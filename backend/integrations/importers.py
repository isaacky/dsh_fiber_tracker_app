"""CSV importers.

Each importer takes an iterable of dict rows (header -> value) so the SAP sync
can reuse exactly the same code: SAP data is mapped into these row shapes and
passed to the same functions.

Rows are validated one by one; bad rows are reported and skipped, good rows are
saved. With dry_run=True everything is rolled back and only the report is kept.
"""
import csv
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from fieldwork.models import Material, MaterialCategory, Source, StockIssue
from network.models import CORES, County, Hub, HubPlan, Institution, InstitutionCategory, Region, Subcontractor

from .models import ImportBatch, ImportKind

TEMPLATES = {
    "materials": {
        "columns": ["sap_material_number", "name", "unit", "category", "core", "unit_cost", "currency"],
        "example": ["100001", "Fibre cable 96-core", "m", "cable", "96", "210.00", "KES"],
        "help": "category: " + ", ".join(c for c, _ in MaterialCategory.choices) + ". core: blank or 96/48/24/12/2.",
    },
    "stock_issues": {
        "columns": ["date", "reference", "sap_material_number", "quantity", "subcontractor", "hub_code", "notes"],
        "example": ["2026-10-01", "4900012345", "100001", "4000", "Savanna Fibre Works Ltd", "HUB-NAI-01", ""],
        "help": "date as YYYY-MM-DD or DD/MM/YYYY. subcontractor = exact name. hub_code optional.",
    },
    "hubs": {
        "columns": ["code", "name", "county", "admin_region", "kplc_region", "subcontractor", "latitude", "longitude",
                    "planned_96", "planned_48", "planned_24", "planned_12", "planned_2"],
        "example": ["HUB-NAK-01", "Naivasha Hub", "Nakuru", "Rift Valley", "Central Rift", "Rift Telecom Builders",
                    "-0.7167", "36.4333", "40", "55", "20", "12", "6.5"],
        "help": "admin_region = ICTA administrative region, kplc_region = KPLC region (names as set up in Settings). "
                "planned_* are design kilometres per core count. Existing hub codes are updated.",
    },
    "institutions": {
        "columns": ["hub_code", "name", "category", "latitude", "longitude", "contact_person", "phone"],
        "example": ["HUB-NAK-01", "Naivasha Sub-County Hospital", "hospital", "-0.72", "36.43", "", ""],
        "help": "category: " + ", ".join(c for c, _ in InstitutionCategory.choices),
    },
}


class RowError(Exception):
    pass


def _norm(row):
    return {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}


def _req(row, key):
    v = row.get(key, "")
    if not v:
        raise RowError(f"'{key}' is required")
    return v


def _dec(v, key, allow_blank=True):
    if v in ("", None):
        if allow_blank:
            return None
        raise RowError(f"'{key}' is required")
    try:
        return Decimal(str(v).replace(",", ""))
    except InvalidOperation:
        raise RowError(f"'{key}' is not a number: {v}")


def _date(v, key):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%Y%m%d"):
        try:
            return datetime.strptime(v, fmt).date()
        except (ValueError, TypeError):
            continue
    raise RowError(f"'{key}' is not a valid date: {v}")


def _subcontractor(name):
    if not name:
        return None
    sub = Subcontractor.objects.filter(name__iexact=name).first()
    if not sub:
        raise RowError(f"unknown subcontractor '{name}'")
    return sub


def import_material(row, source):
    code = _req(row, "sap_material_number")
    category = row.get("category") or MaterialCategory.OTHER
    if category not in MaterialCategory.values:
        raise RowError(f"unknown category '{category}'")
    core = row.get("core")
    core = int(core) if core else None
    if core is not None and core not in CORES:
        raise RowError(f"core must be one of {CORES}")
    cost = _dec(row.get("unit_cost"), "unit_cost")
    defaults = {"name": _req(row, "name"), "unit": _req(row, "unit"), "category": category, "core": core,
                "source": source}
    if cost is not None:
        defaults.update(unit_cost=cost, cost_updated_at=timezone.now())
    if row.get("currency"):
        defaults["currency"] = row["currency"].upper()[:3]
    _, created = Material.objects.update_or_create(code=code, defaults=defaults)
    return created


