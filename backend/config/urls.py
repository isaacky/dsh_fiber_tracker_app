from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from attachments.views import AttachmentViewSet
from accounts.views import ChangePasswordView, ForgotPasswordView, MeView, ResetPasswordView, UserViewSet
from billing.views import InvoiceViewSet, ProjectLogoView, ProjectSettingsView, RateItemViewSet
from dashboard import views as dash
from fieldwork.views import DailyLogViewSet, EquipmentViewSet, MaterialViewSet, StockIssueViewSet
from integrations.views import ImportViewSet
from maintenance.views import (
    MaintenanceChoicesView,
    MaintenanceDashboardView,
    MaintenancePlanViewSet,
    MaintenanceVisitViewSet,
    SlaPolicyViewSet,
    TicketViewSet,
)
from config.health import health
from config.mobile import MobileBootstrapView
from network.route_views import RouteMarkerViewSet, RouteViewSet
from network.views import (
    CountyViewSet,
    HubViewSet,
    InstitutionViewSet,
    RegionViewSet,
    SubcontractorViewSet,
)
from quality.views import ChecklistTemplateViewSet, InspectionViewSet
from notifications.views import NotificationViewSet

router = DefaultRouter()
router.register("users", UserViewSet)
router.register("regions", RegionViewSet)
router.register("counties", CountyViewSet)
router.register("subcontractors", SubcontractorViewSet)
router.register("hubs", HubViewSet)
router.register("institutions", InstitutionViewSet)
router.register("materials", MaterialViewSet)
router.register("stock-issues", StockIssueViewSet)
router.register("logs", DailyLogViewSet)
router.register("equipment", EquipmentViewSet)
router.register("checklists", ChecklistTemplateViewSet)
router.register("inspections", InspectionViewSet)
router.register("rate-items", RateItemViewSet)
router.register("invoices", InvoiceViewSet)
router.register("imports", ImportViewSet)
router.register("attachments", AttachmentViewSet)
router.register("routes", RouteViewSet, basename="route")
router.register("route-markers", RouteMarkerViewSet, basename="route-marker")
router.register("maintenance/tickets", TicketViewSet, basename="ticket")
router.register("maintenance/sla", SlaPolicyViewSet)
router.register("maintenance/plans", MaintenancePlanViewSet)
router.register("maintenance/visits", MaintenanceVisitViewSet, basename="visit")
router.register("notifications", NotificationViewSet, basename="notification")

api = [
    path("health/", health, name="health"),
    path("auth/token/", TokenObtainPairView.as_view(), name="token"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("auth/password/forgot/", ForgotPasswordView.as_view(), name="password-forgot"),
    path("auth/password/reset/", ResetPasswordView.as_view(), name="password-reset"),
    path("auth/password/change/", ChangePasswordView.as_view(), name="password-change"),
    path("settings/", ProjectSettingsView.as_view(), name="project-settings"),
    path("settings/logo/", ProjectLogoView.as_view(), name="project-logo"),
    path("dashboard/summary/", dash.SummaryView.as_view()),
    path("dashboard/daily/", dash.DailyView.as_view()),
    path("dashboard/progress/", dash.ProgressView.as_view()),
    path("dashboard/pipeline/", dash.PipelineView.as_view()),
    path("dashboard/manpower/", dash.ManpowerView.as_view()),
    path("dashboard/costs/", dash.CostsView.as_view()),
    path("dashboard/regions/", dash.RegionStatsView.as_view()),
    path("maintenance/choices/", MaintenanceChoicesView.as_view()),
    path("maintenance/dashboard/", MaintenanceDashboardView.as_view()),
    path("mobile/bootstrap/", MobileBootstrapView.as_view()),
    path("", include(router.urls)),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(api)),
]
if settings.DEBUG:  # in production nginx serves /media/
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

admin.site.site_header = "Fibre Build Tracker — administration"
