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
    InspectionEquipmentCheck,
    InspectionResult,
    Outcome,
    Result,
)
from .precommissioning import STEPS, build_summary, installed_equipment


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


class EquipmentCheckSerializer(serializers.ModelSerializer):
    equipment = serializers.PrimaryKeyRelatedField(queryset=Equipment.objects.all())
    ok = serializers.BooleanField(read_only=True)
    type_label = serializers.SerializerMethodField()

    class Meta:
        model = InspectionEquipmentCheck
        fields = ("equipment", "institution", "institution_name", "equipment_type", "type_label", "model", "serial",
                  "installed", "powered", "configured", "tested", "remark", "ok")
        read_only_fields = ("institution", "institution_name", "equipment_type", "model", "serial")

    def get_type_label(self, obj):
        return EquipmentType(obj.equipment_type).label if obj.equipment_type in EquipmentType.values else obj.equipment_type


class InspectionSerializer(serializers.ModelSerializer):
    results = InspectionResultSerializer(many=True)
    equipment_checks = EquipmentCheckSerializer(many=True, required=False)
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    counts = serializers.SerializerMethodField()
    certificate_number = serializers.SerializerMethodField()

    class Meta:
        model = Inspection
        fields = (
            "id", "hub", "hub_code", "hub_name", "kind", "kind_label", "template", "date", "inspector",
            "inspector_name", "client_representative", "outcome", "remarks", "results", "equipment_checks", "build_summary", "counts", "certificate_number",
            "created_at", "client_id",
        )
        extra_kwargs = {"client_id": {"validators": [], "required": False}}
        read_only_fields = ("template", "inspector", "outcome", "created_at", "build_summary")

    def get_certificate_number(self, obj):
        from documents.builders import certificate_number

        return certificate_number(obj) if obj.pk else None

    def get_counts(self, obj):
        c = {"pass": 0, "fail": 0, "na": 0}
        for r in obj.results.all():
            c[r.result] += 1
        checks = list(obj.equipment_checks.all()) if obj.pk else []
        c["equipment"] = len(checks)
        c["equipment_ok"] = sum(1 for x in checks if x.ok)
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
        attrs["equipment_checks"] = self._validate_equipment(hub, kind, attrs.get("equipment_checks") or [])
        return attrs

    def _validate_equipment(self, hub, kind, checks):
        """Pre-commissioning checks every unit installed on the hub, once; a box left unticked needs a remark."""
        if kind != InspectionKind.PRE_COMMISSIONING:
            return []
        expected = {e.id: e for e in installed_equipment(hub)}
        seen = set()
        for c in checks:
            e = c["equipment"]
            if e.id not in expected:
                raise serializers.ValidationError({"equipment_checks": f"{e.serial} is not installed on this hub."})
            if e.id in seen:
                raise serializers.ValidationError({"equipment_checks": f"{e.serial} is listed twice."})
            seen.add(e.id)
            if not all(c.get(s) for s in STEPS) and not (c.get("remark") or "").strip():
                missing = ", ".join(s for s in STEPS if not c.get(s))
                raise serializers.ValidationError(
                    {"equipment_checks": f"Add a remark for {e.get_type_display()} {e.serial} (not {missing})."})
        left = [expected[i] for i in expected if i not in seen]
        if left:
            names = ", ".join(f"{e.get_type_display()} {e.serial}" for e in left[:5]) + (" …" if len(left) > 5 else "")
            raise serializers.ValidationError({"equipment_checks": f"Check every installed unit — missing: {names}. "
                                                                   "If it was installed after you opened the form, reload it."})
        return checks

    @transaction.atomic
    def create(self, validated):
        results = validated.pop("results")
        checks = validated.pop("equipment_checks", [])
        user = self.context["request"].user
        failed = any(r["result"] == Result.FAIL for r in results)
        failed = failed or any(not all(c.get(s) for s in STEPS) for c in checks)
        inspection = Inspection.objects.create(
            inspector=user,
            inspector_name=validated.pop("inspector_name", "") or str(user),
            outcome=Outcome.FAILED if failed else Outcome.PASSED,
            build_summary=build_summary(validated["hub"]),
            **validated,
        )
        InspectionResult.objects.bulk_create([InspectionResult(inspection=inspection, **r) for r in results])
        InspectionEquipmentCheck.objects.bulk_create([InspectionEquipmentCheck(
            inspection=inspection, equipment=c["equipment"], institution=c["equipment"].institution,
            institution_name=c["equipment"].institution.name if c["equipment"].institution_id else "",
            equipment_type=c["equipment"].type, model=c["equipment"].model, serial=c["equipment"].serial,
            remark=(c.get("remark") or "").strip()[:255], **{s: bool(c.get(s)) for s in STEPS},
        ) for c in checks])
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
