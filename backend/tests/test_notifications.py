"""Notifications: who is told what, by which channel, and that sending is safe to retry."""
from datetime import datetime, timedelta

import pytest
from django.core import mail
from django.utils import timezone

from fieldwork.models import DailyLog
from maintenance import services as maint
from notifications.dispatch import notify, quiet_until, send_deliveries
from notifications.hooks import check_sla, logs_pending_digest
from notifications.models import Delivery, Notification
from notifications.sms import normalise_phone
from tests.test_core_rules import TODAY, answer_all, base, build, client  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _sync(settings):
    settings.NOTIFICATIONS_ASYNC = False
    settings.SMS_BACKEND = "console"
    settings.SMS_QUIET_HOURS = ""
    settings.FRONTEND_URL = "https://fibre.example"


def _people(users, **phones):
    for role, u in users.items():
        u.email = f"{role}@example.com"
        u.phone = phones.get(role, "")
        u.save()


def test_phone_numbers():
    assert normalise_phone("0712 345 678") == "+254712345678"
    assert normalise_phone("254112345678") == "+254112345678"
    assert normalise_phone("+254-712-345-678") == "+254712345678"
    assert normalise_phone("+256772123456") == "+256772123456"
    assert normalise_phone("12345") is None
    assert normalise_phone("") is None


def test_rejected_log_tells_its_author_by_email_and_sms(base):
    users = base["users"]
    _people(users, subcontractor="0712345678")
    r = client(users["subcontractor"]).post("/api/logs/", {
        "date": str(TODAY()), "hub": base["hub"].id, "activity": "cable_installation", "core": 48, "km": "1.0"},
        format="json")
    assert r.status_code == 201
    assert client(users["pm"]).post(f"/api/logs/{r.data['id']}/reject/", {"note": "km too high"},
                                            format="json").status_code == 200
    n = Notification.objects.get(user=users["subcontractor"], event="log_rejected")
    assert "km too high" in n.body
    assert {d.channel for d in n.deliveries.all()} == {"email", "sms"}
    assert send_deliveries() == {"sent": 2, "failed": 0}
    assert len(mail.outbox) == 1 and "km too high" in mail.outbox[0].body
    assert "https://fibre.example/logs" in mail.outbox[0].body
    assert send_deliveries() == {"sent": 0, "failed": 0}  # nothing sent twice


def test_hub_milestones_and_inspection_results(base):
    hub, users = base["hub"], base["users"]
    _people(users)
    c = client(users["subcontractor"])
    for core, km in ((48, "10"), (2, "1")):
        assert c.post("/api/logs/", {"date": str(TODAY()), "hub": hub.id, "activity": "cable_installation",
                                     "core": core, "km": km}, format="json").status_code == 201
    assert not Notification.objects.filter(event="hub_ready_precommissioning").exists()  # 1 of 2 km for drop
    c.post("/api/logs/", {"date": str(TODAY()), "hub": hub.id, "activity": "cable_installation", "core": 2,
                          "km": "1"}, format="json")
    ready = Notification.objects.filter(event="hub_ready_precommissioning")
    assert set(ready.values_list("user__role", flat=True)) == {"inspector", "pm"}
    # another log on a built hub doesn't repeat it
    c.post("/api/logs/", {"date": str(TODAY()), "hub": hub.id, "activity": "cable_installation", "core": 2,
                          "km": "0.1"}, format="json")
    assert ready.count() == 2

    insp = client(users["inspector"])
    p = {"hub": hub.id, "kind": "pre_commissioning", "date": str(TODAY())}
    insp.post("/api/inspections/", {**p, "results": answer_all("pre_commissioning", fail=True)}, format="json")
    failed = Notification.objects.filter(event="inspection_failed")
    assert set(failed.values_list("user__role", flat=True)) == {"subcontractor", "pm"}
    assert "bad splice" in failed.first().body
    insp.post("/api/inspections/", {**p, "results": answer_all("pre_commissioning")}, format="json")
    assert Notification.objects.filter(event="hub_ready_commissioning", user=users["inspector"]).exists()
    insp.post("/api/inspections/", {**p, "kind": "commissioning", "results": answer_all("commissioning")},
              format="json")
    assert Notification.objects.filter(event="hub_ready_invoice", user=users["finance"]).exists()


def test_invoice_workflow_notifications(base):
    from fieldwork.models import Equipment

    hub, users = base["hub"], base["users"]
    _people(users, finance="0722000000")
    build(hub, 48, 10)
    build(hub, 2, 2)
    insp = client(users["inspector"])
    p = {"hub": hub.id, "kind": "pre_commissioning", "date": str(TODAY())}
    insp.post("/api/inspections/", {**p, "results": answer_all("pre_commissioning")}, format="json")
    insp.post("/api/inspections/", {**p, "kind": "commissioning", "results": answer_all("commissioning")}, format="json")
    Equipment.objects.create(type="olt", model="x", serial="OLT9", hub=hub, status="online")
    fin = client(users["finance"])
    inv = fin.post("/api/invoices/generate/", {"hub": hub.id}, format="json").data
    fin.post(f"/api/invoices/{inv['id']}/submit/")
    assert Notification.objects.filter(event="invoice_submitted", user=users["icta"]).exists()
    client(users["icta"]).post(f"/api/invoices/{inv['id']}/reject/", {"reason": "wrong rate"}, format="json")
    rej = Notification.objects.get(event="invoice_rejected", user=users["finance"])
    assert "wrong rate" in rej.body
    assert rej.deliveries.filter(channel="sms", to="+254722000000").exists()


