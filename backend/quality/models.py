from django.conf import settings
from django.db import models


class InspectionKind(models.TextChoices):
    PRE_COMMISSIONING = "pre_commissioning", "Pre-commissioning"
    COMMISSIONING = "commissioning", "Commissioning"
    PREVENTIVE = "preventive", "Preventive maintenance"


class ChecklistTemplate(models.Model):
    kind = models.CharField(max_length=20, choices=InspectionKind.choices)
    name = models.CharField(max_length=120)
    version = models.PositiveSmallIntegerField(default=1)
    active = models.BooleanField(default=True, help_text="Only one active template per kind is used for new inspections.")

    class Meta:
        ordering = ["kind", "-version"]

    def __str__(self):
        return f"{self.name} v{self.version}"


class ChecklistItem(models.Model):
    template = models.ForeignKey(ChecklistTemplate, on_delete=models.CASCADE, related_name="items")
    order = models.PositiveSmallIntegerField(default=0)
    section = models.CharField(max_length=80, blank=True)
    text = models.CharField(max_length=300)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.text


class Outcome(models.TextChoices):
    PASSED = "passed", "Passed"
    FAILED = "failed", "Failed"


class Inspection(models.Model):
    """Inspections are append-only: a failed hub is re-inspected with a new record."""

    hub = models.ForeignKey("network.Hub", on_delete=models.PROTECT, related_name="inspections")
    kind = models.CharField(max_length=20, choices=InspectionKind.choices)
    template = models.ForeignKey(ChecklistTemplate, on_delete=models.PROTECT, related_name="inspections")
    date = models.DateField()
    inspector = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="inspections")
    inspector_name = models.CharField(max_length=120, blank=True)
    client_representative = models.CharField("ICTA representative", max_length=120, blank=True)
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    client_id = models.UUIDField(null=True, blank=True, unique=True, help_text="Set by the mobile app; makes retries safe")
    build_summary = models.JSONField(default=dict, blank=True,
                                     help_text="Design / built / approved km per core at the time of the inspection")

    class Meta:
        ordering = ["-date", "-id"]


class Result(models.TextChoices):
    PASS = "pass", "Pass"
    FAIL = "fail", "Fail"
    NA = "na", "N/A"


class InspectionResult(models.Model):
    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name="results")
    item = models.ForeignKey(ChecklistItem, on_delete=models.PROTECT)
    result = models.CharField(max_length=4, choices=Result.choices)
    remark = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["item__order"]


class InspectionEquipmentCheck(models.Model):
    """One installed unit checked during pre-commissioning. Type, model, serial and place are copied in,
    so the record stays as inspected even if the unit is later swapped."""

    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name="equipment_checks")
    equipment = models.ForeignKey("fieldwork.Equipment", null=True, on_delete=models.SET_NULL, related_name="+")
    institution = models.ForeignKey("network.Institution", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    institution_name = models.CharField(max_length=200, blank=True, help_text="Empty = at the hub site")
    equipment_type = models.CharField(max_length=10)
    model = models.CharField(max_length=120, blank=True)
    serial = models.CharField(max_length=80)
    installed = models.BooleanField(default=False)
    powered = models.BooleanField(default=False)
    configured = models.BooleanField(default=False)
    tested = models.BooleanField(default=False)
    remark = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["institution_name", "equipment_type", "serial"]

    @property
    def ok(self):
        return self.installed and self.powered and self.configured and self.tested
