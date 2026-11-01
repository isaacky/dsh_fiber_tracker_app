"""Maintenance workflow, SLA timers, swaps, preventive visits, and mobile sync safety."""
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from fieldwork.models import DailyLog, Equipment, Material
from maintenance import services
from maintenance.models import MaintenancePlan, MaintenanceVisit, Ticket
from network.models import County, Hub, HubPlan, Institution

pytestmark = pytest.mark.django_db

# 1x1 transparent PNG
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


@pytest.fixture
def env(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    call_command("setup_defaults", verbosity=0)
    hub = Hub.objects.create(code="HUB-M-01", name="Maint Hub", county=County.objects.get(name="Kisumu"))
    HubPlan.objects.create(hub=hub, core=48, planned_km=Decimal("5"))
    inst = Institution.objects.create(hub=hub, name="Test School")
    onu = Equipment.objects.create(type="onu", model="ONU", serial="ONU-OLD", hub=hub, institution=inst, status="online")
    users = {r: User.objects.create_user(r, password="x" * 10, role=r) for r in ("pm", "noc", "technician", "supervisor", "icta")}
    users["tech2"] = User.objects.create_user("tech2", password="x" * 10, role="technician")
    users["outsider"] = User.objects.create_user("outsider", password="x" * 10, role="subcontractor")
    return {"hub": hub, "inst": inst, "onu": onu, "u": users}


def c(user):
    cl = APIClient()
    cl.force_authenticate(user)
    return cl


def test_ticket_lifecycle_and_sla(env):
    u, hub = env["u"], env["hub"]
    noc = c(u["noc"])
    reported = (timezone.now() - timedelta(minutes=60)).isoformat()
    r = noc.post("/api/maintenance/tickets/", {"title": "ONU down", "priority": "p3", "category": "equipment",
                                                "reported_at": reported,
                                                "hub": hub.id, "institution": env["inst"].id, "equipment": env["onu"].id},
                 format="json")
    assert r.status_code == 201, r.data
    tid = r.data["id"]
    assert r.data["number"].startswith("MT-") and r.data["status"] == "open"
    # P3 default: respond within 8h, restore within 48h
    t = Ticket.objects.get(pk=tid)
    assert t.restore_due - t.reported_at == timedelta(hours=48)

    tech = c(u["technician"])
    assert tech.get(f"/api/maintenance/tickets/{tid}/").status_code == 404  # not assigned to them yet
    assert tech.post(f"/api/maintenance/tickets/{tid}/assign/", {"assigned_to": u["technician"].id}).status_code == 403
    assert noc.post(f"/api/maintenance/tickets/{tid}/assign/", {"assigned_to": u["icta"].id}).status_code == 400
    assert noc.post(f"/api/maintenance/tickets/{tid}/assign/", {"assigned_to": u["technician"].id}).status_code == 200

    # other technicians cannot move it; the assigned one can (offline time is honoured)
    assert c(u["tech2"]).post(f"/api/maintenance/tickets/{tid}/move/", {"to": "en_route"}).status_code == 404
    cid = str(uuid.uuid4())
    at = (timezone.now() - timedelta(minutes=30)).isoformat()
    r = tech.post(f"/api/maintenance/tickets/{tid}/move/", {"to": "on_site", "at": at, "client_id": cid}, format="json")
    assert r.status_code == 200 and r.data["status"] == "on_site"
    # replaying the same offline action is harmless
    assert tech.post(f"/api/maintenance/tickets/{tid}/move/", {"to": "on_site", "at": at, "client_id": cid}, format="json").status_code == 200
    # cannot close it themselves, and resolving needs resolution + root cause
    assert tech.post(f"/api/maintenance/tickets/{tid}/move/", {"to": "closed"}).status_code == 403
    assert tech.post(f"/api/maintenance/tickets/{tid}/move/", {"to": "resolved"}).status_code == 400

    # swap the dead ONU for a new serial
    r = tech.post(f"/api/maintenance/tickets/{tid}/swap/", {"removed": env["onu"].id, "new_serial": "ONU-NEW"}, format="json")
    assert r.status_code == 200, r.data
    env["onu"].refresh_from_db()
    new = Equipment.objects.get(serial="ONU-NEW")
    assert env["onu"].status == "faulty" and new.status == "installed" and new.institution == env["inst"]

    r = tech.post(f"/api/maintenance/tickets/{tid}/move/", {"to": "resolved", "resolution": "Replaced ONU",
                                                             "root_cause": "equipment_failure"}, format="json")
    assert r.data["status"] == "resolved" and r.data["response_breached"] is False and r.data["minutes_to_respond"] >= 29
    assert noc.post(f"/api/maintenance/tickets/{tid}/move/", {"to": "closed"}).status_code == 200
    assert len(noc.get(f"/api/maintenance/tickets/{tid}/").data["events"]) >= 5
    # ICTA has no access to internal maintenance
    assert c(u["icta"]).get("/api/maintenance/tickets/").status_code == 403
    assert noc.get("/api/maintenance/dashboard/").status_code == 200


def test_swap_rejects_installed_serial(env):
    hub = env["hub"]
    other = Equipment.objects.create(type="onu", model="ONU", serial="ONU-BUSY", hub=hub, status="online")
    t = services.create_ticket(env["u"]["noc"], title="x", hub=hub, priority="p3")
    services.assign(t, env["u"]["technician"], env["u"]["noc"])
    r = c(env["u"]["technician"]).post(f"/api/maintenance/tickets/{t.id}/swap/",
                                       {"removed": env["onu"].id, "new_serial": other.serial}, format="json")
    assert r.status_code == 400


def test_preventive_visits(env):
    hub = env["hub"]
    # make the hub "commissioned" so it is maintained
    from quality.models import ChecklistTemplate, Inspection
    for kind in ("pre_commissioning", "commissioning"):
        Inspection.objects.create(hub=hub, kind=kind, template=ChecklistTemplate.objects.filter(kind=kind).first(),
                                  date=timezone.localdate(), outcome="passed")
    hub.supervisor = env["u"]["supervisor"]
    hub.save()
    assert services.generate_visits() == MaintenancePlan.objects.filter(active=True).count()
    assert services.generate_visits() == 0  # idempotent
    visit = MaintenanceVisit.objects.filter(plan__name__icontains="site visit").first()
    items = list(visit.plan.checklist.items.all())
    sup = c(env["u"]["supervisor"])
    bad = [{"item": i.id, "result": "pass"} for i in items[1:]]
    assert sup.post(f"/api/maintenance/visits/{visit.id}/complete/", {"results": bad}, format="json").status_code == 400
    res = [{"item": i.id, "result": "pass"} for i in items]
    res[0] = {"item": items[0].id, "result": "fail", "remark": "Door lock broken"}
    r = sup.post(f"/api/maintenance/visits/{visit.id}/complete/", {"results": res}, format="json")
    assert r.status_code == 200 and r.data["outcome"] == "issues" and r.data["follow_up_number"]
    # completing again (mobile retry) is harmless
    assert sup.post(f"/api/maintenance/visits/{visit.id}/complete/", {"results": res}, format="json").status_code == 200
    # next visit scheduled from the completion date
    services.generate_visits(horizon_days=365)
    nxt = MaintenanceVisit.objects.filter(plan=visit.plan, hub=hub, status="scheduled").get()
    assert nxt.due_date == timezone.localdate() + timedelta(days=visit.plan.frequency_days)


def test_daily_log_retry_is_idempotent(env):
    sup = env["u"]["supervisor"]
    env["hub"].supervisor = sup
    env["hub"].save()
    cid = str(uuid.uuid4())
    body = {"date": str(timezone.localdate()), "hub": env["hub"].id, "activity": "aerial_stringing", "core": 48,
            "km": "1.2", "casuals": 5, "staff": 2, "client_id": cid}
    r1 = c(sup).post("/api/logs/", body, format="json")
    r2 = c(sup).post("/api/logs/", body, format="json")
    assert r1.status_code == 201 and r2.status_code == 200 and r1.data["id"] == r2.data["id"]
    assert DailyLog.objects.count() == 1


def test_photo_and_signature_attachments(env):
    sup = env["u"]["supervisor"]
    env["hub"].supervisor = sup
    env["hub"].save()
    log = DailyLog.objects.create(date=timezone.localdate(), hub=env["hub"], activity="aerial_stringing", core=48,
                                  km=1, created_by=sup)
    cl = c(sup)
    cid = str(uuid.uuid4())
    payload = {"target_type": "daily_log", "target_id": log.id, "client_id": cid, "latitude": "-0.1", "longitude": "34.7",
               "file": SimpleUploadedFile("p.png", PNG, content_type="image/png")}
    r = cl.post("/api/attachments/", payload, format="multipart")
    assert r.status_code == 201, r.data
    payload["file"] = SimpleUploadedFile("p.png", PNG, content_type="image/png")
    assert cl.post("/api/attachments/", payload, format="multipart").status_code == 200  # retry
    r = cl.post("/api/attachments/", {"target_type": "daily_log", "target_id": log.id, "kind": "signature",
                                      "strokes": [[[0, 0], [10, 10]]], "signer_name": "A"}, format="json")
    assert r.status_code == 201, r.data
    import base64
    r = cl.post("/api/attachments/", {"target_type": "daily_log", "target_id": log.id,
                                      "image_base64": "data:image/png;base64," + base64.b64encode(PNG).decode()}, format="json")
    assert r.status_code == 201, r.data
    assert cl.post("/api/attachments/", {"target_type": "daily_log", "target_id": log.id,
                                         "image_base64": base64.b64encode(b"not an image").decode()}, format="json").status_code == 400
    assert len(cl.get(f"/api/attachments/?target_type=daily_log&target_id={log.id}").data) == 3
    # someone without access to the log cannot see or add attachments
    assert c(env["u"]["outsider"]).get(f"/api/attachments/?target_type=daily_log&target_id={log.id}").status_code == 403


def test_mobile_bootstrap(env):
    t = services.create_ticket(env["u"]["noc"], title="x", hub=env["hub"], priority="p2")
    services.assign(t, env["u"]["technician"], env["u"]["noc"])
    d = c(env["u"]["technician"]).get("/api/mobile/bootstrap/").data
    assert d["can"]["maintenance"] and not d["can"]["log_build"]
    assert [x["id"] for x in d["tickets"]] == [t.id]
    assert any(e["serial"] == "ONU-OLD" for e in d["equipment"])
    assert any(cl["kind"] == "preventive" for cl in d["checklists"])
    assert Material.objects.count() == len(d["materials"])
