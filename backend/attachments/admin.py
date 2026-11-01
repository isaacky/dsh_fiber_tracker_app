from django.contrib import admin

from .models import Attachment


@admin.register(Attachment)
class AttachmentAdmin(admin.ModelAdmin):
    list_display = ("created_at", "target_type", "target_id", "kind", "caption", "uploaded_by")
    list_filter = ("target_type", "kind")
