"""The events: called from the workflow code (and the scheduler) to decide who hears about what."""
import logging
from datetime import timedelta

from django.db import transaction

from django.db.models import Count, Q
from django.utils import timezone

from .dispatch import notify

log_ = logging.getLogger("notifications")


def safe(fn, *args, **kwargs):
    """Run a hook without ever breaking the workflow that triggered it (own savepoint, errors logged)."""
    try:
        with transaction.atomic():
            return fn(*args, **kwargs)
    except Exception:
        log_.exception("Notification hook %s failed", getattr(fn, "__name__", fn))
        return None


# ------------------------------------------------------------------ recipients

def users_with_roles(*roles):
    from accounts.models import Role, User

    q = Q(role__in=roles, is_active=True)
    if Role.PM in roles:
        q |= Q(is_superuser=True, is_active=True)
    return list(User.objects.filter(q))


def hub_team(hub):
    """The hub's supervisor and its subcontractor's users."""
    from accounts.models import Role, User

    people = []
    if hub.supervisor_id:
        people.append(hub.supervisor)
    if hub.subcontractor_id:
        people += list(User.objects.filter(subcontractor_id=hub.subcontractor_id, role=Role.SUBCONTRACTOR,
                                           is_active=True))
    return people


def _hub(hub):
    return f"{hub.name} ({hub.code})"


# ------------------------------------------------------------------ build & quality

def log_recorded(log):
    """After a log is created/edited: has the hub just become fully built?"""
    hub_milestones(log.hub)


def log_rejected(log, by):
    if not log.created_by_id or log.created_by_id == by.id:
        return
    what = f"{log.get_activity_display()}, {log.km} km" + (f", {log.core}-core" if log.core else "")
    notify([log.created_by], "log_rejected",
           f"Build log rejected — {log.hub.name} {log.date}",
           body=f"Your daily build log for {_hub(log.hub)} on {log.date} ({what}) was rejected by {by}.\n\n"
                f"Reason: {log.review_note}\n\nCorrect it and record it again.",
           link="/logs", key=f"log:{log.pk}",
           sms=f"Build log rejected: {log.hub.name} {log.date} ({what}). Reason: {log.review_note}"[:300])


def hub_milestones(hub):
    from network.services import HubStatus, hub_summary

    status = hub_summary(hub)["status"]
    if status == HubStatus.BUILT:
        notify(users_with_roles("inspector", "pm") + ([hub.supervisor] if hub.supervisor_id else []),
               "hub_ready_precommissioning", f"{hub.name} is fully built — ready for pre-commissioning",
               body=f"All design km for hub {_hub(hub)}, {hub.county.name} County, have been recorded. "
                    "Schedule the pre-commissioning inspection.",
               link=f"/hubs/{hub.pk}", key=f"hub:{hub.pk}",
               sms=f"Hub {_hub(hub)} is fully built and ready for pre-commissioning.")


def inspection_recorded(ins):
    hub = ins.hub
    if ins.outcome == "failed":
        fails = [r for r in ins.results.select_related("item") if r.result == "fail"]
        lines = [f"- {r.item.text}: {r.remark}" for r in fails]
        for c in ins.equipment_checks.all():
            if not c.ok:
                missing = ", ".join(s for s in ("installed", "powered", "configured", "tested") if not getattr(c, s))
                lines.append(f"- {c.equipment_type.upper()} {c.serial} at {c.institution_name or 'the hub site'}: "
                             f"not {missing} — {c.remark}")
        first = fails[0].item.text if fails else (lines[0][2:] if lines else "")
        notify(hub_team(hub) + users_with_roles("pm"), "inspection_failed",
               f"{ins.get_kind_display()} failed — {hub.name}",
               body=f"The {ins.get_kind_display().lower()} inspection of {_hub(hub)} on {ins.date} failed "
                    f"({len(lines)} item(s)):\n\n" + "\n".join(lines) + "\n\nFix these and ask for a re-inspection.",
               link=f"/hubs/{hub.pk}", key=f"ins:{ins.pk}",
               sms=f"{ins.get_kind_display()} FAILED at {_hub(hub)}: {len(lines)} item(s). {first}"[:300])
    elif ins.kind == "pre_commissioning":
        notify(users_with_roles("inspector", "pm"), "hub_ready_commissioning",
               f"{hub.name} passed pre-commissioning — ready for commissioning",
               body=f"Hub {_hub(hub)} passed pre-commissioning on {ins.date}. Schedule commissioning with ICTA.",
               link=f"/hubs/{hub.pk}", key=f"hub:{hub.pk}:{ins.pk}",
               sms=f"Hub {_hub(hub)} passed pre-commissioning. Ready for commissioning.")
    elif ins.kind == "commissioning":
        notify(users_with_roles("finance", "pm"), "hub_ready_invoice",
               f"{hub.name} commissioned — ready to invoice",
               body=f"Hub {_hub(hub)} passed commissioning on {ins.date}. It can now be invoiced to ICTA.",
               link="/invoices", key=f"hub:{hub.pk}:{ins.pk}")


# ------------------------------------------------------------------ invoices

