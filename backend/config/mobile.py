"""Mobile app support: one call that returns everything the app caches for offline use."""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import role_of
from accounts.serializers import UserSerializer
from fieldwork.install import INSTALL_ROLES
from fieldwork.models import Activity, Equipment, EquipmentType, Material
from network.models import Institution
from maintenance.models import ACTIVE_STATUSES, Category, Priority, RootCause, TicketStatus, VisitStatus
from maintenance.scoping import FIELD_ROLES, MAINT_ADMIN, tickets_for, visits_for
from maintenance.serializers import MaintenanceVisitSerializer, TicketSerializer
from network.models import CORE_CHOICES
from network.scoping import hubs_for
from network.services import HubStatus, hub_summaries
from quality.models import ChecklistTemplate


def capabilities(user):
    role = role_of(user)
    return {
        "log_build": role in ("pm", "supervisor", "subcontractor"),
        "review_logs": role in ("pm", "supervisor"),
        "inspect": role in ("pm", "inspector"),
        "maintenance": role in MAINT_ADMIN + FIELD_ROLES,
        "install_equipment": role in INSTALL_ROLES,
    }


def equipment_row(e):
    return {"id": e.id, "hub": e.hub_id, "type": e.type, "type_label": e.get_type_display(), "serial": e.serial,
            "serial_key": e.serial_key, "model": e.model, "status": e.status,
            "institution": e.institution.name if e.institution_id else None, "institution_id": e.institution_id}


class MobileBootstrapView(APIView):
    read_roles = "*"

    def get(self, request):
        user = request.user
        caps = capabilities(user)
        data = {
            "server_time": timezone.now(),
            "min_app_version": settings.MOBILE_MIN_VERSION,
            "user": UserSerializer(user).data,
            "can": caps,
            "choices": {
                "activities": [{"value": v, "label": l} for v, l in Activity.choices],
                "cores": [{"value": v, "label": l} for v, l in CORE_CHOICES],
                "priorities": [{"value": v, "label": l} for v, l in Priority.choices],
                "categories": [{"value": v, "label": l} for v, l in Category.choices],
                "root_causes": [{"value": v, "label": l} for v, l in RootCause.choices],
                "ticket_statuses": [{"value": v, "label": l} for v, l in TicketStatus.choices],
                "equipment_types": [{"value": v, "label": l} for v, l in EquipmentType.choices],
            },
        }

        hubs = list(hubs_for(user).select_related("county"))
        sums = hub_summaries([h.id for h in hubs]) if hubs else {}
        data["hubs"] = [{
            "id": h.id, "code": h.code, "name": h.name, "county": h.county.name,
            "lat": float(h.latitude) if h.latitude is not None else None,
            "lng": float(h.longitude) if h.longitude is not None else None,
            "status": sums[h.id]["status"], "status_label": sums[h.id]["status_label"],
            "progress": sums[h.id]["progress"], "planned": sums[h.id]["planned"], "built": sums[h.id]["built"],
        } for h in hubs]

        data["materials"] = [
            {"id": m.id, "code": m.code, "name": m.name, "unit": m.unit, "category": m.category, "core": m.core}
            for m in Material.objects.filter(active=True)
        ]
        data["checklists"] = [
            {"id": t.id, "kind": t.kind, "name": t.name, "version": t.version,
             "items": [{"id": i.id, "order": i.order, "section": i.section, "text": i.text} for i in t.items.all()]}
            for t in ChecklistTemplate.objects.filter(active=True).prefetch_related("items")
        ]

        if caps["inspect"]:
            data["inspection_queue"] = [
                {"hub": h["id"], "next": "pre_commissioning" if h["status"] == HubStatus.BUILT else "commissioning"}
                for h in data["hubs"] if h["status"] in (HubStatus.BUILT, HubStatus.PRE_COMMISSIONED)
            ]

        if caps["maintenance"]:
            ctx = {"request": request}
            tickets = (tickets_for(user).filter(status__in=list(ACTIVE_STATUSES) + [TicketStatus.RESOLVED])
                       .select_related("hub__county", "hub__admin_region", "hub__kplc_region", "institution",
                                       "equipment", "assigned_to"))
            if role_of(user) in MAINT_ADMIN:
                tickets = tickets.filter(assigned_to=user) | tickets.filter(status=TicketStatus.OPEN)
            tickets = list(tickets.order_by("priority", "reported_at")[:300])
            visits = list(visits_for(user).filter(
                status=VisitStatus.SCHEDULED, due_date__lte=timezone.localdate() + timedelta(days=30))
                .select_related("plan", "hub__county", "assigned_to")[:300])
            data["tickets"] = TicketSerializer(tickets, many=True, context=ctx).data
            data["visits"] = MaintenanceVisitSerializer(visits, many=True, context=ctx).data
            hub_ids = {t.hub_id for t in tickets} | {v.hub_id for v in visits}
            data["equipment"] = [
                equipment_row(e)
                for e in Equipment.objects.filter(hub_id__in=hub_ids).exclude(status="rma").select_related("institution")
            ]

        if caps["install_equipment"]:
            ids = [h["id"] for h in data["hubs"]]
            data["institutions"] = list(Institution.objects.filter(hub_id__in=ids).values(
                "id", "hub", "name", "category", "connected").order_by("hub", "name"))
            have = {e["id"] for e in data.get("equipment", [])}
            data["equipment"] = data.get("equipment", []) + [
                equipment_row(e) for e in Equipment.objects.filter(hub_id__in=ids).exclude(status="rma")
                .select_related("institution") if e.id not in have]
            data["equipment_models"] = {
                t: list(Equipment.objects.filter(type=t).exclude(model="").values_list("model", flat=True)
                        .distinct().order_by("model")[:20])
                for t in EquipmentType.values}
        return Response(data)
