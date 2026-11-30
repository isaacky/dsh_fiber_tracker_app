"""Pre-commissioning / commissioning certificate (passed) or inspection report (failed)."""
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Spacer, Table, TableStyle

from .common import (
    BAD, BOLD, BODY, GOOD, H2, INK, SMALL, SOFT, WIDTH, P, PM, build_pdf, esc, info_grid, letterhead,
    photo_flowable, signature_block, table,
)

RESULT = {"pass": ("Pass", GOOD), "fail": ("Fail", BAD), "na": ("N/A", None)}


def _equipment_fails(d):
    eq = d.get("equipment") or {}
    return (eq.get("total") or 0) - (eq.get("ok") or 0)


def statement(d):
    hub = d["hub"]
    where = f"hub {hub['name']} ({hub['code']}), {hub['county']} County"
    if d["outcome"] != "passed":
        return (f"The {d['kind_label'].lower()} inspection of {where} on {d['date']} did NOT pass. "
                f"{d['counts']['fail'] + _equipment_fails(d)} item(s) failed and must be corrected before the hub is re-inspected. "
                "This report is not a certificate.")
    if d["kind"] == "pre_commissioning":
        return (f"This is to certify that the fibre network of {where} has been inspected against the "
                f"checklist “{d['template']}” and is complete and fit to proceed to commissioning.")
    if d["kind"] == "commissioning":
        n = d.get("institutions_connected")
        tail = f" {n} institution(s) are connected and in service." if n else ""
        return (f"This is to certify that {where} has been tested and commissioned against the checklist "
                f"“{d['template']}” and is ready for service.{tail}")
    return f"Preventive maintenance inspection of {where} completed against the checklist “{d['template']}”."


