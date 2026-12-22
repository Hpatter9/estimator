"""Forefront's own line-item estimate: "<Last Name> - Itemized Estimate.pdf".

Room by room, in Forefront's layout and Forefront's wording (our_wording.py), with the floor plan always in it:
a cover with the job, the floor plans and what each room costs; then each level with its plan; then each room with
its measurements, the plan with that room shaded (highlight_room.py, from sketches[].rooms in estimate.json), and
its line items under trade headings with the estimator's notes; then totals by trade.

It carries what the Xactimate-format PDF carries (rooms, sizes, every line with quantity, price, O&P and total) but
shares none of its layout, wording or marks. Same money: quantity x price, O&P per line, no markup.
"""
import io
from collections import OrderedDict
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)
from xml.sax.saxutils import escape

from our_wording import ours

ASSETS = Path(__file__).resolve().parent.parent / "assets"
NAVY = colors.HexColor("#16324a")
INK = colors.HexColor("#1f2933")
BODY = colors.HexColor("#3e4c59")
MUTED = colors.HexColor("#7b8794")
PALE = colors.HexColor("#eef2f6")
RULE = colors.HexColor("#c9d2dc")
HAIR = colors.HexColor("#e4e9ef")
SKY = colors.HexColor("#4a90c2")
PAGE_W, PAGE_H = letter
M = 0.6 * inch
W = PAGE_W - 2 * M
TITLE = "Itemized Estimate"
WHOLE = "Whole job"


def S(name, **kw):
    base = dict(fontName="Helvetica", fontSize=8.6, leading=11.2, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


P = S("p")
PB = S("pb", fontName="Helvetica-Bold")
NUM = S("num", alignment=TA_RIGHT)
NUMB = S("numb", alignment=TA_RIGHT, fontName="Helvetica-Bold")
LAB = S("lab", fontName="Helvetica-Bold", fontSize=6.3, leading=8.5, textColor=MUTED)
LABR = S("labr", fontName="Helvetica-Bold", fontSize=6.3, leading=8.5, textColor=MUTED, alignment=TA_RIGHT)
VAL = S("val", fontName="Helvetica-Bold", fontSize=9, leading=11.5)
SUB = S("sub", fontSize=7.8, leading=10.2, textColor=BODY)
WHY = S("why", fontName="Helvetica-Oblique", fontSize=7.3, leading=9.2, textColor=MUTED)
TRADE = S("trade", fontName="Helvetica-Bold", fontSize=6.8, leading=9, textColor=SKY)
ROOM = S("room", fontName="Helvetica-Bold", fontSize=12.5, leading=15, textColor=NAVY)
ROOMR = S("roomr", fontName="Helvetica-Bold", fontSize=12.5, leading=15, textColor=NAVY, alignment=TA_RIGHT)
LEVEL = S("level", fontName="Helvetica-Bold", fontSize=12.5, leading=15, textColor=colors.white)
LEVELR = S("levelr", fontName="Helvetica-Bold", fontSize=12.5, leading=15, textColor=colors.white, alignment=TA_RIGHT)
BIG = S("big", fontName="Helvetica-Bold", fontSize=19, leading=23, textColor=NAVY)
FOOT = S("foot", fontSize=7.2, leading=9.5, textColor=MUTED)


def esc(s):
    return escape(str(s or ""))


def money(v):
    return f"${v:,.2f}"


def qty(v):
    return f"{float(v):,.2f}".rstrip("0").rstrip(".")


def up(s):
    return esc(s).upper()


class Picture(Flowable):
    """An image fitted inside a box, centered, with an optional thin frame."""

    def __init__(self, img, w, h, frame=True, pad=4):
        super().__init__()
        self.img, self.w, self.h, self.frame, self.pad = ImageReader(img), w, h, frame, pad

    def wrap(self, aw, ah):
        return self.w, self.h

    def draw(self):
        c = self.canv
        if self.frame:
            c.setStrokeColor(RULE)
            c.setLineWidth(0.7)
            c.roundRect(0, 0, self.w, self.h, 4, stroke=1, fill=0)
        iw, ih = self.img.getSize()
        k = min((self.w - 2 * self.pad) / iw, (self.h - 2 * self.pad) / ih)
        c.drawImage(self.img, (self.w - iw * k) / 2, (self.h - ih * k) / 2, iw * k, ih * k, mask="auto")


def plain(t, extra=()):
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                           ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), *extra]))
    return t


