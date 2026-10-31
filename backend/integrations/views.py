from django.http import HttpResponse
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from . import sap
from .importers import TEMPLATES, read_csv, run_import, template_csv
from .models import ImportBatch, ImportKind

IMPORT_ROLES = ("pm", "finance")


class ImportBatchSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    uploaded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = ImportBatch
        fields = ("id", "kind", "kind_label", "source", "file_name", "uploaded_by_name", "created_at", "dry_run",
                  "rows_total", "rows_created", "rows_updated", "rows_failed", "errors")

    def get_uploaded_by_name(self, obj):
        return str(obj.uploaded_by) if obj.uploaded_by_id else None


class ImportViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ImportBatch.objects.select_related("uploaded_by")
    serializer_class = ImportBatchSerializer
    read_roles = IMPORT_ROLES
    action_roles = {"upload": IMPORT_ROLES, "template": IMPORT_ROLES, "kinds": IMPORT_ROLES}
    filterset_fields = ("kind", "source")

    @action(detail=False)
    def kinds(self, request):
        return Response({
            "kinds": [{"code": c, "label": l, **TEMPLATES[c]} for c, l in ImportKind.choices],
            "sap_configured": sap.is_configured(),
        })

    @action(detail=False)
    def template(self, request):
        kind = request.query_params.get("kind")
        if kind not in ImportKind.values:
            return Response({"kind": "Unknown import kind."}, status=400)
        resp = HttpResponse(template_csv(kind), content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="{kind}-template.csv"'
        return resp

    @action(detail=False, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def upload(self, request):
        kind = request.data.get("kind")
        f = request.FILES.get("file")
        if kind not in ImportKind.values:
            return Response({"kind": "Choose what you are importing."}, status=400)
        if not f:
            return Response({"file": "Attach a CSV file."}, status=400)
        if f.size > 20 * 1024 * 1024:
            return Response({"file": "File is larger than 20 MB — split it."}, status=400)
        dry_run = str(request.data.get("dry_run", "")).lower() in ("1", "true", "yes", "on")
        rows = read_csv(f)
        batch = run_import(kind, rows, user=request.user, file_name=f.name, dry_run=dry_run)
        return Response(ImportBatchSerializer(batch).data, status=201)
