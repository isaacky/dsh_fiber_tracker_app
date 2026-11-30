"""What a pre-commissioning inspection is checked against, worked out from the hub's own records:

- the fibre built per core (design km, km built, km approved), and
- every institution on the hub with the equipment installed there (plus equipment at the hub site),
  each unit checked as installed / powered / configured / tested with a remark.
"""
from decimal import Decimal

from fieldwork.models import INSTALLED_STATUSES, Equipment
from network.models import CORES
from network.services import built_map, planned_map

STEPS = ("installed", "powered", "configured", "tested")
ZERO = Decimal("0")


def core_label(core):
    return "2-core drop" if core == 2 else f"{core}-core"


def _f(x):
    return round(float(x or 0), 3)


def build_summary(hub):
    """Per core: design km, km built (logs not rejected) and km approved; plus the totals."""
    planned = planned_map([hub.id]).get(hub.id, {})
    built = built_map([hub.id]).get(hub.id, {})
    approved = built_map([hub.id], approved_only=True).get(hub.id, {})
    rows = []
    for c in CORES:
        d, b, a = planned.get(c, ZERO), built.get(c, ZERO), approved.get(c, ZERO)
        if not (d or b):
            continue
        rows.append({"core": c, "label": core_label(c), "design_km": _f(d), "built_km": _f(b), "approved_km": _f(a),
                     "pct": round(float(min(b, d) / d * 100), 1) if d else None})
    td = sum((planned.get(c, ZERO) for c in CORES), ZERO)
    tb = sum((built.get(c, ZERO) for c in CORES), ZERO)
    ta = sum((approved.get(c, ZERO) for c in CORES), ZERO)
    capped = sum((min(built.get(c, ZERO), planned.get(c, ZERO)) for c in CORES), ZERO)
    return {"cores": rows, "total": {"design_km": _f(td), "built_km": _f(tb), "approved_km": _f(ta),
                                     "pct": round(float(capped / td * 100), 1) if td else None}}


def installed_equipment(hub):
    return (Equipment.objects.filter(hub=hub, status__in=INSTALLED_STATUSES)
            .select_related("institution").order_by("institution__name", "type", "serial"))


def equipment_sheet(hub):
    """Institutions (alphabetical) with the units installed at each; 'Hub site' first for units not at an
    institution. Institutions with nothing installed are listed with an empty equipment list."""
    by_inst = {}
    site = []
    for e in installed_equipment(hub):
        row = {"id": e.id, "type": e.type, "type_label": e.get_type_display(), "model": e.model, "serial": e.serial,
               "status": e.status, "status_label": e.get_status_display()}
        (by_inst.setdefault(e.institution_id, []) if e.institution_id else site).append(row)
    groups = []
    if site:
        groups.append({"institution": None, "name": f"Hub site — {hub.name}", "category": "", "equipment": site})
    for i in hub.institutions.order_by("name"):
        groups.append({"institution": i.id, "name": i.name, "category": i.get_category_display(),
                       "equipment": by_inst.get(i.id, [])})
    return groups
