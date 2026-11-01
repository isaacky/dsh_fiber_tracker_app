"""Create notifications and deliver their email / SMS copies.

notify() records everything inside the caller's transaction. Sending starts once that transaction
commits, in a background thread so requests stay fast. Anything that fails (or is held back by SMS
quiet hours) is picked up by `python manage.py run_notifications`, which should run every 5 minutes.
"""
import logging
import threading
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import connections, transaction
from django.db.models import F, Q
from django.utils import timezone

from .events import EVENTS
from .models import Channel, Delivery, DeliveryStatus, Notification, Preference
from .sms import SmsError, normalise_phone, send_sms

log = logging.getLogger("notifications")

MAX_ATTEMPTS = 5
STUCK_AFTER = timedelta(minutes=10)


def _parse_hhmm(s):
    h, m = (s.strip().split(":") + ["0"])[:2]
    return time(int(h), int(m))


def quiet_until(now=None):
    """If `now` is inside SMS quiet hours, the time they end; otherwise None."""
    spec = getattr(settings, "SMS_QUIET_HOURS", "")
    if not spec:
        return None
    try:
        start, end = (_parse_hhmm(x) for x in spec.split("-"))
    except ValueError:
        return None
    now = timezone.localtime(now or timezone.now())
    t = now.time()
    inside = (start <= t or t < end) if start > end else (start <= t < end)
    if not inside:
        return None
    day = now.date() if t < end else now.date() + timedelta(days=1)
    return timezone.make_aware(datetime.combine(day, end))


def wants(user, event, prefs):
    ev = EVENTS[event]
    p = prefs.get(user.id)
    return (p.email if p else ev["email"]), (p.sms if p else ev["sms"])


def notify(users, event, title, body="", link="", key="", sms=None):
    """Notify each user once (per event + key). Returns the notifications created."""
    if event not in EVENTS:
        raise ValueError(f"Unknown notification event {event}")
    ev = EVENTS[event]
    seen, targets = set(), []
    for u in users:
        if u is not None and u.is_active and u.id not in seen:
            seen.add(u.id)
            targets.append(u)
    if not targets:
        return []
    prefs = {p.user_id: p for p in Preference.objects.filter(user__in=targets, event=event)}
    already = set()
    if key:
        already = set(Notification.objects.filter(user__in=targets, event=event, key=key)
                      .values_list("user_id", flat=True))
    hold = None if ev.get("urgent") else quiet_until()
    sms_text = (sms or title)[:300]
    created = []
    for u in targets:
        if u.id in already:
            continue
        n = Notification.objects.create(user=u, event=event, title=title[:200], body=body, link=link[:200],
                                        key=key[:120], sms_text=sms_text)
        want_email, want_sms = wants(u, event, prefs)
        if want_email and u.email:
            Delivery.objects.create(notification=n, channel=Channel.EMAIL, to=u.email)
        if want_sms:
            phone = normalise_phone(u.phone)
            if phone:
                Delivery.objects.create(notification=n, channel=Channel.SMS, to=phone, not_before=hold)
            elif u.phone:
                Delivery.objects.create(notification=n, channel=Channel.SMS, to=u.phone[:200],
                                        status=DeliveryStatus.SKIPPED,
                                        last_error="Phone number not recognised — use 07XX XXX XXX or +2547…")
        created.append(n)
    if created:
        ids = [n.id for n in created]
        transaction.on_commit(lambda: kick(ids))
    return created


def kick(notification_ids):
    if getattr(settings, "NOTIFICATIONS_ASYNC", True):
        threading.Thread(target=_send_in_thread, args=(notification_ids,), daemon=True).start()
    else:
        send_deliveries(notification_ids)


def _send_in_thread(ids):
    try:
        send_deliveries(ids)
    except Exception:  # never let a background send crash anything; run_notifications retries
        log.exception("Sending notifications failed")
    finally:
        connections.close_all()


def due_deliveries(now=None):
    now = now or timezone.now()
    q = Q(status=DeliveryStatus.PENDING) & (Q(not_before__isnull=True) | Q(not_before__lte=now))
    q |= Q(status=DeliveryStatus.SENDING, updated_at__lt=now - STUCK_AFTER)
    retry = Q()
    for n in range(1, MAX_ATTEMPTS):
        retry |= Q(attempts=n, updated_at__lte=now - timedelta(minutes=5 * n))
    q |= Q(status=DeliveryStatus.FAILED) & retry
    return Delivery.objects.filter(q)


def send_deliveries(notification_ids=None, now=None):
    """Send what is due. Returns {"sent": n, "failed": n}."""
    qs = due_deliveries(now).select_related("notification")
    if notification_ids is not None:
        qs = qs.filter(notification_id__in=notification_ids)
    out = {"sent": 0, "failed": 0}
    for d in list(qs[:500]):
        # claim it, so the background thread and the scheduled command never both send it
        claimed = Delivery.objects.filter(pk=d.pk, status=d.status, attempts=d.attempts).update(
            status=DeliveryStatus.SENDING, attempts=F("attempts") + 1, updated_at=timezone.now())
        if not claimed:
            continue
        d.refresh_from_db()
        try:
            ref = _send_one(d)
        except Exception as e:  # provider/network errors are recorded and retried
            d.status, d.last_error = DeliveryStatus.FAILED, str(e)[:300]
            out["failed"] += 1
        else:
            d.status, d.sent_at, d.last_error, d.provider_ref = DeliveryStatus.SENT, timezone.now(), "", ref or ""
            out["sent"] += 1
        d.save(update_fields=["status", "sent_at", "last_error", "provider_ref", "updated_at"])
    return out


def _send_one(d):
    n = d.notification
    base = getattr(settings, "FRONTEND_URL", "").rstrip("/")
    if d.channel == Channel.EMAIL:
        lines = [n.body or n.title, ""]
        if n.link:
            lines.append(f"Open: {base}{n.link}")
        lines += ["", "—", "Fibre Build Tracker. Choose which messages you get by email or SMS: "
                  f"{base}/notifications"]
        send_mail(n.title, "\n".join(lines), settings.DEFAULT_FROM_EMAIL, [d.to], fail_silently=False)
        return "email"
    try:
        return send_sms(d.to, n.sms_text or n.title)
    except SmsError:
        raise
