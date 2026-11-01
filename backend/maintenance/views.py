from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from config.mixins import parse_client_id
from fieldwork.models import Material

from . import services
from .models import (
    ACTIVE_STATUSES,
    Category,
    MaintenancePlan,
    MaintenanceVisit,
    Priority,
    RootCause,
    SlaPolicy,
    Ticket,
    TicketStatus,
    VisitStatus,
)
from .scoping import ASSIGNABLE_ROLES, FIELD_ROLES, MAINT_ADMIN, tickets_for, visits_for
from .serializers import (
    MaintenancePlanSerializer,
    MaintenanceVisitSerializer,
    SlaPolicySerializer,
    TicketDetailSerializer,
    TicketSerializer,
)

ALL_MAINT = MAINT_ADMIN + FIELD_ROLES


def _dec(v, field):
    try:
        return Decimal(str(v))
    except (InvalidOperation, TypeError):
        raise serializers.ValidationError({field: "Must be a number."})


class SlaPolicyViewSet(viewsets.ModelViewSet):
    queryset = SlaPolicy.objects.all()
    serializer_class = SlaPolicySerializer
    read_roles = ALL_MAINT
    write_roles = ("pm",)
    pagination_class = None


class MaintenanceChoicesView(APIView):
    """Dropdown values for forms (web and mobile)."""

    read_roles = ALL_MAINT

    def get(self, request):
        to_list = lambda ch: [{"value": v, "label": l} for v, l in ch.choices]  # noqa: E731
        assignees = User.objects.filter(is_active=True, role__in=ASSIGNABLE_ROLES).order_by("first_name", "username")
        return Response({
            "priorities": to_list(Priority), "categories": to_list(Category), "root_causes": to_list(RootCause),
            "statuses": to_list(TicketStatus),
            "sources": [{"value": v, "label": l} for v, l in Ticket._meta.get_field("source").choices],
            "assignees": [{"value": u.id, "label": str(u), "role": u.get_role_display()} for u in assignees],
        })


