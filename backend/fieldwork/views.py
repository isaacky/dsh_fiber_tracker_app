import csv
from collections import defaultdict

import django_filters
from django.db.models import Count, F, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from accounts.models import Role
from accounts.permissions import can_see_costs, role_of
from network.scoping import filter_by_hub_scope

from .models import (
    DailyLog,
    Equipment,
    EquipmentStatus,
    EquipmentType,
    LogMaterial,
    LogStatus,
    Material,
    StockIssue,
)
from config.mixins import IdempotentCreateMixin

from .serializers import DailyLogSerializer, EquipmentSerializer, MaterialSerializer, StockIssueSerializer

FIELD_ROLES = ("pm", "supervisor", "subcontractor")
REVIEW_ROLES = ("pm", "supervisor")


class MaterialViewSet(viewsets.ModelViewSet):
    queryset = Material.objects.all()
    serializer_class = MaterialSerializer
    write_roles = ("pm",)
    filterset_fields = ("category", "core", "active")
    search_fields = ("code", "name")
    pagination_class = None

    def perform_update(self, serializer):
        cost_changed = "unit_cost" in serializer.validated_data
        obj = serializer.save()
        if cost_changed:
            obj.cost_updated_at = timezone.now()
            obj.save(update_fields=["cost_updated_at"])

    @action(detail=False)
    def ledger(self, request):
        """Issued vs consumed per material, scoped to what the user may see.

        ?subcontractor=<id> narrows to one subcontractor.
        """
        user = request.user
        issues = StockIssue.objects.all()
        used = LogMaterial.objects.exclude(log__status=LogStatus.REJECTED)
        if role_of(user) == Role.SUBCONTRACTOR:
            issues = issues.filter(subcontractor_id=user.subcontractor_id)
        used = filter_by_hub_scope(user, used, "log__hub")
        sub = request.query_params.get("subcontractor")
        if sub:
            issues = issues.filter(subcontractor_id=sub)
            used = used.filter(log__hub__subcontractor_id=sub)
        issued = dict(issues.values("material").annotate(q=Sum("quantity")).values_list("material", "q"))
        consumed = defaultdict(float)
        consumed_value = defaultdict(float)
        for row in used.values("material").annotate(q=Sum("quantity"), v=Sum(F("quantity") * F("unit_cost"))):
            consumed[row["material"]] = float(row["q"] or 0)
            consumed_value[row["material"]] = float(row["v"] or 0)
        show_cost = can_see_costs(user)
        rows = []
        for m in Material.objects.filter(active=True):
            i = float(issued.get(m.id) or 0)
            c = consumed.get(m.id, 0.0)
            row = {
                "material": m.id, "code": m.code, "name": m.name, "unit": m.unit, "category": m.category,
                "core": m.core, "issued": i, "consumed": c, "balance": i - c,
                "used_pct": round(c / i * 100, 1) if i else None,
            }
            if show_cost:
                row.update(unit_cost=float(m.unit_cost), consumed_value=consumed_value.get(m.id, 0.0),
                           balance_value=(i - c) * float(m.unit_cost))
            rows.append(row)
        return Response(rows)


class StockIssueViewSet(viewsets.ModelViewSet):
    queryset = StockIssue.objects.select_related("material", "subcontractor", "hub")
    serializer_class = StockIssueSerializer
    read_roles = ("pm", "finance", "supervisor", "subcontractor")
    write_roles = ("pm",)
    filterset_fields = ("material", "subcontractor", "hub", "source")
    search_fields = ("reference", "material__name", "material__code")

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if role_of(user) == Role.SUBCONTRACTOR:
            qs = qs.filter(subcontractor_id=user.subcontractor_id)
        return qs


class DailyLogFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(field_name="date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="date", lookup_expr="lte")
    admin_region = django_filters.NumberFilter(field_name="hub__admin_region")
    kplc_region = django_filters.NumberFilter(field_name="hub__kplc_region")
    subcontractor = django_filters.NumberFilter(field_name="hub__subcontractor")

    class Meta:
        model = DailyLog
        fields = ("hub", "activity", "core", "status", "date_from", "date_to", "admin_region", "kplc_region",
                  "subcontractor", "created_by")


class DailyLogViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    queryset = DailyLog.objects.select_related(
        "hub__subcontractor", "created_by", "reviewed_by"
    ).prefetch_related("materials__material")
    serializer_class = DailyLogSerializer
    filterset_class = DailyLogFilter
    write_roles = FIELD_ROLES
    action_roles = {"approve": REVIEW_ROLES, "reject": REVIEW_ROLES, "bulk_approve": REVIEW_ROLES}
    search_fields = ("hub__name", "hub__code", "notes")
    ordering_fields = ("date", "km", "created_at")

    def get_queryset(self):
        return filter_by_hub_scope(self.request.user, super().get_queryset())

    def _check_editable(self, log):
        user = self.request.user
        if role_of(user) == Role.PM:
            return
        if log.status != LogStatus.SUBMITTED:
            raise PermissionDenied("Only logs awaiting approval can be changed.")
        if log.created_by_id != user.id:
            raise PermissionDenied("You can only change logs you recorded.")

    def perform_update(self, serializer):
        self._check_editable(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._check_editable(instance)
        instance.delete()

    def _review(self, request, status):
        log = self.get_object()
        if log.created_by_id == request.user.id:
            raise PermissionDenied("You cannot approve or reject a log you recorded yourself — another supervisor or the PM must review it.")
        if log.status != LogStatus.SUBMITTED:
            raise serializers.ValidationError({"status": f"This log is already {log.get_status_display().lower()}."})
        log.status = status
        log.reviewed_by = request.user
        log.reviewed_at = timezone.now()
        log.review_note = (request.data.get("note") or "")[:255]
        if status == LogStatus.REJECTED and not log.review_note:
            raise serializers.ValidationError({"note": "Give a reason when rejecting a log."})
        log.save()
        if status == LogStatus.REJECTED:
            from notifications import hooks

            hooks.safe(hooks.log_rejected, log, request.user)
        return Response(self.get_serializer(log).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._review(request, LogStatus.APPROVED)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._review(request, LogStatus.REJECTED)

    @action(detail=False, methods=["post"])
    def bulk_approve(self, request):
        ids = request.data.get("ids") or []
        qs = self.get_queryset().filter(id__in=ids, status=LogStatus.SUBMITTED)
        own = qs.filter(created_by=request.user).count()
        n = qs.exclude(created_by=request.user).update(
            status=LogStatus.APPROVED, reviewed_by=request.user, reviewed_at=timezone.now())
        return Response({"approved": n, "skipped_own": own})

    def retrieve(self, request, *args, **kwargs):
        log = self.get_object()
        data = self.get_serializer(log).data
        data["history"] = [
            {"when": h.history_date, "by": str(h.history_user) if h.history_user_id else None,
             "change": {"+": "Created", "~": "Changed", "-": "Deleted"}[h.history_type], "status": h.status,
             "km": float(h.km)}
            for h in log.history.select_related("history_user").order_by("history_date")
        ]
        data["can_review"] = (
            role_of(request.user) in REVIEW_ROLES and log.status == LogStatus.SUBMITTED
            and log.created_by_id != request.user.id
        )
        return Response(data)

    @action(detail=False)
    def export(self, request):
        qs = self.filter_queryset(self.get_queryset())
        show_cost = can_see_costs(request.user)
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="build-logs.csv"'
        w = csv.writer(resp)
        head = ["date", "hub_code", "hub", "subcontractor", "activity", "core", "km", "skilled_casuals",
                "unskilled_casuals", "total_casuals", "staff", "status", "materials", "notes", "recorded_by"]
        if show_cost:
            head.append("material_cost")
        w.writerow(head)
        for log in qs:
            mats = list(log.materials.all())
            row = [log.date, log.hub.code, log.hub.name, getattr(log.hub.subcontractor, "name", ""),
                   log.get_activity_display(), log.core or "", log.km, log.casuals_skilled,
                   log.casuals_unskilled, log.casuals, log.staff,
                   log.status, "; ".join(f"{m.material.code} {m.material.name}: {m.quantity}" for m in mats),
                   log.notes, str(log.created_by or "")]
            if show_cost:
                row.append(sum(float(m.quantity * (m.unit_cost or 0)) for m in mats))
            w.writerow(row)
        return resp


class EquipmentViewSet(viewsets.ModelViewSet):
    queryset = Equipment.objects.select_related("hub", "institution")
    serializer_class = EquipmentSerializer
    write_roles = ("pm", "supervisor", "subcontractor", "inspector")
    action_roles = {"install": ("pm", "supervisor", "subcontractor"), "lookup": "*"}
    filterset_fields = ("type", "status", "hub", "institution")
    search_fields = ("serial", "model", "hub__name", "institution__name")

    def get_queryset(self):
        qs = filter_by_hub_scope(self.request.user, super().get_queryset())
        q = self.request.query_params.get("serial")
        if q:  # exact serial, however it was scanned or typed
            from .serials import serial_key

            qs = qs.filter(serial_key=serial_key(q))
        return qs

    @action(detail=False)
    def lookup(self, request):
        """After a scan: is this serial known, and where?"""
        from .install import lookup

        return Response(lookup(request.user, request.query_params.get("serial", "")))

    @action(detail=False, methods=["post"])
    def install(self, request):
        """Record an installation from the field app (safe to send twice)."""
        from .install import install

        e, created = install(request.user, request.data)
        data = self.get_serializer(e).data
        data["created"] = created
        return Response(data, status=201 if created else 200)

    def perform_update(self, serializer):
        obj = serializer.save()
        if obj.status != EquipmentStatus.IN_STORE and not obj.installed_on:
            obj.installed_on = timezone.localdate()
            obj.save(update_fields=["installed_on"])

    @action(detail=False)
    def summary(self, request):
        qs = self.filter_queryset(self.get_queryset())
        counts = defaultdict(dict)
        for row in qs.values("type", "status").annotate(n=Count("id")):
            counts[row["type"]][row["status"]] = row["n"]
        return Response({
            "types": [{"code": c, "label": l} for c, l in EquipmentType.choices],
            "statuses": [{"code": c, "label": l} for c, l in EquipmentStatus.choices],
            "counts": counts,
        })
