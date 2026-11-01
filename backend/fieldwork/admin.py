from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import DailyLog, Equipment, LogMaterial, Material, StockIssue


class LogMaterialInline(admin.TabularInline):
    model = LogMaterial
    extra = 0


@admin.register(DailyLog)
class DailyLogAdmin(SimpleHistoryAdmin):
    list_display = ("date", "hub", "activity", "core", "km", "casuals_skilled", "casuals_unskilled", "staff", "status")
    list_filter = ("status", "activity", "core", "hub__admin_region")
    search_fields = ("hub__code", "hub__name")
    date_hierarchy = "date"
    inlines = [LogMaterialInline]


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "unit", "category", "core", "unit_cost", "source")
    list_filter = ("category", "source")
    search_fields = ("code", "name")


@admin.register(StockIssue)
class StockIssueAdmin(admin.ModelAdmin):
    list_display = ("date", "reference", "material", "quantity", "subcontractor", "hub", "source")
    list_filter = ("source", "subcontractor")
    search_fields = ("reference", "material__code")


@admin.register(Equipment)
class EquipmentAdmin(SimpleHistoryAdmin):
    list_display = ("type", "model", "serial", "hub", "institution", "status")
    list_filter = ("type", "status")
    search_fields = ("serial", "hub__code")
