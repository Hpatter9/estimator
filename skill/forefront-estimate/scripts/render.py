#!/usr/bin/env python3
"""Turn estimate.json into Forefront's documents (needs only reportlab, which Claude's sandbox has).

    python render.py estimate.json --out /mnt/user-data/outputs
    python render.py estimate.json --out out --only estimate          # estimate | agreement | xactimate | itemized
    python render.py estimate.json --out out --only selections        # the Material Selection Approval sheet

Writes:
    <Last Name> - Reconstruction Estimate.pdf   trades with O&P-inclusive totals, bullets, exclusions, billing
    <Last Name> - Reconstruction Agreement.pdf  same scope + material selections, waivers, terms, signature
    <Last Name> - Xactimate Estimate.pdf        Xactimate-format estimate (Forefront letterhead, rooms, recaps, sketch)
    <Last Name> - Itemized Estimate.pdf             Forefront's own room-by-room line items, our wording, floor plan in it
    <Last Name> - Material Selection Approval.pdf   only with --only selections: the owner's sign-off on finishes

and prints the totals. First it runs the checks in check_estimate.py: a "WRONG" one stops it before any PDF is written,
the "LOOK" ones are printed. The JSON format is in references/estimate_format.md.
Money math: O&P is figured per line (like Xactimate), markup is applied per trade on the customer
documents only, and the billing split rounds half-up with the last payment taking the remainder.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, Image, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"

NAVY = colors.HexColor("#16324a")
INK = colors.HexColor("#1f2933")
BODY = colors.HexColor("#3e4c59")
MUTED = colors.HexColor("#7b8794")
PALE = colors.HexColor("#eef2f6")
RULE = colors.HexColor("#c9d2dc")
SKY = colors.HexColor("#4a90c2")
LIGHT = colors.HexColor("#d5dde6")

TRADE_ORDER = ["Demolition & General Conditions", "Framing", "Insulation & Drywall", "Insulation", "Drywall", "Tile & Waterproofing", "FRP Wall Panels", "Cabinetry & Vanities",
               "Plumbing / Shower", "Plumbing", "Electrical", "Flooring", "Finish Carpentry / Trim", "Appliances",
               "Painting", "Customer Selections"]

PAGE_W, PAGE_H = letter
MARGIN = 0.6 * inch
WIDTH = PAGE_W - 2 * MARGIN


def S(name, **kw) -> ParagraphStyle:
    base = dict(fontName="Helvetica", fontSize=8, leading=11, textColor=INK)
    base.update(kw)
    return ParagraphStyle(name, **base)


BODY_S = S("body")
SMALL = S("small", fontSize=7.5, leading=10, textColor=MUTED)
LABEL = S("label", fontName="Helvetica-Bold", fontSize=6.5, leading=9)
H2 = S("h2", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=NAVY, spaceBefore=12, spaceAfter=6)
H3 = S("h3", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=NAVY, spaceBefore=9, spaceAfter=2)
NOTE = S("note", fontName="Helvetica-Oblique", fontSize=7.5, leading=10, textColor=MUTED)
NOTE_BOX = S("notebox", fontSize=7.5, leading=10, textColor=BODY)
RIGHT = S("right", alignment=TA_RIGHT)


def esc(s) -> str:
    return escape(str(s or ""))


def r2(x: float) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def money(v: float) -> str:
    return f"${v:,.2f}"


def payments(total: float, pcts: list[float]) -> list[float]:
    out = [r2(total * p / 100) for p in pcts[:-1]]
    return out + [r2(total - sum(out))]


# ---------------------------------------------------------------- data

def _key(s) -> str:
    return " ".join(str(s or "").split()).lower()


def apply_choice(data: dict) -> dict:
    """The job as the customer picked it. "accepted_options" (names): those options become part of the base and the
    others drop out; [] is the base only. "owner_doing" (owner_can_do labels): those lines come off."""
    accepted, doing = data.get("accepted_options"), data.get("owner_doing")
    if accepted is None and doing is None:
        return data
    d = dict(data)
    options = {_key(s["option"]): s["option"] for s in data.get("sections", []) if s.get("option")}
    if accepted is not None:
        if data.get("units"):
            raise SystemExit("accepted_options is for optional add-ons; this job is one bid split by unit.")
        take = {_key(o) for o in accepted}
        missing = [o for o in accepted if _key(o) not in options]
        if missing:
            raise SystemExit(f"accepted_options: no option named {', '.join(map(repr, missing))}. "
                             f"The options are: {', '.join(options.values()) or 'none'}.")
        kept = lambda x: not x.get("option") or _key(x["option"]) in take
        d["sections"] = [{**s, "option": ""} for s in data.get("sections", []) if kept(s)]
        # a room that is only in an option they turned down isn't part of the job's measurements any more
        names = lambda secs: {_key(s["name"]) for s in secs}
        gone = names(data.get("sections", [])) - names(d["sections"])
        d["rooms"] = [r for r in data.get("rooms") or [] if _key(r.get("name")) not in gone]
        # work with no bullets of its own keeps its item wording, so joining a trade that has some can't hide it
        wrote = {(_key(t.get("option")), t["trade"]) for t in data.get("trades", []) if t.get("bullets")}
        plain = {}
        for s in filter(kept, data.get("sections", [])):
            for i in s.get("items", []):
                k = (_key(s.get("option")), i.get("trade") or "Demolition & General Conditions")
                if k not in wrote:
                    plain.setdefault(k, {"trade": k[1], "option": s.get("option"), "bullets": []})
                    if i["description"] not in plain[k]["bullets"]:
                        plain[k]["bullets"].append(i["description"])
        trades = {}
        for t in [*filter(kept, data.get("trades", [])), *plain.values()]:
            was = trades.get(t["trade"])
            if was:
                was["bullets"] = list(dict.fromkeys([*(was.get("bullets") or []), *(t.get("bullets") or [])]))
                was["note"] = " ".join(dict.fromkeys(n for n in (was.get("note"), t.get("note")) if n))
            else:
                trades[t["trade"]] = {**t, "option": ""}
        d["trades"] = list(trades.values())
        d["scopes"], d["intro"] = [], ""        # both only explain how the options are laid out
    if doing is not None:
        off = {_key(o) for o in doing}
        labels = {_key(i.get("owner_can_do")): i["owner_can_do"] for s in d.get("sections", []) for i in s.get("items", [])
                  if i.get("owner_can_do")}
        missing = [o for o in doing if _key(o) not in labels]
        if missing:
            raise SystemExit(f"owner_doing: no owner_can_do label named {', '.join(map(repr, missing))}. "
                             f"The labels are: {', '.join(labels.values()) or 'none'}.")
        d["sections"] = [s for s in ({**s, "items": [i for i in s.get("items", []) if _key(i.get("owner_can_do")) not in off]}
                                     for s in d.get("sections", [])) if s["items"]]
    return d


PRELIMINARY = ("Preliminary, before demolition. Quantities are based on what can be seen now and are settled once the damaged "
               "materials are out.")


class Job:
    def __init__(self, data: dict, company: dict):
        self.raw = data
        self.chosen = data.get("accepted_options") is not None or data.get("owner_doing") is not None
        data = apply_choice(data)
        # "option": null, or left out, is the base scope like ""
        data = {**data, **{k: [{**x, "option": x.get("option") or ""} for x in data[k]] for k in ("sections", "trades", "scopes", "areas") if data.get(k)}}
        self.d = data
        self.c = company
        self.op_pct = float(data.get("overhead_pct", company.get("overhead_pct", 10))) + \
            float(data.get("profit_pct", company.get("profit_pct", 10)))
        mk = data.get("markup_pct")
        self.markup = float(company.get("markup_pct") or 0) if mk is None else float(mk)
        self.tax_pct = float(data.get("tax_pct", 0) or 0)
        self.sections = data.get("sections", [])
        self.options = list(dict.fromkeys(s.get("option", "") for s in self.sections if s.get("option")))
        # "units": true -> each option is a unit/area included in the total (one bid split by tenant),
        # not an optional add-on; an empty base scope is dropped.
        self.units = bool(data.get("units")) and bool(self.options)
        self.preliminary = PRELIMINARY if data.get("preliminary") else ""
        when = data.get("date")
        self.date = date.fromisoformat(when) if when else date.today()
        self.quoted = self._quoted() if self.chosen and not self.units else None

    def _quoted(self) -> float:
        """What the Estimate showed for the package picked: the base, the accepted options, less the lines the owner does."""
        before = Job({**self.raw, "accepted_options": None, "owner_doing": None}, self.c)
        take = {"", *(_key(o) for o in self.raw.get("accepted_options") or [])}
        doing = {_key(o) for o in self.raw.get("owner_doing") or []}
        return r2(sum(s["total"] for s in before.scopes() if _key(s["option"]) in take)
                  - sum(v for k, v in before.owner_credits(take).items() if _key(k) in doing))

    def owner_credits(self, options=("",)) -> dict:
        """{owner_can_do label: what the customer saves by doing it}, O&P and markup included."""
        out = defaultdict(float)
        for s, i in self.items():
            if i.get("owner_can_do") and _key(s.get("option")) in options:
                out[i["owner_can_do"]] += self.line_total(i) * (1 + self.markup / 100)
        return {k: r2(v) for k, v in out.items()}

    # per-line money, like Xactimate
    @staticmethod
    def ext(i) -> float:
        return r2(float(i.get("quantity", 0)) * float(i.get("unit_price", 0)))

    def op(self, i) -> float:
        # A line read from an Xactimate PDF keeps the O&P printed on it for as long as nobody changes the line.
        was = i.get("printed")
        if was and i.get("price_source") == "xactimate" and was.get("op") is not None and was.get("op_pct") == self.op_pct and all(
                float(i.get(k, 0) or 0) == float(was.get(k) or 0) for k in ("quantity", "unit_price", "tax")):
            return float(was["op"])
        # Rounded once per line, as it always has been: a revised estimate must keep the totals already sent.
        return r2(self.ext(i) * self.op_pct / 100)

    def tax(self, i) -> float:
        """Sales tax on the line: its own "tax" when it has one, else the job's tax_pct. Every document uses this."""
        return r2(float(i.get("tax", 0) or 0) or self.ext(i) * self.tax_pct / 100)

    def line_total(self, i) -> float:
        return r2(self.ext(i) + self.tax(i) + self.op(i))

    def items(self, option=None):
        for s in self.sections:
            if option is None or s.get("option", "") == option:
                for i in s.get("items", []):
                    yield s, i

    def xact_total(self, option="") -> float:
        return r2(sum(self.line_total(i) for _, i in self.items(option)))

    def scopes(self) -> list[dict]:
        texts = {(t.get("option", ""), t["trade"]): t for t in self.d.get("trades", [])}
        scope_text = {s.get("option", ""): s for s in self.d.get("scopes", [])}
        out = []
        for option in ["", *self.options]:
            if self.units and not option and not any(True for _ in self.items("")):
                continue
            by_trade = defaultdict(list)
            for _, i in self.items(option):
                by_trade[i.get("trade") or "Demolition & General Conditions"].append(i)
            trades = []
            for trade in sorted(by_trade, key=trade_key):
                items = by_trade[trade]
                total = r2(sum(self.line_total(i) for i in items) * (1 + self.markup / 100))
                t = texts.get((option, trade), {})
                bullets = t.get("bullets") or list(dict.fromkeys(i["description"] for i in items))
                trades.append({"name": trade, "total": total, "bullets": bullets, "note": t.get("note", "")})
            if self.quoted is not None and not option and trades:
                # rounding each trade again can move the sum a cent; the customer signs the number he was quoted
                biggest = max(trades, key=lambda t: t["total"])
                biggest["total"] = r2(biggest["total"] + self.quoted - sum(t["total"] for t in trades))
            st = scope_text.get(option, {})
            areas = st.get("areas") or ", ".join(dict.fromkeys(
                s["name"] for s in self.sections if s.get("option", "") == option
                and not any(w in s["name"].lower() for w in ("general conditions", "labor minimum"))))
            title = (option or "General") if self.units else ("Base Scope" if not option else f"Optional — {option}")
            out.append({"option": option, "title": title, "unit": self.units,
                        "total": r2(sum(t["total"] for t in trades)), "areas": areas,
                        "description": st.get("description", ""), "trades": trades})
        return out


