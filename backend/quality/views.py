from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from config.mixins import IdempotentCreateMixin
from network.scoping import filter_by_hub_scope, hubs_for
from network.services import HubStatus, hub_summaries

from .models import ChecklistTemplate, Inspection, InspectionKind
from .precommissioning import build_summary, equipment_sheet
from .serializers import ChecklistTemplateSerializer, InspectionSerializer


class ChecklistTemplateViewSet(viewsets.ReadOnlyModelViewSet):
    """Checklists are edited in the Django admin; the API serves them to inspectors."""

    queryset = ChecklistTemplate.objects.prefetch_related("items")
    write_roles = ("pm", "noc")
    serializer_class = ChecklistTemplateSerializer
    filterset_fields = ("kind", "active")
    pagination_class = None


class InspectionViewSet(IdempotentCreateMixin, mixins.CreateModelMixin, viewsets.ReadOnlyModelViewSet):
    """Append-only: inspections can be created and read, never edited or deleted via the API."""

    queryset = Inspection.objects.select_related("hub").prefetch_related("results__item", "equipment_checks")
    serializer_class = InspectionSerializer
    write_roles = ("pm", "inspector")
    filterset_fields = ("hub", "kind", "outcome")
    search_fields = ("hub__name", "hub__code", "inspector_name")

    def get_queryset(self):
        return filter_by_hub_scope(self.request.user, super().get_queryset())

    @action(detail=True)
    def certificate(self, request, pk=None):
        """Certificate (passed) or inspection report (failed) as a PDF, with signatures and photos."""
        from billing.views import pdf_response
        from documents.builders import certificate_number, inspection_data
        from documents.certificate_pdf import render_certificate

        ins = self.get_object()
        photos = request.query_params.get("photos", "1") not in ("0", "false", "no")
        return pdf_response(render_certificate(inspection_data(ins, include_photos=photos)),
                            f"{certificate_number(ins)}.pdf")

    @action(detail=False)
    def prepare(self, request):
        """Everything the inspection form shows for one hub: the active checklist, the fibre built per core and
        (pre-commissioning) every institution with the equipment installed there."""
        from rest_framework.exceptions import ValidationError

        kind = request.query_params.get("kind", InspectionKind.PRE_COMMISSIONING)
        hub = hubs_for(request.user).filter(pk=request.query_params.get("hub") or 0).select_related("county").first()
        if not hub:
            raise ValidationError({"hub": "Choose one of your hubs."})
        template = ChecklistTemplate.objects.filter(kind=kind, active=True).order_by("-version").first()
        return Response({
            "hub": {"id": hub.id, "code": hub.code, "name": hub.name, "county": hub.county.name},
            "kind": kind,
            "template": ChecklistTemplateSerializer(template).data if template else None,
            "build_summary": build_summary(hub),
            "equipment": equipment_sheet(hub) if kind == InspectionKind.PRE_COMMISSIONING else [],
        })

    @action(detail=False)
    def queue(self, request):
        """Hubs waiting for their next inspection."""
        hubs = list(hubs_for(request.user).select_related("county", "subcontractor"))
        summaries = hub_summaries([h.id for h in hubs])
        rows = []
        for h in hubs:
            s = summaries[h.id]
            nxt = None
            if s["status"] == HubStatus.BUILT:
                nxt = "pre_commissioning"
            elif s["status"] == HubStatus.PRE_COMMISSIONED:
                nxt = "commissioning"
            if not nxt:
                continue
            last = s["last_commissioning"] if nxt == "commissioning" else s["last_pre_commissioning"]
            rows.append({
                "hub": h.id, "code": h.code, "name": h.name, "county": h.county.name,
                "subcontractor": getattr(h.subcontractor, "name", None), "status": s["status"],
                "status_label": s["status_label"], "next": nxt,
                "reinspection": bool(last and last["outcome"] == "failed"),
            })
        rows.sort(key=lambda r: (not r["reinspection"], r["next"], r["code"]))
        return Response(rows)
