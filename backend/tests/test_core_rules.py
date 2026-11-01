"""Tests for the rules that money and sign-off depend on."""
import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Role, User
from billing.models import Invoice
from fieldwork.models import DailyLog, Equipment, LogMaterial, Material, StockIssue
from network.models import County, Hub, HubPlan, Subcontractor
from network.services import HubStatus, hub_summary
from quality.models import ChecklistTemplate

pytestmark = pytest.mark.django_db
TODAY = timezone.localdate


@pytest.fixture
def base():
    call_command("setup_defaults", verbosity=0)
    sub = Subcontractor.objects.create(name="Test Sub")
    other = Subcontractor.objects.create(name="Other Sub")
    county = County.objects.get(name="Nakuru")
    hub = Hub.objects.create(code="HUB-T-01", name="Test Hub", county=county, subcontractor=sub)
    HubPlan.objects.create(hub=hub, core=48, planned_km=Decimal("10"))
    HubPlan.objects.create(hub=hub, core=2, planned_km=Decimal("2"))
    other_hub = Hub.objects.create(code="HUB-T-02", name="Other Hub", county=county, subcontractor=other)
    users = {}
    for role in Role.values:
        users[role] = User.objects.create_user(role, password="x" * 10, role=role,
                                               subcontractor=sub if role == "subcontractor" else None)
    cable = Material.objects.create(code="100048", name="Cable 48", unit="m", unit_cost=Decimal("150"))
    return {"hub": hub, "other_hub": other_hub, "users": users, "sub": sub, "cable": cable}


def client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def build(hub, core, km, approved=True, user=None):
    return DailyLog.objects.create(date=TODAY() - timedelta(days=5), hub=hub, activity="cable_installation", core=core,
                                   km=Decimal(str(km)), casuals=10, staff=3, created_by=user,
                                   status="approved" if approved else "submitted")


def answer_all(kind, fail=False):
    t = ChecklistTemplate.objects.get(kind=kind, active=True)
    items = list(t.items.all())
    return [{"item": it.id, "result": "fail" if (fail and i == 0) else "pass",
             "remark": "bad splice" if (fail and i == 0) else ""} for i, it in enumerate(items)]


def test_status_progression(base):
    hub = base["hub"]
    assert hub_summary(hub)["status"] == HubStatus.NOT_STARTED
    build(hub, 48, 4)
    s = hub_summary(hub)
    assert s["status"] == HubStatus.IN_PROGRESS and abs(s["progress"] - 4 / 12) < 1e-6
    build(hub, 48, 7)  # over-build is capped at plan
    build(hub, 2, 2)
    assert hub_summary(hub)["status"] == HubStatus.BUILT


def test_rejected_logs_do_not_count(base):
    log = build(base["hub"], 48, 10)
    log.status = "rejected"
    log.save()
    assert hub_summary(base["hub"])["built_km"] == 0


