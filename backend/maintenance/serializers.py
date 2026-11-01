from rest_framework import serializers

from accounts.permissions import CostFieldsMixin

from .models import (
    EquipmentSwap,
    MaintenancePlan,
    MaintenanceVisit,
    SlaPolicy,
    Ticket,
    TicketEvent,
    TicketMaterial,
    VisitResult,
)


def _name(user):
    return str(user) if user else None


class SlaPolicySerializer(serializers.ModelSerializer):
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)

    class Meta:
        model = SlaPolicy
        fields = ("id", "priority", "priority_label", "response_minutes", "restore_minutes", "notes")


class TicketEventSerializer(serializers.ModelSerializer):
    by_name = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = TicketEvent
        fields = ("id", "at", "by_name", "status", "status_label", "note", "latitude", "longitude")

    def get_by_name(self, obj):
        return _name(obj.by)


class TicketMaterialSerializer(CostFieldsMixin, serializers.ModelSerializer):
    cost_fields = ("unit_cost", "cost")
    material_code = serializers.CharField(source="material.code", read_only=True)
    material_name = serializers.CharField(source="material.name", read_only=True)
    unit = serializers.CharField(source="material.unit", read_only=True)
    cost = serializers.SerializerMethodField()

    class Meta:
        model = TicketMaterial
        fields = ("id", "material", "material_code", "material_name", "unit", "quantity", "unit_cost", "cost")

    def get_cost(self, obj):
        return float(obj.quantity * (obj.unit_cost or 0))


class EquipmentSwapSerializer(serializers.ModelSerializer):
    removed_serial = serializers.CharField(source="removed.serial", read_only=True)
    installed_serial = serializers.CharField(source="installed.serial", read_only=True)
    type_label = serializers.CharField(source="removed.get_type_display", read_only=True)
    by_name = serializers.SerializerMethodField()

    class Meta:
        model = EquipmentSwap
        fields = ("id", "type_label", "removed", "removed_serial", "installed", "installed_serial", "at", "by_name", "notes")

    def get_by_name(self, obj):
        return _name(obj.by)