def invoice_moved(inv, action, by):
    from billing.models import InvoiceStatus

    amount = f"KES {inv.total:,.2f}"
    ref = f"{inv.number} ({inv.hub.name}, {amount})"
    team = users_with_roles("finance", "pm") + ([inv.created_by] if inv.created_by_id else [])
    if action == "submit":
        notify(users_with_roles("icta"), "invoice_submitted", f"Invoice {inv.number} for approval",
               body=f"Invoice {ref} has been submitted for your approval.", link="/invoices",
               key=f"inv:{inv.pk}:submit")
    elif inv.status == InvoiceStatus.APPROVED:
        notify(team, "invoice_approved", f"Invoice {inv.number} approved",
               body=f"{by} approved invoice {ref}.", link="/invoices", key=f"inv:{inv.pk}:approve",
               sms=f"Invoice {ref} approved by ICTA.")
    elif inv.status == InvoiceStatus.REJECTED:
        notify(team, "invoice_rejected", f"Invoice {inv.number} rejected",
               body=f"{by} rejected invoice {ref}.\n\nReason: {inv.rejection_reason}\n\n"
                    "The hub can be re-invoiced once the issue is fixed.",
               link="/invoices", key=f"inv:{inv.pk}:reject",
               sms=f"Invoice {ref} REJECTED: {inv.rejection_reason}"[:300])
    elif inv.status == InvoiceStatus.PAID:
        notify(team, "invoice_paid", f"Invoice {inv.number} paid",
               body=f"Invoice {ref} was marked paid (ref {inv.payment_reference}).", link="/invoices",
               key=f"inv:{inv.pk}:paid")


# ------------------------------------------------------------------ maintenance

def _ticket_line(t):
    return f"{t.number} {t.get_priority_display()} — {t.title} at {_hub(t.hub)}"


def ticket_created(t):
    if t.priority in ("P1", "P2"):
        notify(users_with_roles("noc", "pm"), "ticket_urgent", f"{t.priority} fault: {t.title}",
               body=f"{_ticket_line(t)}\nRestore by {timezone.localtime(t.restore_due):%d %b %H:%M}."
               if t.restore_due else _ticket_line(t),
               link="/maintenance", key=f"t:{t.pk}:new", sms=f"{t.priority} FAULT {_ticket_line(t)}"[:300])


def ticket_assigned(t, by):
    if not t.assigned_to_id or t.assigned_to_id == by.id:
        return
    due = ""
    if t.response_due:
        due = f" Be on site by {timezone.localtime(t.response_due):%d %b %H:%M}."
    notify([t.assigned_to], "ticket_assigned", f"Job assigned: {t.number} {t.title}",
           body=f"{_ticket_line(t)} has been assigned to you by {by}.{due}\n\n{t.description}".strip(),
           link="/maintenance", key=f"t:{t.pk}:assign:{t.assigned_to_id}:{t.assigned_at:%Y%m%d%H%M%S}",
           sms=f"New job {_ticket_line(t)}.{due}"[:300])


def ticket_resolved(t, by):
    notify(users_with_roles("noc"), "ticket_resolved", f"{t.number} restored — please confirm and close",
           body=f"{by} restored {_ticket_line(t)}.\nRoot cause: {t.get_root_cause_display()}\n\n{t.resolution}",
           link="/maintenance", key=f"t:{t.pk}:resolved:{t.resolved_at:%Y%m%d%H%M%S}")


def check_sla(now=None):
    """Warn about open tickets 1 hour before a target and once a target is missed."""
    from maintenance.models import Ticket, TicketStatus as S

    now = now or timezone.now()
    soon = now + timedelta(hours=1)
    open_q = Ticket.objects.exclude(status__in=(S.RESOLVED, S.CLOSED, S.CANCELLED)).select_related("hub", "assigned_to")
    n = 0
    for t in open_q.filter(restore_due__lte=soon):
        late = t.restore_due <= now
        who = users_with_roles("noc") + ([t.assigned_to] if t.assigned_to_id else [])
        if late:
            who += users_with_roles("pm")
        word = "PAST its restore target" if late else "due to be restored within 1 hour"
        n += len(notify(who, "sla_warning", f"{t.number} {word}",
                        body=f"{_ticket_line(t)}\nRestore target: {timezone.localtime(t.restore_due):%d %b %H:%M}. "
                             f"Status: {t.get_status_display()}.",
                        link="/maintenance", key=f"t:{t.pk}:restore:{'late' if late else 'soon'}",
                        sms=f"SLA: {t.number} {word} ({timezone.localtime(t.restore_due):%H:%M}). {t.title}"[:300]))
    for t in open_q.filter(arrived_at__isnull=True, response_due__lte=now):
        who = users_with_roles("noc") + ([t.assigned_to] if t.assigned_to_id else [])
        n += len(notify(who, "sla_warning", f"{t.number} — nobody on site yet, response target missed",
                        body=f"{_ticket_line(t)}\nOn-site target was {timezone.localtime(t.response_due):%d %b %H:%M}.",
                        link="/maintenance", key=f"t:{t.pk}:response:late",
                        sms=f"SLA: nobody on site for {t.number} (target {timezone.localtime(t.response_due):%H:%M})."[:300]))
    return n


# ------------------------------------------------------------------ daily digest

def logs_pending_digest(today=None):
    """One message per reviewer listing logs waiting for approval (never their own)."""
    from fieldwork.models import DailyLog, LogStatus
    from network.scoping import hubs_for

    today = today or timezone.localdate()
    n = 0
    for u in users_with_roles("supervisor", "pm"):
        rows = (DailyLog.objects.filter(status=LogStatus.SUBMITTED, hub__in=hubs_for(u))
                .exclude(created_by=u).values("hub__name").annotate(n=Count("id")).order_by("-n"))
        total = sum(r["n"] for r in rows)
        if not total:
            continue
        lines = "\n".join(f"- {r['hub__name']}: {r['n']}" for r in rows[:30])
        n += len(notify([u], "logs_pending", f"{total} build log(s) waiting for your approval",
                        body=f"These daily build logs are waiting for review:\n\n{lines}\n\n"
                             "Invoices cannot be generated for a hub while its logs are unapproved.",
                        link="/logs", key=f"digest:{today}",
                        sms=f"{total} build log(s) waiting for your approval in Fibre Build Tracker."))
    return n
