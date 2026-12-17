#!/usr/bin/env python3
"""Turn estimate.json into Forefront's documents (needs only reportlab, which Claude's sandbox has).

    python render.py estimate.json --out /mnt/user-data/outputs
    python render.py estimate.json --out out --only estimate          # estimate | agreement | xactimate | itemized
    python render.py estimate.json --out out --only selections        # the Material Selection Approval sheet

Writes:
    <Last Name> - Reconstruction Estimate.pdf   pick-your-package cards, price by trade, the work, exclusions (Palmer layout)
    <Last Name> - Reconstruction Agreement.pdf  same scope + material selections, waivers, terms, signature
    <Last Name> - Xactimate Estimate.pdf        Xactimate-format estimate (Forefront letterhead, rooms, recaps, sketch)
    <Last Name> - Itemized Estimate.pdf             Forefront's own room-by-room line items, our wording, floor plan in it
    <Last Name> - Material Selection Approval.pdf   only with --only selections: the owner's sign-off on finishes

and prints the totals. The JSON format is in references/estimate_format.md.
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
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, Image, KeepTogether, PageBreak, PageTemplate,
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

TRADE_ORDER = ["Demolition & General Conditions", "Framing", "Insulation", "Insulation & Drywall", "Drywall", "Tile & Waterproofing", "FRP Wall Panels", "Cabinetry & Vanities",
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

class Job:
    def __init__(self, data: dict, company: dict):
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
        when = data.get("date")
        self.date = date.fromisoformat(when) if when else date.today()

    # per-line money, like Xactimate
    @staticmethod
    def ext(i) -> float:
        return r2(float(i.get("quantity", 0)) * float(i.get("unit_price", 0)))

    def op(self, i) -> float:
        return r2(self.ext(i) * self.op_pct / 100)

    def line_total(self, i) -> float:
        return r2(self.ext(i) + float(i.get("tax", 0) or 0) + self.op(i))

    def items(self, option=None):
        for s in self.sections:
            if option is None or s.get("option", "") == option:
                for i in s.get("items", []):
                    yield s, i

    def xact_total(self, option="") -> float:
        items = [i for _, i in self.items(option)]
        return r2(sum(self.line_total(i) for i in items) + sum(self.ext(i) for i in items) * self.tax_pct / 100)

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


# ---------------------------------------------------------------- flowables

class Bar(Flowable):
    """Navy bar with a title on the left and an amount on the right."""

    def __init__(self, left: str, right: str = "", width=WIDTH, radius=3):
        super().__init__()
        self.left, self.right, self.width, self.height, self.radius = left, right, width, 18, radius

    def draw(self):
        c = self.canv
        c.setFillColor(NAVY)
        c.roundRect(0, 0, self.width, self.height, self.radius, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(8, 5.5, self.left)
        if self.right:
            c.drawRightString(self.width - 8, 5.5, self.right)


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
    out = [Paragraph("What This Does Not Include", ParagraphStyle("h2k", parent=H2, keepWithNext=1))]
    for e in company.get("exclusions", []):
        out += [Bullet(f"<b>{esc(e['lead'])}</b> {esc(e['text'].replace('{doc}', word))}", bar=agreement), Spacer(1, 2)]
    return out


# ---------------------------------------------------------------- Reconstruction Estimate

GREEN = colors.HexColor("#2e7d4f")
CARD_BLUE = colors.HexColor("#4a8fc6")


def packages(scopes: list) -> list[dict]:
    """Base, Base + each option, and Everything (with two or more options)."""
    base, opts = scopes[0], scopes[1:]
    if not opts:
        return [{"name": "Total Job Price", "short": "Total", "total": base["total"], "has": {""}, "color": NAVY}]
    out = [{"name": "Base", "short": "Base", "total": base["total"], "has": {""}, "color": NAVY}]
    out += [{"name": f"Base + {o['option']}", "short": f"+{o['option']}", "total": r2(base["total"] + o["total"]),
             "has": {"", o["option"]}, "color": CARD_BLUE} for o in opts]
    if len(opts) > 1:
        out.append({"name": "Everything", "short": "Everything", "total": r2(sum(x["total"] for x in scopes)),
                    "has": {"", *(o["option"] for o in opts)}, "color": GREEN})
    return out


def package_cards(pkgs: list, billing: list) -> list:
    pcts = [b["pct"] for b in billing]
    white = dict(textColor=colors.white)
    cells = []
    for p in pkgs:
        lines = [Paragraph(f"<b>{esc(p['name'])}</b>", S("pn", fontSize=8.5, leading=11, **white)),
                 Paragraph(f"<b>{money(p['total'])}</b>", S("pt", fontSize=17, leading=22, spaceBefore=2, spaceAfter=4, **white))]
        lines += [Paragraph(f"{esc(b['short'])} ({b['pct']:g}%)<br/>{money(v)}", S("pb", fontSize=7, leading=9, spaceAfter=2,
                                                                                   textColor=colors.HexColor("#e8eef4")))
                  for b, v in zip(billing, payments(p["total"], pcts))]
        cells.append(lines)
    per = 4
    out = []
    for k in range(0, len(cells), per):
        row = cells[k:k + per]
        colors_row = [p["color"] for p in pkgs[k:k + per]]
        n = len(row) if len(cells) <= per else per
        row += [""] * (n - len(row))
        gap = 6
        w = (WIDTH - gap * (n - 1)) / n
        data, widths, style = [[]], [], [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 8),
                                         ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]
        for i, c in enumerate(row):
            if i:
                data[0].append("")
                widths.append(gap)
            col = len(data[0])
            data[0].append(c)
            widths.append(w)
            if i < len(colors_row):
                style += [("BACKGROUND", (col, 0), (col, 0), colors_row[i]), ("LEFTPADDING", (col, 0), (col, 0), 8)]
        t = Table(data, colWidths=widths)
        t.setStyle(TableStyle(style))
        out += [t, Spacer(1, 6)]
    return out


def grid(head: list, rows: list, widths: list, total_row: bool = False, center_from: int = 1) -> Table:
    """A plain table: small caps header, thin rules, optional bold last row."""
    hs = [S("gh", fontSize=6.5, leading=9, textColor=MUTED, alignment=TA_RIGHT if i >= center_from else 0)
          for i in range(len(head))]
    data = [[Paragraph(esc(h).upper(), hs[i]) for i, h in enumerate(head)]]
    for r, row in enumerate(rows):
        last = total_row and r == len(rows) - 1
        data.append([Paragraph(f"<b>{esc(v)}</b>" if last else esc(v),
                               S("gc", fontSize=9 if last else 8, leading=12, alignment=TA_RIGHT if i >= center_from else 0,
                                 textColor=GREEN if v == "Yes" else MUTED if v == "—" else INK)) for i, v in enumerate(row)])
    t = Table(data, colWidths=widths, repeatRows=1)
    st = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, 0), 1, NAVY),
          ("LINEBELOW", (0, 1), (-1, -1), 0.5, RULE), ("TOPPADDING", (0, 0), (-1, -1), 4),
          ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (0, -1), 0)]
    if total_row:
        st += [("LINEABOVE", (0, -1), (-1, -1), 1, NAVY), ("LINEBELOW", (0, -1), (-1, -1), 1, NAVY)]
    t.setStyle(TableStyle(st))
    return t


def package_rows(job: Job, scopes: list) -> list[tuple[str, str]]:
    """(row label, option) for "What's in each package": the base scope's areas, then each option."""
    groups = {s.get("option", ""): s.get("groups") for s in job.d.get("scopes", [])}
    rows = []
    base = groups.get("")
    if base:
        rows += [(g, "") for g in base]
    else:
        names = list(dict.fromkeys(s["name"] for s in job.sections if not s.get("option")))
        rooms = [n for n in names if not any(w in n.lower() for w in ("general conditions", "labor minimum"))]
        rows += [(n, "") for n in rooms] + ([("Project Costs", "")] if len(rooms) < len(names) else [])
    for sc in scopes[1:]:
        g = groups.get(sc["option"])
        rows += [(x, sc["option"]) for x in g] if g else [(sc["areas"] or sc["option"], sc["option"])]
    return rows


