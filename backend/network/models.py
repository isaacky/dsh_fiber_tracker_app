from decimal import Decimal

from django.conf import settings
from django.db import models

CORES = (96, 48, 24, 12, 2)
CORE_CHOICES = [(c, "2-core drop" if c == 2 else f"{c}-core") for c in CORES]


class RegionKind(models.TextChoices):
    ADMIN = "admin", "ICTA administrative region"
    KPLC = "kplc", "KPLC region"


class Region(models.Model):
    """A hub belongs to one ICTA administrative region and one KPLC region.

    The two groupings differ: e.g. Kasarani hub is in ICTA's "Nairobi & Central"
    region but in KPLC's "Nairobi" region.
    """

    kind = models.CharField(max_length=10, choices=RegionKind.choices, default=RegionKind.ADMIN)
    name = models.CharField(max_length=80)
    target_km = models.DecimalField(
        max_digits=10, decimal_places=1, null=True, blank=True,
        help_text="Leave blank to use the sum of design km of the region's hubs.",
    )
    target_institutions = models.PositiveIntegerField(
        null=True, blank=True, help_text="Leave blank to use the number of institutions on the region's hubs."
    )

    class Meta:
        ordering = ["kind", "name"]
        unique_together = ("kind", "name")

    def __str__(self):
        return self.name


class County(models.Model):
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "counties"

    def __str__(self):
        return self.name


class Subcontractor(models.Model):
    """Civil / installation firms and labour providers engaged by the main contractor."""

    name = models.CharField(max_length=150, unique=True)
    contact_person = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    kra_pin = models.CharField("KRA PIN", max_length=20, blank=True)
    daily_casual_rate = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("800"))
    daily_staff_rate = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("2500"))
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Hub(models.Model):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=150)
    county = models.ForeignKey(County, on_delete=models.PROTECT, related_name="hubs")
    admin_region = models.ForeignKey(
        Region, null=True, blank=True, on_delete=models.SET_NULL, related_name="admin_hubs",
        limit_choices_to={"kind": RegionKind.ADMIN}, verbose_name="ICTA administrative region",
    )
    kplc_region = models.ForeignKey(
        Region, null=True, blank=True, on_delete=models.SET_NULL, related_name="kplc_hubs",
        limit_choices_to={"kind": RegionKind.KPLC}, verbose_name="KPLC region",
    )
    subcontractor = models.ForeignKey(
        Subcontractor, null=True, blank=True, on_delete=models.SET_NULL, related_name="hubs"
    )
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="supervised_hubs"
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class HubPlan(models.Model):
    """Planned (design) kilometres for one core count on a hub."""

    hub = models.ForeignKey(Hub, on_delete=models.CASCADE, related_name="plans")
    core = models.PositiveSmallIntegerField(choices=CORE_CHOICES)
    planned_km = models.DecimalField(max_digits=10, decimal_places=3)

    class Meta:
        unique_together = ("hub", "core")
        ordering = ["-core"]


class InstitutionCategory(models.TextChoices):
    PRIMARY = "primary_school", "Primary school"
    SECONDARY = "secondary_school", "Secondary school"
    TVET = "tvet", "TVET college"
    UNIVERSITY = "university", "University"
    HOSPITAL = "hospital", "Hospital"
    HEALTH_CENTRE = "health_centre", "Health centre"
    DISPENSARY = "dispensary", "Dispensary"
    POLICE = "police", "Police station"
    HUDUMA = "huduma", "Huduma centre"
    COUNTY_OFFICE = "county_office", "County office"
    CHIEF = "chief_office", "Chief's office"
    OTHER = "other", "Other"


class Institution(models.Model):
    hub = models.ForeignKey(Hub, on_delete=models.CASCADE, related_name="institutions")
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=30, choices=InstitutionCategory.choices, default=InstitutionCategory.OTHER)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    contact_person = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    connected = models.BooleanField(default=False)
    connected_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        unique_together = ("hub", "name")

    def __str__(self):
        return self.name
