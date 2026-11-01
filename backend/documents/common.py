"""Shared building blocks for the PDF documents (reportlab).

Renderers in this package take plain dicts (see builders.py) so they can be
tested without a database.
"""
from decimal import ROUND_HALF_UP, Decimal
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import Flowable, Image, Paragraph, Table, TableStyle
from xml.sax.saxutils import escape

PAGE = A4
MARGIN = 16 * mm
WIDTH = PAGE[0] - 2 * MARGIN

INK = colors.HexColor("#1d1d1b")
MUTED = colors.HexColor("#6b6a64")
LINE = colors.HexColor("#d9d7cf")
SOFT = colors.HexColor("#f4f3ef")
ACCENT = colors.HexColor("#0f6b5c")
GOOD = colors.HexColor("#14804a")
BAD = colors.HexColor("#b42318")

_ss = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_ss["Normal"], fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.5, leading=9.5, textColor=MUTED)
BOLD = ParagraphStyle("bold", parent=BODY, fontName="Helvetica-Bold")
RIGHT = ParagraphStyle("right", parent=BODY, alignment=TA_RIGHT)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=18, leading=22)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=11, leading=14, spaceBefore=10, spaceAfter=4)
LABEL = ParagraphStyle("label", parent=BODY, fontSize=7, leading=9, textColor=MUTED)


def P(text, style=BODY):
    """Paragraph from plain text (escaped; newlines kept)."""
    return Paragraph(escape(str(text if text is not None else "")).replace("\n", "<br/>"), style)


def PM(markup, style=BODY):
    """Paragraph from trusted markup (callers escape dynamic parts with esc())."""
    return Paragraph(markup, style)


def esc(text):
    return escape(str(text if text is not None else ""))


def num(x, places=2):
    if x is None or x == "":
        return "—"
    d = Decimal(str(x)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return f"{d:,.{places}f}"


_ONES = ("", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
         "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
_TENS = ("", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def _words(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else "")
    if n < 1000:
        rest = n % 100
        return _ONES[n // 100] + " hundred" + (" and " + _words(rest) if rest else "")
    for size, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= size:
            head, rest = divmod(n, size)
            tail = ""
            if rest:
                tail = (" and " if rest < 100 else ", ") + _words(rest)
            return _words(head) + " " + name + tail
    return ""


def amount_in_words(amount, currency="Kenya Shillings"):
    d = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole = int(d)
    cents = int((d - whole) * 100)
    text = (_words(whole) or "zero")
    out = f"{currency} {text}"
    if cents:
        out += f" and {_words(cents)} cents"
    out += " only"
    return out[0].upper() + out[1:]


def table(rows, widths, header=True, zebra=False, extra=()):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 8.5),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        style += [
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
            ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
        ]
    style.append(("LINEBELOW", (0, 1 if header else 0), (-1, -1), 0.25, LINE))
    if zebra:
        for i in range(1 if header else 0, len(rows)):
            if i % 2 == 0:
                style.append(("BACKGROUND", (0, i), (-1, i), SOFT))
    t.setStyle(TableStyle(style + list(extra)))
    return t


def info_grid(pairs, cols=3):
    """Label/value cells in a grid: [(label, value), ...]."""
    cells = [[PM(f"{esc(k)}", LABEL), P(v if v not in (None, "") else "—", BOLD if i < 0 else BODY)]
             for i, (k, v) in enumerate(pairs)]
    rows = []
    for i in range(0, len(cells), cols):
        chunk = cells[i:i + cols]
        while len(chunk) < cols:
            chunk.append(["", ""])
        rows.append([[c[0], c[1]] for c in chunk])
    t = Table(rows, colWidths=[WIDTH / cols] * cols)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


class Signature(Flowable):
    """Draws pen strokes ([[x, y], ...] per stroke) scaled into a box; blank line when there are none."""

    def __init__(self, strokes, width=60 * mm, height=20 * mm):
        super().__init__()
        self.strokes = [s for s in (strokes or []) if s]
        self.width, self.height = width, height

    def draw(self):
        c = self.canv
        c.setStrokeColor(LINE)
        c.setLineWidth(0.6)
        c.line(0, 0, self.width, 0)
        pts = [p for s in self.strokes for p in s if isinstance(p, (list, tuple)) and len(p) >= 2]
        if not pts:
            return
        xs, ys = [float(p[0]) for p in pts], [float(p[1]) for p in pts]
        x0, y0 = min(xs), min(ys)
        w, h = max(max(xs) - x0, 1), max(max(ys) - y0, 1)
        pad = 2
        scale = min((self.width - 2 * pad) / w, (self.height - 2 * pad) / h)
        ox = (self.width - w * scale) / 2
        c.setStrokeColor(colors.HexColor("#1a2b6d"))
        c.setLineWidth(1.1)
        c.setLineCap(1)
        c.setLineJoin(1)
        for s in self.strokes:
            sp = [p for p in s if isinstance(p, (list, tuple)) and len(p) >= 2]
            if len(sp) == 1:
                x, y = sp[0]
                c.circle(ox + (float(x) - x0) * scale, pad + (h - (float(y) - y0)) * scale, 0.6, fill=1, stroke=0)
                continue
            path = c.beginPath()
            for i, (x, y) in enumerate((float(p[0]), float(p[1])) for p in sp):
                X, Y = ox + (x - x0) * scale, pad + (h - (y - y0)) * scale  # screen y grows downwards
                path.moveTo(X, Y) if i == 0 else path.lineTo(X, Y)
            c.drawPath(path, stroke=1, fill=0)


def signature_block(sigs, cols=2):
    """sigs: [{role, name, strokes, date}] — strokes may be empty for a wet signature."""
    cw = WIDTH / cols
    cells = []
    for s in sigs:
        cells.append([
            Signature(s.get("strokes"), width=cw - 12 * mm),
            P(s.get("name") or "Name: ______________________", BOLD if s.get("name") else SMALL),
            P(f"{s.get('role', '')}" + (f" · {s['date']}" if s.get("date") else "  ·  Date: ____________"), SMALL),
        ])
    rows = [cells[i:i + cols] for i in range(0, len(cells), cols)]
    for r in rows:
        while len(r) < cols:
            r.append("")
    t = Table(rows, colWidths=[cw] * cols)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 8)]))
    return t