def render_estimate(job: Job, company: dict, path: Path):
    """The customer estimate, as on Palmer (December 2026): pick-your-package cards, what's in each package,
    price by trade, items the owner can handle, what the owner supplies, timeline, then the work by trade."""
    d, scopes = job.d, job.scopes()
    if job.units or d.get("estimate_layout") == "classic":
        return render_estimate_classic(job, company, path)
    has_options = len(scopes) > 1
    numbers = d.get("estimate_numbers") or ([d["estimate_number"]] if d.get("estimate_number") else [])
    job_lines = (f"Estimate: {esc(', '.join(numbers))}<br/>" if numbers else "") + \
        f"Estimator: {esc(d.get('estimator') or company.get('estimator', ''))}<br/>" \
        f"Date: {job.date.month}/{job.date.day}/{job.date.year}"
    story = info_block([("Property", address_html(d.get("address"))), ("Customer", esc(d.get("customer"))),
                        ("Job", job_lines)], NAVY)
    if d.get("intro"):
        story += [callout(esc(d["intro"])), Spacer(1, 6)]
    billing = company.get("billing", [])
    pkgs = packages(scopes)
    sub = S("sub", fontSize=8, leading=11, textColor=BODY, spaceAfter=6)
    if has_options:
        story += [Paragraph("Pick your package", H2),
                  Paragraph("Every package includes the full base scope. Tell us which one you want and we will build "
                            "the agreement from it.", sub)]
    else:
        story += [Paragraph("Your price", H2)]
    story += package_cards(pkgs, billing)

    if has_options:
        rows = [[label] + ["Yes" if opt in p["has"] else "—" for p in pkgs] for label, opt in package_rows(job, scopes)]
        w0 = WIDTH * 0.34
        story += [Paragraph("What's in each package", H2),
                  grid([""] + [p["short"] for p in pkgs], rows, [w0] + [(WIDTH - w0) / len(pkgs)] * len(pkgs))]

    trades = sorted({t["name"] for sc in scopes for t in sc["trades"]}, key=trade_key)
    by = {(sc["option"], t["name"]): t["total"] for sc in scopes for t in sc["trades"]}
    rows = [[tr] + [money(by[(sc["option"], tr)]) if (sc["option"], tr) in by else "" for sc in scopes] for tr in trades]
    rows.append(["Total"] + [money(sc["total"]) for sc in scopes])
    head = ["Trade"] + (["Base"] + [sc["option"] for sc in scopes[1:]] if has_options else ["Price"])
    w0 = WIDTH * 0.4
    story += [Paragraph("Price by trade", H2),
              grid(head, rows, [w0] + [(WIDTH - w0) / len(scopes)] * len(scopes), total_row=True)]

    # Items the owner can take care of themselves (detach before, reset after): line items marked "diy".
    diy = defaultdict(float)
    for _, i in job.items():
        if i.get("diy"):
            diy[i["diy"]] += job.line_total(i)
    if diy:
        rows = [[k, money(r2(v * (1 + job.markup / 100)))] for k, v in diy.items()]
        rows.append(["If you handle all of them", money(r2(sum(v for v in diy.values()) * (1 + job.markup / 100)))])
        story += [KeepTogether([Paragraph("Items you can handle yourself", H2),
                                Paragraph("These are in the prices above. Any you would rather do yourself, detach before "
                                          "we start and reset when we finish, and we take them off the estimate.", sub),
                                grid(["If you handle it yourself", "You save"], rows, [WIDTH * 0.75, WIDTH * 0.25],
                                     total_row=True)])]

    boxes = [(title, d.get(key)) for title, key in (("You supply", "owner_supplies"), ("Timeline", "timeline")) if d.get(key)]
    if boxes:
        gap = 10
        w = (WIDTH - gap * (len(boxes) - 1)) / len(boxes)
        cells, widths = [], []
        for k, (title, items) in enumerate(boxes):
            if k:
                cells.append("")
                widths.append(gap)
            cells.append([Paragraph(esc(title).upper(), S("bxh", fontSize=6.5, leading=9, textColor=MUTED, spaceAfter=3))]
                         + [Bullet(esc(x)) for x in items])
            widths.append(w)
        t = Table([cells], colWidths=widths)
        st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]
        for k in range(len(boxes)):
            st += [("BACKGROUND", (k * 2, 0), (k * 2, 0), PALE), ("LEFTPADDING", (k * 2, 0), (k * 2, 0), 9)]
        t.setStyle(TableStyle(st))
        story += [Spacer(1, 12), t]

    th = S("th", fontSize=10, leading=13, textColor=NAVY, spaceBefore=8, spaceAfter=2)
    for sc in scopes:
        head = ("The work — Base scope" if has_options else "The work") if not sc["option"] else f"The work — Option: {sc['option']}"
        story.append(Paragraph(esc(head), ParagraphStyle("h2w", parent=H2, spaceBefore=16)))
        if sc["option"]:
            desc = sc["description"] or (f"{sc['areas'].rstrip('.')}. " if sc["areas"] else "") + \
                "Optional add-on, priced separately and only included if you choose it."
            story.append(Paragraph(esc(desc), NOTE))
        for t in sc["trades"]:
            block = [Paragraph(f"<b>{esc(t['name'])}</b> <font color='#7b8794'>· {money(t['total'])}</font>", th)]
            block += [Bullet(esc(b)) for b in t["bullets"]]
            if t["note"]:
                block.append(Paragraph(esc(t["note"]), ParagraphStyle("tn", parent=NOTE, spaceBefore=2)))
            story.append(KeepTogether(block))

    story += exclusions(company, "estimate", agreement=False)
    pcts = ", ".join(f"{b['pct']:g}% {b['short'][0].lower()}{b['short'][1:]}" for b in billing)
    first = scopes[0]["total"]
    total_line = (f"Total Job Price (Base Scope): {money(first)}." if has_options else f"Total Job Price: {money(first)}.")
    story += [Spacer(1, 4), Paragraph(esc(f"{total_line} Payments are {pcts}."), BODY_S),
              Paragraph(esc(company.get("license_line", "")), BODY_S)]
    make_doc(path, "Reconstruction Estimate", company).build(story)
    return scopes


