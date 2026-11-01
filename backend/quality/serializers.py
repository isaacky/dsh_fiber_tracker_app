from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from fieldwork.models import INSTALLED_STATUSES, Equipment, EquipmentType
from network.scoping import hubs_for
from network.services import HubStatus, hub_summary

from .models import (
    ChecklistItem,
    ChecklistTemplate,
    Inspection,
    InspectionKind,
    InspectionResult,
    Outcome,
    Result,
)


class ChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItem
        fields = ("id", "order", "section", "text")


class ChecklistTemplateSerializer(serializers.ModelSerializer):
    items = ChecklistItemSerializer(many=True, read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = ChecklistTemplate
        fields = ("id", "kind", "kind_label", "name", "version", "active", "items")


class InspectionResultSerializer(serializers.ModelSerializer):
    item_text = serializers.CharField(source="item.text", read_only=True)
    section = serializers.CharField(source="item.section", read_only=True)

    class Meta:
        model = InspectionResult
        fields = ("item", "item_text", "section", "result", "remark")


class InspectionSerializer(serializers.ModelSerializer):
    results = InspectionResultSerializer(many=True)
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    counts = serializers.SerializerMethodField()
    certificate_number = serializers.SerializerMethodField()

    class Meta:
        model = Inspection
        fields = (
            "id", "hub", "hub_code", "hub_name", "kind", "kind_label", "template", "date", "inspector",
            "inspector_name", "client_representative", "outcome", "remarks", "results", "counts", "certificate_number", "created_at",
            "client_id",
        )
        extra_kwargs = {"client_id": {"validators": [], "required": False}}
        read_only_fields = ("template", "inspector", "outcome", "created_at")

    def get_certificate_number(self, obj):
        from documents.builders import certificate_number

        return certificate_number(obj) if obj.pk else None

    def get_counts(self, obj):
        c = {"pass": 0, "fail": 0, "na": 0}
        for r in obj.results.all():
            c[r.result] += 1
        return c

    def validate(self, attrs):
        hub, kind = attrs["hub"], attrs["kind"]
        if kind not in (InspectionKind.PRE_COMMISSIONING, InspectionKind.COMMISSIONING):
            raise serializers.ValidationError({"kind": "Use the maintenance module for preventive visits."})
        user = self.context["request"].user
        if not hubs_for(user).filter(pk=hub.pk).exists():
            raise serializers.ValidationError({"hub": "You do not have access to this hub."})
        if attrs["date"] > timezone.localdate():
            raise serializers.ValidationError({"date": "Inspection date cannot be in the future."})

        status = hub_summary(hub)["status"]
        if kind == InspectionKind.PRE_COMMISSIONING and status not in (HubStatus.BUILT,):
            raise serializers.ValidationError(
                {"hub": f"Pre-commissioning needs the hub fully built (current stage: {HubStatus.LABELS[status]})."}
            )
        if kind == InspectionKind.COMMISSIONING and status != HubStatus.PRE_COMMISSIONED:
            raise serializers.ValidationError(
                {"hub": f"Commissioning needs a passed pre-commissioning (current stage: {HubStatus.LABELS[status]})."}
            )

        template = ChecklistTemplate.objects.filter(kind=kind, active=True).order_by("-version").first()
        if not template:
            raise serializers.ValidationError({"kind": "No active checklist template for this inspection type."})
        item_ids = set(template.items.values_list("id", flat=True))
        answered = {r["item"].id for r in attrs["results"]}
        if answered != item_ids:
            raise serializers.ValidationError({"results": "Answer every checklist item (and only items from the active checklist)."})
        for r in attrs["results"]:
            if r["result"] == Result.FAIL and not (r.get("remark") or "").strip():
                raise serializers.ValidationError({"results": f"Add a remark for failed item: {r['item'].text}"})
        attrs["template"] = template
        return attrs

    @transaction.atomic
    def create(self, validated):
        results = validated.pop("results")
        user = self.context["request"].user
        failed = any(r["result"] == Result.FAIL for r in results)
        inspection = Inspection.objects.create(
            inspector=user,
            inspector_name=validated.pop("inspector_name", "") or str(user),
            outcome=Outcome.FAILED if failed else Outcome.PASSED,
            **validated,
        )
        InspectionResult.objects.bulk_create([InspectionResult(inspection=inspection, **r) for r in results])
        if inspection.kind == InspectionKind.COMMISSIONING and inspection.outcome == Outcome.PASSED:
            mark_institutions_connected(inspection.hub, inspection.date)
        from notifications import hooks

        hooks.safe(hooks.inspection_recorded, inspection)
        return inspection


def mark_institutions_connected(hub, date):
    """After commissioning passes, every institution with an installed ONU counts as connected."""
    inst_ids = Equipment.objects.filter(
        hub=hub, type=EquipmentType.ONU, status__in=INSTALLED_STATUSES, institution__isnull=False
    ).values_list("institution_id", flat=True)
    hub.institutions.filter(id__in=list(inst_ids), connected=False).update(connected=True, connected_on=date)
