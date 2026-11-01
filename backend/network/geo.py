"""Read fibre routes from KML, KMZ, GPX and GeoJSON files (WGS84 lon/lat).

Pure Python — no GDAL/PostGIS needed. Returns lines (with a guessed core count) and point
markers (closures, manholes, poles…). CAD drawings (DWG/DXF) must first be exported to KML
in WGS84 from AutoCAD Map / Civil 3D or QGIS.
"""
import io
import json
import math
import re
import zipfile
import xml.etree.ElementTree as ET

MAX_BYTES = 25 * 1024 * 1024
MAX_UNZIPPED = 80 * 1024 * 1024
MAX_LINES = 5000
MAX_POINTS_PER_LINE = 200000
# Kenya with a margin — used to catch files in the wrong coordinate system.
KENYA = {"lat": (-5.5, 5.8), "lng": (33.3, 42.5)}
FORMATS = ("kml", "kmz", "gpx", "geojson", "json")


class GeoError(Exception):
    pass


# --------------------------------------------------------------------------- geometry helpers

def haversine_km(a, b):
    """Distance between two [lng, lat] points in km."""
    lng1, lat1, lng2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(h)))


def line_length_km(coords):
    return sum(haversine_km(coords[i], coords[i + 1]) for i in range(len(coords) - 1))


def simplify(coords, tolerance=0.00005):
    """Douglas–Peucker (tolerance in degrees; 0.00005° ≈ 5 m). Keeps the first and last point."""
    if len(coords) < 3:
        return coords
    keep = [False] * len(coords)
    keep[0] = keep[-1] = True
    stack = [(0, len(coords) - 1)]
    while stack:
        start, end = stack.pop()
        ax, ay = coords[start]
        bx, by = coords[end]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy) or 1e-12
        best, idx = 0.0, None
        for i in range(start + 1, end):
            px, py = coords[i]
            d = abs(dy * px - dx * py + bx * ay - by * ax) / norm
            if d > best:
                best, idx = d, i
        if idx is not None and best > tolerance:
            keep[idx] = True
            stack.append((start, idx))
            stack.append((idx, end))
    return [c for c, k in zip(coords, keep) if k]


def bbox(coords):
    lngs = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    return [min(lngs), min(lats), max(lngs), max(lats)]


# --------------------------------------------------------------------------- guessing from names

_CORE_RE = re.compile(r"(?<![\d.])(96|48|24|12|2)\s*-?\s*(?:c\b|cores?\b|f\b|fo\b|fib(?:re|er)s?\b|core\w*)", re.I)


def guess_core(*texts):
    text = " ".join(t for t in texts if t)
    m = _CORE_RE.search(text)
    if m:
        return int(m.group(1))
    if re.search(r"\bdrop\b", text, re.I):
        return 2
    return None


def guess_marker_kind(*texts):
    t = " ".join(x for x in texts if x).lower()
    if re.search(r"closure|joint|splice|\bjc\b|\bfosc\b", t):
        return "closure"
    if re.search(r"handhole|hand hole|\bhh\b", t):
        return "handhole"
    if re.search(r"manhole|man hole|\bmh\b|chamber", t):
        return "manhole"
    if re.search(r"\bpole\b|\bpl\b", t):
        return "pole"
    if re.search(r"\bodf\b|cabinet|\bfdt\b|\bfat\b|\bfdb\b|\bolt\b", t):
        return "odf"
    return "other"


# --------------------------------------------------------------------------- parsers

def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(el, name):
    return [c for c in el if _local(c.tag) == name]


def _find_all(el, name):
    return [c for c in el.iter() if _local(c.tag) == name]


def _text(el, name):
    for c in el:
        if _local(c.tag) == name and c.text:
            return c.text.strip()
    return ""


def _kml_coords(text):
    pts = []
    for tup in (text or "").split():
        parts = tup.split(",")
        if len(parts) >= 2:
            try:
                pts.append([float(parts[0]), float(parts[1])])
            except ValueError:
                continue
    return pts


def _parse_xml(raw):
    try:
        return ET.fromstring(raw)
    except ET.ParseError as e:
        raise GeoError(f"The file is not valid XML: {e}")


def parse_kml(raw):
    root = _parse_xml(raw)
    lines, markers = [], []
    for pm in _find_all(root, "Placemark"):
        name = _text(pm, "name")
        desc = re.sub(r"<[^>]+>", " ", _text(pm, "description"))[:2000]
        extra = " ".join(f"{d.get('name', '')} {(_text(d, 'value'))}" for d in _find_all(pm, "Data"))
        extra += " " + " ".join((s.text or "") for s in _find_all(pm, "SimpleData"))
        for ls in _find_all(pm, "LineString"):
            for c in _children(ls, "coordinates"):
                lines.append({"name": name, "description": desc, "coords": _kml_coords(c.text), "hint": extra})
        for pt in _find_all(pm, "Point"):
            for c in _children(pt, "coordinates"):
                p = _kml_coords(c.text)
                if p:
                    markers.append({"name": name, "description": desc, "lng": p[0][0], "lat": p[0][1], "hint": extra})
    return lines, markers


