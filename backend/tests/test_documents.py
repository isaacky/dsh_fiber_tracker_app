"""PDF invoices and inspection certificates."""
import pytest
from decimal import Decimal

from attachments.models import Attachment
from fieldwork.models import Equipment
from network.models import Institution
from tests.test_core_rules import TODAY, answer_all, base, build, client  # noqa: F401  (fixture)

from documents.common import amount_in_words

pytestmark = pytest.mark.django_db


def _commission(hub, users):
    insp = client(users["inspector"])
    build(hub, 48, 10)
    build(hub, 2, 2)
    p = {"hub": hub.id, "kind": "pre_commissioning", "date": str(TODAY()), "inspector_name": "Peter Otieno"}
    failed = insp.post("/api/inspections/", {**p, "results": answer_all("pre_commissioning", fail=True)}, format="json")
    passed = insp.post("/api/inspections/", {**p, "results": answer_all("pre_commissioning")}, format="json")
    com = insp.post("/api/inspections/", {**p, "kind": "commissioning", "client_representative": "J. Mwangi",
                                          "results": answer_all("commissioning")}, format="json")
    assert failed.status_code == passed.status_code == com.status_code == 201
    return failed.data, passed.data, com.data


def test_amount_in_words():
    assert amount_in_words(Decimal("5867280")) == "Kenya Shillings five million, eight hundred and sixty-seven thousand, two hundred and eighty only"
    assert amount_in_words(Decimal("1000.50")) == "Kenya Shillings one thousand and fifty cents only"


def test_inspection_certificates(base):
    hub, users = base["hub"], base["users"]
    failed, passed, com = _commission(hub, users)
    assert failed["certificate_number"].startswith("IR-HUB-T-01-")
    assert passed["certificate_number"].startswith("PCC-HUB-T-01-")
    assert com["certificate_number"].startswith("CC-HUB-T-01-")
    # a drawn signature is included
    Attachment.objects.create(target_type="inspection", target_id=com["id"], kind="signature",
                              strokes=[[[0, 0], [10, 20], [30, 5]]], signer_name="Peter Otieno", signer_role="Inspector")
    for ins in (failed, passed, com):
        r = client(users["inspector"]).get(f"/api/inspections/{ins['id']}/certificate/")
        assert r.status_code == 200
        assert r["Content-Type"] == "application/pdf"
        assert r.content.startswith(b"%PDF")
        assert ins["certificate_number"] in r["Content-Disposition"]
    # the subcontractor of the hub can download it; others cannot see the inspection
    assert client(users["subcontractor"]).get(f"/api/inspections/{com['id']}/certificate/").status_code == 200


def test_invoice_pdf(base):
    hub, users = base["hub"], base["users"]
    _commission(hub, users)
    Institution.objects.create(hub=hub, name="Test Primary School", connected=True)
    Equipment.objects.create(type="olt", model="MA5800", serial="OLT1", hub=hub, status="online")
    fin, pm, icta = client(users["finance"]), client(users["pm"]), client(users["icta"])
    assert pm.patch("/api/settings/", {"bank_name": "KCB Bank", "bank_account_number": "123", "contractor_phone": "0700"},
                    format="json").status_code == 200
    inv = fin.post("/api/invoices/generate/", {"hub": hub.id}, format="json").data
    r = fin.get(f"/api/invoices/{inv['id']}/pdf/")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert f'{inv["number"]}.pdf' in r["Content-Disposition"]
    assert icta.get(f"/api/invoices/{inv['id']}/pdf/").status_code == 404  # draft hidden from ICTA
    fin.post(f"/api/invoices/{inv['id']}/submit/")
    assert icta.get(f"/api/invoices/{inv['id']}/pdf/").status_code == 200
    assert client(users["subcontractor"]).get(f"/api/invoices/{inv['id']}/pdf/").status_code == 403


def test_logo_upload(base, tmp_path, settings):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    settings.MEDIA_ROOT = tmp_path
    buf = io.BytesIO()
    Image.new("RGB", (200, 80), "#0f6b5c").save(buf, "PNG")
    pm = client(base["users"]["pm"])
    r = pm.post("/api/settings/logo/", {"file": SimpleUploadedFile("logo.png", buf.getvalue(), "image/png")},
                format="multipart")
    assert r.status_code == 200, r.data
    assert r.data["logo_url"]
    bad = pm.post("/api/settings/logo/", {"file": SimpleUploadedFile("x.gif", b"GIF89a", "image/gif")}, format="multipart")
    assert bad.status_code == 400
    assert client(base["users"]["finance"]).post("/api/settings/logo/", {}, format="multipart").status_code == 403
    assert pm.delete("/api/settings/logo/").data["logo_url"] is None