def logo_flowable(path, max_w=42 * mm, max_h=18 * mm):
    if not path or not Path(path).exists():
        return None
    try:
        img = Image(path)
        iw, ih = img.imageWidth, img.imageHeight
        s = min(max_w / iw, max_h / ih)
        img.drawWidth, img.drawHeight = iw * s, ih * s
        img.hAlign = "LEFT"
        return img
    except Exception:  # unreadable image: leave the logo out rather than fail the document
        return None


def _prepared_photo(path, longest=1400):
    """Upright (EXIF rotation applied), downsized JPEG in memory, so phone photos print the right way up
    and the PDF stays small."""
    from PIL import Image as PILImage, ImageOps

    with PILImage.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((longest, longest))
        buf = BytesIO()
        im.save(buf, "JPEG", quality=78, optimize=True)
    buf.seek(0)
    return buf


def photo_flowable(path, max_w, max_h):
    if not path or not Path(path).exists():
        return None
    try:
        img = Image(_prepared_photo(path))
        iw, ih = img.imageWidth, img.imageHeight
        s = min(max_w / iw, max_h / ih)
        img.drawWidth, img.drawHeight = iw * s, ih * s
        return img
    except Exception:
        return None


def letterhead(company, title, subtitle_lines):
    """Company block on the left, document title on the right."""
    left = []
    logo = logo_flowable(company.get("logo_path"))
    if logo:
        left.append(logo)
    left.append(P(company.get("name") or "", ParagraphStyle("co", parent=BOLD, fontSize=11, leading=14)))
    details = [company.get("address"), " · ".join(x for x in (
        company.get("phone"), company.get("email")) if x), f"KRA PIN {company['kra_pin']}" if company.get("kra_pin") else ""]
    left.append(P("\n".join(d for d in details if d), SMALL))
    size = 18 if len(title) <= 16 else 13.5
    right = [P(title, ParagraphStyle("t", parent=H1, alignment=TA_RIGHT, fontSize=size, leading=size + 4))]
    for ln in subtitle_lines:
        right.append(PM(ln, RIGHT))
    t = Table([[left, right]], colWidths=[WIDTH * 0.55, WIDTH * 0.45])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("LINEBELOW", (0, 0), (-1, 0), 1.2, ACCENT),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return t


def make_canvas(footer_left, watermark=None):
    """Canvas class with 'Page x of y', a footer and an optional diagonal watermark."""

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self._pages = []

        def showPage(self):
            self._pages.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._pages)
            for state in self._pages:
                self.__dict__.update(state)
                self._decorate(total)
                super().showPage()
            super().save()

        def _decorate(self, total):
            self.saveState()
            if watermark:
                self.setFillColor(colors.Color(0.75, 0.1, 0.1, alpha=0.09))
                self.setFont("Helvetica-Bold", 96)
                self.translate(PAGE[0] / 2, PAGE[1] / 2)
                self.rotate(35)
                self.drawCentredString(0, -30, watermark)
                self.rotate(-35)
                self.translate(-PAGE[0] / 2, -PAGE[1] / 2)
            self.setFont("Helvetica", 7)
            self.setFillColor(MUTED)
            self.setStrokeColor(LINE)
            self.line(MARGIN, 11 * mm, PAGE[0] - MARGIN, 11 * mm)
            self.drawString(MARGIN, 7.5 * mm, footer_left)
            self.drawRightString(PAGE[0] - MARGIN, 7.5 * mm, f"Page {self._pageNumber} of {total}")
            self.restoreState()

    return NumberedCanvas


def build_pdf(story, title, footer_left, watermark=None, author=""):
    from reportlab.platypus import SimpleDocTemplate

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=PAGE, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
                            bottomMargin=18 * mm, title=title, author=author, creator="Fibre Build Tracker")
    doc.build(story, canvasmaker=make_canvas(footer_left, watermark))
    return buf.getvalue()