def parse_gpx(raw):
    root = _parse_xml(raw)
    lines, markers = [], []

    def pts(nodes):
        out = []
        for n in nodes:
            try:
                out.append([float(n.get("lon")), float(n.get("lat"))])
            except (TypeError, ValueError):
                continue
        return out

    for trk in _find_all(root, "trk"):
        name = _text(trk, "name")
        for seg in _children(trk, "trkseg"):
            lines.append({"name": name, "description": _text(trk, "desc"), "coords": pts(_children(seg, "trkpt")), "hint": ""})
    for rte in _find_all(root, "rte"):
        lines.append({"name": _text(rte, "name"), "description": _text(rte, "desc"), "coords": pts(_children(rte, "rtept")), "hint": ""})
    for wpt in _children(root, "wpt"):
        p = pts([wpt])
        if p:
            markers.append({"name": _text(wpt, "name"), "description": _text(wpt, "desc"), "lng": p[0][0], "lat": p[0][1],
                            "hint": _text(wpt, "type") + " " + _text(wpt, "sym")})
    return lines, markers


def parse_geojson(raw):
    try:
        doc = json.loads(raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw)
    except (ValueError, UnicodeDecodeError) as e:
        raise GeoError(f"The file is not valid GeoJSON: {e}")
    lines, markers = [], []

    def props_text(props):
        return " ".join(f"{k} {v}" for k, v in (props or {}).items() if isinstance(v, (str, int, float)))

    def name_of(props):
        for k in ("name", "Name", "NAME", "label", "id", "route", "Route"):
            if props and props.get(k) not in (None, ""):
                return str(props[k])
        return ""

    def add(geom, props):
        if not geom:
            return
        t, c = geom.get("type"), geom.get("coordinates")
        name, hint = name_of(props), props_text(props)
        if t == "LineString":
            lines.append({"name": name, "description": "", "coords": [p[:2] for p in c], "hint": hint})
        elif t == "MultiLineString":
            for part in c:
                lines.append({"name": name, "description": "", "coords": [p[:2] for p in part], "hint": hint})
        elif t == "Point":
            markers.append({"name": name, "description": "", "lng": c[0], "lat": c[1], "hint": hint})
        elif t == "MultiPoint":
            for p in c:
                markers.append({"name": name, "description": "", "lng": p[0], "lat": p[1], "hint": hint})
        elif t == "GeometryCollection":
            for g in geom.get("geometries", []):
                add(g, props)

    kind = doc.get("type") if isinstance(doc, dict) else None
    if kind == "FeatureCollection":
        for f in doc.get("features", []):
            add(f.get("geometry"), f.get("properties"))
    elif kind == "Feature":
        add(doc.get("geometry"), doc.get("properties"))
    elif kind:
        add(doc, {})
    else:
        raise GeoError("Unrecognised GeoJSON (expected a FeatureCollection, Feature or geometry).")
    if isinstance(doc, dict) and doc.get("crs") and "4326" not in json.dumps(doc["crs"]) and "CRS84" not in json.dumps(doc["crs"]):
        raise GeoError("This GeoJSON is not in WGS84 (EPSG:4326). Re-export it with coordinates in latitude/longitude.")
    return lines, markers


