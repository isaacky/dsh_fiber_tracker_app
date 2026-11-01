from django.conf import settings
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .dispatch import notify, send_deliveries, wants
from .events import EVENTS, events_for_role
from .models import Notification, Preference
from .sms import normalise_phone


class NotificationSerializer(serializers.ModelSerializer):
    event_label = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ("id", "event", "event_label", "title", "body", "link", "created_at", "read_at")

    def get_event_label(self, obj):
        return EVENTS.get(obj.event, {}).get("label", obj.event)


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The signed-in user's own notifications and notification settings."""

    serializer_class = NotificationSerializer
    read_roles = "*"
    action_roles = {"read": "*", "read_all": "*", "preferences": "*", "test": "*"}

    def get_queryset(self):
        qs = Notification.objects.filter(user=self.request.user)
        if self.request.query_params.get("unread") in ("1", "true"):
            qs = qs.filter(read_at__isnull=True)
        return qs

    @action(detail=False)
    def unread_count(self, request):
        return Response({"unread": Notification.objects.filter(user=request.user, read_at__isnull=True).count()})

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        n = Notification.objects.filter(user=request.user, pk=pk).first()
        if n and not n.read_at:
            n.read_at = timezone.now()
            n.save(update_fields=["read_at"])
        return Response({"ok": True})

    @action(detail=False, methods=["post"])
    def read_all(self, request):
        n = Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
        return Response({"marked": n})

    def _prefs_payload(self, user):
        prefs = {p.event: p for p in Preference.objects.filter(user=user)}
        rows = []
        for code, ev in events_for_role(user.effective_role):
            email, sms = wants(user, code, {user.id: prefs[code]} if code in prefs else {})
            rows.append({"event": code, "label": ev["label"], "email": email, "sms": sms,
                         "urgent": bool(ev.get("urgent"))})
        return {"email": user.email, "phone": user.phone, "phone_ok": bool(normalise_phone(user.phone)),
                "sms_backend": getattr(settings, "SMS_BACKEND", "console"),
                "quiet_hours": getattr(settings, "SMS_QUIET_HOURS", ""), "events": rows}

    @action(detail=False, methods=["get", "put"])
    def preferences(self, request):
        user = request.user
        if request.method == "PUT":
            d = request.data
            changed = []
            if "email" in d:
                user.email = serializers.EmailField(allow_blank=True).run_validation(d["email"] or "")
                changed.append("email")
            if "phone" in d:
                raw = (d["phone"] or "").strip()
                if raw and not normalise_phone(raw):
                    raise ValidationError({"phone": "Use a Kenyan mobile number like 0712 345 678, or +<country code>…"})
                user.phone = normalise_phone(raw) or ""
                changed.append("phone")
            if changed:
                user.save(update_fields=changed)
            allowed = {code for code, _ in events_for_role(user.effective_role)}
            for row in d.get("events") or []:
                if row.get("event") in allowed:
                    Preference.objects.update_or_create(user=user, event=row["event"], defaults={
                        "email": bool(row.get("email")), "sms": bool(row.get("sms"))})
        return Response(self._prefs_payload(user))

    @action(detail=False, methods=["post"])
    def test(self, request):
        """Send a test message to yourself on every channel and report what happened."""
        u = request.user
        created = notify([u], "test", "Test message from Fibre Build Tracker",
                         body="If you can read this, notifications reach you. No action needed.",
                         link="/notifications", sms="Test SMS from Fibre Build Tracker. No action needed.")
        ids = [n.id for n in created]
        send_deliveries(ids)
        out = []
        for n in Notification.objects.filter(id__in=ids).prefetch_related("deliveries"):
            for dl in n.deliveries.all():
                out.append({"channel": dl.channel, "to": dl.to, "status": dl.status, "error": dl.last_error})
        if not u.email:
            out.append({"channel": "email", "to": "", "status": "skipped", "error": "You have no email address."})
        if not u.phone:
            out.append({"channel": "sms", "to": "", "status": "skipped", "error": "You have no phone number."})
        return Response({"deliveries": out})
