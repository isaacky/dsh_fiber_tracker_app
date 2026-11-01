"""Tax invoice PDF for one hub, with annexes listing the equipment and institutions it covers."""
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, PageBreak, Spacer, Table, TableStyle

from .common import (
    BOLD, BODY, H2, INK, LINE, SMALL, SOFT, WIDTH, P, PM, amount_in_words, build_pdf, esc,
    info_grid, letterhead, num, signature_block, table,
)

WATERMARK = {"draft": "DRAFT", "rejected": "REJECTED"}


def render_invoice(d):
    """d: dict from builders.invoice_data()."""
    co, hub = d["company"], d["hub"]
    story = [letterhead(co, "TAX INVOICE", [
        f"<b>{esc(d['number'])}</b>",
        f"Date: {esc(d['date'])}",
        *( [f"Due: {esc(d['due_date'])}"] if d.get("due_date") else []),
        f"Status: {esc(d['status_label'])}",
    ]), Spacer(1, 6 * mm)]

    bill = [P("BILL TO", SMALL), P(d["client"]["name"], BOLD), P(d["client"].get("address") or "", BODY)]
    if d["client"].get("kra_pin"):
        bill.append(P(f"KRA PIN {d['client']['kra_pin']}", SMALL))
    proj = [P("PROJECT", SMALL), P(d.get("programme") or "National Optic Fibre Backbone — last-mile connectivity", BOLD),
            P(f"Hub {hub['name']} ({hub['code']}), {hub['county']} County", BODY)]
    if hub.get("admin_region"):
        proj.append(P(f"ICTA region: {hub['admin_region']}", SMALL))
    t = Table([[bill, proj]], colWidths=[WIDTH / 2 - 3 * mm, WIDTH / 2 + 3 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    story += [t, Spacer(1, 6 * mm)]

    rows = [["#", "Description", "Qty", "Unit", "Rate (KES)", "Amount (KES)"]]
    for i, l in enumerate(d["lines"], 1):
        rows.append([str(i), P(l["description"]), num(l["quantity"], 3 if l["unit"] == "km" else 0), l["unit"],
                     num(l["rate"]), num(l["amount"])])
    n = len(rows)
    totals = [
        ("Subtotal", num(d["subtotal"]), False),
        (f"Less retention ({num(d['retention_percent'], 1)}%)", f"({num(d['retention'])})", False),
        ("Net works value", num(d["net"]), False),
        (f"VAT ({num(d['vat_percent'], 0)}%)", num(d["vat"]), False),
        ("TOTAL PAYABLE (KES)", num(d["total"]), True),
    ]
    for label, value, strong in totals:
        rows.append(["", "", "", "", label, value])
    w = [8 * mm, WIDTH - 8 * mm - 20 * mm - 13 * mm - 30 * mm - 30 * mm, 20 * mm, 13 * mm, 30 * mm, 30 * mm]
    extra = [("ALIGN", (2, 0), (2, -1), "RIGHT"), ("ALIGN", (4, 0), (-1, -1), "RIGHT"),
             ("LINEBELOW", (0, n - 1), (-1, n - 1), 0.8, INK)]
    for k in range(len(totals)):
        r = n + k
        extra += [("SPAN", (0, r), (3, r)), ("LINEBELOW", (0, r), (-1, r), 0, LINE)]
    last = n + len(totals) - 1
    extra += [("FONT", (4, last), (-1, last), "Helvetica-Bold", 9.5), ("LINEABOVE", (4, last), (-1, last), 0.8, INK),
              ("BACKGROUND", (4, last), (-1, last), SOFT), ("LINEBELOW", (4, last), (-1, last), 0.8, INK)]
    story.append(table(rows, w, extra=extra))
    story += [Spacer(1, 3 * mm), PM(f"<b>Amount in words:</b> {esc(amount_in_words(d['total']))}", BODY), Spacer(1, 2 * mm)]
    if d.get("retention", 0):
        story.append(P(f"Retention of KES {num(d['retention'])} is held in accordance with the contract.", SMALL))

    # basis
    basis = ["Quantities are taken from supervisor-approved daily build logs, capped at the design quantity per "
             "core, and from equipment registered as installed (see annexes)."]
    c = d.get("commissioning")
    if c:
        basis.append(f"Hub commissioned on {c['date']} — certificate {c['number']}"
                     + (f", witnessed by {c['client_representative']} (ICTA)" if c.get("client_representative") else "")
                     + ".")
    story += [PM("<b>Basis of claim</b>", H2), P(" ".join(basis), BODY)]

    bank = d.get("bank") or {}
    if any(bank.values()):
        pairs = [("Bank", bank.get("bank_name")), ("Branch", bank.get("branch")),
                 ("Account name", bank.get("account_name")), ("Account number", bank.get("account_number")),
                 ("SWIFT / bank code", bank.get("swift")), ("Payment terms", d.get("payment_terms"))]
        story += [PM("<b>Payment details</b>", H2), info_grid([p for p in pairs if p[1]], cols=3)]

    status = []
    if d.get("approved"):
        status.append(f"Approved by {d['approved']['by']} (ICTA) on {d['approved']['at']}.")
    if d.get("paid"):
        status.append(f"Paid on {d['paid']['at']}, reference {d['paid']['reference']}.")
    if d.get("rejection_reason"):
        status.append(f"Rejected: {d['rejection_reason']}")
    if status:
        story += [Spacer(1, 3 * mm), P(" ".join(status), BOLD)]

    story.append(KeepTogether([PM("<b>Authorisation</b>", H2), signature_block([
        {"role": f"For {co.get('name') or 'the contractor'}", "name": d.get("prepared_by"), "date": d.get("date")},
        {"role": f"For {d['client']['name']} — certified for payment",
         "name": d["approved"]["by"] if d.get("approved") else None,
         "date": d["approved"]["at"] if d.get("approved") else None},
    ])]))

    # annexes
    eq = d.get("equipment") or []
    inst = d.get("institutions") or []
    built = d.get("build_by_core") or []
    if eq or inst or built:
        story.append(PageBreak())
        story.append(PM(f"<b>Annex — quantities for {esc(d['number'])}</b>", H2))
        story.append(P(f"Hub {hub['name']} ({hub['code']}), {hub['county']} County", SMALL))
    if built:
        rows = [["Core", "Design km", "Approved km built", "Claimed km"]]
        for b in built:
            rows.append([b["label"], num(b["design_km"], 3), num(b["built_km"], 3), num(b["claimed_km"], 3)])
        story += [PM("<b>A. Fibre installed</b>", H2),
                  table(rows, [40 * mm, 40 * mm, 45 * mm, 40 * mm], zebra=True,
                        extra=[("ALIGN", (1, 0), (-1, -1), "RIGHT")])]
    if eq:
        rows = [["#", "Type", "Model", "Serial number", "Location", "Installed"]]
        for i, e in enumerate(eq, 1):
            rows.append([str(i), e["type"], P(e["model"]), e["serial"], P(e.get("location") or "Hub"), e.get("installed_on") or "—"])
        story += [PM(f"<b>B. Equipment installed ({len(eq)})</b>", H2),
                  table(rows, [8 * mm, 18 * mm, 42 * mm, 38 * mm, WIDTH - 128 * mm, 22 * mm], zebra=True)]
    if inst:
        rows = [["#", "Institution", "Category", "Status"]]
        for i, x in enumerate(inst, 1):
            rows.append([str(i), P(x["name"]), x.get("category") or "", "Connected" if x.get("connected") else "Not yet connected"])
        story += [PM(f"<b>C. Institutions served ({len(inst)})</b>", H2),
                  table(rows, [8 * mm, WIDTH - 78 * mm, 40 * mm, 30 * mm], zebra=True)]

    return build_pdf(story, title=f"Invoice {d['number']}",
                     footer_left=f"{co.get('name') or ''} · Invoice {d['number']} · generated {d.get('generated_at', '')}",
                     watermark=WATERMARK.get(d.get("status")), author=co.get("name") or "")
