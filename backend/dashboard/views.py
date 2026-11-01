"""Aggregates for the dashboards. All endpoints accept ?admin_region=&kplc_region=&county=&subcontractor= filters
and are automatically limited to the hubs the user may see."""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from accounts.permissions import can_see_costs, role_of
from billing.models import Invoice, InvoiceStatus, ProjectSettings
from fieldwork.models import BUILD_ACTIVITIES, DailyLog, Equipment, EquipmentStatus, LogMaterial, LogStatus
from network.models import CORES, Hub, Institution, Region, Subcontractor
from network.scoping import hubs_for
from network.services import HubStatus, built_map, hub_summaries, planned_map

ZERO = Decimal(0)


def scoped_hubs(request):
    qs = hubs_for(request.user)
    p = request.query_params
    if p.get("admin_region"):
        qs = qs.filter(admin_region_id=p["admin_region"])
    if p.get("kplc_region"):
        qs = qs.filter(kplc_region_id=p["kplc_region"])
    if p.get("county"):
        qs = qs.filter(county_id=p["county"])
    if p.get("subcontractor"):
        qs = qs.filter(subcontractor_id=p["subcontractor"])
    return qs


def live_logs(hub_qs):
    return DailyLog.objects.filter(hub__in=hub_qs).exclude(status=LogStatus.REJECTED)


def labour_cost(logs):
    total = ZERO
    rows = logs.values("hub__subcontractor__daily_casual_rate", "hub__subcontractor__daily_skilled_casual_rate",
                       "hub__subcontractor__daily_staff_rate").annotate(
        cu=Sum("casuals_unskilled"), cs=Sum("casuals_skilled"), s=Sum("staff"))
    for r in rows:
        total += (r["cu"] or 0) * (r["hub__subcontractor__daily_casual_rate"] or ZERO)
        total += (r["cs"] or 0) * (r["hub__subcontractor__daily_skilled_casual_rate"] or ZERO)
        total += (r["s"] or 0) * (r["hub__subcontractor__daily_staff_rate"] or ZERO)
    return total


def labour_for(sub, unskilled, skilled, staff):
    """Labour cost for man-day counts at one subcontractor's rates."""
    if not sub:
        return 0.0
    return float((unskilled or 0) * sub.daily_casual_rate + (skilled or 0) * sub.daily_skilled_casual_rate
                 + (staff or 0) * sub.daily_staff_rate)


def material_cost(logs):
    v = LogMaterial.objects.filter(log__in=logs).aggregate(v=Sum(F("quantity") * F("unit_cost")))["v"]
    return v or ZERO


class SummaryView(APIView):
    def get(self, request):
        hub_qs = scoped_hubs(request)
        hub_ids = list(hub_qs.values_list("id", flat=True))
        summaries = hub_summaries(hub_ids)
        cfg = ProjectSettings.load()
        today = timezone.localdate()
        logs = live_logs(hub_qs)
        build = logs.filter(activity__in=BUILD_ACTIVITIES)
        week_km = build.filter(date__gt=today - timedelta(days=7)).aggregate(k=Sum("km"))["k"] or ZERO
        today_km = build.filter(date=today).aggregate(k=Sum("km"))["k"] or ZERO
        inst = Institution.objects.filter(hub__in=hub_qs).aggregate(
            total=Count("id"), connected=Count("id", filter=Q(connected=True)))
        status_counts = {s: 0 for s in HubStatus.ORDER}
        for s in summaries.values():
            status_counts[s["status"]] += 1
        built_km = sum(s["built_km"] for s in summaries.values())
        planned_km = sum(s["planned_km"] for s in summaries.values())
        data = {
            "programme_km": float(cfg.programme_km),
            "programme_institutions": cfg.programme_institutions,
            "hubs": len(hub_ids),
            "planned_km": planned_km,
            "built_km": built_km,
            "km_last_7_days": float(week_km),
            "km_today": float(today_km),
            "institutions_total": inst["total"],
            "institutions_connected": inst["connected"],
            "status_counts": status_counts,
            "status_labels": HubStatus.LABELS,
            "logs_pending_approval": logs.filter(status=LogStatus.SUBMITTED).count(),
            "logs_today": logs.filter(date=today).count(),
            "equipment_faulty": Equipment.objects.filter(hub__in=hub_qs, status=EquipmentStatus.FAULTY).count(),
            "as_of": today.isoformat(),
        }
        role = role_of(request.user)
        if role in (Role.PM, Role.FINANCE, Role.ICTA):
            invs = Invoice.objects.filter(hub__in=hub_qs).exclude(status=InvoiceStatus.REJECTED)
            if role == Role.ICTA:
                invs = invs.exclude(status=InvoiceStatus.DRAFT)
            data["invoices"] = {
                row["status"]: {"count": row["n"], "total": float(row["t"] or 0)}
                for row in invs.values("status").annotate(n=Count("id"), t=Sum("total"))
            }
            data["retention_held"] = float(invs.aggregate(r=Sum("retention"))["r"] or 0)
        if can_see_costs(request.user):
            mc, lc = material_cost(logs), labour_cost(logs)
            data["costs"] = {"materials": float(mc), "labour": float(lc), "total": float(mc + lc),
                             "per_km": float((mc + lc) / Decimal(str(built_km))) if built_km else None}
        return Response(data)


