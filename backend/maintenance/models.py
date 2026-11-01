"""Maintenance of commissioned hubs and equipment (internal; tickets raised by our NOC/helpdesk).

Corrective:  Ticket -> assigned -> en route -> on site -> service restored -> closed
             with response/restoration targets (SLA) by priority, a timeline of events,
             materials used and equipment swaps (by serial number).
Preventive:  MaintenancePlan (checklist + frequency) -> MaintenanceVisit per hub, completed in the field.
"""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords


class Priority(models.TextChoices):
    P1 = "p1", "P1 – Critical (hub or backbone down)"
    P2 = "p2", "P2 – High (several institutions down)"
    P3 = "p3", "P3 – Medium (one institution down)"
    P4 = "p4", "P4 – Low (degraded / not service affecting)"


class Category(models.TextChoices):
    FIBRE_CUT = "fibre_cut", "Fibre cut / damage"
    EQUIPMENT = "equipment", "Equipment fault"
    POWER = "power", "Power / UPS"
    CONFIG = "config", "Configuration / logical"
    VANDALISM = "vandalism", "Theft / vandalism"
    OTHER = "other", "Other"


class RootCause(models.TextChoices):
    THIRD_PARTY = "third_party", "Third-party works (roads, water, other utilities)"
    VANDALISM = "vandalism", "Theft / vandalism"
    EQUIPMENT_FAILURE = "equipment_failure", "Equipment failure"
    POWER_OUTAGE = "power_outage", "Power outage"
    CONFIGURATION = "configuration", "Configuration error"
    WEATHER = "weather", "Weather / natural causes"
    WORKMANSHIP = "workmanship", "Installation workmanship"
    CUSTOMER_SIDE = "customer_side", "Institution side (internal LAN, power)"
    UNKNOWN = "unknown", "Not determined"


class Source(models.TextChoices):
    MONITORING = "monitoring", "NOC monitoring"
    PHONE = "phone", "Phone call"
    EMAIL = "email", "Email"
    FIELD = "field", "Found in the field"
    PREVENTIVE = "preventive", "Preventive visit"
    OTHER = "other", "Other"


class TicketStatus(models.TextChoices):
    OPEN = "open", "Open (not assigned)"
    ASSIGNED = "assigned", "Assigned"
    EN_ROUTE = "en_route", "Technician en route"
    ON_SITE = "on_site", "On site"
    RESOLVED = "resolved", "Service restored"
    CLOSED = "closed", "Closed"
    CANCELLED = "cancelled", "Cancelled"


ACTIVE_STATUSES = (TicketStatus.OPEN, TicketStatus.ASSIGNED, TicketStatus.EN_ROUTE, TicketStatus.ON_SITE)


class SlaPolicy(models.Model):
    """Response = time from report to technician on site. Restoration = time from report to service restored."""

    priority = models.CharField(max_length=2, choices=Priority.choices, unique=True)
    response_minutes = models.PositiveIntegerField()
    restore_minutes = models.PositiveIntegerField()
    notes = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["priority"]
        verbose_name = "SLA policy"
        verbose_name_plural = "SLA policies"

    def __str__(self):
        return f"{self.get_priority_display()}: respond {self.response_minutes} min, restore {self.restore_minutes} min"


