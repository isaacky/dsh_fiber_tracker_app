from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Invoice, InvoiceLine, ProjectSettings, RateItem


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0
    readonly_fields = ("rate_code", "description", "quantity", "unit", "rate", "amount")
    can_delete = False


@admin.register(Invoice)
class InvoiceAdmin(SimpleHistoryAdmin):
    list_display = ("number", "hub", "date", "status", "total")
    list_filter = ("status",)
    search_fields = ("number", "hub__code")
    inlines = [InvoiceLineInline]


admin.site.register(RateItem, list_display=("code", "description", "unit", "rate"))
admin.site.register(ProjectSettings)
