from django.db.models import Count, Q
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


class RegionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Region.objects.all()
    serializer_class = RegionSerializer
    pagination_class = None


class CountyViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = County.objects.select_related("region")
    serializer_class = CountySerializer
    filterset_fields = ("region",)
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
    filterset_fields = ("county", "subcontractor", "supervisor")
    search_fields = ("code", "name", "county__name")
    ordering_fields = ("code", "name", "start_date")

    def get_queryset(self):
        qs = hubs_for(self.request.user).select_related(
            "county__region", "subcontractor", "supervisor"
        ).prefetch_related("plans").annotate(
            institutions_total=Count("institutions", distinct=True),
            institutions_connected=Count("institutions", filter=Q(institutions__connected=True), distinct=True),
        )
        region = self.request.query_params.get("region")
        if region:
            qs = qs.filter(county__region_id=region)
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
