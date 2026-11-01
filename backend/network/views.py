from django.db.models import Count, Q, Subquery, OuterRef, Sum, IntegerField, DecimalField
from django.db.models.functions import Coalesce
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import County, Hub, Institution, Region, Subcontractor
from .scoping import filter_by_hub_scope, hubs_for
from .serializers import (
    CountySerializer,
    HubSerializer,
    InstitutionSerializer,
    RegionSerializer,
    SubcontractorSerializer,
)
from .services import hub_summaries


class RegionViewSet(viewsets.ModelViewSet):
    """ICTA administrative and KPLC regions (?kind=admin|kplc), with targets.

    A blank target means "use the sum of the region's hubs".
    """

    queryset = Region.objects.all()
    serializer_class = RegionSerializer
    write_roles = ("pm",)
    filterset_fields = ("kind",)
    pagination_class = None

    def get_queryset(self):
        from .models import HubPlan

        qs = super().get_queryset()
        planned = lambda field: Subquery(  # noqa: E731
            HubPlan.objects.filter(**{f"hub__{field}": OuterRef("pk")}).values(f"hub__{field}")
            .annotate(t=Sum("planned_km")).values("t")[:1], output_field=DecimalField())
        insts = lambda field: Subquery(  # noqa: E731
            Institution.objects.filter(**{f"hub__{field}": OuterRef("pk")}).values(f"hub__{field}")
            .annotate(n=Count("id")).values("n")[:1], output_field=IntegerField())
        hubs = lambda field: Subquery(  # noqa: E731
            Hub.objects.filter(**{field: OuterRef("pk")}).values(field).annotate(n=Count("id")).values("n")[:1],
            output_field=IntegerField())
        return qs.annotate(
            hubs=Coalesce(hubs("admin_region"), hubs("kplc_region"), 0),
            hubs_planned_km=Coalesce(planned("admin_region"), planned("kplc_region")),
            hubs_institutions=Coalesce(insts("admin_region"), insts("kplc_region"), 0),
        )

    def perform_destroy(self, instance):
        from rest_framework.exceptions import ValidationError

        if instance.admin_hubs.exists() or instance.kplc_hubs.exists():
            raise ValidationError("This region still has hubs. Move them to another region first.")
        instance.delete()


class CountyViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = County.objects.all()
    serializer_class = CountySerializer
    pagination_class = None


class SubcontractorViewSet(viewsets.ModelViewSet):
    queryset = Subcontractor.objects.all()
    serializer_class = SubcontractorSerializer
    write_roles = ("pm",)
    search_fields = ("name", "contact_person")
    pagination_class = None


class HubViewSet(viewsets.ModelViewSet):
    """Hubs with derived progress/status.

    Extra query params: region, status (derived status code, comma-separated allowed).
    """

    queryset = Hub.objects.all()
    serializer_class = HubSerializer
    write_roles = ("pm",)
    filterset_fields = ("county", "subcontractor", "supervisor", "admin_region", "kplc_region")
    search_fields = ("code", "name", "county__name")
    ordering_fields = ("code", "name", "start_date")

    def get_queryset(self):
        qs = hubs_for(self.request.user).select_related(
            "county", "admin_region", "kplc_region", "subcontractor", "supervisor"
        ).prefetch_related("plans").annotate(
            institutions_total=Count("institutions", distinct=True),
            institutions_connected=Count("institutions", filter=Q(institutions__connected=True), distinct=True),
        )
        return qs

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        summaries = hub_summaries(qs.values_list("id", flat=True))
        wanted = request.query_params.get("status")
        if wanted:
            codes = set(wanted.split(","))
            qs = qs.filter(id__in=[hid for hid, s in summaries.items() if s["status"] in codes])
        page = self.paginate_queryset(qs)
        ctx = {**self.get_serializer_context(), "summaries": summaries}
        if page is not None:
            return self.get_paginated_response(HubSerializer(page, many=True, context=ctx).data)
        return Response(HubSerializer(qs, many=True, context=ctx).data)

    def retrieve(self, request, *args, **kwargs):
        hub = self.get_object()
        ctx = {**self.get_serializer_context(), "summaries": hub_summaries([hub.id])}
        return Response(HubSerializer(hub, context=ctx).data)

    @action(detail=False)
    def map(self, request):
        """Hubs with coordinates for the map, with stage and institution counts."""
        qs = self.filter_queryset(self.get_queryset())
        summaries = hub_summaries(qs.values_list("id", flat=True))
        points, unmapped = [], 0
        for h in qs:
            if h.latitude is None or h.longitude is None:
                unmapped += 1
                continue
            s = summaries[h.id]
            points.append({
                "id": h.id, "code": h.code, "name": h.name, "lat": float(h.latitude), "lng": float(h.longitude),
                "county": h.county.name, "admin_region": getattr(h.admin_region, "name", None),
                "kplc_region": getattr(h.kplc_region, "name", None),
                "subcontractor": getattr(h.subcontractor, "name", None),
                "institutions_total": h.institutions_total, "institutions_connected": h.institutions_connected,
                "status": s["status"], "status_label": s["status_label"], "progress": s["progress"],
                "built_km": s["built_km"], "planned_km": s["planned_km"],
            })
        return Response({"hubs": points, "unmapped": unmapped})

    @action(detail=False)
    def options_list(self, request):
        """Light list (id, code, name) for dropdowns."""
        qs = hubs_for(request.user).order_by("name").values("id", "code", "name", "county__name")
        return Response([{"id": h["id"], "code": h["code"], "name": h["name"], "county": h["county__name"]} for h in qs])


class InstitutionViewSet(viewsets.ModelViewSet):
    queryset = Institution.objects.select_related("hub")
    serializer_class = InstitutionSerializer
    write_roles = ("pm", "supervisor")
    filterset_fields = ("hub", "category", "connected")
    search_fields = ("name", "hub__name", "hub__code")

    def get_queryset(self):
        return filter_by_hub_scope(self.request.user, super().get_queryset())
