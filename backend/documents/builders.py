"""Collect database records into the plain dicts the PDF renderers take."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

KIND_PREFIX = {"pre_commissioning": "PCC", "commissioning": "CC", "preventive": "PMR"}


def certificate_number(inspection):
    """PCC-/CC- for passed certificates, IR- (inspection report) for failed ones."""
    prefix = KIND_PREFIX.get(inspection.kind, "IR") if inspection.outcome == "passed" else "IR"
    return f"{prefix}-{inspection.hub.code}-{inspection.pk:05d}"


def core_label(core):
    return "2-core drop" if core == 2 else f"{core}-core"


def _local(dt, fmt="%Y-%m-%d %H:%M"):
    return timezone.localtime(dt).strftime(fmt) if dt else None


def company_and_client():
    from billing.models import ProjectSettings

    s = ProjectSettings.load()
    logo = None
    if s.logo:
        try:
            logo = s.logo.path
        except (NotImplementedError, ValueError):  # remote storage or missing file
            logo = None
    company = {"name": s.contractor_name, "address": s.contractor_address, "kra_pin": s.contractor_kra_pin,
               "phone": s.contractor_phone, "email": s.contractor_email, "logo_path": logo}
    client = {"name": s.client_name, "address": s.client_address, "kra_pin": s.client_kra_pin}
    return s, company, client


def _hub_info(hub):
    from network.services import planned_map

    planned = planned_map([hub.id]).get(hub.id, {})
    return {"code": hub.code, "name": hub.name, "county": hub.county.name,
            "admin_region": getattr(hub.admin_region, "name", None),
            "design_km": f"{sum(planned.values(), Decimal(0)):,.1f}" if planned else None,
            "institutions": hub.institutions.count()}


def invoice_data(invoice):
    from fieldwork.models import INSTALLED_STATUSES, Equipment
    from network.models import CORES
    from network.services import built_map, planned_map
    from quality.models import Inspection, InspectionKind, Outcome

    s, company, client = company_and_client()
    hub = invoice.hub
    lines = list(invoice.lines.all())

    comm = (Inspection.objects.filter(hub=hub, kind=InspectionKind.COMMISSIONING, outcome=Outcome.PASSED)
            .select_related("hub").order_by("-date", "-id").first())
    planned = planned_map([hub.id]).get(hub.id, {})
    built = built_map([hub.id], approved_only=True).get(hub.id, {})
    claimed = {l.rate_code: l.quantity for l in lines}
    build = [{"label": core_label(c), "design_km": planned.get(c, 0), "built_km": built.get(c, 0),
              "claimed_km": claimed.get(f"CORE_{c}", 0)} for c in CORES if planned.get(c) or built.get(c)]

    equipment = [{"type": e.get_type_display(), "model": e.model, "serial": e.serial,
                  "location": e.institution.name if e.institution_id else "Hub",
                  "installed_on": e.installed_on.isoformat() if e.installed_on else None}
                 for e in Equipment.objects.filter(hub=hub, status__in=INSTALLED_STATUSES)
                 .select_related("institution").order_by("type", "serial")]
    institutions = [{"name": i.name, "category": i.get_category_display(), "connected": i.connected}
                    for i in hub.institutions.all()]

    due = invoice.date + timedelta(days=s.payment_terms_days) if s.payment_terms_days else None
    return {
        "company": company, "client": client, "number": invoice.number, "date": invoice.date.isoformat(),
        "due_date": due.isoformat() if due and invoice.status != "draft" else None,
        "status": invoice.status, "status_label": invoice.get_status_display(), "hub": _hub_info(hub),
        "programme": s.programme_name,
        "lines": [{"description": l.description, "quantity": l.quantity, "unit": l.unit, "rate": l.rate,
                   "amount": l.amount} for l in lines],
        "subtotal": invoice.subtotal, "retention_percent": invoice.retention_percent, "retention": invoice.retention,
        "net": invoice.net, "vat_percent": invoice.vat_percent, "vat": invoice.vat, "total": invoice.total,
        "commissioning": {"number": certificate_number(comm), "date": comm.date.isoformat(),
                          "client_representative": comm.client_representative} if comm else None,
        "bank": {"bank_name": s.bank_name, "branch": s.bank_branch, "account_name": s.bank_account_name,
                 "account_number": s.bank_account_number, "swift": s.bank_swift},
        "payment_terms": f"{s.payment_terms_days} days from invoice date" if s.payment_terms_days else None,
        "prepared_by": str(invoice.created_by) if invoice.created_by_id else None,
        "approved": {"by": str(invoice.approved_by) if invoice.approved_by_id else "ICTA",
                     "at": _local(invoice.approved_at, "%Y-%m-%d")} if invoice.approved_at else None,
        "paid": {"at": _local(invoice.paid_at, "%Y-%m-%d"), "reference": invoice.payment_reference}
        if invoice.paid_at else None,
        "rejection_reason": invoice.rejection_reason if invoice.status == "rejected" else None,
        "build_by_core": build, "equipment": equipment, "institutions": institutions,
        "generated_at": _local(timezone.now()),
    }


def _equipment_groups(inspection):
    """Equipment checks grouped by place (hub site first), plus institutions that had nothing installed."""
    checks = list(inspection.equipment_checks.all())
    if inspection.kind != "pre_commissioning":
        return None
    groups = {}
    for c in checks:
        g = groups.setdefault(c.institution_name, [])
        g.append({"type": c.equipment_type.upper(), "model": c.model, "serial": c.serial, "installed": c.installed,
                  "powered": c.powered, "configured": c.configured, "tested": c.tested, "remark": c.remark,
                  "ok": c.ok})
    out = [{"name": name or "Hub site", "equipment": rows} for name, rows in
           sorted(groups.items(), key=lambda kv: (kv[0] != "", kv[0]))]
    with_kit = {c.institution_id for c in checks if c.institution_id}
    empty = [i.name for i in inspection.hub.institutions.order_by("name") if i.id not in with_kit]
    return {"groups": out, "without_equipment": empty,
            "ok": sum(1 for c in checks if c.ok), "total": len(checks)}


def inspection_data(inspection, include_photos=True):
    from attachments.models import Attachment, AttachmentKind, TargetType
    from quality.models import Inspection, Outcome

    _, company, client = company_and_client()
    hub = inspection.hub
    results = list(inspection.results.select_related("item").order_by("item__order", "item__id"))
    counts = {"pass": 0, "fail": 0, "na": 0}
    sections = []
    for r in results:
        counts[r.result] = counts.get(r.result, 0) + 1
        sec = r.item.section or ""
        if not sections or sections[-1]["section"] != sec:
            sections.append({"section": sec, "items": []})
        sections[-1]["items"].append({"text": r.item.text, "result": r.result, "remark": r.remark})

    atts = Attachment.objects.filter(target_type=TargetType.INSPECTION, target_id=inspection.pk)
    signatures = [{"role": a.signer_role or "Signed", "name": a.signer_name, "strokes": a.strokes,
                   "date": _local(a.created_at, "%Y-%m-%d")}
                  for a in atts if a.kind == AttachmentKind.SIGNATURE and a.strokes]
    photos = []
    if include_photos:
        for a in atts:
            if a.kind != AttachmentKind.PHOTO or not a.file:
                continue
            try:
                path = a.file.path
            except (NotImplementedError, ValueError):
                continue
            photos.append({"path": path, "caption": a.caption or (a.checklist_item.text if a.checklist_item_id else ""),
                           "taken_at": _local(a.taken_at or a.created_at),
                           "gps": f"{a.latitude}, {a.longitude}" if a.latitude is not None else None})

    prev = (Inspection.objects.filter(hub=hub, kind=inspection.kind, outcome=Outcome.FAILED, id__lt=inspection.id)
            .select_related("hub").order_by("-id").first())
    return {
        "company": company, "client": client, "number": certificate_number(inspection),
        "kind": inspection.kind, "kind_label": inspection.get_kind_display(), "outcome": inspection.outcome,
        "date": inspection.date.isoformat(), "hub": _hub_info(hub),
        "template": f"{inspection.template.name} v{inspection.template.version}",
        "inspector_name": inspection.inspector_name or (str(inspection.inspector) if inspection.inspector_id else ""),
        "client_representative": inspection.client_representative, "counts": counts, "sections": sections,
        "remarks": inspection.remarks, "signatures": signatures, "photos": photos,
        "institutions_connected": hub.institutions.filter(connected=True).count(),
        "build_summary": inspection.build_summary or None,
        "equipment": _equipment_groups(inspection),
        "previous": {"date": prev.date.isoformat(), "number": certificate_number(prev)} if prev else None,
        "generated_at": _local(timezone.now()),
    }
