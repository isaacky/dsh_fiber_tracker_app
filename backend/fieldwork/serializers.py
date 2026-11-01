from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from accounts.permissions import CostFieldsMixin
from network.scoping import hubs_for
from notifications import hooks

from .models import BUILD_ACTIVITIES, DailyLog, Equipment, LogMaterial, Material, StockIssue


class MaterialSerializer(CostFieldsMixin, serializers.ModelSerializer):
    cost_fields = ("unit_cost", "currency", "cost_updated_at")
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Material
        fields = (
            "id", "code", "name", "unit", "category", "category_label", "core",
            "unit_cost", "currency", "active", "source", "cost_updated_at",
        )
        read_only_fields = ("source", "cost_updated_at")


class StockIssueSerializer(serializers.ModelSerializer):
    material_code = serializers.CharField(source="material.code", read_only=True)
    material_name = serializers.CharField(source="material.name", read_only=True)
    unit = serializers.CharField(source="material.unit", read_only=True)
    subcontractor_name = serializers.CharField(source="subcontractor.name", read_only=True, default=None)
    hub_code = serializers.CharField(source="hub.code", read_only=True, default=None)

    class Meta:
        model = StockIssue
        fields = (
            "id", "date", "reference", "material", "material_code", "material_name", "unit", "quantity",
            "subcontractor", "subcontractor_name", "hub", "hub_code", "source", "notes",
        )
        read_only_fields = ("source",)


class LogMaterialSerializer(CostFieldsMixin, serializers.ModelSerializer):
    cost_fields = ("unit_cost", "cost")
    material_code = serializers.CharField(source="material.code", read_only=True)
    material_name = serializers.CharField(source="material.name", read_only=True)
    unit = serializers.CharField(source="material.unit", read_only=True)
    cost = serializers.SerializerMethodField()

    class Meta:
        model = LogMaterial
        fields = ("material", "material_code", "material_name", "unit", "quantity", "unit_cost", "cost")
        read_only_fields = ("unit_cost",)

    def get_cost(self, obj):
        return float(obj.quantity * (obj.unit_cost or 0))


class DailyLogSerializer(serializers.ModelSerializer):
    materials = LogMaterialSerializer(many=True, required=False)
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    subcontractor_name = serializers.CharField(source="hub.subcontractor.name", read_only=True, default=None)
    activity_label = serializers.CharField(source="get_activity_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    created_by_name = serializers.SerializerMethodField()
    casuals = serializers.IntegerField(required=False, min_value=0, help_text="Total; send the split instead")
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = DailyLog
        fields = (
            "id", "date", "hub", "hub_code", "hub_name", "subcontractor_name", "activity", "activity_label",
            "core", "km", "casuals_skilled", "casuals_unskilled", "casuals", "staff", "notes", "latitude", "longitude", "materials",
            "status", "status_label", "created_by", "created_by_name", "created_at",
            "reviewed_by", "reviewed_by_name", "reviewed_at", "review_note", "client_id",
        )
        extra_kwargs = {"client_id": {"validators": [], "required": False}}
        read_only_fields = ("status", "created_by", "created_at", "reviewed_by", "reviewed_at", "review_note")

    def get_created_by_name(self, obj):
        return str(obj.created_by) if obj.created_by_id else None

    def get_reviewed_by_name(self, obj):
        return str(obj.reviewed_by) if obj.reviewed_by_id else None

    def validate_hub(self, hub):
        user = self.context["request"].user
        if not hubs_for(user).filter(pk=hub.pk).exists():
            raise serializers.ValidationError("You are not assigned to this hub.")
        return hub

    def validate(self, attrs):
        date = attrs.get("date", getattr(self.instance, "date", None))
        if date and date > timezone.localdate():
            raise serializers.ValidationError({"date": "Date cannot be in the future."})
        activity = attrs.get("activity", getattr(self.instance, "activity", None))
        km = attrs.get("km", getattr(self.instance, "km", 0)) or 0
        core = attrs.get("core", getattr(self.instance, "core", None))
        if activity in BUILD_ACTIVITIES:
            if not core:
                raise serializers.ValidationError({"core": "Core count is required for cable installation."})
            if km <= 0:
                raise serializers.ValidationError({"km": "Enter the kilometres installed."})
        if km > 50:
            raise serializers.ValidationError({"km": "More than 50 km in a day looks wrong — please check."})
        # Older app versions send one "casuals" total: count it as unskilled.
        total = attrs.pop("casuals", None)
        if total and "casuals_skilled" not in attrs and "casuals_unskilled" not in attrs:
            attrs["casuals_unskilled"] = total
        return attrs

    @transaction.atomic
    def create(self, validated):
        materials = validated.pop("materials", [])
        log = DailyLog.objects.create(created_by=self.context["request"].user, **validated)
        for m in materials:
            LogMaterial.objects.create(log=log, **m)
        hooks.safe(hooks.log_recorded, log)
        return log

    @transaction.atomic
    def update(self, instance, validated):
        materials = validated.pop("materials", None)
        for k, v in validated.items():
            setattr(instance, k, v)
        instance.save()
        if materials is not None:
            instance.materials.all().delete()
            for m in materials:
                LogMaterial.objects.create(log=instance, **m)
        hooks.safe(hooks.log_recorded, instance)
        return instance


class EquipmentSerializer(serializers.ModelSerializer):
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    institution_name = serializers.CharField(source="institution.name", read_only=True, default=None)
    type_label = serializers.CharField(source="get_type_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    installed_by_name = serializers.SerializerMethodField()

    def get_installed_by_name(self, obj):
        return str(obj.installed_by) if obj.installed_by_id else None

    class Meta:
        model = Equipment
        fields = (
            "id", "type", "type_label", "model", "serial", "hub", "hub_code", "hub_name",
            "institution", "institution_name", "status", "status_label", "installed_on", "installed_by",
            "installed_by_name", "latitude", "longitude", "notes",
        )
        read_only_fields = ("installed_by",)

    def validate(self, attrs):
        hub = attrs.get("hub", getattr(self.instance, "hub", None))
        inst = attrs.get("institution", getattr(self.instance, "institution", None))
        if inst and hub and inst.hub_id != hub.id:
            raise serializers.ValidationError({"institution": "Institution does not belong to this hub."})
        user = self.context["request"].user
        if hub and not hubs_for(user).filter(pk=hub.pk).exists():
            raise serializers.ValidationError({"hub": "You are not assigned to this hub."})
        return attrs