def render_estimate_classic(job: Job, company: dict, path: Path):
    """The earlier customer estimate (cost summary, trades, billing table). Used for multi-unit jobs, or with
    "estimate_layout": "classic"."""
    d, scopes = job.d, job.scopes()
    has_options = len(scopes) > 1
    numbers = d.get("estimate_numbers") or ([d["estimate_number"]] if d.get("estimate_number") else [])
    job_lines = (f"Estimate: {esc(', '.join(numbers))}<br/>" if numbers else "") + \
        f"Estimator: {esc(d.get('estimator') or company.get('estimator', ''))}<br/>" \
        f"Date: {job.date.month}/{job.date.day}/{job.date.year}"
    story = info_block([("Property", address_html(d.get("address"))), ("Customer", esc(d.get("customer"))),
                        ("Job", job_lines)], NAVY)
    if d.get("intro"):
        story += [callout(esc(d["intro"])), Spacer(1, 6)]
    combined = r2(sum(s["total"] for s in scopes))
    names = " and ".join(s["option"] for s in scopes[1:])
    units = job.units
    if units:
        rows = [(s["title"], money(s["total"])) for s in scopes] + [("Total Job Price", money(combined))]
        story += [Paragraph("Cost Summary", H2),
                  money_table(rows, total_rows=[len(rows) - 1], plain_rows=range(len(rows) - 1))]
    elif has_options:
        rows = [("Base Scope", money(scopes[0]["total"])), ("Total Job Price (Base Scope)", money(scopes[0]["total"]))]
        rows += [(f"Optional: {s['option']}", money(s["total"])) for s in scopes[1:]]
        rows.append((f"Total Job Price with Optional {names}", money(combined)))
        story += [Paragraph("Cost Summary", H2),
                  money_table(rows, total_rows=[1, len(rows) - 1], italic_rows=range(2, len(rows) - 1),
                              plain_rows=[0, *range(2, len(rows) - 1)])]
    story.append(Paragraph(esc(company.get("amounts_note", "")), S("an", fontSize=7.5, textColor=MUTED, spaceBefore=6)))
    for scope in scopes:
        story += scope_flowables(scope, has_options, agreement=False)
    story += exclusions(company, "estimate", agreement=False)

    billing = company.get("billing", [])
    pcts = [b["pct"] for b in billing]
    tail = [Paragraph("Job Total &amp; Billing", H2)]
    if has_options and not units:
        head = ["", "Total"] + [f"{b['short']} ({b['pct']:g}%)" for b in billing]
        rows = [("Total Job Price (Base Scope)", scopes[0]["total"], True)]
        rows += [(f"Optional: {s['option']}, if accepted", s["total"], False) for s in scopes[1:]]
        rows.append((f"Total Job Price with Optional {names}", combined, True))
        data = [[Paragraph(f"<b>{esc(h)}</b>", S("bh", fontSize=6.5, textColor=MUTED, alignment=TA_RIGHT)) for h in head]]
        for label, total, strong in rows:
            sz = 10 if strong else 7.5
            cell = S("bc", fontSize=sz, leading=sz + 3, alignment=TA_RIGHT, fontName="Helvetica-Bold" if strong else "Helvetica")
            data.append([Paragraph(esc(label), S("bl", fontSize=sz, leading=sz + 3, fontName="Helvetica-Bold" if strong else "Helvetica")),
                         Paragraph(money(total), S("bt", fontSize=sz, leading=sz + 3, fontName="Helvetica-Bold", alignment=TA_RIGHT))]
                        + [Paragraph(money(v), cell) for v in payments(total, pcts)])
        widths = [WIDTH * 0.34, WIDTH * 0.14] + [WIDTH * 0.52 / len(billing)] * len(billing)
        t = Table(data, colWidths=widths)
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 1.2, NAVY), ("LINEBELOW", (0, 1), (-1, -2), 0.6, RULE),
                               ("LINEBELOW", (0, -1), (-1, -1), 1.2, NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("TOPPADDING", (0, 1), (-1, -1), 7), ("BOTTOMPADDING", (0, 1), (-1, -1), 7)]))
        tail += [t, Paragraph(f"Payment for the Base Scope, and for the optional {esc(names.lower())} if accepted, is "
                              "Owner’s responsibility per the schedule above.", S("p", fontSize=7.5, textColor=MUTED, spaceBefore=6))]
    else:
        total = combined if units else scopes[0]["total"]
        rows = [("Total Job Price", money(total))] + [(f"{b['label']} ({b['pct']:g}%)", money(v))
                                                     for b, v in zip(billing, payments(total, pcts))]
        tail += [money_table(rows, total_rows=[0], plain_rows=range(1, len(rows))),
                 Paragraph("Payment for the full Total Job Price is Owner’s responsibility per the schedule above.",
                           S("p", fontSize=7.5, textColor=MUTED, spaceBefore=6))]
    tail += [Spacer(1, 6), Paragraph(esc(company.get("license_line", "")), BODY_S)]
    story.append(KeepTogether(tail))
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
        img = sel.get("image")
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
from itemized_pdf import render_itemized  # noqa: E402


