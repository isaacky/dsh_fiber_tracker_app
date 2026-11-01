import uuid
from pathlib import Path

from django.conf import settings
from django.db import models


class TargetType(models.TextChoices):
    DAILY_LOG = "daily_log", "Daily build log"
    INSPECTION = "inspection", "Inspection"
    TICKET = "ticket", "Maintenance ticket"
    VISIT = "visit", "Preventive maintenance visit"
    EQUIPMENT = "equipment", "Equipment (label / installation photo)"


class AttachmentKind(models.TextChoices):
    PHOTO = "photo", "Photo"
    SIGNATURE = "signature", "Signature"


def upload_path(instance, filename):
    ext = (Path(filename).suffix or ".jpg").lower()[:6]
    return f"attachments/{instance.target_type}/{uuid.uuid4().hex}{ext}"


class Attachment(models.Model):
    """A photo (file) or a signature (pen strokes) attached to a log, inspection, ticket or visit."""

    target_type = models.CharField(max_length=20, choices=TargetType.choices)
    target_id = models.PositiveBigIntegerField()
    kind = models.CharField(max_length=10, choices=AttachmentKind.choices, default=AttachmentKind.PHOTO)
    file = models.FileField(upload_to=upload_path, blank=True)
    strokes = models.JSONField(null=True, blank=True, help_text="Signature: list of strokes, each a list of [x, y]")
    signer_name = models.CharField(max_length=120, blank=True)
    signer_role = models.CharField(max_length=120, blank=True)
    caption = models.CharField(max_length=200, blank=True)
    checklist_item = models.ForeignKey(
        "quality.ChecklistItem", null=True, blank=True, on_delete=models.SET_NULL, related_name="attachments"
    )
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    taken_at = models.DateTimeField(null=True, blank=True)
    client_id = models.UUIDField(null=True, blank=True, unique=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [models.Index(fields=["target_type", "target_id"])]
