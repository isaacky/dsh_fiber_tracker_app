from django.db import transaction
from rest_framework import serializers

from accounts.permissions import CostFieldsMixin

from .models import CORES, County, Hub, HubPlan, Institution, Region, Subcontractor


class RegionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Region
        fields = ("id", "name")


class CountySerializer(serializers.ModelSerializer):
    region_name = serializers.CharField(source="region.name", read_only=True)

    class Meta:
        model = County
        fields = ("id", "name", "region", "region_name")


class SubcontractorSerializer(CostFieldsMixin, serializers.ModelSerializer):
    cost_fields = ("daily_casual_rate", "daily_staff_rate")

    class Meta:
        model = Subcontractor
        fields = (
            "id", "name", "contact_person", "phone", "email", "kra_pin",
            "daily_casual_rate", "daily_staff_rate", "active",
        )


class HubPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = HubPlan
        fields = ("core", "planned_km")


class HubSerializer(serializers.ModelSerializer):
    county_name = serializers.CharField(source="county.name", read_only=True)
    region = serializers.IntegerField(source="county.region_id", read_only=True)
    region_name = serializers.CharField(source="county.region.name", read_only=True)
    subcontractor_name = serializers.CharField(source="subcontractor.name", read_only=True, default=None)
    supervisor_name = serializers.SerializerMethodField()
    plans = HubPlanSerializer(many=True, required=False)
    institutions_total = serializers.IntegerField(read_only=True, default=None)
    institutions_connected = serializers.IntegerField(read_only=True, default=None)
    summary = serializers.SerializerMethodField()

    class Meta:
        model = Hub
        fields = (
            "id", "code", "name", "county", "county_name", "region", "region_name",
            "subcontractor", "subcontractor_name", "supervisor", "supervisor_name",
            "latitude", "longitude", "start_date", "target_date", "notes", "plans",
            "institutions_total", "institutions_connected", "summary",
        )

    def get_supervisor_name(self, obj):
        return str(obj.supervisor) if obj.supervisor_id else None

    def get_summary(self, obj):
        summaries = self.context.get("summaries") or {}
        return summaries.get(obj.id)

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
