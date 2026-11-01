from decimal import Decimal

from django.conf import settings
from django.db import models
from simple_history.models import HistoricalRecords


class ProjectSettings(models.Model):
    """Singleton (pk=1) with programme targets and invoicing parameters."""

    programme_km = models.DecimalField(max_digits=10, decimal_places=1, default=Decimal("10000"))
    programme_institutions = models.PositiveIntegerField(default=5447)
    vat_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("16"))
    retention_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("10"))
    invoice_prefix = models.CharField(max_length=20, default="ICTA-NFB")
    next_invoice_seq = models.PositiveIntegerField(default=1)
    client_name = models.CharField(max_length=150, default="ICT Authority")
    contractor_name = models.CharField(max_length=150, default="Main Contractor Ltd")
    contractor_address = models.TextField(blank=True)
    contractor_kra_pin = models.CharField(max_length=20, blank=True)
    contractor_phone = models.CharField(max_length=40, blank=True)
    contractor_email = models.EmailField(blank=True)
    logo = models.FileField(upload_to="branding/", blank=True, help_text="PNG or JPEG, printed on invoices and certificates")
    client_address = models.TextField(blank=True, default="Telposta Towers, Kenyatta Avenue\nP.O. Box 27150-00100, Nairobi")
    client_kra_pin = models.CharField(max_length=20, blank=True)
    programme_name = models.CharField(max_length=200, default="National Optic Fibre Backbone — last-mile connectivity")
    payment_terms_days = models.PositiveSmallIntegerField(default=30, help_text="0 = no due date on invoices")
    bank_name = models.CharField(max_length=100, blank=True)
    bank_branch = models.CharField(max_length=100, blank=True)
    bank_account_name = models.CharField(max_length=150, blank=True)
    bank_account_number = models.CharField(max_length=40, blank=True)
    bank_swift = models.CharField("SWIFT / bank code", max_length=20, blank=True)

    class Meta:
        verbose_name_plural = "project settings"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Project settings"


class RateItem(models.Model):
    """Contract rate card (BoQ). Codes: CORE_96 … CORE_2 per km; EQ_OLT, EQ_ONU, EQ_WAC, EQ_AP per unit."""

    code = models.CharField(max_length=30, unique=True)
    description = models.CharField(max_length=200)
    unit = models.CharField(max_length=20)
    rate = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.rate}"


class InvoiceStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted to ICTA"
    APPROVED = "approved", "Approved by ICTA"
    REJECTED = "rejected", "Rejected"
    PAID = "paid", "Paid"


class Invoice(models.Model):
    number = models.CharField(max_length=40, unique=True)
    hub = models.ForeignKey("network.Hub", on_delete=models.PROTECT, related_name="invoices")
    date = models.DateField()
    status = models.CharField(max_length=10, choices=InvoiceStatus.choices, default=InvoiceStatus.DRAFT)
    subtotal = models.DecimalField(max_digits=16, decimal_places=2)
    retention_percent = models.DecimalField(max_digits=5, decimal_places=2)
    retention = models.DecimalField(max_digits=16, decimal_places=2)
    net = models.DecimalField(max_digits=16, decimal_places=2)
    vat_percent = models.DecimalField(max_digits=5, decimal_places=2)
    vat = models.DecimalField(max_digits=16, decimal_places=2)
    total = models.DecimalField(max_digits=16, decimal_places=2)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_reference = models.CharField(max_length=80, blank=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return self.number


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    order = models.PositiveSmallIntegerField(default=0)
    rate_code = models.CharField(max_length=30)
    description = models.CharField(max_length=200)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.CharField(max_length=20)
    rate = models.DecimalField(max_digits=14, decimal_places=2)
    amount = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        ordering = ["order"]
