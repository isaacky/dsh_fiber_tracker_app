from rest_framework import serializers

from .models import Invoice, InvoiceLine, ProjectSettings, RateItem


class ProjectSettingsSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()

    class Meta:
        model = ProjectSettings
        exclude = ("id", "logo")
        read_only_fields = ("next_invoice_seq",)

    def get_logo_url(self, obj):
        if not obj.logo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.logo.url) if request else obj.logo.url


class RateItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = RateItem
        fields = ("id", "code", "description", "unit", "rate")


class InvoiceLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceLine
        fields = ("rate_code", "description", "quantity", "unit", "rate", "amount")


class InvoiceSerializer(serializers.ModelSerializer):
    lines = InvoiceLineSerializer(many=True, read_only=True)
    hub_code = serializers.CharField(source="hub.code", read_only=True)
    hub_name = serializers.CharField(source="hub.name", read_only=True)
    county = serializers.CharField(source="hub.county.name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    approved_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = (
            "id", "number", "hub", "hub_code", "hub_name", "county", "date", "status", "status_label",
            "subtotal", "retention_percent", "retention", "net", "vat_percent", "vat", "total", "lines",
            "created_at", "submitted_at", "approved_by_name", "approved_at", "rejection_reason",
            "paid_at", "payment_reference",
        )
        read_only_fields = fields

    def get_approved_by_name(self, obj):
        return str(obj.approved_by) if obj.approved_by_id else None
