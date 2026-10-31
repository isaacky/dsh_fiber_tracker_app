"""Hub progress and stage-gate status.

Status is always *derived* from data, never typed in:

    not_started -> in_progress -> built (100 % of planned km)
      -> pre_commissioned (latest pre-commissioning passed)
      -> commissioned (latest commissioning passed)
      -> invoiced -> paid
"""
from collections import defaultdict
from decimal import Decimal

from django.db.models import Sum

ZERO = Decimal("0")


class HubStatus:
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    BUILT = "built"
    PRE_COMMISSIONED = "pre_commissioned"
    COMMISSIONED = "commissioned"
    INVOICED = "invoiced"
    PAID = "paid"
    ORDER = [NOT_STARTED, IN_PROGRESS, BUILT, PRE_COMMISSIONED, COMMISSIONED, INVOICED, PAID]
    LABELS = {
        NOT_STARTED: "Not started",
        IN_PROGRESS: "In progress",
        BUILT: "Built",
        PRE_COMMISSIONED: "Pre-commissioned",
        COMMISSIONED: "Commissioned",
        INVOICED: "Invoiced",
        PAID: "Paid",
    }


def planned_map(hub_ids=None):
    from .models import HubPlan

    qs = HubPlan.objects.all()
    if hub_ids is not None:
        qs = qs.filter(hub_id__in=hub_ids)
    out = defaultdict(dict)
    for hub_id, core, km in qs.values_list("hub_id", "core", "planned_km"):
        out[hub_id][core] = km
    return out


def built_map(hub_ids=None, approved_only=False):
    """km of cable installed/strung per hub per core (rejected logs excluded)."""
    from fieldwork.models import BUILD_ACTIVITIES, DailyLog, LogStatus

    qs = DailyLog.objects.filter(activity__in=BUILD_ACTIVITIES).exclude(status=LogStatus.REJECTED)
    if approved_only:
        qs = qs.filter(status=LogStatus.APPROVED)
    if hub_ids is not None:
        qs = qs.filter(hub_id__in=hub_ids)
    out = defaultdict(dict)
    for row in qs.values("hub_id", "core").annotate(km=Sum("km")):
        out[row["hub_id"]][row["core"]] = row["km"] or ZERO
    return out


def progress_fraction(planned, built):
    total = sum(planned.values(), ZERO)
    if total <= 0:
        return 0.0
    done = sum((min(built.get(core, ZERO), km) for core, km in planned.items()), ZERO)
    return float(done / total)


def latest_inspections(hub_ids=None):
    from quality.models import Inspection

    qs = Inspection.objects.order_by("date", "id")
    if hub_ids is not None:
        qs = qs.filter(hub_id__in=hub_ids)
    out = defaultdict(dict)
    for row in qs.values("hub_id", "kind", "outcome", "date", "id"):
        out[row["hub_id"]][row["kind"]] = row  # later rows overwrite earlier ones
    return out


def active_invoices(hub_ids=None):
    from billing.models import Invoice, InvoiceStatus

    qs = Invoice.objects.exclude(status=InvoiceStatus.REJECTED).order_by("created_at")
    if hub_ids is not None:
        qs = qs.filter(hub_id__in=hub_ids)
    return {row["hub_id"]: row for row in qs.values("hub_id", "id", "number", "status", "total")}


def derive_status(progress, inspections, invoice):
    if invoice:
        return HubStatus.PAID if invoice["status"] == "paid" else HubStatus.INVOICED
    if inspections.get("commissioning", {}).get("outcome") == "passed":
        return HubStatus.COMMISSIONED
    if inspections.get("pre_commissioning", {}).get("outcome") == "passed":
        return HubStatus.PRE_COMMISSIONED
    if progress >= 0.999:
        return HubStatus.BUILT
    if progress > 0:
        return HubStatus.IN_PROGRESS
    return HubStatus.NOT_STARTED


def hub_summaries(hub_ids):
    """{hub_id: {planned, built, planned_km, built_km, progress, status, ...}} in 4 queries."""
    hub_ids = list(hub_ids)
    planned, built = planned_map(hub_ids), built_map(hub_ids)
    insp, invoices = latest_inspections(hub_ids), active_invoices(hub_ids)
    out = {}
    for hid in hub_ids:
        p, b = planned.get(hid, {}), built.get(hid, {})
        prog = progress_fraction(p, b)
        status = derive_status(prog, insp.get(hid, {}), invoices.get(hid))
        out[hid] = {
            "planned": {str(k): float(v) for k, v in p.items()},
            "built": {str(k): float(v) for k, v in b.items()},
            "planned_km": float(sum(p.values(), ZERO)),
            "built_km": float(sum(b.values(), ZERO)),
            "progress": round(prog, 4),
            "status": status,
            "status_label": HubStatus.LABELS[status],
            "invoice": invoices.get(hid),
            "last_pre_commissioning": insp.get(hid, {}).get("pre_commissioning"),
            "last_commissioning": insp.get(hid, {}).get("commissioning"),
        }
    return out


def hub_summary(hub):
    return hub_summaries([hub.id])[hub.id]