def trade_key(t: str):
    base = t.split(" — ")[0]
    return (TRADE_ORDER.index(base) if base in TRADE_ORDER else len(TRADE_ORDER) - 1, t)


Job.trade_key = staticmethod(trade_key)         # the Itemized Estimate prints trades in the same order


# ---------------------------------------------------------------- flowables

class Bar(Flowable):
    """Navy bar with a title on the left and an amount on the right."""

    def __init__(self, left: str, right: str = "", width=WIDTH, radius=3):
        super().__init__()
        self.left, self.right, self.width, self.height, self.radius = left, right, width, 18, radius
        room = width - 16 - (stringWidth(right, "Helvetica-Bold", 8.5) + 12 if right else 0)
        self.p = None
        if stringWidth(left, "Helvetica-Bold", 8.5) > room:      # a long name wraps instead of running into the amount
            self.p = Paragraph(esc(left), S("bar", fontName="Helvetica-Bold", fontSize=8.5, leading=10.5, textColor=colors.white))
            self.height = self.p.wrap(room, 1000)[1] + 8

    def draw(self):
        c = self.canv
        c.setFillColor(NAVY)
        c.roundRect(0, 0, self.width, self.height, self.radius, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.5)
        if self.p:
            self.p.drawOn(c, 8, 4)
        else:
            c.drawString(8, 5.5, self.left)
        if self.right:
            c.drawRightString(self.width - 8, self.height / 2 - 3.5, self.right)