def render_certificate(d):
    passed = d["outcome"] == "passed"
    co, hub = d["company"], d["hub"]
    title = (f"{d['kind_label'].upper()} CERTIFICATE" if passed and d["kind"] != "preventive"
             else "INSPECTION REPORT")
    story = [letterhead(co, title, [
        f"<b>{esc(d['number'])}</b>",
        f"Inspection date: {esc(d['date'])}",
        f"Client: {esc(d['client']['name'])}",
    ]), Spacer(1, 6 * mm)]

    colour = GOOD if passed else BAD
    banner = Table([[PM(f"<font color='{colour.hexval().replace('0x', '#')}'><b>"
                        f"{'PASSED' if passed else 'FAILED'}</b></font>", BOLD),
                     P(statement(d), BODY)]], colWidths=[24 * mm, WIDTH - 24 * mm])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                ("LINEBEFORE", (0, 0), (0, -1), 3, colour), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story += [banner, Spacer(1, 5 * mm)]

    c = d["counts"]
    story.append(info_grid([
        ("Hub", f"{hub['name']} ({hub['code']})"), ("County", hub["county"]), ("ICTA region", hub.get("admin_region")),
        ("Design route", f"{hub['design_km']} km" if hub.get("design_km") else None),
        ("Institutions", hub.get("institutions")), ("Checklist", d["template"]),
        ("Inspector", d.get("inspector_name")), ("ICTA representative", d.get("client_representative")),
        ("Result", f"{c['pass']} pass · {c['fail']} fail · {c['na']} N/A"),
    ], cols=3))
    if d.get("previous"):
        story.append(P(f"Re-inspection: the previous {d['kind_label'].lower()} inspection on "
                       f"{d['previous']['date']} ({d['previous']['number']}) failed.", SMALL))

    bs = d.get("build_summary")
    if bs and bs.get("cores"):
        rows = [["Core", "Design km", "Built km", "Approved km", "Built %"]]
        for r in bs["cores"]:
            rows.append([r["label"], f"{r['design_km']:,.3f}", f"{r['built_km']:,.3f}", f"{r['approved_km']:,.3f}",
                         "—" if r.get("pct") is None else f"{r['pct']:.1f}%"])
        t = bs["total"]
        rows.append(["All cores", f"{t['design_km']:,.3f}", f"{t['built_km']:,.3f}", f"{t['approved_km']:,.3f}",
                     "—" if t.get("pct") is None else f"{t['pct']:.1f}%"])
        last = len(rows) - 1
        story += [PM("<b>Fibre built</b>", H2),
                  table(rows, [WIDTH * 0.28] + [WIDTH * 0.18] * 4, extra=[
                      ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("FONT", (0, last), (-1, last), "Helvetica-Bold", 8.5),
                      ("LINEABOVE", (0, last), (-1, last), 0.8, INK)])]

    eq = d.get("equipment")
    if eq is not None:
        story.append(PM(f"<b>Institutions and equipment</b> — {eq['ok']} of {eq['total']} unit(s) installed, "
                        "powered, configured and tested", H2))
        if eq["groups"]:
            yes = lambda v: "Yes" if v else "NO"  # noqa: E731
            rows = [["Place", "Equipment", "Serial", "Installed", "Powered", "Configured", "Tested", "Remark"]]
            extra = []
            for g in eq["groups"]:
                for k, e in enumerate(g["equipment"]):
                    rows.append([P(g["name"], SMALL) if k == 0 else "", P(f"{e['type']} {e['model']}", SMALL),
                                 P(e["serial"], SMALL), yes(e["installed"]), yes(e["powered"]),
                                 yes(e["configured"]), yes(e["tested"]), P(e["remark"], SMALL)])
                    r = len(rows) - 1
                    for col, key in ((3, "installed"), (4, "powered"), (5, "configured"), (6, "tested")):
                        extra += [("TEXTCOLOR", (col, r), (col, r), GOOD if e[key] else BAD)]
                        if not e[key]:
                            extra += [("FONT", (col, r), (col, r), "Helvetica-Bold", 8)]
            w = [32 * mm, 30 * mm, 30 * mm, 15 * mm, 15 * mm, 17 * mm, 13 * mm]
            w.append(WIDTH - sum(w))
            story.append(table(rows, w, extra=extra + [("FONT", (3, 1), (6, -1), "Helvetica", 7.5),
                                                       ("ALIGN", (3, 0), (6, -1), "CENTER"),
                                                       ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7)]))
        else:
            story.append(P("No equipment was registered as installed on this hub.", SMALL))
        if eq["without_equipment"]:
            names = ", ".join(eq["without_equipment"][:40]) + (" …" if len(eq["without_equipment"]) > 40 else "")
            story.append(P(f"Institutions with no equipment registered ({len(eq['without_equipment'])}): {names}", SMALL))

    story.append(PM("<b>Checklist results</b>", H2))
    rows = [["#", "Check", "Result", "Remark"]]
    extra = []
    n = 0
    for sec in d["sections"]:
        if sec["section"]:
            rows.append(["", PM(f"<b>{esc(sec['section'])}</b>", BODY), "", ""])
            r = len(rows) - 1
            extra += [("SPAN", (1, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), SOFT)]
        for it in sec["items"]:
            n += 1
            label, col = RESULT.get(it["result"], (it["result"], None))
            rows.append([str(n), P(it["text"]), label, P(it.get("remark") or "", SMALL)])
            r = len(rows) - 1
            if col is not None:
                extra += [("TEXTCOLOR", (2, r), (2, r), col), ("FONT", (2, r), (2, r), "Helvetica-Bold", 8.5)]
    story.append(table(rows, [9 * mm, WIDTH - 9 * mm - 16 * mm - 55 * mm, 16 * mm, 55 * mm], extra=extra))

    if d.get("remarks"):
        story += [PM("<b>General remarks</b>", H2), P(d["remarks"], BODY)]

    sigs = {s["role"]: s for s in d.get("signatures", [])}
    block = []
    for role, name in (("Inspector", d.get("inspector_name")), ("ICTA representative", d.get("client_representative"))):
        s = sigs.pop(role, None)
        block.append({"role": role, "name": (s or {}).get("name") or name, "strokes": (s or {}).get("strokes"),
                      "date": (s or {}).get("date") or (d["date"] if s else None)})
    block += list(sigs.values())
    story.append(KeepTogether([PM("<b>Signatures</b>", H2), signature_block(block)]))
    if any(b.get("strokes") for b in block):
        story.append(P("Signatures were captured on the field tablet at the time of inspection.", SMALL))

    cw, ch = (WIDTH - 6 * mm) / 2, 70 * mm
    cells = []
    for p in d.get("photos", []):
        img = photo_flowable(p.get("path"), cw - 4 * mm, ch)
        if img is None:  # missing or unreadable file
            continue
        cap = p.get("caption") or ""
        if p.get("taken_at"):
            cap += f" · {p['taken_at']}"
        if p.get("gps"):
            cap += f" · {p['gps']}"
        cells.append([img, P(cap, SMALL)])
    if cells:
        story += [PageBreak(), PM(f"<b>Photo record ({len(cells)})</b>", H2)]
        rows = [cells[i:i + 2] for i in range(0, len(cells), 2)]
        for r in rows:
            if len(r) < 2:
                r.append("")
        if rows:
            t = Table(rows, colWidths=[cw + 3 * mm] * 2)
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            story.append(t)

    return build_pdf(story, title=f"{title.title()} {d['number']}",
                     footer_left=f"{co.get('name') or ''} · {d['number']} · generated {d.get('generated_at', '')}",
                     watermark=None if passed else "FAILED", author=co.get("name") or "")
