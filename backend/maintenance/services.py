"""Ticket workflow, equipment swaps and preventive-visit scheduling."""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts.permissions import role_of
from fieldwork.models import Equipment, EquipmentStatus

from .models import (
    EquipmentSwap,
    MaintenancePlan,
    MaintenanceVisit,
    Priority,
    RootCause,
    Source,
    Ticket,
    TicketEvent,
    TicketMaterial,
    TicketStatus,
    VisitResult,
    VisitStatus,
)
from .scoping import ASSIGNABLE_ROLES, MAINT_ADMIN

S = TicketStatus

# to-status: (allowed from-statuses, who may do it: "field" = assigned person or admin, "admin" = PM/NOC only)
TRANSITIONS = {
    S.EN_ROUTE: ((S.ASSIGNED,), "field"),
    S.ON_SITE: ((S.ASSIGNED, S.EN_ROUTE), "field"),
    S.RESOLVED: ((S.ASSIGNED, S.EN_ROUTE, S.ON_SITE), "field"),
    S.CLOSED: ((S.RESOLVED,), "admin"),
    S.ASSIGNED: ((S.RESOLVED,), "admin"),  # re-open: service not actually restored
    S.CANCELLED: ((S.OPEN, S.ASSIGNED, S.EN_ROUTE, S.ON_SITE), "admin"),
}


def event_time(value):
    """Time reported by the device (offline actions), clamped to something sensible."""
    now = timezone.now()
    if not value:
        return now
    t = parse_datetime(str(value)) if not hasattr(value, "tzinfo") else value
    if t is None:
        raise ValidationError({"at": "Invalid date/time."})
    if timezone.is_naive(t):
        t = timezone.make_aware(t)
    return min(t, now + timedelta(minutes=5))


@transaction.atomic
def create_ticket(user, **data):
    t = Ticket(created_by=user, **data)
    t.apply_sla()
    t.save()
    t.number = f"MT-{t.reported_at:%Y}-{t.id:05d}"
    t.save(update_fields=["number"])
    TicketEvent.objects.create(ticket=t, by=user, status=t.status, at=t.reported_at,
                               note=f"Ticket raised ({t.get_source_display()}). {t.get_priority_display()}")
    from notifications import hooks

    hooks.safe(hooks.ticket_created, t)
    if t.assigned_to_id:
        assign(t, t.assigned_to, user)
    return t


@transaction.atomic
def assign(ticket, assignee, by, note=""):
    if ticket.status in (S.RESOLVED, S.CLOSED, S.CANCELLED):
        raise ValidationError({"status": "This ticket is no longer open."})
    if role_of(assignee) not in ASSIGNABLE_ROLES or not assignee.is_active:
        raise ValidationError({"assigned_to": "Assign to an active technician, supervisor or subcontractor user."})
    ticket.assigned_to = assignee
    ticket.assigned_at = timezone.now()
    if ticket.status == S.OPEN:
        ticket.status = S.ASSIGNED
    ticket.save()
    TicketEvent.objects.create(ticket=ticket, by=by, status=ticket.status,
                               note=f"Assigned to {assignee}. {note}".strip())
    from notifications import hooks

    hooks.safe(hooks.ticket_assigned, ticket, by)
    return ticket