class Bullet(Flowable):
    """A paragraph with a round bullet (estimate) or a short navy bar (agreement)."""

    def __init__(self, html: str, style=BODY_S, bar=False):
        super().__init__()
        self.p, self.bar = Paragraph(html, style), bar
        self.indent = 14 if bar else 11

    def wrap(self, aw, ah):
        w, h = self.p.wrap(aw - self.indent, ah)
        self.height = h + (3 if self.bar else 1)
        self.width = aw
        return aw, self.height

    def draw(self):
        top = self.height - (3 if self.bar else 1)
        if self.bar:
            self.canv.setFillColor(NAVY)
            self.canv.rect(2, top - 8, 1.8, 7, stroke=0, fill=1)
        else:
            self.canv.setFillColor(INK)
            self.canv.circle(5, top - 4.2, 1.1, stroke=0, fill=1)
        self.p.drawOn(self.canv, self.indent, top - self.p.height)


def rule(color=NAVY, width=1.5, space=6):
    t = Table([[""]], colWidths=[WIDTH], rowHeights=[1])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), width, color), ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    return [t, Spacer(1, space)]


def callout(text: str, left_border=True):
    t = Table([[Paragraph(text, NOTE_BOX if not left_border else S("co", textColor=BODY))]], colWidths=[WIDTH])
    style = [("BACKGROUND", (0, 0), (-1, -1), PALE), ("LEFTPADDING", (0, 0), (-1, -1), 10),
             ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]
    if left_border:
        style.append(("LINEBEFORE", (0, 0), (0, -1), 4, NAVY))
    t.setStyle(TableStyle(style))
    return t


def money_table(rows, total_rows=(), italic_rows=(), plain_rows=(), col2=1.6 * inch):
    data = [[Paragraph(esc(a), BODY_S), Paragraph(f"<b>{esc(b)}</b>", RIGHT)] for a, b in rows]
    t = Table(data, colWidths=[WIDTH - col2, col2])
    st = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
    for r in plain_rows:
        st.append(("LINEBELOW", (0, r), (-1, r), 0.6, RULE))
    for r in total_rows:
        data[r] = [Paragraph(f"<b>{esc(rows[r][0])}</b>", S("t", fontSize=9.5, leading=12)),
                   Paragraph(f"<b>{esc(rows[r][1])}</b>", S("tr", fontSize=9.5, leading=12, alignment=TA_RIGHT))]
        st += [("LINEABOVE", (0, r), (-1, r), 1.2, NAVY), ("LINEBELOW", (0, r), (-1, r), 1.2, NAVY)]
    for r in italic_rows:
        data[r] = [Paragraph(f"<i>{esc(rows[r][0])}</i>", S("i", textColor=BODY)),
                   Paragraph(f"<b><i>{esc(rows[r][1])}</i></b>", RIGHT)]
    t = Table(data, colWidths=[WIDTH - col2, col2])
    t.setStyle(TableStyle(st))
    return t


# ---------------------------------------------------------------- page furniture