class Ticket(models.Model):
    number = models.CharField(max_length=30, unique=True, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    priority = models.CharField(max_length=2, choices=Priority.choices, default=Priority.P3)
    status = models.CharField(max_length=12, choices=TicketStatus.choices, default=TicketStatus.OPEN)
    source = models.CharField(max_length=12, choices=Source.choices, default=Source.MONITORING)
    hub = models.ForeignKey("network.Hub", on_delete=models.PROTECT, related_name="tickets")
    institution = models.ForeignKey("network.Institution", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="tickets")
    equipment = models.ForeignKey("fieldwork.Equipment", null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="tickets")
    reported_by_name = models.CharField("Reported by (caller)", max_length=120, blank=True)
    reported_at = models.DateTimeField(default=timezone.now)
    response_due = models.DateTimeField(null=True, blank=True)
    restore_due = models.DateTimeField(null=True, blank=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="maintenance_tickets")
    assigned_at = models.DateTimeField(null=True, blank=True)
    en_route_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    root_cause = models.CharField(max_length=20, choices=RootCause.choices, blank=True)
    resolution = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    client_id = models.UUIDField(null=True, blank=True, unique=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["-reported_at", "-id"]
        indexes = [models.Index(fields=["status", "priority"]), models.Index(fields=["hub", "reported_at"])]

    def __str__(self):
        return f"{self.number} {self.title}"

    def apply_sla(self):
        policy = SlaPolicy.objects.filter(priority=self.priority).first()
        if policy:
            self.response_due = self.reported_at + timedelta(minutes=policy.response_minutes)
            self.restore_due = self.reported_at + timedelta(minutes=policy.restore_minutes)

    @property
    def response_breached(self):
        if not self.response_due:
            return False
        return (self.arrived_at or self.resolved_at or timezone.now()) > self.response_due

    @property
    def restore_breached(self):
        if not self.restore_due:
            return False
        return (self.resolved_at or timezone.now()) > self.restore_due

    @property
    def minutes_to_respond(self):
        end = self.arrived_at or self.resolved_at
        return round((end - self.reported_at).total_seconds() / 60) if end else None

    @property
    def minutes_to_restore(self):
        return round((self.resolved_at - self.reported_at).total_seconds() / 60) if self.resolved_at else None


class TicketEvent(models.Model):
    """Timeline entry: status changes, assignments and notes (with where/when it happened)."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="events")
    at = models.DateTimeField(default=timezone.now)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=12, choices=TicketStatus.choices, blank=True)
    note = models.TextField(blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    client_id = models.UUIDField(null=True, blank=True, unique=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]


class TicketMaterial(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="materials")
    material = models.ForeignKey("fieldwork.Material", on_delete=models.PROTECT, related_name="+")
    quantity = models.DecimalField(max_digits=14, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    added_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    client_id = models.UUIDField(null=True, blank=True, unique=True)

    def save(self, *args, **kwargs):
        if self.unit_cost is None:
            self.unit_cost = self.material.unit_cost
        super().save(*args, **kwargs)


class EquipmentSwap(models.Model):
    """A faulty unit replaced by another (from store or new). The removed unit becomes 'faulty'."""

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="swaps")
    removed = models.ForeignKey("fieldwork.Equipment", on_delete=models.PROTECT, related_name="+")
    installed = models.ForeignKey("fieldwork.Equipment", on_delete=models.PROTECT, related_name="+")
    at = models.DateTimeField(default=timezone.now)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    notes = models.CharField(max_length=255, blank=True)
    client_id = models.UUIDField(null=True, blank=True, unique=True)


class MaintenancePlan(models.Model):
    """A recurring preventive task, e.g. 'Quarterly hub site visit' every 90 days with its checklist."""

    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    checklist = models.ForeignKey("quality.ChecklistTemplate", on_delete=models.PROTECT, related_name="plans",
                                  limit_choices_to={"kind": "preventive"})
    frequency_days = models.PositiveIntegerField(default=90)
    admin_region = models.ForeignKey("network.Region", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+", help_text="Leave blank for all commissioned hubs.")
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class VisitStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    DONE = "done", "Done"
    CANCELLED = "cancelled", "Cancelled"


class MaintenanceVisit(models.Model):
    plan = models.ForeignKey(MaintenancePlan, on_delete=models.PROTECT, related_name="visits")
    hub = models.ForeignKey("network.Hub", on_delete=models.PROTECT, related_name="maintenance_visits")
    due_date = models.DateField()
    status = models.CharField(max_length=10, choices=VisitStatus.choices, default=VisitStatus.SCHEDULED)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="maintenance_visits")
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    outcome = models.CharField(max_length=10, blank=True, choices=[("passed", "All OK"), ("issues", "Issues found")])
    remarks = models.TextField(blank=True)
    follow_up = models.ForeignKey(Ticket, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        ordering = ["due_date", "id"]
        unique_together = ("plan", "hub", "due_date")

    @property
    def overdue(self):
        return self.status == VisitStatus.SCHEDULED and self.due_date < timezone.localdate()


class VisitResult(models.Model):
    visit = models.ForeignKey(MaintenanceVisit, on_delete=models.CASCADE, related_name="results")
    item = models.ForeignKey("quality.ChecklistItem", on_delete=models.PROTECT, related_name="+")
    result = models.CharField(max_length=4, choices=[("pass", "Pass"), ("fail", "Fail"), ("na", "N/A")])
    remark = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["item__order"]