def test_preferences_and_api(base):
    users = base["users"]
    _people(users)
    c = client(users["subcontractor"])
    prefs = c.get("/api/notifications/preferences/").data
    codes = {e["event"] for e in prefs["events"]}
    assert "log_rejected" in codes and "invoice_submitted" not in codes  # only events for their role
    r = c.put("/api/notifications/preferences/", {"phone": "0700 111 222", "events": [
        {"event": "log_rejected", "email": False, "sms": True},
        {"event": "invoice_paid", "email": True, "sms": True}]}, format="json")  # not theirs: ignored
    assert r.status_code == 200 and r.data["phone"] == "+254700111222"
    assert c.put("/api/notifications/preferences/", {"phone": "123"}, format="json").status_code == 400
    users["subcontractor"].refresh_from_db()
    n = notify([users["subcontractor"]], "log_rejected", "Rejected")[0]
    assert [d.channel for d in n.deliveries.all()] == ["sms"]  # email switched off

    assert c.get("/api/notifications/unread_count/").data["unread"] == 1
    lst = c.get("/api/notifications/").data
    assert lst["results"][0]["title"] == "Rejected"
    c.post(f"/api/notifications/{n.id}/read/")
    assert c.get("/api/notifications/unread_count/").data["unread"] == 0
    # nobody can read someone else's
    assert client(users["pm"]).get("/api/notifications/").data["count"] == 0

    t = c.post("/api/notifications/test/").data["deliveries"]
    assert {(d["channel"], d["status"]) for d in t} == {("email", "sent"), ("sms", "sent")}


def test_same_event_is_not_sent_twice(base):
    u = base["users"]["pm"]
    notify([u, u], "invoice_paid", "Paid", key="inv:1")
    notify([u], "invoice_paid", "Paid", key="inv:1")
    assert Notification.objects.filter(user=u, event="invoice_paid").count() == 1


def test_quiet_hours_hold_non_urgent_sms(base, settings):
    settings.SMS_QUIET_HOURS = "21:00-06:30"
    late = timezone.make_aware(datetime(2026, 11, 2, 22, 15))
    until = quiet_until(late)
    assert timezone.localtime(until).strftime("%Y-%m-%d %H:%M") == "2026-11-03 06:30"
    assert quiet_until(timezone.make_aware(datetime(2026, 11, 2, 12, 0))) is None
    assert timezone.localtime(quiet_until(timezone.make_aware(datetime(2026, 11, 3, 5, 0)))).hour == 6


def test_africastalking_and_retries(base, settings, monkeypatch):
    settings.SMS_BACKEND = "africastalking"
    settings.AT_USERNAME, settings.AT_API_KEY, settings.AT_SENDER_ID, settings.AT_SANDBOX = "sandbox", "k", "", True
    u = base["users"]["finance"]
    u.phone, u.email = "0711000000", ""
    u.save()
    calls = []

    class Resp:
        def __init__(self, ok):
            self.status_code, self.ok = 201, ok
            self.text = "x"

        def json(self):
            st = "Success" if self.ok else "InsufficientBalance"
            return {"SMSMessageData": {"Recipients": [{"status": st, "statusCode": 101 if self.ok else 405,
                                                       "messageId": "ATX1"}]}}

    def fake_post(url, data, timeout, headers):
        calls.append((url, data, headers))
        return Resp(len(calls) > 1)

    monkeypatch.setattr("notifications.sms.requests.post", fake_post)
    notify([u], "invoice_approved", "Approved", sms="Invoice approved")
    assert send_deliveries() == {"sent": 0, "failed": 1}
    d = Delivery.objects.get()
    assert d.status == "failed" and "InsufficientBalance" in d.last_error
    assert calls[0][0].startswith("https://api.sandbox.africastalking.com")
    assert calls[0][1] == {"username": "sandbox", "to": "+254711000000", "message": "Invoice approved"}
    assert calls[0][2]["apiKey"] == "k"
    assert send_deliveries() == {"sent": 0, "failed": 0}  # waits before retrying
    assert send_deliveries(now=timezone.now() + timedelta(minutes=6)) == {"sent": 1, "failed": 0}
    d.refresh_from_db()
    assert d.status == "sent" and d.provider_ref == "ATX1" and d.attempts == 2


def test_tickets_sla_and_digest(base):
    users = base["users"]
    _people(users, technician="0733000000")
    noc = users["noc"]
    t = maint.create_ticket(noc, title="Fibre cut", priority="P1", hub=base["hub"], assigned_to=users["technician"])
    assert Notification.objects.filter(event="ticket_urgent", user=noc).exists()
    job = Notification.objects.get(event="ticket_assigned", user=users["technician"])
    assert job.deliveries.filter(channel="sms").exists()
    # push the targets into the past
    t.reported_at = timezone.now() - timedelta(hours=12)
    t.response_due = timezone.now() - timedelta(hours=8)
    t.restore_due = timezone.now() - timedelta(hours=1)
    t.save()
    assert check_sla() > 0
    first = Notification.objects.filter(event="sla_warning").count()
    assert check_sla() == 0 and Notification.objects.filter(event="sla_warning").count() == first
    assert Notification.objects.filter(event="sla_warning", user=users["pm"]).exists()  # missed: PM told

    DailyLog.objects.create(date=TODAY(), hub=base["hub"], activity="cable_installation", core=48, km=1,
                            created_by=users["subcontractor"])
    assert logs_pending_digest() >= 1
    assert Notification.objects.filter(event="logs_pending", user=users["pm"]).exists()
    assert logs_pending_digest() == 0  # once a day
