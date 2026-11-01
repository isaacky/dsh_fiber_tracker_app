from django.conf import settings
from django.db import models
from simple_history.models import HistoricalRecords

from network.models import CORE_CHOICES


class Activity(models.TextChoices):
    TRENCHING = "trenching", "Trenching"
    DUCT_LAYING = "duct_laying", "Duct laying"
    CABLE_INSTALLATION = "cable_installation", "Cable installation (underground)"
    AERIAL_STRINGING = "aerial_stringing", "Aerial stringing"
    SPLICING = "splicing", "Splicing & termination"
    REINSTATEMENT = "reinstatement", "Reinstatement"


# Only these activities count as "fibre built" for progress and invoicing.
BUILD_ACTIVITIES = (Activity.CABLE_INSTALLATION, Activity.AERIAL_STRINGING)


class LogStatus(models.TextChoices):
    SUBMITTED = "submitted", "Awaiting approval"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class Source(models.TextChoices):
    MANUAL = "manual", "Manual"
    CSV = "csv", "CSV upload"
    SAP = "sap", "SAP"


class MaterialCategory(models.TextChoices):
    CABLE = "cable", "Fibre cable"
    DUCT = "duct", "Duct & tape"
    CIVIL = "civil", "Civil (manholes, poles)"
    CLOSURE = "closure", "Closures & splicing"
    TERMINATION = "termination", "Termination (ODF, patch cords, splitters)"
    OTHER = "other", "Other"


class Material(models.Model):
    code = models.CharField("SAP material number", max_length=40, unique=True)
    name = models.CharField(max_length=150)
    unit = models.CharField(max_length=20, help_text="m, pcs, roll …")
    category = models.CharField(max_length=20, choices=MaterialCategory.choices, default=MaterialCategory.OTHER)
    core = models.PositiveSmallIntegerField(choices=CORE_CHOICES, null=True, blank=True)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="KES")
    active = models.BooleanField(default=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MANUAL)
    cost_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.code} {self.name}"


class StockIssue(models.Model):
    """Material issued from stores (SAP goods issue) to a subcontractor / hub."""

    date = models.DateField()
    reference = models.CharField(max_length=60, help_text="SAP material document / issue voucher no.")
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="issues")
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    subcontractor = models.ForeignKey(
        "network.Subcontractor", null=True, blank=True, on_delete=models.PROTECT, related_name="stock_issues"
    )
    hub = models.ForeignKey("network.Hub", null=True, blank=True, on_delete=models.PROTECT, related_name="stock_issues")
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MANUAL)
    import_batch = models.ForeignKey(
        "integrations.ImportBatch", null=True, blank=True, on_delete=models.SET_NULL, related_name="stock_issues"
    )
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["reference", "material"], name="unique_issue_line"),
        ]


class DailyLog(models.Model):
    date = models.DateField()
    hub = models.ForeignKey("network.Hub", on_delete=models.PROTECT, related_name="logs")
    activity = models.CharField(max_length=30, choices=Activity.choices)
    core = models.PositiveSmallIntegerField(choices=CORE_CHOICES, null=True, blank=True)
    km = models.DecimalField(max_digits=8, decimal_places=3, default=0)
    casuals_skilled = models.PositiveIntegerField("Skilled casuals", default=0, help_text="e.g. splicers' helpers, climbers")
    casuals_unskilled = models.PositiveIntegerField("Unskilled casuals", default=0, help_text="General labourers")
    casuals = models.PositiveIntegerField(default=0, editable=False, help_text="Total casuals (skilled + unskilled), kept for totals")
    staff = models.PositiveIntegerField(default=0, help_text="Subcontractor staff on site")
    notes = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    status = models.CharField(max_length=10, choices=LogStatus.choices, default=LogStatus.SUBMITTED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="logs_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs_reviewed"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=255, blank=True)
    client_id = models.UUIDField(null=True, blank=True, unique=True, help_text="Set by the mobile app; makes retries safe")
    history = HistoricalRecords()

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["hub", "date"]), models.Index(fields=["date"])]

    def save(self, *args, **kwargs):
        # Older callers send only a total: treat it as unskilled.
        if self._state.adding and not self.casuals_skilled and not self.casuals_unskilled and self.casuals:
            self.casuals_unskilled = self.casuals
        self.casuals = (self.casuals_skilled or 0) + (self.casuals_unskilled or 0)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.date} {self.hub_id} {self.activity} {self.km} km"


class LogMaterial(models.Model):
    log = models.ForeignKey(DailyLog, on_delete=models.CASCADE, related_name="materials")
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="consumption")
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True, help_text="Snapshot of material cost when logged"
    )

    def save(self, *args, **kwargs):
        if self.unit_cost is None:
            self.unit_cost = self.material.unit_cost
        super().save(*args, **kwargs)


class EquipmentType(models.TextChoices):
    OLT = "olt", "OLT"
    ONU = "onu", "ONU"
    WAC = "wac", "WAC"
    AP = "ap", "Access point"
    SWITCH = "switch", "Switch"
    ODF = "odf", "ODF"
    UPS = "ups", "UPS"


class EquipmentStatus(models.TextChoices):
    IN_STORE = "in_store", "In store"
    INSTALLED = "installed", "Installed"
    CONFIGURED = "configured", "Configured"
    ONLINE = "online", "Online"
    FAULTY = "faulty", "Faulty"
    RMA = "rma", "Returned to vendor (RMA)"


INSTALLED_STATUSES = (EquipmentStatus.INSTALLED, EquipmentStatus.CONFIGURED, EquipmentStatus.ONLINE)


class Equipment(models.Model):
    type = models.CharField(max_length=10, choices=EquipmentType.choices)
    model = models.CharField(max_length=120)
    serial = models.CharField(max_length=80, unique=True)
    serial_key = models.CharField(max_length=80, db_index=True, editable=False, default="",
                                  help_text="Serial in comparable form (see fieldwork/serials.py)")
    hub = models.ForeignKey("network.Hub", on_delete=models.PROTECT, related_name="equipment")
    institution = models.ForeignKey(
        "network.Institution", null=True, blank=True, on_delete=models.SET_NULL, related_name="equipment"
    )
    status = models.CharField(max_length=12, choices=EquipmentStatus.choices, default=EquipmentStatus.IN_STORE)
    installed_on = models.DateField(null=True, blank=True)
    installed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                   help_text="Where it was installed (phone GPS)")
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["hub", "type", "serial"]
        verbose_name_plural = "equipment"

    def save(self, *args, **kwargs):
        from .serials import clean_serial, serial_key

        self.serial = clean_serial(self.serial)
        self.serial_key = serial_key(self.serial)
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = list(set(kwargs["update_fields"]) | {"serial", "serial_key"})
        super().save(*args, **kwargs)

    @classmethod
    def find_serial(cls, raw):
        """The unit with this serial, however it was scanned or typed (None if unknown)."""
        from .serials import serial_key

        key = serial_key(raw)
        return cls.objects.filter(serial_key=key).first() if key else None

    def __str__(self):
        return f"{self.get_type_display()} {self.serial}"