def test_inspection_gates_and_invoice(base):
    hub, users = base["hub"], base["users"]
    insp = client(users["inspector"])
    payload = {"hub": hub.id, "kind": "pre_commissioning", "date": str(TODAY()), "results": answer_all("pre_commissioning")}
    # not built yet -> refused
    assert insp.post("/api/inspections/", payload, format="json").status_code == 400
    build(hub, 48, 10)
    build(hub, 2, 2)
    # commissioning before pre-commissioning -> refused
    com = {**payload, "kind": "commissioning", "results": answer_all("commissioning")}
    assert insp.post("/api/inspections/", com, format="json").status_code == 400
    # failed item without remark -> refused
    bad = answer_all("pre_commissioning", fail=True)
    bad[0]["remark"] = ""
    assert insp.post("/api/inspections/", {**payload, "results": bad}, format="json").status_code == 400
    # failed pre-commissioning keeps hub at built
    r = insp.post("/api/inspections/", {**payload, "results": answer_all("pre_commissioning", fail=True)}, format="json")
    assert r.status_code == 201 and r.data["outcome"] == "failed"
    assert hub_summary(hub)["status"] == HubStatus.BUILT
    assert insp.post("/api/inspections/", payload, format="json").status_code == 201
    assert insp.post("/api/inspections/", com, format="json").status_code == 201
    assert hub_summary(hub)["status"] == HubStatus.COMMISSIONED

    Equipment.objects.create(type="olt", model="x", serial="OLT1", hub=hub, status="online")
    fin = client(users["finance"])
    r = fin.post("/api/invoices/generate/", {"hub": hub.id}, format="json")
    assert r.status_code == 201, r.data
    # 10 km x 360,000 + 2 km x 85,000 + 1 OLT x 1,850,000 = 5,620,000
    assert Decimal(str(r.data["subtotal"])) == Decimal("5620000")
    assert Decimal(str(r.data["retention"])) == Decimal("562000")
    assert Decimal(str(r.data["vat"])) == Decimal("809280")
    assert Decimal(str(r.data["total"])) == Decimal("5867280")
    assert hub_summary(hub)["status"] == HubStatus.INVOICED
    # no second invoice for the same hub
    assert fin.post("/api/invoices/generate/", {"hub": hub.id}, format="json").status_code == 400

    inv_id = r.data["id"]
    icta = client(users["icta"])
    assert icta.get(f"/api/invoices/{inv_id}/").status_code == 404  # drafts hidden from ICTA
    assert fin.post(f"/api/invoices/{inv_id}/submit/").status_code == 200
    assert fin.post(f"/api/invoices/{inv_id}/approve/").status_code == 403  # only ICTA / PM approve
    assert icta.post(f"/api/invoices/{inv_id}/approve/").status_code == 200
    assert fin.post(f"/api/invoices/{inv_id}/mark_paid/", {}, format="json").status_code == 400  # needs reference
    assert fin.post(f"/api/invoices/{inv_id}/mark_paid/", {"payment_reference": "EFT-1"}, format="json").status_code == 200
    assert hub_summary(hub)["status"] == HubStatus.PAID


def test_unapproved_logs_block_invoice(base):
    hub = base["hub"]
    build(hub, 48, 10)
    build(hub, 2, 2, approved=False)
    from billing.services import compute_invoice
    calc = compute_invoice(hub)
    assert any("awaiting approval" in p for p in calc["problems"])


def test_subcontractor_scoping(base):
    c = client(base["users"]["subcontractor"])
    codes = [h["code"] for h in c.get("/api/hubs/").data["results"]]
    assert codes == ["HUB-T-01"]
    r = c.post("/api/logs/", {"date": str(TODAY()), "hub": base["other_hub"].id, "activity": "cable_installation",
                              "core": 48, "km": "1.5"}, format="json")
    assert r.status_code == 400  # not their hub
    r = c.post("/api/logs/", {"date": str(TODAY()), "hub": base["hub"].id, "activity": "cable_installation",
                              "core": 48, "km": "1.5", "casuals": 8, "staff": 3,
                              "materials": [{"material": base["cable"].id, "quantity": "1560"}]}, format="json")
    assert r.status_code == 201, r.data
    assert r.data["status"] == "submitted"
    assert "cost" not in r.data["materials"][0]  # subcontractors never see internal costs


def test_log_validation(base):
    c = client(base["users"]["supervisor"])
    base["hub"].supervisor = base["users"]["supervisor"]
    base["hub"].save()
    future = str(TODAY() + timedelta(days=1))
    r = c.post("/api/logs/", {"date": future, "hub": base["hub"].id, "activity": "cable_installation", "core": 48, "km": "1"},
               format="json")
    assert r.status_code == 400
    r = c.post("/api/logs/", {"date": str(TODAY()), "hub": base["hub"].id, "activity": "cable_installation", "km": "1"},
               format="json")
    assert r.status_code == 400 and "core" in r.data


def test_icta_cannot_see_costs(base):
    icta, pm = client(base["users"]["icta"]), client(base["users"]["pm"])
    assert "unit_cost" not in icta.get("/api/materials/").data[0]
    assert "unit_cost" in pm.get("/api/materials/").data[0]
    assert icta.get("/api/dashboard/costs/").status_code == 403
    assert "costs" not in icta.get("/api/dashboard/summary/").data
    assert "costs" in pm.get("/api/dashboard/summary/").data