class TicketSerializer(serializers.ModelSerializer):
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    county = serializers.CharField(source="hub.county.name", read_only=True)
    admin_region_name = serializers.CharField(source="hub.admin_region.name", read_only=True, default=None)
    kplc_region_name = serializers.CharField(source="hub.kplc_region.name", read_only=True, default=None)
    hub_lat = serializers.DecimalField(source="hub.latitude", max_digits=9, decimal_places=6, read_only=True)
    hub_lng = serializers.DecimalField(source="hub.longitude", max_digits=9, decimal_places=6, read_only=True)
    institution_name = serializers.CharField(source="institution.name", read_only=True, default=None)
    equipment_serial = serializers.CharField(source="equipment.serial", read_only=True, default=None)
    equipment_label = serializers.SerializerMethodField()
    assigned_to_name = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    priority_label = serializers.CharField(source="get_priority_display", read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    source_label = serializers.CharField(source="get_source_display", read_only=True)
    root_cause_label = serializers.CharField(source="get_root_cause_display", read_only=True)
    response_breached = serializers.BooleanField(read_only=True)
    restore_breached = serializers.BooleanField(read_only=True)
    minutes_to_respond = serializers.IntegerField(read_only=True)
    minutes_to_restore = serializers.IntegerField(read_only=True)

    class Meta:
        model = Ticket
        fields = (
            "id", "number", "title", "description", "category", "category_label", "priority", "priority_label",
            "status", "status_label", "source", "source_label", "hub", "hub_code", "hub_name", "county",
            "admin_region_name", "kplc_region_name", "hub_lat", "hub_lng", "institution", "institution_name",
            "equipment", "equipment_serial", "equipment_label", "reported_by_name", "reported_at", "response_due",
            "restore_due", "assigned_to", "assigned_to_name", "assigned_at", "en_route_at", "arrived_at",
            "resolved_at", "closed_at", "root_cause", "root_cause_label", "resolution", "response_breached",
            "restore_breached", "minutes_to_respond", "minutes_to_restore", "created_at", "client_id",
        )
        read_only_fields = (
            "number", "status", "response_due", "restore_due", "assigned_at", "en_route_at", "arrived_at",
            "resolved_at", "closed_at", "root_cause", "resolution", "created_at",
        )
        extra_kwargs = {"client_id": {"validators": [], "required": False}}

    def get_assigned_to_name(self, obj):
        return _name(obj.assigned_to)

    def get_equipment_label(self, obj):
        return f"{obj.equipment.get_type_display()} {obj.equipment.serial}" if obj.equipment_id else None

    def validate(self, attrs):
        hub = attrs.get("hub", getattr(self.instance, "hub", None))
        inst = attrs.get("institution", getattr(self.instance, "institution", None))
        eq = attrs.get("equipment", getattr(self.instance, "equipment", None))
        if inst and inst.hub_id != hub.id:
            raise serializers.ValidationError({"institution": "Institution is not on this hub."})
        if eq and eq.hub_id != hub.id:
            raise serializers.ValidationError({"equipment": "Equipment is not on this hub."})
        return attrs


class TicketDetailSerializer(TicketSerializer):
    events = TicketEventSerializer(many=True, read_only=True)
    materials = TicketMaterialSerializer(many=True, read_only=True)
    swaps = EquipmentSwapSerializer(many=True, read_only=True)

    class Meta(TicketSerializer.Meta):
        fields = TicketSerializer.Meta.fields + ("events", "materials", "swaps")


class MaintenancePlanSerializer(serializers.ModelSerializer):
    checklist_name = serializers.CharField(source="checklist.name", read_only=True)
    items = serializers.IntegerField(source="checklist.items.count", read_only=True)
    admin_region_name = serializers.CharField(source="admin_region.name", read_only=True, default=None)

    class Meta:
        model = MaintenancePlan
        fields = ("id", "name", "description", "checklist", "checklist_name", "items", "frequency_days",
                  "admin_region", "admin_region_name", "active")

    def validate_checklist(self, value):
        if value.kind != "preventive":
            raise serializers.ValidationError("Choose a preventive-maintenance checklist.")
        return value


class VisitResultSerializer(serializers.ModelSerializer):
    item_text = serializers.CharField(source="item.text", read_only=True)
    section = serializers.CharField(source="item.section", read_only=True)

    class Meta:
        model = VisitResult
        fields = ("item", "item_text", "section", "result", "remark")


class MaintenanceVisitSerializer(serializers.ModelSerializer):
    plan_name = serializers.CharField(source="plan.name", read_only=True)
    checklist = serializers.IntegerField(source="plan.checklist_id", read_only=True)
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    county = serializers.CharField(source="hub.county.name", read_only=True)
    hub_lat = serializers.DecimalField(source="hub.latitude", max_digits=9, decimal_places=6, read_only=True)
    hub_lng = serializers.DecimalField(source="hub.longitude", max_digits=9, decimal_places=6, read_only=True)
    assigned_to_name = serializers.SerializerMethodField()
    completed_by_name = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    overdue = serializers.BooleanField(read_only=True)
    follow_up_number = serializers.CharField(source="follow_up.number", read_only=True, default=None)
    results = VisitResultSerializer(many=True, read_only=True)

    class Meta:
        model = MaintenanceVisit
        fields = ("id", "plan", "plan_name", "checklist", "hub", "hub_code", "hub_name", "county", "hub_lat", "hub_lng",
                  "due_date", "status", "status_label", "overdue", "assigned_to", "assigned_to_name", "completed_at",
                  "completed_by_name", "outcome", "remarks", "follow_up", "follow_up_number", "results")
        read_only_fields = ("status", "completed_at", "outcome", "remarks", "follow_up")

    def get_assigned_to_name(self, obj):
        return _name(obj.assigned_to)

    def get_completed_by_name(self, obj):
        return _name(obj.completed_by)