def make_doc(path: Path, title: str, company: dict) -> BaseDocTemplate:
    band_h = 1.15 * inch
    logo = ASSETS / "logo.png"

    def first(c, doc):
        c.saveState()
        c.setFillColor(NAVY)
        c.rect(0, PAGE_H - band_h, PAGE_W, band_h, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 19)
        c.drawString(MARGIN, PAGE_H - 0.6 * inch, title)
        c.setFillColor(LIGHT)
        c.setFont("Helvetica", 9)
        c.drawString(MARGIN, PAGE_H - 0.85 * inch, company.get("name", ""))
        if logo.exists():
            h = 0.42 * inch
            w = h * 800 / 123
            c.drawImage(str(logo), PAGE_W - MARGIN - w, PAGE_H - 0.78 * inch, w, h, mask="auto")
        c.restoreState()
        footer(c, doc)

    def footer(c, doc):
        c.saveState()
        c.setFont("Helvetica", 7.5)
        c.setFillColor(colors.HexColor("#9aa5b1"))
        c.drawString(MARGIN, 0.4 * inch, title)
        c.drawRightString(PAGE_W - MARGIN, 0.4 * inch, f"{company.get('name', '')} | Page {doc.page}")
        c.restoreState()

    doc = BaseDocTemplate(str(path), pagesize=letter, title=title, leftMargin=MARGIN, rightMargin=MARGIN,
                          topMargin=0.55 * inch, bottomMargin=0.65 * inch)
    f1 = Frame(MARGIN, 0.65 * inch, WIDTH, PAGE_H - band_h - 0.2 * inch - 0.65 * inch, id="f1",
               leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    f2 = Frame(MARGIN, 0.65 * inch, WIDTH, PAGE_H - 0.55 * inch - 0.65 * inch, id="f2",
               leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate("first", [f1], onPage=first, autoNextPageTemplate="later"),
                          PageTemplate("later", [f2], onPage=footer)])
    return doc


def info_block(cols: list[tuple[str, str]], rule_color):
    cells = [[Paragraph(esc(lbl).upper(), LABEL) for lbl, _ in cols],
             [Paragraph(val, BODY_S) for _, val in cols]]
    t = Table(cells, colWidths=[WIDTH / len(cols)] * len(cols))
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, 1), (-1, 1), 10)]))
    return [t] + rule(rule_color, 1.2, 8)


def address_html(addr: str) -> str:
    street, _, rest = (addr or "").partition(", ")
    return esc(street) + (f"<br/>{esc(rest)}" if rest else "")


def scope_flowables(scope: dict, has_options: bool, agreement: bool) -> list:
    out = []
    if has_options:
        head = Table([[Paragraph(f"<b>{esc(scope['title'])}</b>", S("sh", fontSize=12, leading=15, textColor=NAVY)),
                       Paragraph(f"<b>{money(scope['total'])}</b>",
                                 S("shr", fontSize=12, leading=15, textColor=NAVY, alignment=TA_RIGHT))]],
                     colWidths=[WIDTH * 0.7, WIDTH * 0.3])
        head.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 1.2, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                  ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        out += [Spacer(1, 12), head]
        if scope["areas"]:
            out.append(Paragraph(esc(scope["areas"].rstrip(".")) + ".", S("areas", textColor=colors.HexColor("#5a6672"),
                                                                         spaceBefore=4, spaceAfter=4)))
        if scope["option"] and not scope.get("unit"):
            word = "Total Agreement Amount" if agreement else "Total Job Price"
            out.append(Paragraph(esc(scope["description"] or f"Optional add-on. Priced separately. This section is "
                                     f"not included in the {word} unless accepted."), NOTE))
    for t in scope["trades"]:
        block = [Spacer(1, 7), Bar(t["name"], money(t["total"])), Spacer(1, 3)]
        block += [Bullet(esc(b), bar=agreement) for b in t["bullets"]]
        if t["note"]:
            block += [Spacer(1, 3), callout(esc(t["note"]), left_border=not agreement) if len(t["note"]) > 130
                      else Paragraph(esc(t["note"]), NOTE)]
        out.append(KeepTogether(block))
    return out


def exclusions(company: dict, word: str, agreement: bool) -> list:
    out = [Paragraph("What This Does Not Include", H2)]
    for e in company.get("exclusions", []):
        out += [Bullet(f"<b>{esc(e['lead'])}</b> {esc(e['text'].replace('{doc}', word))}", bar=agreement), Spacer(1, 2)]
    return [KeepTogether(out[:4]), *out[4:]] if agreement else out


# ---------------------------------------------------------------- Reconstruction Estimate

def _grid(rows, widths, extra=(), header=True):
    t = Table(rows, colWidths=widths)
    st = [("FONT", (0, 0), (-1, -1), "Helvetica", 8.5), ("TEXTCOLOR", (0, 0), (-1, -1), INK),
          ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
          ("ALIGN", (1, 0), (-1, -1), "RIGHT")]
    if header:
        st += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5), ("TEXTCOLOR", (0, 0), (-1, 0), MUTED)]
    t.setStyle(TableStyle(st + list(extra)))
    return t


def _name(text: str, width: float):
    """A trade name for a _grid cell: as is when it fits, wrapped when it would run into the amounts."""
    if stringWidth(text, "Helvetica", 8.5) <= width - 14:
        return text
    return Paragraph(esc(text), S("nm", fontSize=8.5, leading=10.2))


def job_boxes(job) -> list:
    """What the owner supplies (and does, once he has said so) and the timeline, side by side."""
    d, boxes = job.d, []
    if d.get("owner_supplied"):
        boxes.append(("You supply", d["owner_supplied"]))
    if d.get("owner_doing"):
        boxes.append(("You are doing", d["owner_doing"]))
    tl = d.get("timeline") or {}
    lines = [x for x in (tl.get("lead") and f"Start: {tl['lead']}", tl.get("duration") and f"On site: {tl['duration']}") if x]
    if lines:
        boxes.append(("Timeline", lines))
    return [Spacer(1, 10), _side_by_side(boxes)] if boxes else []


def _box(flows, width=WIDTH, pad=8):
    t = Table([[flows]], colWidths=[width])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("LEFTPADDING", (0, 0), (-1, -1), pad),
                           ("RIGHTPADDING", (0, 0), (-1, -1), pad), ("TOPPADDING", (0, 0), (-1, -1), pad),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), pad)]))
    return t


def _side_by_side(boxes, gap=12):
    w = (WIDTH - gap * (len(boxes) - 1)) / len(boxes)
    cells, widths = [], []
    for n, (cap, lines) in enumerate(boxes):
        if n:
            cells.append("")
            widths.append(gap)
        cells.append(_box([Paragraph(esc(cap).upper(), S("cap", fontName="Helvetica-Bold", fontSize=7, textColor=MUTED)),
                           Spacer(1, 2)] + [Bullet(esc(x)) for x in lines], width=w))
        widths.append(w)
    t = Table([cells], colWidths=widths)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
    return t


