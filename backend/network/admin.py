from django.contrib import admin

from .models import County, Hub, HubPlan, Institution, Region, Subcontractor


class HubPlanInline(admin.TabularInline):
    model = HubPlan
    extra = 0


@admin.register(Hub)
class HubAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "county", "subcontractor", "supervisor", "start_date")
    list_filter = ("county__region", "subcontractor")
    search_fields = ("code", "name")
    inlines = [HubPlanInline]


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "hub", "connected")
    list_filter = ("category", "connected", "hub__county__region")
    search_fields = ("name", "hub__code")


admin.site.register(Region)
admin.site.register(County, list_display=("name", "region"), list_filter=("region",))
admin.site.register(Subcontractor, list_display=("name", "contact_person", "phone", "active"))