class DailyView(APIView):
    """Daily km by core + manpower for the last N days (?days=30, max 365)."""

    def get(self, request):
        days = max(7, min(365, int(request.query_params.get("days", 30))))
        today = timezone.localdate()
        start = today - timedelta(days=days - 1)
        dates = [start + timedelta(days=i) for i in range(days)]
        idx = {d: i for i, d in enumerate(dates)}
        logs = live_logs(scoped_hubs(request)).filter(date__gte=start, date__lte=today)
        cores = {str(c): [0.0] * days for c in CORES}
        for r in logs.filter(activity__in=BUILD_ACTIVITIES).values("date", "core").annotate(km=Sum("km")):
            if r["core"] in CORES:
                cores[str(r["core"])][idx[r["date"]]] = round(float(r["km"]), 3)
        casuals, skilled, unskilled, staff = [0] * days, [0] * days, [0] * days, [0] * days
        for r in logs.values("date").annotate(cs=Sum("casuals_skilled"), cu=Sum("casuals_unskilled"), s=Sum("staff")):
            i = idx[r["date"]]
            skilled[i], unskilled[i], staff[i] = r["cs"] or 0, r["cu"] or 0, r["s"] or 0
            casuals[i] = skilled[i] + unskilled[i]
        return Response({"dates": [d.isoformat() for d in dates], "cores": cores, "casuals": casuals,
                         "casuals_skilled": skilled, "casuals_unskilled": unskilled, "staff": staff})


class ProgressView(APIView):
    """Planned vs built km grouped by ?group=admin_region|kplc_region|county|subcontractor|core."""

    def get(self, request):
        group = request.query_params.get("group", "admin_region")
        hubs = list(scoped_hubs(request).select_related("county", "admin_region", "kplc_region", "subcontractor"))
        ids = [h.id for h in hubs]
        planned, built = planned_map(ids), built_map(ids)
        rows = defaultdict(lambda: {"planned_km": 0.0, "built_km": 0.0, "hubs": 0})
        for h in hubs:
            p, b = planned.get(h.id, {}), built.get(h.id, {})
            if group == "core":
                for core, km in p.items():
                    r = rows[(core, f"{core}-core" if core != 2 else "2-core drop")]
                    r["planned_km"] += float(km)
                    r["built_km"] += float(min(b.get(core, ZERO), km))
                continue
            if group == "county":
                key = (h.county_id, h.county.name)
            elif group == "subcontractor":
                key = (h.subcontractor_id, h.subcontractor.name if h.subcontractor else "Unassigned")
            else:
                field = "kplc_region" if group == "kplc_region" else "admin_region"
                reg = getattr(h, field)
                key = (reg.id, reg.name) if reg else (None, "Unassigned")
            r = rows[key]
            r["hubs"] += 1
            r["planned_km"] += float(sum(p.values(), ZERO))
            r["built_km"] += float(sum((min(b.get(c, ZERO), km) for c, km in p.items()), ZERO))
        out = []
        for (key, label), r in rows.items():
            out.append({"id": key, "label": label, **{k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()},
                        "pct": round(r["built_km"] / r["planned_km"] * 100, 1) if r["planned_km"] else 0})
        if group == "core":
            out.sort(key=lambda x: -x["id"])
        elif group in ("admin_region", "kplc_region"):
            # include regions without hubs so the chart is stable
            seen = {r["id"] for r in out}
            kind = "kplc" if group == "kplc_region" else "admin"
            for reg in Region.objects.filter(kind=kind).exclude(id__in=seen):
                out.append({"id": reg.id, "label": reg.name, "planned_km": 0, "built_km": 0, "hubs": 0, "pct": 0})
            out.sort(key=lambda x: x["label"])
        else:
            out.sort(key=lambda x: -x["planned_km"])
        return Response(out)


