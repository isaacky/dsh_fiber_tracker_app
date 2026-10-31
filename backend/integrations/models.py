from django.conf import settings
from django.db import models


class ImportKind(models.TextChoices):
    MATERIALS = "materials", "Material master & costs"
    STOCK_ISSUES = "stock_issues", "Stock issues (goods issues)"
    HUBS = "hubs", "Hubs & planned km"
    INSTITUTIONS = "institutions", "Institutions"


class ImportBatch(models.Model):
    kind = models.CharField(max_length=20, choices=ImportKind.choices)
    source = models.CharField(max_length=10, default="csv")  # csv | sap
    file_name = models.CharField(max_length=255, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    dry_run = models.BooleanField(default=False)
    rows_total = models.PositiveIntegerField(default=0)
    rows_created = models.PositiveIntegerField(default=0)
    rows_updated = models.PositiveIntegerField(default=0)
    rows_failed = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "import batches"