@transaction.atomic
def move(ticket, to, user, *, at=None, note="", latitude=None, longitude=None, resolution="", root_cause="",
         client_id=None):
    if client_id and TicketEvent.objects.filter(client_id=client_id).exists():
        return ticket  # already applied (mobile retry)
    if to not in TRANSITIONS:
        raise ValidationError({"to": "Unknown status change."})
    allowed_from, who = TRANSITIONS[to]
    is_admin = role_of(user) in MAINT_ADMIN
    if who == "admin" and not is_admin:
        raise PermissionDenied("Only the NOC or the project manager can do this.")
    if who == "field" and not (is_admin or ticket.assigned_to_id == user.id):
        raise PermissionDenied("Only the assigned technician (or the NOC) can update this ticket.")
    if ticket.status not in allowed_from:
        raise ValidationError({"to": f"Cannot go from '{ticket.get_status_display()}' to '{S(to).label}'."})
    when = max(event_time(at), ticket.reported_at)
    if to == S.EN_ROUTE:
        ticket.en_route_at = when
    elif to == S.ON_SITE:
        ticket.arrived_at = when
    elif to == S.RESOLVED:
        if not (resolution or "").strip():
            raise ValidationError({"resolution": "Describe what was done to restore service."})
        if root_cause not in RootCause.values:
            raise ValidationError({"root_cause": "Choose the root cause."})
        ticket.resolved_at, ticket.resolution, ticket.root_cause = when, resolution.strip(), root_cause
        if not ticket.arrived_at:
            ticket.arrived_at = when
    elif to == S.CLOSED:
        ticket.closed_at = when
    elif to == S.ASSIGNED:  # re-open
        if not (note or "").strip():
            raise ValidationError({"note": "Say why the ticket is being re-opened."})
        ticket.resolved_at = None
    elif to == S.CANCELLED:
        if not (note or "").strip():
            raise ValidationError({"note": "Give a reason for cancelling."})
    ticket.status = to
    ticket.save()
    TicketEvent.objects.create(ticket=ticket, by=user, status=to, at=when, note=note or "",
                               latitude=latitude or None, longitude=longitude or None, client_id=client_id)
    if to == S.RESOLVED:
        from notifications import hooks

        hooks.safe(hooks.ticket_resolved, ticket, user)
    return ticket


def add_note(ticket, user, note, *, at=None, latitude=None, longitude=None, client_id=None):
    if client_id and TicketEvent.objects.filter(client_id=client_id).exists():
        return
    if not (note or "").strip():
        raise ValidationError({"note": "Write a note."})
    TicketEvent.objects.create(ticket=ticket, by=user, at=event_time(at), note=note.strip(),
                               latitude=latitude or None, longitude=longitude or None, client_id=client_id)


def _check_field_access(ticket, user):
    if role_of(user) not in MAINT_ADMIN and ticket.assigned_to_id != user.id:
        raise PermissionDenied("Only the assigned technician (or the NOC) can update this ticket.")
    if ticket.status in (S.CLOSED, S.CANCELLED):
        raise ValidationError({"status": "This ticket is closed."})


def add_material(ticket, user, material, quantity, client_id=None):
    if client_id:
        existing = TicketMaterial.objects.filter(client_id=client_id).first()
        if existing:
            return existing
    _check_field_access(ticket, user)
    if quantity is None or quantity <= 0:
        raise ValidationError({"quantity": "Quantity must be positive."})
    return TicketMaterial.objects.create(ticket=ticket, material=material, quantity=quantity, added_by=user,
                                         client_id=client_id)


@transaction.atomic
def swap_equipment(ticket, user, removed_id, new_serial, new_model="", notes="", client_id=None):
    if client_id:
        existing = EquipmentSwap.objects.filter(client_id=client_id).first()
        if existing:
            return existing
    _check_field_access(ticket, user)
    removed = Equipment.objects.select_for_update().filter(pk=removed_id, hub=ticket.hub).first()
    if not removed:
        raise ValidationError({"removed": "Choose equipment installed on this hub."})
    from fieldwork.serials import clean_serial, serial_key

    new_serial = clean_serial(new_serial)
    if not new_serial:
        raise ValidationError({"new_serial": "Enter the serial number of the replacement unit."})
    if serial_key(new_serial) == removed.serial_key:
        raise ValidationError({"new_serial": "The replacement must have a different serial number."})
    installed = Equipment.objects.select_for_update().filter(serial_key=serial_key(new_serial)).first()
    if installed and installed.status != EquipmentStatus.IN_STORE:
        raise ValidationError({"new_serial": f"{new_serial} is already {installed.get_status_display().lower()} "
                                             f"at {installed.hub} — only units in store can be installed."})
    today = timezone.localdate()
    if installed:
        installed.hub, installed.institution = removed.hub, removed.institution
        installed.status, installed.installed_on = EquipmentStatus.INSTALLED, today
        installed.notes = f"Installed on {ticket.number} replacing {removed.serial}"
        installed.save()
    else:
        installed = Equipment.objects.create(
            type=removed.type, model=new_model or removed.model, serial=new_serial, hub=removed.hub,
            institution=removed.institution, status=EquipmentStatus.INSTALLED, installed_on=today,
            notes=f"Installed on {ticket.number} replacing {removed.serial}")
    removed.status = EquipmentStatus.FAULTY
    removed.institution = None
    removed.notes = f"Removed on {ticket.number}, replaced by {installed.serial}. {notes}".strip()
    removed.save()
    swap = EquipmentSwap.objects.create(ticket=ticket, removed=removed, installed=installed, by=user, notes=notes,
                                        client_id=client_id)
    TicketEvent.objects.create(ticket=ticket, by=user,
                               note=f"Swapped {removed.get_type_display()} {removed.serial} → {installed.serial}")
    return swap


