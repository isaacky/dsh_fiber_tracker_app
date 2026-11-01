"""Route files: preview, import, map data, export and access rules."""
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from rest_framework.test import APIClient

from accounts.models import User
from network.models import County, Hub, Route, RouteMarker, Subcontractor

pytestmark = pytest.mark.django_db

KML = b"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<Placemark><name>AHR 48C backbone</name><LineString><coordinates>34.92,-0.17,0 34.93,-0.175,0 34.94,-0.18,0</coordinates></LineString></Placemark>
<Placemark><name>Spur</name><LineString><coordinates>34.94,-0.18 34.95,-0.18</coordinates></LineString></Placemark>
<Placemark><name>JC-1 closure</name><Point><coordinates>34.93,-0.175,0</coordinates></Point></Placemark>
</Document></kml>"""


@pytest.fixture
def env():
    call_command("setup_defaults", verbosity=0)
    sub = Subcontractor.objects.create(name="S1")
    hub = Hub.objects.create(code="HUB-R-01", name="Route Hub", county=County.objects.get(name="Kisumu"), subcontractor=sub)
    other = Hub.objects.create(code="HUB-R-02", name="Other Hub", county=County.objects.get(name="Kisumu"))
    pm = User.objects.create_user("pm", password="x" * 10, role="pm")
    sup = User.objects.create_user("sup", password="x" * 10, role="supervisor")
    subu = User.objects.create_user("subu", password="x" * 10, role="subcontractor", subcontractor=sub)
    return {"hub": hub, "other": other, "pm": pm, "sup": sup, "subu": subu}


def client(u):
    c = APIClient()
    c.force_authenticate(u)
    return c


def test_preview_import_map_export(env):
    pm = client(env["pm"])
    r = pm.post("/api/routes/preview/", {"file": SimpleUploadedFile("ahero.kml", KML)}, format="multipart")
    assert r.status_code == 200, r.data
    assert [l["core_guess"] for l in r.data["lines"]] == [48, None]
    assert r.data["markers"][0]["kind_guess"] == "closure"
    assert Route.objects.count() == 0  # preview saves nothing

    lines = [{"name": l["name"], "core": l["core_guess"] or 12, "coords": l["coords"]} for l in r.data["lines"]]
    markers = [{"name": m["name"], "kind": m["kind_guess"], "lat": m["lat"], "lng": m["lng"]} for m in r.data["markers"]]
    body = {"hub": env["hub"].id, "kind": "as_built", "file_name": "ahero.kml", "source_format": "kml", "lines": lines, "markers": markers}
    r = pm.post("/api/routes/import/", body, format="json")
    assert r.status_code == 201, r.data
    assert r.data["routes"] == 2 and r.data["markers"] == 1
    env["hub"].refresh_from_db()
    assert env["hub"].latitude is not None  # hub placed from the first point
    # replace=True swaps out the previous as-built set
    r = pm.post("/api/routes/import/", {**body, "replace": True}, format="json")
    assert r.data["replaced"] == 2 and Route.objects.count() == 2 and RouteMarker.objects.count() == 1

    m = pm.get(f"/api/routes/map/?hub={env['hub'].id}").data
    assert len(m["routes"]) == 2 and len(m["markers"]) == 1 and m["routes"][0]["core"] in (48, 12)
    s = pm.get(f"/api/routes/summary/?hub={env['hub'].id}").data
    assert s["48"]["as_built"] > 2
    k = pm.get(f"/api/routes/export/?hub={env['hub'].id}")
    assert k.status_code == 200 and b"<LineString>" in k.content


def test_bad_files_are_explained(env):
    pm = client(env["pm"])
    utm = b"<kml><Placemark><LineString><coordinates>678123,9981234 679000,9982000</coordinates></LineString></Placemark></kml>"
    r = pm.post("/api/routes/preview/", {"file": SimpleUploadedFile("utm.kml", utm)}, format="multipart")
    assert r.status_code == 400 and "WGS84" in str(r.data)
    r = pm.post("/api/routes/preview/", {"file": SimpleUploadedFile("plan.dwg", b"AC1027")}, format="multipart")
    assert r.status_code == 400 and "KML" in str(r.data)


def test_route_access(env):
    pm = client(env["pm"])
    coords = [[34.9, -0.1], [34.91, -0.11]]
    for hub in (env["hub"], env["other"]):
        pm.post("/api/routes/import/", {"hub": hub.id, "lines": [{"name": "x", "core": 24, "coords": coords}]}, format="json")
    # subcontractor sees only their hub's routes and cannot import
    sub = client(env["subu"])
    assert {r["hub"] for r in sub.get("/api/routes/map/").data["routes"]} == {env["hub"].id}
    assert sub.post("/api/routes/import/", {"hub": env["hub"].id, "lines": [{"core": 24, "coords": coords}]}, format="json").status_code == 403
    # a supervisor can only import into hubs they supervise
    sup = client(env["sup"])
    assert sup.post("/api/routes/import/", {"hub": env["other"].id, "lines": [{"core": 24, "coords": coords}]}, format="json").status_code == 404
    env["other"].supervisor = env["sup"]
    env["other"].save()
    assert sup.post("/api/routes/import/", {"hub": env["other"].id, "lines": [{"core": 24, "coords": coords}]}, format="json").status_code == 201
    assert Route.objects.get(hub=env["other"], core=24, kind="as_built", name="").length_km > Decimal("1")
