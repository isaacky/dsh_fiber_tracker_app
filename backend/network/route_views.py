"""Fibre route lines: preview a file, import it into a hub, serve lines for maps, export KML."""
from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from .geo import GeoError, bbox, in_kenya, line_length_km, parse_route_file, simplify, to_kml
from .models import CORES, MarkerKind, Route, RouteKind, RouteMarker
from .scoping import hubs_for

IMPORT_ROLES = ("pm", "supervisor")


class RouteSerializer(serializers.ModelSerializer):
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    imported_by_name = serializers.SerializerMethodField()
    points = serializers.SerializerMethodField()

    class Meta:
        model = Route
        fields = ("id", "hub", "hub_code", "hub_name", "name", "kind", "kind_label", "core", "length_km", "points",
                  "description", "source_file", "source_format", "imported_by_name", "created_at")
        read_only_fields = ("hub", "length_km", "source_file", "source_format", "created_at")

    def get_imported_by_name(self, obj):
        return str(obj.imported_by) if obj.imported_by_id else None

    def get_points(self, obj):
        return len(obj.coordinates or [])


class LineIn(serializers.Serializer):
    name = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")
    description = serializers.CharField(allow_blank=True, required=False, default="")
    core = serializers.ChoiceField(choices=CORES, allow_null=True, required=False)
    coords = serializers.ListField(child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=3),
                                   min_length=2, max_length=200000)


class MarkerIn(serializers.Serializer):
    name = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")
    kind = serializers.ChoiceField(choices=MarkerKind.choices, default=MarkerKind.OTHER)
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)


class ImportIn(serializers.Serializer):
    hub = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=RouteKind.choices, default=RouteKind.AS_BUILT)
    replace = serializers.BooleanField(default=False, help_text="Delete this hub's existing routes of the same kind first")
    file_name = serializers.CharField(max_length=255, allow_blank=True, required=False, default="")
    source_format = serializers.CharField(max_length=10, allow_blank=True, required=False, default="")
    lines = LineIn(many=True, required=False, default=list)
    markers = MarkerIn(many=True, required=False, default=list)

    def validate(self, attrs):
        if not attrs["lines"] and not attrs["markers"]:
            raise serializers.ValidationError("Nothing to import.")
        for ln in attrs["lines"]:
            for p in ln["coords"]:
                if abs(p[0]) > 180 or abs(p[1]) > 90:
                    raise serializers.ValidationError("Coordinates must be longitude/latitude (WGS84).")
        return attrs


def _route_json(r, tolerance):
    coords = r.coordinates if not tolerance else simplify(r.coordinates, tolerance)
    return {"id": r.id, "hub": r.hub_id, "hub_name": r.hub.name, "name": r.name, "kind": r.kind, "core": r.core,
            "length_km": float(r.length_km), "coords": [[round(p[0], 6), round(p[1], 6)] for p in coords]}


class RouteViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                   mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """GET /routes/?hub=  (list without coordinates) · PATCH name/core/kind · DELETE
    POST /routes/preview/  multipart file  -> parsed lines/markers, nothing saved
    POST /routes/import/   {hub, kind, replace, lines, markers} -> saved
    GET  /routes/map/      ?hub= | admin_region= | kplc_region= | subcontractor=  -> lines for maps
    GET  /routes/export/?hub=  -> KML download
    """

    serializer_class = RouteSerializer
    write_roles = IMPORT_ROLES
    action_roles = {"preview": IMPORT_ROLES, "import_routes": IMPORT_ROLES, "map": "*", "export": "*", "summary": "*"}
    pagination_class = None

    def get_queryset(self):
        qs = Route.objects.filter(hub__in=hubs_for(self.request.user)).select_related("hub", "imported_by")
        p = self.request.query_params
        for f in ("hub", "kind", "core"):
            if p.get(f):
                qs = qs.filter(**{f: p[f]})
        if p.get("admin_region"):
            qs = qs.filter(hub__admin_region_id=p["admin_region"])
        if p.get("kplc_region"):
            qs = qs.filter(hub__kplc_region_id=p["kplc_region"])
        if p.get("subcontractor"):
            qs = qs.filter(hub__subcontractor_id=p["subcontractor"])
        return qs

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def preview(self, request):
        f = request.FILES.get("file")
        if not f:
            return Response({"file": "Attach a KML, KMZ, GPX or GeoJSON file."}, status=400)
        try:
            parsed = parse_route_file(f.name, f.read())
        except GeoError as e:
            return Response({"file": str(e)}, status=400)
        lines = parsed["lines"]
        all_pts = [p for ln in lines for p in ln["coords"]] + [[m["lng"], m["lat"]] for m in parsed["markers"]]
        totals = defaultdict(float)
        for ln in lines:
            totals[str(ln["core_guess"] or "unknown")] += ln["length_km"]
        return Response({**parsed, "file_name": f.name, "bbox": bbox(all_pts) if all_pts else None,
                         "total_km": round(sum(l["length_km"] for l in lines), 3),
                         "km_by_core_guess": {k: round(v, 3) for k, v in totals.items()}})

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[JSONParser])
    def import_routes(self, request):
        s = ImportIn(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        hub = get_object_or_404(hubs_for(request.user), pk=d["hub"])
        with transaction.atomic():
            removed = 0
            if d["replace"]:
                removed = hub.routes.filter(kind=d["kind"]).count()
                hub.routes.filter(kind=d["kind"]).delete()
                hub.route_markers.filter(route_kind=d["kind"]).delete()
            routes = [Route(hub=hub, name=ln["name"], description=ln["description"][:5000], kind=d["kind"], core=ln.get("core"),
                            coordinates=[[round(p[0], 7), round(p[1], 7)] for p in ln["coords"]],
                            length_km=Decimal(str(round(line_length_km(ln["coords"]), 3))), source_file=d["file_name"],
                            source_format=d["source_format"][:10], imported_by=request.user) for ln in d["lines"]]
            Route.objects.bulk_create(routes)
            RouteMarker.objects.bulk_create([
                RouteMarker(hub=hub, name=m["name"], kind=m["kind"], latitude=Decimal(str(round(m["lat"], 6))),
                            longitude=Decimal(str(round(m["lng"], 6))), route_kind=d["kind"], source_file=d["file_name"],
                            imported_by=request.user) for m in d["markers"]])
            # place the hub on the map if it has no coordinates yet
            if hub.latitude is None and routes:
                first = routes[0].coordinates[0]
                if in_kenya(first[0], first[1]):
                    hub.longitude, hub.latitude = Decimal(str(round(first[0], 6))), Decimal(str(round(first[1], 6)))
                    hub.save(update_fields=["latitude", "longitude"])
        return Response({"routes": len(routes), "markers": len(d["markers"]), "replaced": removed,
                         "km": round(sum(float(r.length_km) for r in routes), 3)}, status=201)

    @action(detail=False)
    def map(self, request):
        """Lines for the map. Overview requests are simplified (~5 m); a single hub gets full detail + markers."""
        qs = self.get_queryset()
        one_hub = bool(request.query_params.get("hub"))
        routes = [_route_json(r, None if one_hub else 0.00005) for r in qs]
        out = {"routes": routes}
        if one_hub:
            mk = RouteMarker.objects.filter(hub__in=hubs_for(request.user), hub_id=request.query_params["hub"])
            out["markers"] = [{"id": m.id, "name": m.name, "kind": m.kind, "kind_label": m.get_kind_display(),
                               "route_kind": m.route_kind, "lat": float(m.latitude), "lng": float(m.longitude)} for m in mk]
        return Response(out)

    @action(detail=False)
    def summary(self, request):
        """km mapped per core and kind for one hub (?hub=), to compare with design and logged km."""
        rows = defaultdict(lambda: {"design": 0.0, "as_built": 0.0})
        for r in self.get_queryset().only("core", "kind", "length_km"):
            rows[str(r.core or "unknown")][r.kind] += float(r.length_km)
        return Response({k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in rows.items()})

    @action(detail=False)
    def export(self, request):
        hub = get_object_or_404(hubs_for(request.user), pk=request.query_params.get("hub"))
        routes = [{"name": r.name, "core": r.core, "kind": r.get_kind_display(), "coords": r.coordinates,
                   "length_km": r.length_km} for r in hub.routes.all()]
        markers = [{"name": m.name, "kind": m.get_kind_display(), "lat": float(m.latitude), "lng": float(m.longitude)}
                   for m in hub.route_markers.all()]
        resp = HttpResponse(to_kml(f"{hub.code} {hub.name}", routes, markers), content_type="application/vnd.google-earth.kml+xml")
        resp["Content-Disposition"] = f'attachment; filename="{hub.code}-routes.kml"'
        return resp

    def perform_destroy(self, instance):
        instance.delete()


class RouteMarkerViewSet(mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = RouteMarker.objects.all()
    write_roles = IMPORT_ROLES

    def get_queryset(self):
        return RouteMarker.objects.filter(hub__in=hubs_for(self.request.user))
