from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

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


class EventInline(admin.TabularInline):
    model = TicketEvent
    extra = 0
    readonly_fields = ("at", "by", "status", "note", "latitude", "longitude")


class MaterialInline(admin.TabularInline):
    model = TicketMaterial
    extra = 0


class SwapInline(admin.TabularInline):
    model = EquipmentSwap
    extra = 0
    readonly_fields = ("removed", "installed", "at", "by", "notes")


@admin.register(Ticket)
class TicketAdmin(SimpleHistoryAdmin):
    list_display = ("number", "title", "priority", "status", "hub", "assigned_to", "reported_at", "restore_due")
    list_filter = ("status", "priority", "category", "hub__admin_region")
    search_fields = ("number", "title", "hub__code", "hub__name")
    inlines = [EventInline, MaterialInline, SwapInline]


class VisitResultInline(admin.TabularInline):
    model = VisitResult
    extra = 0


@admin.register(MaintenanceVisit)
class VisitAdmin(admin.ModelAdmin):
    list_display = ("plan", "hub", "due_date", "status", "assigned_to", "outcome")
    list_filter = ("status", "plan", "outcome")
    inlines = [VisitResultInline]


admin.site.register(SlaPolicy, list_display=("priority", "response_minutes", "restore_minutes", "notes"))
admin.site.register(MaintenancePlan, list_display=("name", "frequency_days", "checklist", "admin_region", "active"))