class TicketViewSet(mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.ReadOnlyModelViewSet):
    """Fault tickets. Filters: status (comma list), active=true, breached=true, priority, category, hub,
    assigned_to, admin_region, kplc_region, date_from, date_to, search."""

    serializer_class = TicketSerializer
    read_roles = ALL_MAINT
    write_roles = MAINT_ADMIN
    action_roles = {"move": ALL_MAINT, "note": ALL_MAINT, "add_material": ALL_MAINT, "swap": ALL_MAINT,
                    "assign": MAINT_ADMIN}
    search_fields = ("number", "title", "hub__name", "hub__code", "institution__name", "equipment__serial")
    ordering_fields = ("reported_at", "priority", "restore_due")

    def get_queryset(self):
        qs = tickets_for(self.request.user).select_related(
            "hub__county", "hub__admin_region", "hub__kplc_region", "institution", "equipment", "assigned_to")
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        if p.get("active") == "true":
            qs = qs.filter(status__in=ACTIVE_STATUSES)
        for f in ("priority", "category", "hub", "assigned_to"):
            if p.get(f):
                qs = qs.filter(**{f: p[f]})
        if p.get("admin_region"):
            qs = qs.filter(hub__admin_region_id=p["admin_region"])
        if p.get("kplc_region"):
            qs = qs.filter(hub__kplc_region_id=p["kplc_region"])
        if p.get("date_from"):
            qs = qs.filter(reported_at__date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(reported_at__date__lte=p["date_to"])
        if p.get("breached") == "true":
            now = timezone.now()
            qs = qs.filter(
                Q(restore_due__lt=F("resolved_at")) | Q(resolved_at__isnull=True, restore_due__lt=now)
                | Q(response_due__lt=F("arrived_at")) | Q(arrived_at__isnull=True, resolved_at__isnull=True, response_due__lt=now))
        if self.action == "retrieve":
            qs = qs.prefetch_related("events__by", "materials__material", "swaps__removed", "swaps__installed", "swaps__by")
        return qs

    def get_serializer_class(self):
        return TicketDetailSerializer if self.action == "retrieve" else TicketSerializer

    def create(self, request, *args, **kwargs):
        cid = parse_client_id(request.data.get("client_id"))
        if cid and Ticket.objects.filter(client_id=cid).exists():
            return Response(TicketSerializer(Ticket.objects.get(client_id=cid), context={"request": request}).data)
        s = TicketSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        t = services.create_ticket(request.user, **s.validated_data)
        return Response(TicketDetailSerializer(t, context={"request": request}).data, status=201)

    def perform_update(self, serializer):
        old_priority = serializer.instance.priority
        new_assignee = serializer.validated_data.pop("assigned_to", None)
        t = serializer.save()
        if new_assignee and new_assignee.id != t.assigned_to_id:
            services.assign(t, new_assignee, self.request.user)
        if t.priority != old_priority:  # re-baseline targets from the original report time
            t.apply_sla()
            t.save(update_fields=["response_due", "restore_due"])
            services.add_note(t, self.request.user, f"Priority changed to {t.get_priority_display()}")

    def _detail(self, t):
        t = self.get_queryset().get(pk=t.pk) if t else None
        return Response(TicketDetailSerializer(t, context={"request": self.request}).data)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        t = self.get_object()
        user = get_object_or_404(User, pk=request.data.get("assigned_to"))
        services.assign(t, user, request.user, request.data.get("note", ""))
        return self._detail(t)

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        """{to, at?, note?, latitude?, longitude?, resolution?, root_cause?, client_id?}"""
        t = self.get_object()
        d = request.data
        services.move(t, d.get("to"), request.user, at=d.get("at"), note=d.get("note", ""), latitude=d.get("latitude"),
                      longitude=d.get("longitude"), resolution=d.get("resolution", ""), root_cause=d.get("root_cause", ""),
                      client_id=parse_client_id(d.get("client_id")))
        return self._detail(t)

    @action(detail=True, methods=["post"])
    def note(self, request, pk=None):
        t = self.get_object()
        d = request.data
        services.add_note(t, request.user, d.get("note", ""), at=d.get("at"), latitude=d.get("latitude"),
                          longitude=d.get("longitude"), client_id=parse_client_id(d.get("client_id")))
        return self._detail(t)

    @action(detail=True, methods=["post"], url_path="materials")
    def add_material(self, request, pk=None):
        t = self.get_object()
        m = get_object_or_404(Material, pk=request.data.get("material"))
        services.add_material(t, request.user, m, _dec(request.data.get("quantity"), "quantity"),
                              client_id=parse_client_id(request.data.get("client_id")))
        return self._detail(t)

    @action(detail=True, methods=["post"])
    def swap(self, request, pk=None):
        """{removed: equipment id, new_serial, new_model?, notes?, client_id?}"""
        t = self.get_object()
        d = request.data
        services.swap_equipment(t, request.user, d.get("removed"), d.get("new_serial"), d.get("new_model", ""),
                                d.get("notes", ""), client_id=parse_client_id(d.get("client_id")))
        return self._detail(t)


class MaintenancePlanViewSet(viewsets.ModelViewSet):
    queryset = MaintenancePlan.objects.select_related("checklist", "admin_region")
    serializer_class = MaintenancePlanSerializer
    read_roles = ALL_MAINT
    write_roles = MAINT_ADMIN
    action_roles = {"generate": MAINT_ADMIN}
    pagination_class = None

    @action(detail=False, methods=["post"])
    def generate(self, request):
        days = int(request.data.get("horizon_days") or 30)
        n = services.generate_visits(horizon_days=max(1, min(days, 365)))
        return Response({"created": n})


class MaintenanceVisitViewSet(mixins.UpdateModelMixin, viewsets.ReadOnlyModelViewSet):
    """Preventive visits. Filters: status, plan, hub, assigned_to, overdue=true, due_before, admin_region."""

    serializer_class = MaintenanceVisitSerializer
    read_roles = ALL_MAINT
    write_roles = MAINT_ADMIN
    action_roles = {"complete": ALL_MAINT, "cancel": MAINT_ADMIN}

    def get_queryset(self):
        qs = visits_for(self.request.user).select_related("plan", "hub__county", "assigned_to", "completed_by", "follow_up")
        p = self.request.query_params
        for f in ("status", "plan", "hub", "assigned_to"):
            if p.get(f):
                qs = qs.filter(**{f: p[f]})
        if p.get("admin_region"):
            qs = qs.filter(hub__admin_region_id=p["admin_region"])
        if p.get("overdue") == "true":
            qs = qs.filter(status=VisitStatus.SCHEDULED, due_date__lt=timezone.localdate())
        if p.get("due_before"):
            qs = qs.filter(due_date__lte=p["due_before"])
        if self.action == "retrieve":
            qs = qs.prefetch_related("results__item")
        return qs

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """{results: [{item, result, remark}], remarks?, at?, latitude?, longitude?}"""
        v = self.get_object()
        d = request.data
        services.complete_visit(v, request.user, d.get("results") or [], d.get("remarks", ""), d.get("at"),
                                d.get("latitude"), d.get("longitude"))
        return Response(MaintenanceVisitSerializer(self.get_queryset().get(pk=v.pk), context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        v = self.get_object()
        if v.status != VisitStatus.SCHEDULED:
            return Response({"status": "Only scheduled visits can be cancelled."}, status=400)
        v.status = VisitStatus.CANCELLED
        v.remarks = request.data.get("reason", "")
        v.save()
        return Response(MaintenanceVisitSerializer(v, context={"request": request}).data)


class MaintenanceDashboardView(APIView):
    """KPIs for the maintenance dashboard (PM and NOC). ?days=30 for the reporting window."""

    read_roles = MAINT_ADMIN

    def get(self, request):
        days = max(7, min(365, int(request.query_params.get("days", 30))))
        now = timezone.now()
        since = now - timedelta(days=days)
        qs = Ticket.objects.all()
        if request.query_params.get("admin_region"):
            qs = qs.filter(hub__admin_region_id=request.query_params["admin_region"])
        active = qs.filter(status__in=ACTIVE_STATUSES)
        resolved = list(qs.filter(resolved_at__gte=since).select_related("hub"))
        restored_ok = [t for t in resolved if not t.restore_breached]
        responded = [t for t in resolved if t.response_due]
        response_ok = [t for t in responded if not t.response_breached]
        mttr = sorted(t.minutes_to_restore for t in resolved if t.minutes_to_restore is not None)

        by_priority = {p: {"open": 0, "breached": 0} for p in Priority.values}
        for t in active:
            by_priority[t.priority]["open"] += 1
            by_priority[t.priority]["breached"] += int(t.restore_breached)

        per_day = defaultdict(lambda: {"raised": 0, "restored": 0})
        for t in qs.filter(reported_at__gte=since).only("reported_at"):
            per_day[timezone.localtime(t.reported_at).date().isoformat()]["raised"] += 1
        for t in resolved:
            per_day[timezone.localtime(t.resolved_at).date().isoformat()]["restored"] += 1
        dates = [(timezone.localdate() - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]

        cause = Counter(t.root_cause or "unknown" for t in resolved)
        cats = Counter(qs.filter(reported_at__gte=since).values_list("category", flat=True))
        repeat = (qs.filter(reported_at__gte=now - timedelta(days=90)).values("hub", "hub__name", "hub__code")
                  .annotate(n=Count("id")).filter(n__gte=3).order_by("-n")[:10])
        by_region = (active.values("hub__admin_region__name").annotate(n=Count("id")).order_by("-n"))

        visits = MaintenanceVisit.objects.all()
        if request.query_params.get("admin_region"):
            visits = visits.filter(hub__admin_region_id=request.query_params["admin_region"])
        due_window = visits.filter(due_date__gte=(now - timedelta(days=days)).date(), due_date__lte=timezone.localdate())
        due_n = due_window.exclude(status=VisitStatus.CANCELLED).count()
        done_n = due_window.filter(status=VisitStatus.DONE).count()

        return Response({
            "days": days,
            "open": active.count(),
            "unassigned": active.filter(status=TicketStatus.OPEN).count(),
            "breached_open": sum(v["breached"] for v in by_priority.values()),
            "resolved": len(resolved),
            "restore_sla_pct": round(len(restored_ok) / len(resolved) * 100, 1) if resolved else None,
            "response_sla_pct": round(len(response_ok) / len(responded) * 100, 1) if responded else None,
            "mttr_minutes": round(sum(mttr) / len(mttr)) if mttr else None,
            "median_ttr_minutes": mttr[len(mttr) // 2] if mttr else None,
            "by_priority": [{"priority": p, "label": Priority(p).label, **by_priority[p]} for p in Priority.values],
            "per_day": [{"date": d, **per_day.get(d, {"raised": 0, "restored": 0})} for d in dates],
            "root_causes": [{"code": c, "label": RootCause(c).label if c in RootCause.values else c, "count": n}
                            for c, n in cause.most_common()],
            "categories": [{"code": c, "label": Category(c).label, "count": n} for c, n in cats.most_common()],
            "repeat_hubs": [{"hub": r["hub"], "name": r["hub__name"], "code": r["hub__code"], "tickets": r["n"]}
                            for r in repeat],
            "open_by_region": [{"region": r["hub__admin_region__name"] or "No region", "open": r["n"]} for r in by_region],
            "pm_due": due_n, "pm_done": done_n,
            "pm_completion_pct": round(done_n / due_n * 100, 1) if due_n else None,
            "pm_overdue": visits.filter(status=VisitStatus.SCHEDULED, due_date__lt=timezone.localdate()).count(),
            "pm_upcoming_14d": visits.filter(status=VisitStatus.SCHEDULED, due_date__gte=timezone.localdate(),
                                             due_date__lte=timezone.localdate() + timedelta(days=14)).count(),
        })