class PipelineView(APIView):
    def get(self, request):
        ids = scoped_hubs(request).values_list("id", flat=True)
        counts = {s: 0 for s in HubStatus.ORDER}
        for s in hub_summaries(ids).values():
            counts[s["status"]] += 1
        return Response([{"status": s, "label": HubStatus.LABELS[s], "count": counts[s]} for s in HubStatus.ORDER])


class ManpowerView(APIView):
    """Man-days, km and (for cost roles) labour cost per subcontractor."""

    def get(self, request):
        hub_qs = scoped_hubs(request)
        logs = live_logs(hub_qs)
        p = request.query_params
        if p.get("date_from"):
            logs = logs.filter(date__gte=p["date_from"])
        if p.get("date_to"):
            logs = logs.filter(date__lte=p["date_to"])
        show_cost = can_see_costs(request.user)
        agg = {r["hub__subcontractor"]: r for r in logs.values("hub__subcontractor").annotate(
            cs=Sum("casuals_skilled"), cu=Sum("casuals_unskilled"), s=Sum("staff"), n=Count("id"),
            days=Count("date", distinct=True))}
        km = dict(logs.filter(activity__in=BUILD_ACTIVITIES).values("hub__subcontractor").annotate(
            k=Sum("km")).values_list("hub__subcontractor", "k"))
        subs = Subcontractor.objects.filter(id__in=[k for k in agg if k])
        if role_of(request.user) == Role.SUBCONTRACTOR:
            subs = subs.filter(id=request.user.subcontractor_id)
        rows = []
        for sub in subs:
            a = agg.get(sub.id, {})
            cs, cu, s, k = a.get("cs") or 0, a.get("cu") or 0, a.get("s") or 0, float(km.get(sub.id) or 0)
            c = cs + cu
            row = {"subcontractor": sub.id, "name": sub.name, "contact": sub.contact_person, "phone": sub.phone,
                   "casual_days": c, "skilled_casual_days": cs, "unskilled_casual_days": cu, "staff_days": s, "logs": a.get("n", 0), "working_days": a.get("days", 0),
                   "km_built": round(k, 2), "man_days_per_km": round((c + s) / k, 1) if k else None}
            if show_cost:
                row["labour_cost"] = labour_for(sub, cu, cs, s)
            rows.append(row)
        rows.sort(key=lambda r: -(r["casual_days"] + r["staff_days"]))
        return Response(rows)


class CostsView(APIView):
    """Internal cost vs invoiced value per hub (project manager and finance only)."""

    read_roles = ("pm", "finance")

    def get(self, request):
        hubs = list(scoped_hubs(request).select_related("subcontractor"))
        ids = [h.id for h in hubs]
        summaries = hub_summaries(ids)
        mat = dict(LogMaterial.objects.filter(log__hub_id__in=ids).exclude(log__status=LogStatus.REJECTED)
                   .values("log__hub").annotate(v=Sum(F("quantity") * F("unit_cost"))).values_list("log__hub", "v"))
        lab = {r["hub"]: r for r in DailyLog.objects.filter(hub_id__in=ids).exclude(status=LogStatus.REJECTED)
               .values("hub").annotate(cs=Sum("casuals_skilled"), cu=Sum("casuals_unskilled"), s=Sum("staff"))}
        inv = dict(Invoice.objects.filter(hub_id__in=ids).exclude(status=InvoiceStatus.REJECTED)
                   .values("hub").annotate(t=Sum("subtotal")).values_list("hub", "t"))
        rows = []
        for h in hubs:
            m = float(mat.get(h.id) or 0)
            l = lab.get(h.id, {})
            sub = h.subcontractor
            labour = labour_for(sub, l.get("cu"), l.get("cs"), l.get("s"))
            s = summaries[h.id]
            invoiced = float(inv.get(h.id) or 0)
            rows.append({"hub": h.id, "code": h.code, "name": h.name, "status": s["status"],
                         "status_label": s["status_label"], "built_km": s["built_km"], "material_cost": m,
                         "labour_cost": labour, "total_cost": m + labour, "invoiced": invoiced,
                         "margin": invoiced - (m + labour) if invoiced else None,
                         "cost_per_km": round((m + labour) / s["built_km"], 0) if s["built_km"] else None})
        rows.sort(key=lambda r: -r["total_cost"])
        return Response(rows)


