from django.contrib import admin

from .models import ChecklistItem, ChecklistTemplate, Inspection, InspectionResult


class ChecklistItemInline(admin.TabularInline):
    model = ChecklistItem
    extra = 1


@admin.register(ChecklistTemplate)
class ChecklistTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "version", "active")
    list_filter = ("kind", "active")
    inlines = [ChecklistItemInline]


class InspectionResultInline(admin.TabularInline):
    model = InspectionResult
    extra = 0
    readonly_fields = ("item", "result", "remark")
    can_delete = False


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = ("date", "hub", "kind", "inspector_name", "client_representative", "outcome")
    list_filter = ("kind", "outcome")
    search_fields = ("hub__code", "hub__name")
    inlines = [InspectionResultInline]