def _unzip_kml(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise GeoError("The KMZ file is damaged (not a valid zip).")
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
        raise GeoError("The KMZ unpacks to more than 80 MB — split it into smaller files.")
    names = [n for n in z.namelist() if n.lower().endswith(".kml")]
    if not names:
        raise GeoError("No .kml file found inside the KMZ.")
    names.sort(key=lambda n: (n.lower() != "doc.kml", n.count("/"), n))
    return z.read(names[0])


def detect_format(filename, raw):
    ext = (filename or "").rsplit(".", 1)[-1].lower()
    if ext in FORMATS:
        return "geojson" if ext == "json" else ext
    head = raw[:400].lstrip().lower()
    if raw[:2] == b"PK":
        return "kmz"
    if head.startswith(b"{"):
        return "geojson"
    if b"<gpx" in head:
        return "gpx"
    if b"<kml" in head or b"<?xml" in head:
        return "kml"
    if ext in ("dwg", "dxf", "shp"):
        raise GeoError(f".{ext} files can't be read directly. Export the drawing to KML (WGS84) from AutoCAD Map/Civil 3D or QGIS.")
    raise GeoError("Unsupported file. Use KML, KMZ, GPX or GeoJSON.")


def _clean_line(coords):
    out = []
    for p in coords:
        if len(p) < 2:
            continue
        pt = [round(float(p[0]), 7), round(float(p[1]), 7)]
        if not out or out[-1] != pt:
            out.append(pt)
    return out


def _check_crs(points):
    """Raise if coordinates are clearly not longitude/latitude (e.g. UTM metres)."""
    if any(abs(p[0]) > 180 or abs(p[1]) > 90 for p in points):
        raise GeoError("Coordinates are not latitude/longitude — the file looks like it is in a projected system "
                       "(e.g. UTM Arc 1960 zone 37S). Re-export it in WGS84 (EPSG:4326).")


def in_kenya(lng, lat):
    return KENYA["lat"][0] <= lat <= KENYA["lat"][1] and KENYA["lng"][0] <= lng <= KENYA["lng"][1]


def parse_route_file(filename, raw):
    """-> {"format", "lines": [...], "markers": [...], "warnings": [...]}

    line: {name, description, coords [[lng,lat]...], core_guess, length_km, points, outside_kenya}
    marker: {name, description, lat, lng, kind_guess}
    """
    if not raw:
        raise GeoError("The file is empty.")
    if len(raw) > MAX_BYTES:
        raise GeoError("The file is larger than 25 MB — split it (e.g. one file per hub).")
    fmt = detect_format(filename, raw)
    if fmt == "kmz":
        lines, markers = parse_kml(_unzip_kml(raw))
    elif fmt == "kml":
        lines, markers = parse_kml(raw)
    elif fmt == "gpx":
        lines, markers = parse_gpx(raw)
    else:
        lines, markers = parse_geojson(raw)

    warnings = []
    out_lines = []
    for ln in lines:
        coords = _clean_line(ln["coords"])
        if len(coords) < 2:
            continue
        _check_crs(coords)
        if len(coords) > MAX_POINTS_PER_LINE:
            raise GeoError(f"Line '{ln['name']}' has more than {MAX_POINTS_PER_LINE} points.")
        outside = sum(not in_kenya(*p) for p in coords)
        out_lines.append({
            "name": (ln["name"] or "")[:200], "description": ln["description"][:2000], "coords": coords,
            "core_guess": guess_core(ln["name"], ln["description"], ln["hint"]),
            "length_km": round(line_length_km(coords), 3), "points": len(coords), "outside_kenya": outside > 0,
        })
    if len(out_lines) > MAX_LINES:
        raise GeoError(f"The file has more than {MAX_LINES} lines — split it into smaller files.")
    out_markers = []
    for m in markers:
        _check_crs([[m["lng"], m["lat"]]])
        out_markers.append({"name": (m["name"] or "")[:200], "description": (m["description"] or "")[:500],
                            "lat": round(float(m["lat"]), 6), "lng": round(float(m["lng"]), 6),
                            "kind_guess": guess_marker_kind(m["name"], m["description"], m["hint"]),
                            "outside_kenya": not in_kenya(m["lng"], m["lat"])})
    if not out_lines and not out_markers:
        raise GeoError("No lines or points were found in the file.")
    n_out = sum(l["outside_kenya"] for l in out_lines) + sum(m["outside_kenya"] for m in out_markers)
    if n_out:
        warnings.append(f"{n_out} feature(s) are partly outside Kenya — check the coordinate system or the file.")
    if out_lines and all(l["core_guess"] is None for l in out_lines):
        warnings.append("Core counts could not be read from the line names — choose them before saving.")
    return {"format": fmt, "lines": out_lines, "markers": out_markers, "warnings": warnings}


def to_kml(name, routes, markers=()):
    """routes: [{name, core, kind, coords, length_km}], markers: [{name, kind, lat, lng}] -> KML bytes."""
    colors = {96: "ffd6782a", 48: "ff3468eb", 24: "ff7aaf1b", 12: "ff00a1ed", 2: "ffa47be8", None: "ff5c6b0f"}

    def esc(s):
        return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

    styles = "".join(
        f'<Style id="c{c or 0}"><LineStyle><color>{col}</color><width>{4 if c in (96, 48) else 3}</width></LineStyle></Style>'
        for c, col in colors.items())
    parts = []
    for r in routes:
        coords = " ".join(f"{p[0]:.7f},{p[1]:.7f},0" for p in r["coords"])
        label = f"{r['core']}-core" if r.get("core") else "core not set"
        parts.append(
            f"<Placemark><name>{esc(r['name'])}</name><description>{esc(label)} · {esc(r['kind'])} · {r['length_km']} km"
            f"</description><styleUrl>#c{r.get('core') or 0}</styleUrl><LineString><tessellate>1</tessellate>"
            f"<coordinates>{coords}</coordinates></LineString></Placemark>")
    for m in markers:
        parts.append(f"<Placemark><name>{esc(m['name'] or m['kind'])}</name><description>{esc(m['kind'])}</description>"
                     f"<Point><coordinates>{m['lng']:.6f},{m['lat']:.6f},0</coordinates></Point></Placemark>")
    doc = (f'<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
           f"<name>{esc(name)}</name>{styles}{''.join(parts)}</Document></kml>")
    return doc.encode("utf-8")
