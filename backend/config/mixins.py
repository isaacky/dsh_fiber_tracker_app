import uuid

from rest_framework import serializers
from rest_framework.response import Response


def parse_client_id(value):
    """Validate a client-generated UUID (from the mobile app). Returns a UUID or None."""
    if value in (None, ""):
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError:
        raise serializers.ValidationError({"client_id": "Must be a UUID."})


class IdempotentCreateMixin:
    """POSTing the same client_id twice returns the record created the first time (HTTP 200)
    instead of creating a duplicate. The mobile app relies on this when it retries uploads."""

    def create(self, request, *args, **kwargs):
        cid = parse_client_id(request.data.get("client_id"))
        if cid:
            existing = self.get_queryset().model.objects.filter(client_id=cid).first()
            if existing is not None:
                return Response(self.get_serializer(existing).data, status=200)
        return super().create(request, *args, **kwargs)
