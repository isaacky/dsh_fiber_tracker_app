from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from accounts.permissions import role_of
from network.models import Hub
from network.scoping import hubs_for
from network.services import HubStatus, hub_summaries

from . import services
from .models import Invoice, InvoiceStatus, ProjectSettings, RateItem
from .serializers import InvoiceSerializer, ProjectSettingsSerializer, RateItemSerializer

FIN = ("pm", "finance")


class ProjectSettingsView(APIView):
    read_roles = "*"
    write_roles = ("pm",)

    def get(self, request):
        return Response(ProjectSettingsSerializer(ProjectSettings.load()).data)

    def put(self, request):
        s = ProjectSettingsSerializer(ProjectSettings.load(), data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)

    patch = put


class RateItemViewSet(viewsets.ModelViewSet):
    queryset = RateItem.objects.all()
    serializer_class = RateItemSerializer
    read_roles = ("pm", "finance", "icta")
    write_roles = FIN
    pagination_class = None


def _calc_json(calc):
    out = {k: (float(v) if hasattr(v, "quantize") else v) for k, v in calc.items() if k != "lines"}
    out["lines"] = [{k: (float(v) if hasattr(v, "quantize") else v) for k, v in l.items()} for l in calc["lines"]]
    return out


class InvoiceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Invoice.objects.select_related("hub__county", "approved_by").prefetch_related("lines")
    serializer_class = InvoiceSerializer
    read_roles = ("pm", "finance", "icta")
    action_roles = {
        "generate": FIN, "preview": FIN + ("icta",), "ready": FIN + ("icta",),
        "submit": FIN, "approve": ("icta", "pm"), "reject": ("icta", "pm"), "mark_paid": FIN,
    }
    filterset_fields = ("status", "hub")
    search_fields = ("number", "hub__name", "hub__code")

    def get_queryset(self):
        qs = super().get_queryset()
        if role_of(self.request.user) == Role.ICTA:
            qs = qs.exclude(status=InvoiceStatus.DRAFT)  # ICTA sees invoices once submitted
        return qs

    @action(detail=False)
    def ready(self, request):
        """Commissioned hubs with no active invoice, with an estimated value."""
        hubs = list(hubs_for(request.user).select_related("county"))
        summaries = hub_summaries([h.id for h in hubs])
        rows = []
        for h in hubs:
            if summaries[h.id]["status"] != HubStatus.COMMISSIONED:
                continue
            calc = services.compute_invoice(h)
            rows.append({"hub": h.id, "code": h.code, "name": h.name, "county": h.county.name,
                         "built_km": summaries[h.id]["built_km"], "estimated_total": float(calc["total"]),
                         "problems": calc["problems"]})
        return Response(rows)

    @action(detail=False)
    def preview(self, request):
        hub = get_object_or_404(hubs_for(request.user), pk=request.query_params.get("hub"))
        return Response(_calc_json(services.compute_invoice(hub)))

    @action(detail=False, methods=["post"])
    def generate(self, request):
        hub = get_object_or_404(Hub, pk=request.data.get("hub"))
        inv = services.generate_invoice(hub, request.user)
        return Response(self.get_serializer(inv).data, status=201)

    def _move(self, request, name):
        inv = self.get_object()
        services.transition(inv, name, request.user, request.data)
        return Response(self.get_serializer(inv).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._move(request, "submit")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._move(request, "approve")

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._move(request, "reject")

    @action(detail=True, methods=["post"])
    def mark_paid(self, request, pk=None):
        return self._move(request, "mark_paid")