def fit(text, font, size, width):
    """The text, cut short with "..." when it's wider than the space."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "...", font, size) > width:
        text = text[:-1]
    return text.rstrip(" ·") + "..."


def make_doc(path, company, sub):
    band = 0.95 * inch
    logo = ASSETS / "logo.png"

    def footer(c, doc):
        c.saveState()
        c.setFont("Helvetica", 7.2)
        c.setFillColor(colors.HexColor("#9aa5b1"))
        right = f"{company.get('name', '')} | Page {doc.page}"
        c.drawString(M, 0.4 * inch, fit(f"{TITLE} · {sub}", "Helvetica", 7.2, W - stringWidth(right, "Helvetica", 7.2) - 14))
        c.drawRightString(PAGE_W - M, 0.4 * inch, right)
        c.restoreState()

    def first(c, doc):
        c.saveState()
        c.setFillColor(NAVY)
        c.rect(0, PAGE_H - band, PAGE_W, band, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(M, PAGE_H - 0.5 * inch, TITLE)
        c.setFillColor(colors.HexColor("#d5dde6"))
        c.setFont("Helvetica", 8.5)
        h = 0.38 * inch
        w = h * 800 / 123
        c.drawString(M, PAGE_H - 0.72 * inch, fit(sub, "Helvetica", 8.5, W - w - 14))
        if logo.exists():
            c.drawImage(str(logo), PAGE_W - M - w, PAGE_H - 0.66 * inch, w, h, mask="auto")
        c.restoreState()
        footer(c, doc)

    doc = BaseDocTemplate(str(path), pagesize=letter, title=TITLE, leftMargin=M, rightMargin=M,
                          topMargin=0.55 * inch, bottomMargin=0.65 * inch)
    pad = dict(leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    f1 = Frame(M, 0.65 * inch, W, PAGE_H - band - 0.18 * inch - 0.65 * inch, id="f1", **pad)
    f2 = Frame(M, 0.65 * inch, W, PAGE_H - 1.2 * inch, id="f2", **pad)
    doc.addPageTemplates([PageTemplate("first", [f1], onPage=first, autoNextPageTemplate="later"),
                          PageTemplate("later", [f2], onPage=footer)])
    return doc


def _sketches(d):
    """The floor plans that can be opened: {title lower: sketch dict}, in order."""
    out = OrderedDict()
    for s in d.get("sketches") or []:
        img = s.get("image")
        if img and Path(img).exists():
            out[str(s.get("title", "")).strip().lower()] = s
    return out


def _shaded(sketch, room):
    """The plan with this room shaded, as PNG bytes; None when the estimate doesn't say where the room is."""
    spec = next((v for k, v in (sketch.get("rooms") or {}).items() if k.strip().lower() == room.strip().lower()), None)
    if not spec:
        return None
    try:
        from highlight_room import highlight
        b = io.BytesIO()
        others = [(v or {}).get("at") for v in sketch["rooms"].values() if v is not spec]
        highlight(sketch["image"], spec, scale=3, others=others, name=room).save(b, "PNG")
        b.seek(0)
        return b
    except Exception:
        return None


def _measures(r):
    floor = float(r.get("floor_sf") or 0)
    fp = float(r.get("floor_perimeter_lf") or 0)
    rows = [("Floor", f"{floor:,.0f} SF"), ("Walls", f"{float(r.get('wall_sf') or 0):,.0f} SF"),
            ("Ceiling", f"{float(r.get('ceiling_sf') or floor):,.0f} SF"), ("Floor perimeter", f"{fp:,.1f} LF"),
            ("Ceiling perimeter", f"{float(r.get('ceiling_perimeter_lf') or fp):,.1f} LF")]
    if r.get("height_ft"):
        rows.append(("Ceiling height", f"{float(r['height_ft']):g} ft"))
    return [x for x in rows if not x[1].startswith(("0 ", "0.0 "))]