def test_csv_import_materials_and_issues(base):
    fin = client(base["users"]["finance"])
    csv1 = ("sap_material_number,name,unit,category,core,unit_cost,currency\n"
            "100048,Fibre cable 48-core,m,cable,48,155.50,KES\n"
            "200040,HDPE duct 40 mm,m,duct,,95,KES\n"
            ",Missing number,m,cable,,1,KES\n")
    r = fin.post("/api/imports/upload/", {"kind": "materials", "file": SimpleUploadedFile("m.csv", csv1.encode())},
                 format="multipart")
    assert r.status_code == 201, r.data
    assert (r.data["rows_created"], r.data["rows_updated"], r.data["rows_failed"]) == (1, 1, 1)
    assert Material.objects.get(code="100048").unit_cost == Decimal("155.50")

    csv2 = ("date,reference,sap_material_number,quantity,subcontractor,hub_code,notes\n"
            "01/10/2026,4900001,100048,4000,Test Sub,HUB-T-01,\n"
            "2026-10-02,4900002,999999,10,Test Sub,,\n")
    # dry run saves nothing
    r = fin.post("/api/imports/upload/", {"kind": "stock_issues", "dry_run": "true",
                                          "file": SimpleUploadedFile("s.csv", csv2.encode())}, format="multipart")
    assert r.data["rows_created"] == 1 and r.data["rows_failed"] == 1 and StockIssue.objects.count() == 0
    r = fin.post("/api/imports/upload/", {"kind": "stock_issues", "file": SimpleUploadedFile("s.csv", csv2.encode())},
                 format="multipart")
    assert StockIssue.objects.count() == 1
    # re-importing the same SAP document updates rather than duplicates
    fin.post("/api/imports/upload/", {"kind": "stock_issues", "file": SimpleUploadedFile("s.csv", csv2.encode())},
             format="multipart")
    assert StockIssue.objects.count() == 1


def test_seed_demo_runs():
    call_command("seed_demo", verbosity=0)
    assert Hub.objects.count() > 20
    assert Invoice.objects.exists()
    pm = User.objects.get(username="pm")
    r = client(pm).get("/api/dashboard/summary/")
    assert r.status_code == 200 and r.data["built_km"] > 0
    for url in ("/api/dashboard/daily/", "/api/dashboard/progress/?group=subcontractor", "/api/dashboard/pipeline/",
                "/api/dashboard/manpower/", "/api/dashboard/costs/", "/api/materials/ledger/", "/api/hubs/",
                "/api/logs/", "/api/equipment/summary/", "/api/inspections/queue/", "/api/invoices/ready/",
                "/api/dashboard/regions/?kind=admin", "/api/dashboard/regions/?kind=kplc", "/api/hubs/map/",
                "/api/regions/?kind=kplc", "/api/dashboard/progress/?group=kplc_region"):
        assert client(pm).get(url).status_code == 200, url


def test_nobody_reviews_their_own_log(base):
    sup = base["users"]["supervisor"]
    base["hub"].supervisor = sup
    base["hub"].save()
    own = build(base["hub"], 48, 1, approved=False, user=sup)
    r = client(sup).post(f"/api/logs/{own.id}/approve/")
    assert r.status_code == 403
    r = client(sup).post("/api/logs/bulk_approve/", {"ids": [own.id]}, format="json")
    assert r.data == {"approved": 0, "skipped_own": 1}
    theirs = build(base["hub"], 48, 1, approved=False, user=base["users"]["subcontractor"])
    assert client(sup).post(f"/api/logs/{theirs.id}/approve/").status_code == 200
    # detail view says whether the viewer may review
    assert client(sup).get(f"/api/logs/{own.id}/").data["can_review"] is False


