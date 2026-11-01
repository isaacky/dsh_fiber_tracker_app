from django.contrib import admin

from .models import County, Hub, HubPlan, Institution, Region, Route, RouteMarker, Subcontractor


class HubPlanInline(admin.TabularInline):
    model = HubPlan
    extra = 0


@admin.register(Hub)
class HubAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "county", "admin_region", "kplc_region", "subcontractor", "supervisor")
    list_filter = ("admin_region", "kplc_region", "subcontractor")
    search_fields = ("code", "name")
    inlines = [HubPlanInline]


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "hub", "connected")
    list_filter = ("category", "connected", "hub__admin_region")
    search_fields = ("name", "hub__code")


admin.site.register(Region, list_display=("name", "kind", "target_km", "target_institutions"), list_filter=("kind",))
admin.site.register(County)
admin.site.register(Subcontractor, list_display=("name", "contact_person", "phone", "active"))


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("hub", "name", "kind", "core", "length_km", "source_file", "created_at")
    list_filter = ("kind", "core")
    search_fields = ("hub__code", "name", "source_file")
    exclude = ("coordinates",)


admin.site.register(RouteMarker, list_display=("hub", "name", "kind", "route_kind", "latitude", "longitude"), list_filter=("kind",))