# ---------------------------------------------------------------- main

def safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in " -_.,&" else "_" for ch in name).strip() or "Estimate"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("estimate", type=Path)
    p.add_argument("--out", type=Path, default=Path("."))
    p.add_argument("--only", default="estimate,agreement,xactimate,itemized")
    p.add_argument("--company", type=Path, default=ASSETS / "company.json")
    a = p.parse_args(argv)

    data = json.loads(a.estimate.read_text(encoding="utf-8"))
    company = json.loads(a.company.read_text(encoding="utf-8"))
    job = Job(data, company)
    problems = [f"{s['name']}: '{i.get('description', '?')}' has no trade" for s, i in job.items() if not i.get("trade")]
    for msg in problems[:10]:
        print("! " + msg, file=sys.stderr)

    a.out.mkdir(parents=True, exist_ok=True)
    # Forefront names files by the customer's last name: "Wegener - Reconstruction Agreement.pdf"
    cust = (data.get("customer") or "").strip()
    last = cust.split(",")[0].strip() if "," in cust else (cust.split()[-1] if cust else "")
    stem = safe(last or data.get("estimate_number") or "Estimate")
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
    est = [i["description"] for _, i in job.items() if i.get("price_source") == "estimated"]
    if est:
        print(f"{len(est)} items priced without price-book history: " + "; ".join(est[:12]))
    for f in written:
        print(f"-> {f}")
    core = [f for f in written if not f.name.endswith(("Material Selection Approval.pdf", "Itemized Estimate.pdf"))]
    if len(core) < 3 and wanted & {"estimate", "agreement", "xactimate"}:
        print(f"Note: only {len(core)} of 3 documents written (--only {a.only}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