def import_stock_issue(row, source, batch):
    material = Material.objects.filter(code=_req(row, "sap_material_number")).first()
    if not material:
        raise RowError(f"unknown material number '{row.get('sap_material_number')}' — import the material master first")
    hub = None
    if row.get("hub_code"):
        hub = Hub.objects.filter(code=row["hub_code"]).first()
        if not hub:
            raise RowError(f"unknown hub code '{row['hub_code']}'")
    qty = _dec(row.get("quantity"), "quantity", allow_blank=False)
    if qty <= 0:
        raise RowError("quantity must be positive")
    _, created = StockIssue.objects.update_or_create(
        reference=_req(row, "reference"), material=material,
        defaults={"date": _date(_req(row, "date"), "date"), "quantity": qty,
                  "subcontractor": _subcontractor(row.get("subcontractor")), "hub": hub,
                  "source": source, "import_batch": batch, "notes": row.get("notes", "")[:255]},
    )
    return created


def _region(kind, name):
    if not name:
        return None
    region = Region.objects.filter(kind=kind, name__iexact=name).first()
    if not region:
        label = "ICTA administrative" if kind == "admin" else "KPLC"
        raise RowError(f"unknown {label} region '{name}' — add it in Settings first")
    return region


def import_hub(row, source):
    county = County.objects.filter(name__iexact=_req(row, "county")).first()
    if not county:
        raise RowError(f"unknown county '{row.get('county')}'")
    hub, created = Hub.objects.update_or_create(
        code=_req(row, "code"),
        defaults={"name": _req(row, "name"), "county": county,
                  "admin_region": _region("admin", row.get("admin_region")),
                  "kplc_region": _region("kplc", row.get("kplc_region")),
                  "subcontractor": _subcontractor(row.get("subcontractor")),
                  "latitude": _dec(row.get("latitude"), "latitude"),
                  "longitude": _dec(row.get("longitude"), "longitude")},
    )
    for core in CORES:
        km = _dec(row.get(f"planned_{core}"), f"planned_{core}")
        if km is None:
            continue
        if km > 0:
            HubPlan.objects.update_or_create(hub=hub, core=core, defaults={"planned_km": km})
        else:
            HubPlan.objects.filter(hub=hub, core=core).delete()
    return created


def import_institution(row, source):
    hub = Hub.objects.filter(code=_req(row, "hub_code")).first()
    if not hub:
        raise RowError(f"unknown hub code '{row.get('hub_code')}'")
    category = row.get("category") or InstitutionCategory.OTHER
    if category not in InstitutionCategory.values:
        raise RowError(f"unknown category '{category}'")
    _, created = Institution.objects.update_or_create(
        hub=hub, name=_req(row, "name"),
        defaults={"category": category, "latitude": _dec(row.get("latitude"), "latitude"),
                  "longitude": _dec(row.get("longitude"), "longitude"),
                  "contact_person": row.get("contact_person", ""), "phone": row.get("phone", "")},
    )
    return created


def _import_row(kind, row, source, batch):
    if kind == ImportKind.MATERIALS:
        return import_material(row, source)
    if kind == ImportKind.STOCK_ISSUES:
        return import_stock_issue(row, source, batch)
    if kind == ImportKind.HUBS:
        return import_hub(row, source)
    if kind == ImportKind.INSTITUTIONS:
        return import_institution(row, source)
    raise RowError(f"unknown import kind {kind}")


def run_import(kind, rows, *, user=None, file_name="", dry_run=False, source=Source.CSV):
    batch = ImportBatch.objects.create(kind=kind, source=source, file_name=file_name, uploaded_by=user, dry_run=dry_run)
    errors, created, updated, total = [], 0, 0, 0
    with transaction.atomic():
        for i, raw in enumerate(rows, start=2):  # row 1 is the header
            row = _norm(raw)
            if not any(row.values()):
                continue
            total += 1
            try:
                with transaction.atomic():  # one savepoint per row: a bad row never half-saves
                    was_new = _import_row(kind, row, source, None if dry_run else batch)
                created += bool(was_new)
                updated += not was_new
            except RowError as e:
                errors.append({"row": i, "error": str(e)})
            except Exception as e:  # noqa: BLE001 - report any DB error against the row
                errors.append({"row": i, "error": f"{type(e).__name__}: {e}"})
        if dry_run:
            transaction.set_rollback(True)
    batch.rows_total, batch.rows_created, batch.rows_updated = total, created, updated
    batch.rows_failed, batch.errors = len(errors), errors[:500]
    batch.save()
    return batch


def read_csv(uploaded_file):
    raw = uploaded_file.read()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return list(csv.DictReader(io.StringIO(text), dialect=dialect))


def template_csv(kind):
    t = TEMPLATES[kind]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(t["columns"])
    w.writerow(t["example"])
    return buf.getvalue()