def test_password_reset_by_email(base):
    from django.core import mail

    user = base["users"]["finance"]
    user.email = "finance@example.com"
    user.save()
    anon = APIClient()
    r = anon.post("/api/auth/password/forgot/", {"email": "FINANCE@example.com"}, format="json")
    assert r.status_code == 200 and len(mail.outbox) == 1
    # unknown address gets the same answer and no email
    assert anon.post("/api/auth/password/forgot/", {"email": "nobody@example.com"}, format="json").status_code == 200
    assert len(mail.outbox) == 1
    link = [w for w in mail.outbox[0].body.split() if "reset-password?" in w][0]
    q = dict(part.split("=", 1) for part in link.split("?", 1)[1].split("&"))
    assert anon.post("/api/auth/password/reset/", {**q, "password": "short"}, format="json").status_code == 400
    assert anon.post("/api/auth/password/reset/", {**q, "password": "New-strong-pass-2026"}, format="json").status_code == 200
    user.refresh_from_db()
    assert user.check_password("New-strong-pass-2026")
    # link is single-use
    assert anon.post("/api/auth/password/reset/", {**q, "password": "Another-pass-2026"}, format="json").status_code == 400
    # change password while signed in
    c = client(user)
    assert c.post("/api/auth/password/change/", {"old_password": "wrong", "new_password": "Xx-2026-pass"}, format="json").status_code == 400
    assert c.post("/api/auth/password/change/", {"old_password": "New-strong-pass-2026", "new_password": "Xx-2026-pass-ok"},
                  format="json").status_code == 200


def test_regions_and_targets(base):
    from network.models import Region

    hub = base["hub"]
    admin = Region.objects.get(kind="admin", name="Rift Valley")
    kplc = Region.objects.get(kind="kplc", name="Central Rift")
    pm = client(base["users"]["pm"])
    # a KPLC region cannot be used as the administrative region
    r = pm.patch(f"/api/hubs/{hub.id}/", {"admin_region": kplc.id}, format="json")
    assert r.status_code == 400
    assert pm.patch(f"/api/hubs/{hub.id}/", {"admin_region": admin.id, "kplc_region": kplc.id}, format="json").status_code == 200
    rows = {r["name"]: r for r in pm.get("/api/regions/?kind=admin").data}
    assert rows["Rift Valley"]["effective_target_km"] == 12.0  # no target set -> sum of hub design km
    pm.patch(f"/api/regions/{admin.id}/", {"target_km": "500"}, format="json")
    rows = {r["name"]: r for r in pm.get("/api/regions/?kind=admin").data}
    assert rows["Rift Valley"]["effective_target_km"] == 500.0
    build(hub, 48, 5)
    stats = {r["name"]: r for r in pm.get("/api/dashboard/regions/?kind=admin").data}
    assert stats["Rift Valley"]["built_km"] == 5.0 and stats["Rift Valley"]["pct_of_target"] == 1.0
    assert client(base["users"]["subcontractor"]).get("/api/dashboard/regions/").status_code == 403


def test_skilled_and_unskilled_casuals(base):
    from dashboard.views import labour_cost
    sub = base["hub"].subcontractor
    sub.daily_casual_rate, sub.daily_skilled_casual_rate, sub.daily_staff_rate = 800, 1500, 2500
    sub.save()
    c = client(base["users"]["subcontractor"])
    r = c.post("/api/logs/", {"date": str(TODAY()), "hub": base["hub"].id, "activity": "cable_installation",
                              "core": 48, "km": "1.0", "casuals_skilled": 2, "casuals_unskilled": 6, "staff": 1},
               format="json")
    assert r.status_code == 201, r.data
    assert (r.data["casuals_skilled"], r.data["casuals_unskilled"], r.data["casuals"]) == (2, 6, 8)
    log = DailyLog.objects.get(pk=r.data["id"])
    assert labour_cost(DailyLog.objects.filter(pk=log.pk)) == 2 * 1500 + 6 * 800 + 1 * 2500
    # an older app version sending only a total is counted as unskilled
    r = c.post("/api/logs/", {"date": str(TODAY()), "hub": base["hub"].id, "activity": "cable_installation",
                              "core": 48, "km": "1.0", "casuals": 5}, format="json")
    assert r.status_code == 201, r.data
    assert (r.data["casuals_skilled"], r.data["casuals_unskilled"], r.data["casuals"]) == (0, 5, 5)
    # editing the split keeps the total in step
    r = c.patch(f"/api/logs/{log.pk}/", {"casuals_skilled": 0, "casuals_unskilled": 0}, format="json")
    assert r.status_code == 200, r.data
    assert r.data["casuals"] == 0
