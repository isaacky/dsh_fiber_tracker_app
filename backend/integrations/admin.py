from django.contrib import admin

from .models import ImportBatch


@admin.register(ImportBatch)
class ImportBatchAdmin(admin.ModelAdmin):
    list_display = ("created_at", "kind", "source", "file_name", "rows_total", "rows_failed", "dry_run")
    list_filter = ("kind", "source", "dry_run")
