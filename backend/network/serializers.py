from django.db import transaction
from rest_framework import serializers

from accounts.permissions import CostFieldsMixin

from .models import CORES, County, Hub, HubPlan, Institution, Region, Subcontractor


class RegionSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    hubs = serializers.IntegerField(read_only=True, default=None)
    hubs_planned_km = serializers.SerializerMethodField()
    hubs_institutions = serializers.IntegerField(read_only=True, default=None)
    effective_target_km = serializers.SerializerMethodField()
    effective_target_institutions = serializers.SerializerMethodField()

    class Meta:
        model = Region
        fields = ("id", "kind", "kind_label", "name", "target_km", "target_institutions", "hubs", "hubs_planned_km",
                  "hubs_institutions", "effective_target_km", "effective_target_institutions")

    def get_hubs_planned_km(self, obj):
        return float(getattr(obj, "hubs_planned_km", None) or 0)

    def get_effective_target_km(self, obj):
        return float(obj.target_km) if obj.target_km is not None else self.get_hubs_planned_km(obj)

    def get_effective_target_institutions(self, obj):
        if obj.target_institutions is not None:
            return obj.target_institutions
        return getattr(obj, "hubs_institutions", None) or 0


class CountySerializer(serializers.ModelSerializer):
    class Meta:
        model = County
        fields = ("id", "name")


class SubcontractorSerializer(CostFieldsMixin, serializers.ModelSerializer):
    cost_fields = ("daily_casual_rate", "daily_skilled_casual_rate", "daily_staff_rate")

    class Meta:
        model = Subcontractor
        fields = (
            "id", "name", "contact_person", "phone", "email", "kra_pin",
            "daily_casual_rate", "daily_skilled_casual_rate", "daily_staff_rate", "active",
        )


class HubPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = HubPlan
        fields = ("core", "planned_km")


class HubSerializer(serializers.ModelSerializer):
    county_name = serializers.CharField(source="county.name", read_only=True)
    admin_region_name = serializers.CharField(source="admin_region.name", read_only=True, default=None)
    kplc_region_name = serializers.CharField(source="kplc_region.name", read_only=True, default=None)
    subcontractor_name = serializers.CharField(source="subcontractor.name", read_only=True, default=None)
    supervisor_name = serializers.SerializerMethodField()
    plans = HubPlanSerializer(many=True, required=False)
    institutions_total = serializers.IntegerField(read_only=True, default=None)
    institutions_connected = serializers.IntegerField(read_only=True, default=None)
    summary = serializers.SerializerMethodField()

    class Meta:
        model = Hub
        fields = (
            "id", "code", "name", "county", "county_name", "admin_region", "admin_region_name",
            "kplc_region", "kplc_region_name",
            "subcontractor", "subcontractor_name", "supervisor", "supervisor_name",
            "latitude", "longitude", "start_date", "target_date", "notes", "plans",
            "institutions_total", "institutions_connected", "summary",
        )

    def get_supervisor_name(self, obj):
        return str(obj.supervisor) if obj.supervisor_id else None

    def get_summary(self, obj):
        summaries = self.context.get("summaries") or {}
        return summaries.get(obj.id)

    def validate(self, attrs):
        for field, kind in (("admin_region", "admin"), ("kplc_region", "kplc")):
            region = attrs.get(field)
            if region is not None and region.kind != kind:
                raise serializers.ValidationError({field: f"Choose a {'ICTA administrative' if kind == 'admin' else 'KPLC'} region."})
        return attrs

    def validate_plans(self, plans):
        cores = [p["core"] for p in plans]
        if len(cores) != len(set(cores)):
            raise serializers.ValidationError("Each core count may appear only once.")
        for p in plans:
            if p["core"] not in CORES:
                raise serializers.ValidationError(f"Unknown core count {p['core']}.")
            if p["planned_km"] < 0:
                raise serializers.ValidationError("Planned km cannot be negative.")
        return plans

    def _save_plans(self, hub, plans):
        if plans is None:
            return
        hub.plans.all().delete()
        HubPlan.objects.bulk_create([HubPlan(hub=hub, **p) for p in plans if p["planned_km"] > 0])

    @transaction.atomic
    def create(self, validated):
        plans = validated.pop("plans", [])
        hub = Hub.objects.create(**validated)
        self._save_plans(hub, plans)
        return hub

    @transaction.atomic
    def update(self, instance, validated):
        plans = validated.pop("plans", None)
        for k, v in validated.items():
            setattr(instance, k, v)
        instance.save()
        self._save_plans(instance, plans)
        return instance


class InstitutionSerializer(serializers.ModelSerializer):
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Institution
        fields = (
            "id", "hub", "hub_code", "hub_name", "name", "category", "category_label",
            "latitude", "longitude", "contact_person", "phone", "connected", "connected_on",
        )