PACK_COLORS = [NAVY, SKY, SKY, SKY, colors.HexColor("#2f7d4f")]


def render_estimate(job: Job, company: dict, path: Path):
    """"Pick your package" layout: price boxes with payments up front, what each package covers, price by trade,
    do-it-yourself credits, what the owner supplies, timeline, then the work by trade and the exclusions."""
    d, scopes = job.d, job.scopes()
    units = job.units
    base, opts = scopes[0], ([] if units else scopes[1:])
    billing = company.get("billing", [])
    pcts = [b["pct"] for b in billing]
    numbers = d.get("estimate_numbers") or ([d["estimate_number"]] if d.get("estimate_number") else [])
    job_lines = (f"Estimate: {esc(', '.join(numbers))}<br/>" if numbers else "") + \
        f"Estimator: {esc(d.get('estimator') or company.get('estimator', ''))}<br/>" \
        f"Date: {job.date.month}/{job.date.day}/{job.date.year}"
    story = info_block([("Property", address_html(d.get("address"))), ("Customer", esc(d.get("customer"))),
                        ("Job", job_lines)], NAVY)
    if job.preliminary:
        story += [callout(f"<b>{esc(job.preliminary.split('. ')[0])}.</b> {esc(job.preliminary.split('. ', 1)[1])}"), Spacer(1, 8)]
    show_payments = d.get("payment_schedule") is not False      # the Agreement always carries its payment table

    # packages: base, base + each option (when there are two or three), everything
    if not opts:
        packs = [("Total Job Price", scopes if units else [base])]
    else:
        packs = [("Base", [base])]
        if len(opts) > 1 and len(opts) <= 3:
            packs += [(f"Base + {o['option']}", [base, o]) for o in opts]
        packs.append(("Everything" if len(opts) > 1 else f"Base + {opts[0]['option']}", scopes))
    if opts:
        story += [Paragraph("Pick your package", H2),
                  Paragraph("Every package includes the full base scope. Tell us which one you want and we will build "
                            "the agreement from it.", BODY_S), Spacer(1, 6)]
    cw = WIDTH / len(packs)
    white = dict(textColor=colors.white)
    cells = []
    for name, ss in packs:
        tot = r2(sum(s["total"] for s in ss))
        inner = [Paragraph(f"<b>{esc(name)}</b>", S("pn", fontSize=8.5, leading=10.5, **white)), Spacer(1, 4),
                 Paragraph(f"<b>{money(tot)}</b>", S("pt", fontSize=16 if len(packs) > 2 else 20, leading=22, **white)),
                 Spacer(1, 6)]
        for b, amt in zip(billing, payments(tot, pcts)) if show_payments else ():
            inner += [Paragraph(f"<font color='#cfe0ee'>{esc(b['short'])} ({b['pct']:g}%)</font><br/><b>{money(amt)}</b>",
                                S("pp", fontSize=7.5, leading=9.5, **white)), Spacer(1, 3)]
        cells.append(inner)
    t = Table([cells], colWidths=[cw] * len(packs))
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                           ("LINEAFTER", (0, 0), (-2, -1), 3, colors.white)]
                          + [("BACKGROUND", (n, 0), (n, 0), PACK_COLORS[-1] if n and n == len(packs) - 1 and len(packs) > 2
                              else PACK_COLORS[min(n, 1)]) for n in range(len(packs))]))
    story.append(t)

    # what's in each package
    if opts:
        story += [CondPageBreak(1.2 * inch), Paragraph("What's in each package", H2)]
        areas = d.get("areas") or [{"name": s["areas"] or s["title"], "option": s["option"]} for s in scopes]
        fc = 2.3 * inch
        yes = S("mk", fontSize=8.5, alignment=1)
        rows = [[""] + [Paragraph(f"<b>{esc(n.replace('Base + ', '+ '))}</b>", S("ph", fontSize=7, textColor=MUTED, alignment=1))
                        for n, _ in packs]]
        for a in areas:
            rows.append([Paragraph(esc(a["name"]), BODY_S)] + [
                Paragraph("<font color='#2f7d4f'><b>Yes</b></font>" if a.get("option", "") in {s["option"] for s in ss}
                          else "<font color='#c9d2dc'>&mdash;</font>", yes) for _, ss in packs])
        story.append(_grid(rows, [fc] + [(WIDTH - fc) / len(packs)] * len(packs)))

        story += [CondPageBreak(1.2 * inch), Paragraph("Price by trade", H2)]
        trades = sorted({t["name"] for s in scopes for t in s["trades"]}, key=trade_key)
        cols = [("Base", base)] + [(o["option"], o) for o in opts]
        tw = min(1.3 * inch, (WIDTH - 2.2 * inch) / len(cols))
        rows = [[Paragraph("<b>TRADE</b>", S("th", fontSize=7, textColor=MUTED))] +
                [Paragraph(f"<b>{esc(n.upper())}</b>", S("th2", fontSize=7, textColor=MUTED, alignment=TA_RIGHT)) for n, _ in cols]]
        for tr in trades:
            rows.append([_name(tr, WIDTH - tw * len(cols))] + [next((money(t["total"]) for t in s["trades"] if t["name"] == tr), "") for _, s in cols])
        rows.append(["Total"] + [money(s["total"]) for _, s in cols])
        story.append(_grid(rows, [WIDTH - tw * len(cols)] + [tw] * len(cols),
                           [("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9), ("LINEABOVE", (0, -1), (-1, -1), 1, NAVY)]))

    if units:  # one bid split by unit: show each unit's share by trade
        story += [CondPageBreak(1.2 * inch), Paragraph("Price by unit", H2)]
        rows = [[Paragraph("<b>UNIT</b>", S("uh", fontSize=7, textColor=MUTED)), Paragraph("<b>PRICE</b>", S("uh2", fontSize=7, textColor=MUTED, alignment=TA_RIGHT))]]
        rows += [[s["title"], money(s["total"])] for s in scopes] + [["Total Job Price", money(r2(sum(s["total"] for s in scopes)))]]
        story.append(_grid(rows, [WIDTH - 1.4 * inch, 1.4 * inch],
                           [("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9), ("LINEABOVE", (0, -1), (-1, -1), 1, NAVY)]))

    # do-it-yourself credits: items flagged "owner_can_do": "<label>"
    diy = {} if d.get("owner_doing") is not None else job.owner_credits()
    if diy:
        rows = [["IF YOU HANDLE IT YOURSELF", "YOU SAVE"]] + [[_name(k, WIDTH - 1.4 * inch), money(v)] for k, v in diy.items()]
        rows.append(["If you handle all of them", money(r2(sum(diy.values())))])
        story.append(KeepTogether([
            Paragraph("Items you can handle yourself", H2),
            Paragraph("These are in the prices above. Any you would rather do yourself, detach before we start and "
                      "reset when we finish. Tell us before you sign the agreement and we take them off the price.", BODY_S), Spacer(1, 4),
            _grid(rows, [WIDTH - 1.4 * inch, 1.4 * inch],
                  [("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9), ("LINEABOVE", (0, -1), (-1, -1), 1, NAVY)])]))

    story += job_boxes(job)

    # the work, by trade
    for s in scopes:
        story.append(CondPageBreak(2 * inch))
        head = []
        head.append(Paragraph(f"The work \u2014 {s['title']}" if units else
                               ("The work \u2014 " + (f"Option: {s['option']}" if s["option"] else "Base scope"))
                               if opts else "The work", H2))
        if s["option"] and s["areas"] and not units:
            head.append(Paragraph(esc(s["areas"].rstrip(".")) + ". " + esc(s["description"] or
                         "Optional add-on, priced separately and only included if you choose it."), NOTE))
        for n, t in enumerate(s["trades"]):
            block = [] if n else head       # the heading stays with the first trade
            block += [Paragraph(f"<b>{esc(t['name'])}</b> <font color='#7b8794'>&middot; {money(t['total'])}</font>",
                               S("tn", fontSize=9.5, leading=12, spaceBefore=6))]
            block += [Bullet(esc(b)) for b in t["bullets"]]
            if t["note"]:
                block += [Spacer(1, 2), Paragraph(esc(t["note"]), NOTE)]
            story.append(KeepTogether(block + [Spacer(1, 3)]))
    # The total in words Keystone reads back from the sent PDF (Homebase's proposal amount).
    total_line = (f"Total Job Price: {money(r2(sum(x['total'] for x in scopes)))}. " if units else
                  f"Total Job Price (Base Scope): {money(base['total'])}. " if opts else
                  f"Total Job Price: {money(base['total'])}. ")
    # Kept in one piece, so the heading, or the total and license lines, never sit on a page by themselves.
    story.append(KeepTogether([
        *exclusions(company, "estimate", agreement=False),
        Spacer(1, 6), Paragraph(total_line + ("Payments are " + ", ".join(f"{b['pct']:g}% {b['short'].lower()}" for b in billing)
                                                   + "." if show_payments else ""), SMALL),
        Paragraph(esc(company.get("license_line", "")), SMALL)]))
    make_doc(path, "Reconstruction Estimate", company).build(story)
    return scopes


# ---------------------------------------------------------------- Reconstruction Agreement

def selection_flowables(sels: list, company: dict, initials: bool = False) -> list:
    """The selection blocks (fields + photo) and the acknowledgments, shared by the Agreement and the sign-off sheet."""
    story = []
    for sel in sels:
        fields = [tuple(f) if isinstance(f, (list, tuple)) else (f["label"], f["value"]) for f in sel.get("fields", [])]
        fields.append(("Viewed", sel.get("viewed", "Online only (not viewed in person)")))
        rows = [[Paragraph(f"<b>{esc(k).upper()}</b>", S("k", fontSize=6.5, textColor=MUTED)), Paragraph(esc(v), BODY_S)]
                for k, v in fields]
        if initials:
            rows.append([Paragraph("<b>APPROVED</b>", S("k", fontSize=6.5, textColor=MUTED)),
                         Paragraph("Owner initials: ________", BODY_S)])
        tbl = Table(rows, colWidths=[1.3 * inch, WIDTH - 1.3 * inch - 1.75 * inch])
        tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("LINEBELOW", (0, 0), (-1, -1), 2, colors.white),
                                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 5),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        img_cell = ""
        img = sel.get("picture") or sel.get("image")
        if img and Path(img).exists():
            img_cell = [Image(img, width=1.6 * inch, height=1.6 * inch, kind="proportional"),
                        Paragraph(esc(sel.get("caption", "")), S("cap", fontSize=6.5, textColor=MUTED))]
        row = Table([[tbl, img_cell]], colWidths=[WIDTH - 1.75 * inch, 1.75 * inch])
        row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story.append(KeepTogether([Bar(sel.get("title", ""), radius=0), row, Spacer(1, 10)]))
    story.append(Paragraph("SELECTION ACKNOWLEDGMENTS", H3))
    for a in company.get("selection_acknowledgments", []):
        story.append(Bullet(f"<b>{esc(a['lead'])}</b> {esc(a['text'])}", bar=True))
    return story


def render_selections(job: Job, company: dict, path: Path):
    """Material Selection Approval: the owner's sign-off on finishes, on its own so it can be signed before ordering."""
    d = job.d
    sels = d.get("selections") or []
    cols = [("Property", address_html(d.get("address"))), ("Customer", esc(d.get("customer")))]
    story = info_block(cols, SKY)
    story += [callout(esc(company.get("selection_sheet_intro") or
                          "Please review each selection below, initial it, and sign at the bottom. We order materials "
                          "once this sheet is signed, so check brand, product, color and size carefully.")),
              Spacer(1, 8)]
    story += selection_flowables(sels, company, initials=True)
    sign = Table([[Paragraph("<b>CUSTOMER SIGNATURE / DATE</b>", S("sg", fontSize=6.5)), "",
                   Paragraph("<b>PRINTED NAME</b>", S("sg2", fontSize=6.5))]],
                 colWidths=[WIDTH * 0.5, WIDTH * 0.08, WIDTH * 0.42])
    sign.setStyle(TableStyle([("LINEABOVE", (0, 0), (0, 0), 0.8, INK), ("LINEABOVE", (2, 0), (2, 0), 0.8, INK),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(KeepTogether([Paragraph("Approval", H2),
                               Paragraph("By signing, Owner approves the material selections above as listed.", BODY_S),
                               Spacer(1, 36), sign]))
    make_doc(path, "Material Selection Approval", company).build(story)


def render_agreement(job: Job, company: dict, path: Path):
    d, scopes = job.d, job.scopes()
    has_options = len(scopes) > 1
    story = info_block([("Property", address_html(d.get("address"))), ("Customer", esc(d.get("customer")))], SKY)
    if d.get("intro"):
        story += [callout(esc(d["intro"])), Spacer(1, 6)]
    for scope in scopes:
        story += scope_flowables(scope, has_options, agreement=True)
    story += job_boxes(job)

    sels = d.get("selections") or []
    if sels:
        story += [PageBreak(), Paragraph("Material Selections", H2)] + rule(SKY, 0.8, 6)
        story += selection_flowables(sels, company)

    story += exclusions(company, "agreement", agreement=True)
    if job.units:
        rows = [(s["title"], money(s["total"])) for s in scopes]
        total = r2(sum(s["total"] for s in scopes))
    else:
        rows = [("Scope of work" if not s["option"] else f"Optional: {s['option']}", money(s["total"])) for s in scopes]
        total = scopes[0]["total"]
    rows.append(("Total Agreement Amount", money(total)))
    pcts = [b["pct"] for b in company.get("billing", [])]
    bill = [(f"{b['label']} ({b['pct']:g}%)", money(v)) for b, v in zip(company.get("billing", []), payments(total, pcts))]
    story.append(KeepTogether([Spacer(1, 8), money_table(rows, total_rows=[len(rows) - 1], plain_rows=range(len(rows) - 1)),
                               Paragraph("Billing", H2), money_table(bill, plain_rows=range(len(bill)))]))

    story += [PageBreak(), Paragraph("Waivers and Acknowledgments", H2)] + rule(SKY, 0.8, 4)
    for w in company.get("waivers", []):
        story.append(KeepTogether([Paragraph(esc(w["heading"]).upper(), H3)] + [Bullet(esc(i), bar=True) for i in w["items"]]))
    story += [Paragraph("Reconstruction Work Authorization / Direct to Pay", H2)] + rule(SKY, 0.8, 4)
    story.append(Paragraph(esc(company.get("agreement_terms_intro", "")), BODY_S))
    for n, t in enumerate(company.get("agreement_terms", []), 1):
        story.append(Paragraph(f"{n}. {esc(t['text'])}", S("term", leftIndent=12, firstLineIndent=-12, spaceBefore=3)))
        for letter_, sub in zip("abcdefghij", t.get("sub", [])):
            story.append(Paragraph(f"{letter_}. {esc(sub)}", S("sub", leftIndent=26, firstLineIndent=-10, spaceBefore=1)))
    story += [Spacer(1, 6), Paragraph(f"<b>{esc(company.get('agreement_terms_footer', ''))}</b>", BODY_S), Spacer(1, 4),
              Paragraph(esc(company.get("license_line", "")), BODY_S)]
    sign = Table([[Paragraph("<b>CUSTOMER SIGNATURE / DATE</b>", S("sg", fontSize=6.5))]], colWidths=[WIDTH * 0.55])
    sign.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, -1), 0.8, INK), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(KeepTogether([Paragraph("Approval", H2), Paragraph(esc(company.get("approval_text", "")), BODY_S),
                               Spacer(1, 36), sign]))
    make_doc(path, "Reconstruction Agreement", company).build(story)


# ---------------------------------------------------------------- Xactimate-style PDF
# Laid out like Forefront's real Xactimate exports (see xactimate_pdf.py).

from xactimate_pdf import render_xactimate  # noqa: E402
from itemized_pdf import render_itemized, without_split  # noqa: E402
from file_names import file_stem  # noqa: E402


# ---------------------------------------------------------------- main

def with_pictures(data: dict, folder: Path) -> dict:
    """The estimate with every picture's path made one that opens (check_estimate.find_image says where it looks)."""
    from check_estimate import find_image
    d = dict(data)
    for k in ("sketches", "selections"):
        if isinstance(d.get(k), list):
            d[k] = [{**x, "image": str(find_image(x.get("picture") or x.get("image"), folder) or ""), "picture": ""}
                    if isinstance(x, dict) and (x.get("picture") or x.get("image")) else x for x in d[k]]
    return d


def wording_problems(data: dict) -> list[str]:
    """Customer wording that would be dropped, or that is missing so the raw item wording prints."""
    have = {}
    for sec in data.get("sections", []):
        for i in sec.get("items", []):
            have.setdefault((sec.get("option") or "", i.get("trade") or "Demolition & General Conditions"), []).append(i)
    where = lambda o: f" (option {o!r})" if o else ""
    out, wrote = [], set()
    for t in data.get("trades", []):
        k = (t.get("option") or "", t["trade"])
        if k not in have:
            names = ", ".join(repr(n) for o, n in have if o == k[0]) or "none"
            out.append(f"trades: {k[1]!r}{where(k[0])} matches no line items, so its bullets and note are not printed. "
                       f"Use the trade name exactly as on the items: {names}")
        elif t.get("bullets"):
            wrote.add(k)
    out += [f"{name!r}{where(o)} has no customer bullets, so its line-item descriptions print instead"
            for o, name in have if (o, name) not in wrote]
    options = {"", *(s.get("option") or "" for s in data.get("sections", []))}
    out += [f"scopes: no option is named {s['option']!r}, so its text is not printed"
            for s in data.get("scopes", []) if (s.get("option") or "") not in options]
    if any(a.get("bullets") for a in data.get("areas") or []):
        out.append("areas: only the name and option print; put the bullets under trades")
    return out


def undated_prices(data: dict) -> list[str]:
    """Lines priced from the price book where it has no current price, only the median of every price ever charged."""
    from price_lookup import BOOK, _read
    book = {(r["description"].lower(), r["unit"].upper()) for r in _read(BOOK) if not r.get("now_price")}
    return list(dict.fromkeys(i["description"] for s in data.get("sections", []) for i in s.get("items") or []
                              if i.get("price_source") == "price_book" and (i["description"].lower(), str(i.get("unit") or "").upper()) in book))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("estimate", type=Path)
    p.add_argument("--out", type=Path, default=Path("."))
    p.add_argument("--only", default="estimate,agreement,xactimate,itemized")
    p.add_argument("--company", type=Path, default=ASSETS / "company.json")
    a = p.parse_args(argv)

    from check_estimate import check, load
    folder = a.estimate.resolve().parent
    data = load(a.estimate)
    company = json.loads(a.company.read_text(encoding="utf-8"))
    wrong, look = check(data, folder)
    if wrong:
        for w in wrong:
            print("WRONG: " + w, file=sys.stderr)
        print("Nothing was rendered. Fix these in the estimate and run it again.", file=sys.stderr)
        return 1
    data = with_pictures(data, folder)
    job = Job(data, company)
    problems = [f"{s['name']}: '{i.get('description', '?')}' has no trade" for s, i in job.items() if not i.get("trade")]
    for msg in problems[:10] + wording_problems(data):
        print("! " + msg, file=sys.stderr)

    a.out.mkdir(parents=True, exist_ok=True)
    stem = file_stem(data)      # "Wegener - Reconstruction Agreement.pdf"
    wanted = {w.strip() for w in a.only.split(",")}
    written = []
    if "estimate" in wanted:
        written.append(a.out / f"{stem} - Reconstruction Estimate.pdf")
        render_estimate(job, company, written[-1])
    if "agreement" in wanted:
        written.append(a.out / f"{stem} - Reconstruction Agreement.pdf")
        render_agreement(job, company, written[-1])
    if "xactimate" in wanted:
        written.append(a.out / f"{stem} - Xactimate Estimate.pdf")
        render_xactimate(job, company, written[-1])
    if "itemized" in wanted:
        # Forefront's own line-item layout (room by room, our wording, floor plan in it). The Xactimate-format PDF
        # above stays available for anyone who needs that layout.
        written.append(a.out / f"{stem} - Itemized Estimate.pdf")
        render_itemized(job, company, written[-1])
    if "selections" in wanted:
        if not data.get("selections"):
            print("! --only selections: estimate.json has no selections, so no sign-off sheet was written.", file=sys.stderr)
        else:
            written.append(a.out / f"{stem} - Material Selection Approval.pdf")
            render_selections(job, company, written[-1])

    scopes = job.scopes()
    print(f"Markup on customer documents: {job.markup:g}%   O&P: {job.op_pct:g}%")
    for s in scopes:
        print(f"{s['title']}: {money(s['total'])}  (Xactimate-style, no markup: {money(job.xact_total(s['option']))})")
        for t in s["trades"]:
            print(f"    {t['name']:<34} {money(t['total']):>12}")
    printed = data.get("printed_total")     # set by read_xactimate.py: what the Xactimate PDF itself totals
    now = r2(sum(job.xact_total(o) for o in ["", *job.options]))
    if printed is not None and abs(now - float(printed)) >= 0.005:
        print(f"! This comes to {money(now)} before markup, but the Xactimate it was read from printed {money(float(printed))}. "
              "Expected if lines were changed on purpose; otherwise find the line that differs before sending.", file=sys.stderr)
    est = [i["description"] for _, i in job.items() if i.get("price_source") == "estimated"]
    if est:
        print(f"{len(est)} items priced without price-book history: " + "; ".join(est[:12]))
    if data.get("accepted_options") is not None:
        took = {_key(o) for o in data["accepted_options"]}
        left = [o for o in dict.fromkeys(s.get("option") for s in data.get("sections", [])) if o and _key(o) not in took]
        if left and (data.get("selections") or data.get("owner_supplied")):
            print(f"Not taken: {', '.join(left)}. Check that selections and owner_supplied don't still list anything for it.")
    for name in job.d.get("owner_doing") or []:
        print(f"Owner is doing: {name}. Check that no trade's bullets still promise it.")
    if job.options and not job.units and "agreement" in wanted:
        print("Agreement: base price only. When the customer picks a package, set accepted_options and run this again.")
    if data.get("material_labor") and "itemized" in wanted and (lost := without_split(job)):
        print(f"The Itemized Estimate has no material and labor columns: {len(lost)} items have no known split. Put \"material\" (cost "
              "per unit) on these: " + "; ".join(lost))
    if undated := undated_prices(data):
        print(f"{len(undated)} items priced from an old price of unknown date (not on the list, no current price in the price book): "
              + "; ".join(undated[:12]))
    for k in look:
        print("LOOK: " + k)
    for f in written:
        print(f"-> {f}")
    core = [f for f in written if not f.name.endswith("Material Selection Approval.pdf")]
    if len(core) < 4 and wanted & {"estimate", "agreement", "xactimate", "itemized"}:
        print(f"Note: only {len(core)} of 4 documents written (--only {a.only}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
