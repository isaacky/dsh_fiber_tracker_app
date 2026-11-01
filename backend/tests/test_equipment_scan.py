"""Scanning serial numbers: installs from the field app, lookups and swaps."""
import pytest
from fieldwork.models import Equipment
from fieldwork.serials import clean_serial, serial_key
from network.models import Institution
from tests.test_core_rules import base, client  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


def test_serial_forms():
    assert clean_serial(" s/n: hwtc 1a2b3c4d ") == "HWTC1A2B3C4D"
    assert clean_serial("SNAKE123") == "SNAKE123"  # a real serial starting with SN is kept
    assert clean_serial("Serial No.: AB-12") == "AB-12"
    assert serial_key("48575443 1A2B3C4D") == serial_key("HWTC-1A2B-3C4D") == "HWTC1A2B3C4D"
    assert serial_key("0000000012345678") == "0000000012345678"


def test_install_onu_from_scan(base):
    hub, users = base["hub"], base["users"]
    school = Institution.objects.create(hub=hub, name="Test Primary")
    sub = client(users["subcontractor"])
    body = {"serial": "48575443 1A2B3C4D", "hub": hub.id, "type": "onu", "model": "EG8145V5",
            "institution": school.id, "latitude": "-0.303099", "longitude": "36.080025"}
    # an ONU needs its institution
    assert sub.post("/api/equipment/install/", {**body, "institution": None}, format="json").status_code == 400
    r = sub.post("/api/equipment/install/", body, format="json")
    assert r.status_code == 201, r.data
    assert r.data["serial"] == "485754431A2B3C4D" and r.data["status"] == "installed" and r.data["created"]
    assert r.data["installed_by"] == users["subcontractor"].id and r.data["institution_name"] == "Test Primary"
    # sent twice (offline retry): same unit, nothing changes
    again = sub.post("/api/equipment/install/", body, format="json")
    assert again.status_code == 200 and again.data["id"] == r.data["id"] and not again.data["created"]
    # scanned the other way round, it is the same unit
    look = sub.get("/api/equipment/lookup/", {"serial": "SN: HWTC1A2B3C4D"}).data
    assert look["found"] and look["id"] == r.data["id"] and look["institution_name"] == "Test Primary"
    assert sub.get("/api/equipment/", {"serial": "hwtc1a2b3c4d"}).data["count"] == 1
    # already installed at the school: refused elsewhere
    other = Institution.objects.create(hub=hub, name="Health Centre")
    assert sub.post("/api/equipment/install/", {**body, "institution": other.id}, format="json").status_code == 400
    assert sub.get("/api/equipment/lookup/", {"serial": "NEW-0001"}).data == {"found": False, "serial": "NEW-0001"}


def test_install_rules(base):
    hub, other_hub, users = base["hub"], base["other_hub"], base["users"]
    sub = client(users["subcontractor"])
    Equipment.objects.create(type="olt", model="MA5800", serial="OLT-STORE-1", hub=hub)  # in store
    r = sub.post("/api/equipment/install/", {"serial": "olt store 1", "hub": hub.id}, format="json")
    assert r.status_code == 200 and r.data["status"] == "installed" and r.data["installed_on"]
    Equipment.objects.create(type="onu", model="x", serial="BROKEN1", hub=hub, status="faulty")
    assert sub.post("/api/equipment/install/", {"serial": "BROKEN1", "hub": hub.id}, format="json").status_code == 400
    # new unit needs type and model
    assert sub.post("/api/equipment/install/", {"serial": "AP-9", "hub": hub.id}, format="json").status_code == 400
    # not their hub
    assert sub.post("/api/equipment/install/", {"serial": "AP-9", "hub": other_hub.id, "type": "ap", "model": "x"},
                    format="json").status_code == 400
    # stock booked to a hub they can't see
    Equipment.objects.create(type="ap", model="x", serial="AP-OTHER", hub=other_hub)
    assert sub.post("/api/equipment/install/", {"serial": "AP-OTHER", "hub": hub.id}, format="json").status_code == 400
    assert sub.get("/api/equipment/lookup/", {"serial": "AP-OTHER"}).data == {"found": True, "visible": False,
                                                                             "serial": "AP-OTHER"}
    # future date refused; technicians don't install (they swap on tickets)
    assert sub.post("/api/equipment/install/", {"serial": "AP-10", "hub": hub.id, "type": "ap", "model": "x",
                                                "installed_on": "2999-01-01"}, format="json").status_code == 400
    assert client(users["technician"]).post("/api/equipment/install/", {"serial": "AP-11", "hub": hub.id,
                                            "type": "ap", "model": "x"}, format="json").status_code == 403


def test_swap_matches_scanned_serial(base):
    from maintenance import services as maint

    hub, users = base["hub"], base["users"]
    old = Equipment.objects.create(type="onu", model="x", serial="HWTC00000001", hub=hub, status="online")
    spare = Equipment.objects.create(type="onu", model="y", serial="HWTC00000002", hub=hub)  # in store
    t = maint.create_ticket(users["noc"], title="ONU down", priority="P3", hub=hub, assigned_to=users["technician"])
    swap = maint.swap_equipment(t, users["technician"], old.id, "48575443 00000002")
    assert swap.installed_id == spare.id  # matched the spare, not a new record
    spare.refresh_from_db()
    old.refresh_from_db()
    assert spare.status == "installed" and old.status == "faulty"


def test_bootstrap_and_label_photo(base):
    hub, users = base["hub"], base["users"]
    Institution.objects.create(hub=hub, name="Test Primary")
    e = Equipment.objects.create(type="olt", model="MA5800", serial="OLT1", hub=hub)
    sub = client(users["subcontractor"])
    data = sub.get("/api/mobile/bootstrap/").data
    assert data["can"]["install_equipment"]
    assert [i["name"] for i in data["institutions"]] == ["Test Primary"]
    assert any(x["serial_key"] == "OLT1" for x in data["equipment"])
    assert "onu" in data["equipment_models"]
    png = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
    r = sub.post("/api/attachments/", {"target_type": "equipment", "target_id": e.id, "kind": "photo",
                                       "image_base64": png, "caption": "Label"}, format="json")
    assert r.status_code == 201, r.data
    assert not client(users["inspector"]).get("/api/mobile/bootstrap/").data["can"]["install_equipment"]