def without_split(job) -> list[str]:
    """The lines with no material / labor split on file; the two columns print only when there are none."""
    from labor_minimums import material
    plist = str(job.d.get("price_list") or "").strip().upper()
    return list(OrderedDict.fromkeys(i["description"] for _, i in job.items() if job.ext(i) and material(i, plist) is None))


def material_split(job):
    """{id(line): its material cost}, or None when any line's split isn't known (never a guess)."""
    from labor_minimums import material
    if without_split(job):
        return None
    plist = str(job.d.get("price_list") or "").strip().upper()
    return {id(i): round(float(i.get("quantity") or 0) * (material(i, plist) or 0) + 1e-9, 2) for _, i in job.items()}


def render_itemized(job, company, path):
    d = job.d
    x = {**company.get("xactimate", {}), **(d.get("xactimate") or {})}
    oh = float(d.get("overhead_pct", company.get("overhead_pct", 10)))
    pr = float(d.get("profit_pct", company.get("profit_pct", 10)))
    rooms = {r["name"].strip().lower(): r for r in d.get("rooms", []) if r.get("name")}
    sketches = _sketches(d)
    default_area = d.get("level") or ""
    when = f"{job.date:%B} {job.date.day}, {job.date.year}"
    sub = " · ".join(v for v in (d.get("estimate_number"), when) if v)

    def area_of(s):
        if job.units and (s.get("area") or s.get("option")):
            return s.get("area") or s["option"]         # a unit's own General Conditions count in that unit's total
        if any(w in s["name"].lower() for w in ("general conditions", "labor minimum")):
            return WHOLE
        return s.get("area") or default_area or "Rooms"

    def sec_total(s):
        return round(sum(job.line_total(i) for i in s.get("items", [])), 2)

    def tot(secs):
        return round(sum(sec_total(s) for s in secs), 2)

    # The parts of the job: each level, the whole-job items last, then any options on their own.
    counted = [s for s in job.sections if s.get("items") and (job.units or not s.get("option"))]
    extra = [s for s in job.sections if s.get("items") and s.get("option") and not job.units]
    parts = OrderedDict()
    for s in counted:
        parts.setdefault(area_of(s), []).append(s)
    if WHOLE in parts:
        parts.move_to_end(WHOLE)
    options = OrderedDict()
    for s in extra:
        options.setdefault(s["option"], []).append(s)

    items = [i for s in counted for i in s["items"]]
    work = round(sum(job.ext(i) for i in items), 2)
    op = round(sum(job.op(i) for i in items), 2)
    tax = round(sum(job.tax(i) for i in items), 2)
    overhead = round(op * oh / (oh + pr), 2) if oh + pr else 0.0
    grand = round(work + op + tax, 2)
    has_tax = tax > 0

    parted = material_split(job) if d.get("material_labor") else None

    story = []
    if job.preliminary:
        story += [plain(Table([[Paragraph(f"<b>{esc(job.preliminary.split('. ')[0])}.</b> {esc(job.preliminary.split('. ', 1)[1])}", SUB)]], colWidths=[W]),
                        [("BACKGROUND", (0, 0), (-1, -1), PALE), ("LINEBEFORE", (0, 0), (0, -1), 3, SKY), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                         ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]), Spacer(1, 7)]

    # ---- cover: who, the plans, what each room costs
    levels = [a for a in parts if a != WHOLE]
    nrooms = sum(len(v) for a, v in parts.items() if a != WHOLE)
    claim = d.get("claim_number")
    loss = d.get("type_of_estimate")
    facts = [("Prepared for", d.get("customer", ""), d.get("address", "")),
             ("Insurance claim", claim, " · ".join(v for v in (d.get("carrier"), f"Type of loss: {loss}" if loss else "") if v)) if claim
             else ("Project", d.get("project") or (f"{loss} repair" if loss else "Repair"), ""),
             ("Areas", ", ".join(levels) if levels and len(levels) <= 3 else f"{len(levels)} areas", f"{nrooms} room{'' if nrooms == 1 else 's'}"),
             ("Estimator", x.get("estimator") or company.get("estimator", ""),
              "<br/>".join(esc(v) for v in (x.get("business_phone") or company.get("phone"), x.get("email") or company.get("email")) if v))]
    cells = [[[Paragraph(up(a), LAB), Paragraph(esc(b), VAL), Paragraph(c if "<br/>" in str(c) else esc(c), SUB)] for a, b, c in facts]]
    story.append(plain(Table(cells, colWidths=[W * 0.3, W * 0.24, W * 0.2, W * 0.26]),
                       [("BOX", (0, 0), (-1, -1), 0.7, RULE), ("LINEAFTER", (0, 0), (-2, -1), 0.7, RULE),
                        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(Spacer(1, 9))
    shown = list(sketches.values())[:4]
    if shown:
        per = 2 if len(shown) > 1 else 1
        cw = (W - (per - 1) * 8) / per
        h = 2.9 * inch if len(shown) <= 2 else 2.1 * inch
        rows = []
        for k in range(0, len(shown), per):
            row = shown[k:k + per]
            rows.append([[Paragraph(up(f"Floor plan · {s.get('title', '')}"), LAB), Spacer(1, 2), Picture(s["image"], cw, h)] for s in row] + [""] * (per - len(row)))
        t = Table(rows, colWidths=[cw + (8 if n < per - 1 else 0) for n in range(per)])
        t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(t)
        story.append(Spacer(1, 4))

    rr = [[Paragraph("ROOM", LAB), Paragraph("TOTAL", LABR)]]
    st = [("LINEBELOW", (0, 0), (-1, 0), 0.8, INK)]
    for a, secs in parts.items():
        if len(parts) > 1:
            rr.append([Paragraph(up(a), LAB), ""])
            st.append(("TOPPADDING", (0, len(rr) - 1), (-1, len(rr) - 1), 6))
        for s in secs:
            rr.append([Paragraph(esc(s["name"]), P), Paragraph(money(sec_total(s)), NUM)])
            st.append(("LINEBELOW", (0, len(rr) - 1), (-1, len(rr) - 1), 0.5, HAIR))
    left = plain(Table(rr, colWidths=[W * 0.42, W * 0.16]), st)
    lines = [f"Work {money(work)}", f"Overhead ({oh:g}%) {money(overhead)}", f"Profit ({pr:g}%) {money(round(op - overhead, 2))}"]
    if has_tax:
        lines.append(f"Sales tax {money(tax)}")
    box = Table([[[Paragraph("TOTAL ESTIMATE", LAB), Paragraph(money(grand), BIG), Spacer(1, 3), Paragraph("<br/>".join(lines), SUB)]]], colWidths=[W * 0.36])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("LINEBEFORE", (0, 0), (0, -1), 3, SKY),
                             ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
    both = Table([[left, "", box]], colWidths=[W * 0.58, W * 0.06, W * 0.36])
    both.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(both)
    if options:
        story.append(Spacer(1, 6))
        story.append(Paragraph("Not in the total above, priced separately: " + "; ".join(f"{esc(o)} {money(tot(v))}" for o, v in options.items()) + ".", SUB))

    # ---- the line items
    cols = [W - 4.02 * inch, 0.72 * inch, 0.8 * inch, 0.85 * inch, 0.75 * inch, 0.9 * inch]
    heads = ["WHAT WE'LL DO", "QUANTITY", "UNIT PRICE", "AMOUNT", "O&amp;P", "TOTAL"]
    if parted:              # material and labor stand in for the amount: together they are it
        cols = [W - 4.72 * inch, 0.7 * inch, 0.76 * inch, 0.82 * inch, 0.82 * inch, 0.74 * inch, 0.88 * inch]
        heads[3:4] = ["MATERIAL", "LABOR"]

    def amounts(its):
        """The money cells between the unit price and the O&P for these lines."""
        whole = round(sum(job.ext(i) for i in its), 2)
        if not parted:
            return [money(whole)]
        mat = round(sum(parted[id(i)] for i in its), 2)
        return [money(mat), money(round(whole - mat, 2))]

    def room_block(s, sketch):
        out = []
        head = Table([[Paragraph(esc(s["name"]), ROOM), Paragraph(money(sec_total(s)), ROOMR)]], colWidths=[W * 0.7, W * 0.3])
        head.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 2, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                  ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        top = [head]
        ms = _measures(rooms[s["name"].strip().lower()]) if s["name"].strip().lower() in rooms else []
        pic = _shaded(sketch, s["name"]) if sketch else None
        mw = W - (1.7 * inch if pic else 0)
        grid = None
        if ms:
            n = 3 if pic else 6
            rows = [[[Paragraph(up(k), LAB), Paragraph(esc(v), PB)] for k, v in ms[r:r + n]] + [""] * (n - len(ms[r:r + n])) for r in range(0, len(ms), n)]
            grid = plain(Table(rows, colWidths=[mw / n] * n), [("BACKGROUND", (0, 0), (-1, -1), PALE), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)])
        if pic:
            side = grid or Paragraph("This room is the one shaded on the plan.", SUB)
            t = Table([[Picture(pic, 1.58 * inch, 1.2 * inch, pad=3), side]], colWidths=[1.7 * inch, mw])
            t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                   ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            top.append(t)
        elif grid:
            top += [grid, Spacer(1, 3)]
        rows = [[Paragraph(h, LAB if n == 0 else LABR) for n, h in enumerate(heads)]]
        style = [("LINEBELOW", (0, 0), (-1, 0), 0.8, INK)]
        by_trade = OrderedDict()
        for i in s["items"]:
            by_trade.setdefault(i.get("trade") or "General", []).append(i)
        for trade, its in sorted(by_trade.items(), key=lambda x: job.trade_key(x[0])):
            rows.append([Paragraph(up(trade), TRADE)] + [""] * (len(heads) - 1))
            style += [("SPAN", (0, len(rows) - 1), (-1, len(rows) - 1)), ("TOPPADDING", (0, len(rows) - 1), (-1, len(rows) - 1), 6),
                      ("BOTTOMPADDING", (0, len(rows) - 1), (-1, len(rows) - 1), 1), ("NOSPLIT", (0, len(rows) - 1), (-1, len(rows)))]
            for i in its:
                what = [Paragraph(esc(ours(i)), P)]
                if i.get("note"):
                    what.append(Paragraph(esc(i["note"]), WHY))
                rows.append([what, Paragraph(f"{qty(i.get('quantity', 0))} {esc(i.get('unit', ''))}", NUM), Paragraph(money(float(i.get("unit_price", 0))), NUM),
                             *(Paragraph(v, NUM) for v in amounts([i])), Paragraph(money(job.op(i)), NUM), Paragraph(money(job.line_total(i)), NUMB)])
                style.append(("LINEBELOW", (0, len(rows) - 1), (-1, len(rows) - 1), 0.5, HAIR))
        its = s["items"]
        rows.append([Paragraph(f"{esc(s['name'])} total", PB), "", "", *(Paragraph(v, NUMB) for v in amounts(its)),
                     Paragraph(money(round(sum(job.op(i) for i in its), 2)), NUMB), Paragraph(money(sec_total(s)), NUMB)])
        style.append(("LINEABOVE", (0, len(rows) - 1), (-1, len(rows) - 1), 1, INK))
        table = plain(Table(rows, colWidths=cols, repeatRows=1), style)
        if len(rows) <= 9:
            out.append(KeepTogether(top + [table]))
        else:
            out += [CondPageBreak(2.6 * inch), *top, table]
        out.append(Spacer(1, 12))
        return out

    def level_bar(name, amount, sketch, secs, note=""):
        bar = Table([[Paragraph(esc(name), LEVEL), Paragraph(money(amount), LEVELR)]], colWidths=[W * 0.7, W * 0.3])
        bar.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 12), ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                                 ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
        out = [bar, Spacer(1, 8)]
        if note:
            out += [Paragraph(esc(note), SUB), Spacer(1, 6)]
        if sketch:
            lst = [[Paragraph("ROOMS ON THIS LEVEL", LAB), ""]] + [[Paragraph(esc(s["name"]), P), Paragraph(money(sec_total(s)), NUMB)] for s in secs]
            lt = plain(Table(lst, colWidths=[W * 0.36, W * 0.16]), [("LINEBELOW", (0, 1), (-1, -1), 0.5, HAIR)])
            t = Table([[Picture(sketch["image"], 3.1 * inch, 2.4 * inch), "", lt]], colWidths=[3.1 * inch, W - 3.1 * inch - W * 0.52, W * 0.52])
            t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            out += [t, Spacer(1, 10)]
        return out

    for a, secs in parts.items():
        sketch = sketches.get(a.strip().lower()) or (sketches.get(default_area.strip().lower()) if a != WHOLE else None) or (list(sketches.values())[0] if len(sketches) == 1 and a != WHOLE else None)
        if a == WHOLE:
            story.append(CondPageBreak(3 * inch))
            story.append(Spacer(1, 6))
        else:
            story.append(PageBreak())
        story += level_bar(a, tot(secs), sketch, secs)
        for s in secs:
            story += room_block(s, sketch)
    for o, secs in options.items():
        story += [CondPageBreak(3 * inch), Spacer(1, 10)]     # a short option shares the page
        story += level_bar(f"Optional: {o}", tot(secs), None, secs, "Priced separately. Not included in the total estimate.")
        for s in secs:
            story += room_block(s, sketches.get(str(s.get("area") or default_area).strip().lower()))

    # ---- totals by trade
    by = OrderedDict()
    for i in items:
        by.setdefault(i.get("trade") or "General", []).append(i)
    rows = [[Paragraph("TRADE", LAB), Paragraph("AMOUNT", LABR), Paragraph("O&amp;P", LABR), Paragraph("TOTAL", LABR)]]
    for t, its in sorted(by.items(), key=lambda x: job.trade_key(x[0])):
        rows.append([Paragraph(esc(t), P), Paragraph(money(round(sum(job.ext(i) for i in its), 2)), NUM), Paragraph(money(round(sum(job.op(i) for i in its), 2)), NUM),
                     Paragraph(money(round(sum(job.line_total(i) for i in its), 2)), NUMB)])
    rows.append([Paragraph("Total Estimate", PB), Paragraph(money(work), NUMB), Paragraph(money(op), NUMB), Paragraph(money(grand), NUMB)])
    tt = plain(Table(rows, colWidths=[W - 3.3 * inch, 1.1 * inch, 1.1 * inch, 1.1 * inch]),
               [("LINEBELOW", (0, 0), (-1, 0), 0.8, INK), ("LINEBELOW", (0, 1), (-1, -2), 0.5, HAIR), ("LINEABOVE", (0, -1), (-1, -1), 1, INK)])
    head = Table([[Paragraph("Totals by trade", ROOM)]], colWidths=[W])
    head.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 2, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 5)]))
    if parted:
        mat = round(sum(parted[id(i)] for i in items), 2)
        lab = f" Of the {money(work)} of work, {money(mat)} is material and {money(round(work - mat, 2))} is labor and equipment."
    note = (f"Prices include labor and materials.{lab if parted else ''} Overhead ({oh:g}%) and profit ({pr:g}%) are shown on each line"
            + (f", and sales tax ({money(tax)} in all) is included in each line's total where it applies" if has_tax else "")
            + ". Room sizes are from the on-site measurements shown on the floor plans.")
    story.append(KeepTogether([head, tt, Spacer(1, 8), Paragraph(note, FOOT)]))

    make_doc(path, company, sub).build(story)
    return grand