# --------------------------------------------------------------------------- preventive maintenance

def maintained_hubs(plan):
    """Hubs handed over (commissioned or later) that the plan covers."""
    from network.models import Hub
    from network.services import HubStatus, hub_summaries

    qs = Hub.objects.all()
    if plan.admin_region_id:
        qs = qs.filter(admin_region_id=plan.admin_region_id)
    ids = list(qs.values_list("id", flat=True))
    done = {HubStatus.COMMISSIONED, HubStatus.INVOICED, HubStatus.PAID}
    sums = hub_summaries(ids)
    return Hub.objects.filter(id__in=[i for i in ids if sums[i]["status"] in done]).select_related("supervisor")


@transaction.atomic
def generate_visits(horizon_days=30, today=None):
    """Create the next scheduled visit for every plan/hub pair that is due within the horizon."""
    today = today or timezone.localdate()
    created = 0
    for plan in MaintenancePlan.objects.filter(active=True):
        for hub in maintained_hubs(plan):
            last = plan.visits.filter(hub=hub).exclude(status=VisitStatus.CANCELLED).order_by("-due_date").first()
            if last and last.status == VisitStatus.SCHEDULED:
                continue
            if last:
                base = timezone.localtime(last.completed_at).date() if last.completed_at else last.due_date
                due = base + timedelta(days=plan.frequency_days)
            else:
                due = today
            if due <= today + timedelta(days=horizon_days):
                _, made = MaintenanceVisit.objects.get_or_create(
                    plan=plan, hub=hub, due_date=due, defaults={"assigned_to": hub.supervisor})
                created += made
    return created


@transaction.atomic
def complete_visit(visit, user, results, remarks="", at=None, latitude=None, longitude=None):
    if visit.status == VisitStatus.DONE:
        return visit  # already completed (mobile retry)
    if visit.status == VisitStatus.CANCELLED:
        raise ValidationError({"status": "This visit was cancelled."})
    if role_of(user) not in MAINT_ADMIN and visit.assigned_to_id not in (None, user.id):
        raise PermissionDenied("This visit is assigned to someone else.")
    items = {i.id: i for i in visit.plan.checklist.items.all()}
    answers = {int(r["item"]): r for r in results}
    if set(answers) != set(items):
        raise ValidationError({"results": "Answer every checklist item."})
    for r in answers.values():
        if r.get("result") not in ("pass", "fail", "na"):
            raise ValidationError({"results": "Each answer must be pass, fail or na."})
        if r["result"] == "fail" and not (r.get("remark") or "").strip():
            raise ValidationError({"results": f"Add a remark for failed item: {items[int(r['item'])].text}"})
    VisitResult.objects.bulk_create([
        VisitResult(visit=visit, item=items[i], result=r["result"], remark=(r.get("remark") or "")[:255])
        for i, r in answers.items()])
    fails = [r for r in answers.values() if r["result"] == "fail"]
    visit.status = VisitStatus.DONE
    visit.completed_at = event_time(at)
    visit.completed_by = user
    visit.outcome = "issues" if fails else "passed"
    visit.remarks = remarks or ""
    visit.latitude, visit.longitude = latitude or None, longitude or None
    if fails:
        text = "\n".join(f"- {items[int(r['item'])].text}: {r.get('remark', '')}" for r in fails)
        visit.follow_up = create_ticket(
            user, title=f"Issues found on {visit.plan.name}", description=f"{text}\n\n{remarks}".strip(),
            category="other", priority=Priority.P4, source=Source.PREVENTIVE, hub=visit.hub)
    visit.save()
    return visit


