"""Pre-commissioning: fibre built per core and every institution's equipment, checked unit by unit."""
import importlib

import pytest
from django.apps import apps

from fieldwork.models import Equipment
from network.models import Institution
from quality.models import ChecklistItem, ChecklistTemplate, Inspection
from tests.test_core_rules import TODAY, answer_all, base, build, client  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db

ALL = {"installed": True, "powered": True, "configured": True, "tested": True}


def _hub_with_kit(base):
    hub = base["hub"]
    build(hub, 48, 10)
    build(hub, 2, 1.5, approved=False)  # submitted, not yet approved
    build(hub, 2, 0.5)
    school = Institution.objects.create(hub=hub, name="Alpha Primary", category="primary_school")
    Institution.objects.create(hub=hub, name="Beta Dispensary", category="dispensary")  # nothing installed
    olt = Equipment.objects.create(type="olt", model="MA5800", serial="OLT-1", hub=hub, status="online")
    onu = Equipment.objects.create(type="onu", model="EG8145", serial="HWTC00000001", hub=hub, institution=school,
                                   status="installed")
    Equipment.objects.create(type="onu", model="EG8145", serial="HWTC00000009", hub=hub)  # in store: not checked
    return hub, olt, onu


def _post(base, hub, checks, results=None):
    return client(base["users"]["inspector"]).post("/api/inspections/", {
        "hub": hub.id, "kind": "pre_commissioning", "date": str(TODAY()),
        "results": results or answer_all("pre_commissioning"), "equipment_checks": checks}, format="json")


def test_checklist_has_no_civil_works(base):
    t = ChecklistTemplate.objects.get(kind="pre_commissioning", active=True)
    sections = set(t.items.values_list("section", flat=True))
    assert "Civil works" not in sections
    assert {"Optical testing", "Documentation"} <= sections


def test_prepare_shows_build_and_equipment(base):
    hub, olt, onu = _hub_with_kit(base)
    r = client(base["users"]["inspector"]).get("/api/inspections/prepare/", {"hub": hub.id,
                                                                            "kind": "pre_commissioning"})
    assert r.status_code == 200
    bs = r.data["build_summary"]
    by_core = {c["core"]: c for c in bs["cores"]}
    assert by_core[48]["built_km"] == 10 and by_core[48]["design_km"] == 10
    assert by_core[2]["built_km"] == 2 and by_core[2]["approved_km"] == 0.5
    assert bs["total"] == {"design_km": 12.0, "built_km": 12.0, "approved_km": 10.5, "pct": 100.0}
    groups = r.data["equipment"]
    assert groups[0]["institution"] is None and [e["serial"] for e in groups[0]["equipment"]] == ["OLT-1"]
    names = {g["name"]: [e["serial"] for e in g["equipment"]] for g in groups[1:]}
    assert names == {"Alpha Primary": ["HWTC00000001"], "Beta Dispensary": []}
    assert r.data["template"]["kind"] == "pre_commissioning"


def test_every_unit_must_be_checked(base):
    hub, olt, onu = _hub_with_kit(base)
    r = _post(base, hub, [{"equipment": olt.id, **ALL}])
    assert r.status_code == 400 and "HWTC00000001" in str(r.data)
    # unticked box needs a remark
    r = _post(base, hub, [{"equipment": olt.id, **ALL}, {"equipment": onu.id, **ALL, "powered": False}])
    assert r.status_code == 400 and "remark" in str(r.data).lower()
    # a unit from another hub is refused
    other = Equipment.objects.create(type="ap", model="x", serial="AP-X", hub=base["other_hub"], status="online")
    r = _post(base, hub, [{"equipment": olt.id, **ALL}, {"equipment": onu.id, **ALL}, {"equipment": other.id, **ALL}])
    assert r.status_code == 400


def test_unit_not_ready_fails_the_inspection(base):
    hub, olt, onu = _hub_with_kit(base)
    r = _post(base, hub, [{"equipment": olt.id, **ALL},
                          {"equipment": onu.id, **ALL, "configured": False, "tested": False,
                           "remark": "No power at the school yet"}])
    assert r.status_code == 201, r.data
    assert r.data["outcome"] == "failed"
    assert r.data["counts"]["equipment"] == 2 and r.data["counts"]["equipment_ok"] == 1
    bad = next(c for c in r.data["equipment_checks"] if not c["ok"])
    assert bad["serial"] == "HWTC00000001" and bad["institution_name"] == "Alpha Primary"
    pdf = client(base["users"]["inspector"]).get(f"/api/inspections/{r.data['id']}/certificate/")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_all_ready_passes_and_keeps_a_snapshot(base):
    hub, olt, onu = _hub_with_kit(base)
    r = _post(base, hub, [{"equipment": olt.id, **ALL}, {"equipment": onu.id, **ALL}])
    assert r.status_code == 201 and r.data["outcome"] == "passed"
    assert r.data["build_summary"]["total"]["built_km"] == 12.0
    # the record keeps what was inspected even if the unit is swapped later
    onu.serial = "HWTC00000002"
    onu.save()
    ins = Inspection.objects.get(pk=r.data["id"])
    assert sorted(ins.equipment_checks.values_list("serial", flat=True)) == ["HWTC00000001", "OLT-1"]
    # commissioning does not ask for equipment checks
    c = client(base["users"]["inspector"]).post("/api/inspections/", {
        "hub": hub.id, "kind": "commissioning", "date": str(TODAY()), "results": answer_all("commissioning")},
        format="json")
    assert c.status_code == 201 and c.data["equipment_checks"] == []


def test_migration_removes_civil_works():
    mig = importlib.import_module("quality.migrations.0003_precommissioning_equipment")
    # an unused template is edited in place
    t1 = ChecklistTemplate.objects.create(kind="pre_commissioning", name="Pre", version=1, active=True)
    ChecklistItem.objects.create(template=t1, order=1, section="Civil works", text="Trench depth")
    ChecklistItem.objects.create(template=t1, order=2, section="Optical testing", text="Splice loss")
    mig.drop_civil_works(apps, None)
    assert list(t1.items.values_list("section", flat=True)) == ["Optical testing"]
    # a template already used keeps its history: a new version replaces it
    ChecklistItem.objects.create(template=t1, order=3, section="Civil works", text="Markers")
    from network.models import County, Hub

    hub = Hub.objects.create(code="HUB-MIG", name="Mig", county=County.objects.create(name="MigCounty"))
    Inspection.objects.create(hub=hub, kind="pre_commissioning", template=t1, date=TODAY(), outcome="passed")
    mig.drop_civil_works(apps, None)
    t1.refresh_from_db()
    new = ChecklistTemplate.objects.get(kind="pre_commissioning", active=True)
    assert not t1.active and new.version == 2
    assert list(new.items.values_list("section", flat=True)) == ["Optical testing"]
    assert t1.items.filter(section="Civil works").exists()
