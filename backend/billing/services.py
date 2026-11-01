"""Invoice calculation and workflow.

Quantities come only from *approved* daily logs (capped at the design quantity
per core) and from equipment registered as installed/configured/online.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from fieldwork.models import BUILD_ACTIVITIES, INSTALLED_STATUSES, DailyLog, Equipment, LogStatus
from network.models import CORES
from network.services import HubStatus, built_map, hub_summary, planned_map

from .models import Invoice, InvoiceLine, InvoiceStatus, ProjectSettings, RateItem

CENT = Decimal("0.01")
EQUIPMENT_RATE_CODES = (("olt", "EQ_OLT"), ("wac", "EQ_WAC"), ("onu", "EQ_ONU"), ("ap", "EQ_AP"))


def money(x):
    return Decimal(x).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_invoice(hub):
    """Return {lines, subtotal, retention, net, vat, total, problems} without saving anything."""
    settings = ProjectSettings.load()
    rates = {r.code: r for r in RateItem.objects.all()}
    planned = planned_map([hub.id]).get(hub.id, {})
    built = built_map([hub.id], approved_only=True).get(hub.id, {})
    problems = []
    lines = []
    for core in CORES:
        qty = min(built.get(core, Decimal(0)), planned.get(core, Decimal(0)))
        if qty <= 0:
            continue
        code = f"CORE_{core}"
        rate = rates.get(code)
        if not rate:
            problems.append(f"Rate {code} is missing from the rate card.")
            continue
        lines.append({"rate_code": code, "description": rate.description, "quantity": qty,
                      "unit": rate.unit, "rate": rate.rate, "amount": money(qty * rate.rate)})
    for eq_type, code in EQUIPMENT_RATE_CODES:
        n = Equipment.objects.filter(hub=hub, type=eq_type, status__in=INSTALLED_STATUSES).count()
        if not n:
            continue
        rate = rates.get(code)
        if not rate:
            problems.append(f"Rate {code} is missing from the rate card.")
            continue
        lines.append({"rate_code": code, "description": rate.description, "quantity": Decimal(n),
                      "unit": rate.unit, "rate": rate.rate, "amount": money(n * rate.rate)})

    pending = DailyLog.objects.filter(hub=hub, activity__in=BUILD_ACTIVITIES, status=LogStatus.SUBMITTED).count()
    if pending:
        problems.append(f"{pending} build log(s) on this hub are still awaiting approval.")

    subtotal = money(sum((l["amount"] for l in lines), Decimal(0)))
    retention = money(subtotal * settings.retention_percent / 100)
    net = subtotal - retention
    vat = money(net * settings.vat_percent / 100)
    return {
        "lines": lines, "subtotal": subtotal, "retention_percent": settings.retention_percent,
        "retention": retention, "net": net, "vat_percent": settings.vat_percent, "vat": vat,
        "total": net + vat, "problems": problems,
    }


@transaction.atomic
def generate_invoice(hub, user):
    status = hub_summary(hub)["status"]
    if status != HubStatus.COMMISSIONED:
        raise ValidationError({"hub": f"Only commissioned hubs without an invoice can be invoiced "
                                      f"(this hub is: {HubStatus.LABELS[status]})."})
    calc = compute_invoice(hub)
    if calc["problems"]:
        raise ValidationError({"hub": calc["problems"]})
    if not calc["lines"]:
        raise ValidationError({"hub": "Nothing to invoice: no approved build quantities or installed equipment."})
    settings = ProjectSettings.objects.select_for_update().get(pk=ProjectSettings.load().pk)
    year = timezone.localdate().year
    number = f"{settings.invoice_prefix}-{year}-{settings.next_invoice_seq:04d}"
    settings.next_invoice_seq += 1
    settings.save(update_fields=["next_invoice_seq"])
    inv = Invoice.objects.create(
        number=number, hub=hub, date=timezone.localdate(), created_by=user,
        **{k: calc[k] for k in ("subtotal", "retention_percent", "retention", "net", "vat_percent", "vat", "total")},
    )
    InvoiceLine.objects.bulk_create(
        [InvoiceLine(invoice=inv, order=i, **line) for i, line in enumerate(calc["lines"])]
    )
    return inv


TRANSITIONS = {
    "submit": (InvoiceStatus.DRAFT, InvoiceStatus.SUBMITTED),
    "approve": (InvoiceStatus.SUBMITTED, InvoiceStatus.APPROVED),
    "reject": (InvoiceStatus.SUBMITTED, InvoiceStatus.REJECTED),
    "mark_paid": (InvoiceStatus.APPROVED, InvoiceStatus.PAID),
}


@transaction.atomic
def transition(invoice, action, user, data=None):
    data = data or {}
    src, dst = TRANSITIONS[action]
    if invoice.status != src:
        raise ValidationError({"status": f"Cannot {action.replace('_', ' ')} an invoice that is "
                                         f"{invoice.get_status_display().lower()}."})
    now = timezone.now()
    if action == "submit":
        invoice.submitted_at = now
    elif action == "approve":
        invoice.approved_by, invoice.approved_at = user, now
    elif action == "reject":
        reason = (data.get("reason") or "").strip()
        if not reason:
            raise ValidationError({"reason": "Give a reason for rejecting the invoice."})
        invoice.rejection_reason = reason
    elif action == "mark_paid":
        ref = (data.get("payment_reference") or "").strip()
        if not ref:
            raise ValidationError({"payment_reference": "Enter the payment reference."})
        invoice.paid_at, invoice.payment_reference = now, ref
    invoice.status = dst
    invoice.save()
    from notifications import hooks

    hooks.safe(hooks.invoice_moved, invoice, action, user)
    return invoice