class RegionStatsView(APIView):
    """Statistics per region (?kind=admin|kplc) for the ICTA and PM dashboards.

    Target = the region's own target if set, otherwise the sum of its hubs' design km
    (institutions likewise).
    """

    read_roles = ("pm", "icta", "finance")

    def get(self, request):
        kind = "kplc" if request.query_params.get("kind") == "kplc" else "admin"
        field = "kplc_region" if kind == "kplc" else "admin_region"
        hubs = list(scoped_hubs(request).select_related(field))
        ids = [h.id for h in hubs]
        summaries = hub_summaries(ids)
        today = timezone.localdate()
        week = dict(DailyLog.objects.filter(hub_id__in=ids, activity__in=BUILD_ACTIVITIES, date__gt=today - timedelta(days=7))
                    .exclude(status=LogStatus.REJECTED).values(f"hub__{field}").annotate(k=Sum("km"))
                    .values_list(f"hub__{field}", "k"))
        inst = {r[f"hub__{field}"]: r for r in Institution.objects.filter(hub_id__in=ids).values(f"hub__{field}")
                .annotate(n_total=Count("id"), n_connected=Count("id", filter=Q(connected=True)))}
        show_money = role_of(request.user) in (Role.PM, Role.FINANCE, Role.ICTA)
        invoiced = {}
        if show_money:
            invs = Invoice.objects.filter(hub_id__in=ids).exclude(status__in=[InvoiceStatus.REJECTED, InvoiceStatus.DRAFT])
            invoiced = {r[f"hub__{field}"]: r for r in invs.values(f"hub__{field}").annotate(
                inv_total=Sum("total"), inv_paid=Sum("total", filter=Q(status=InvoiceStatus.PAID)))}

        regions = {r.id: r for r in Region.objects.filter(kind=kind)}
        rows = {rid: {"id": rid, "name": r.name, "target_km_set": r.target_km is not None,
                      "target_institutions_set": r.target_institutions is not None} for rid, r in regions.items()}
        acc = defaultdict(lambda: {"hubs": 0, "planned_km": 0.0, "built_km": 0.0, "commissioned": 0, "awaiting_inspection": 0,
                                   **{s: 0 for s in HubStatus.ORDER}})
        done = {HubStatus.COMMISSIONED, HubStatus.INVOICED, HubStatus.PAID}
        for h in hubs:
            s = summaries[h.id]
            a = acc[getattr(h, f"{field}_id")]
            a["hubs"] += 1
            a["planned_km"] += s["planned_km"]
            a["built_km"] += s["planned_km"] * s["progress"]  # capped at design per core
            a["commissioned"] += s["status"] in done
            a["awaiting_inspection"] += s["status"] in (HubStatus.BUILT, HubStatus.PRE_COMMISSIONED)
            a[s["status"]] += 1
        out = []
        for rid in list(regions) + ([None] if None in acc else []):
            a = acc.get(rid) or acc.default_factory()
            reg = regions.get(rid)
            i = inst.get(rid, {})
            target_km = float(reg.target_km) if reg and reg.target_km is not None else a["planned_km"]
            target_inst = reg.target_institutions if reg and reg.target_institutions is not None else i.get("n_total", 0)
            row = {
                **(rows.get(rid) or {"id": None, "name": "No region assigned", "target_km_set": False,
                                     "target_institutions_set": False}),
                "hubs": a["hubs"], "planned_km": round(a["planned_km"], 2), "built_km": round(a["built_km"], 2),
                "target_km": round(target_km, 2),
                "pct_of_target": round(a["built_km"] / target_km * 100, 1) if target_km else 0,
                "km_last_7_days": float(week.get(rid) or 0),
                "institutions_total": i.get("n_total", 0), "institutions_connected": i.get("n_connected", 0),
                "target_institutions": target_inst,
                "pct_institutions": round(i.get("n_connected", 0) / target_inst * 100, 1) if target_inst else 0,
                "hubs_commissioned": a["commissioned"], "hubs_awaiting_inspection": a["awaiting_inspection"],
                "status_counts": {k: a[k] for k in HubStatus.ORDER},
            }
            if show_money:
                v = invoiced.get(rid, {})
                row["invoiced"] = float(v.get("inv_total") or 0)
                row["paid"] = float(v.get("inv_paid") or 0)
            out.append(row)
        return Response(out)
