"""Xactimate entry sheet: the estimate as room -> section -> CAT / SEL / ACT / CALC, for typing into Xactimate.

    python entry_sheet.py estimate.json --out /mnt/user-data/outputs

Hunter builds the real Xactimate (and its ESX) himself; this is the sheet he types from. Lines are numbered and
grouped under the same italic section headings as the Xactimate PDF (xactimate_pdf.py), so the two line up.

Codes come from references/selectors.csv (category and selector exactly as Forefront's Xactimate prints them on a
rough draft), then from Xactimate's trade summary where it is loaded (Hunter's PC). A line whose item is in neither
prints "?" and is shaded, and the sheet says at the top how many there are: never guess a selector. Add the
item to selectors.csv from a rough draft once Hunter has entered it.

ACT   + replace   - remove   & remove and replace (R&R)   R detach and reset   I install only
CALC  the sketch variable when the quantity is one (F floor, W walls, C ceiling, WC walls and ceiling,
      PF floor perimeter, PC ceiling perimeter), otherwise the item's "calc" from estimate.json, otherwise the number.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

sys.path.insert(0, str(Path(__file__).parent))
from file_names import file_stem, safe  # noqa: E402
from render import apply_choice  # noqa: E402
from xactimate_pdf import GROUP_ORDER, groups_in  # noqa: E402

REFS = Path(__file__).resolve().parent.parent / "references"
PREFIX = [("R&R ", "&"), ("Remove ", "-"), ("Tear out ", "-"), ("Detach & Reset ", "R"), ("Install ", "I")]
PAINT_AREA = re.compile(r" (the walls and ceiling|the walls|the ceiling|the surface area|part of the walls)\b")


def norm(desc: str) -> str:
    """One key for the wordings Xactimate prints for the same selector (paint follows the calc variable)."""
    return PAINT_AREA.sub(" the surface", desc).lower().strip()


def load_selectors(path: Path | None = None) -> dict:
    out = {}
    from price_lookup import TRADE, _read
    for r in [] if path else _read(TRADE):          # the trade summary (on Hunter's PC) names every list item's code: "APP CTRS"
        cat, _, sel = str(r.get("code") or "").partition(" ")
        if cat and sel:
            out.setdefault(norm(r["description"]), (cat, sel.strip()))
    with open(path or REFS / "selectors.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[norm(r["description"])] = (r["cat"], r["sel"])
    return out


def code_for(desc: str, selectors: dict) -> tuple[str, str, str]:
    """(CAT, SEL, ACT) for a line-item description; ("?", "?", act) when the item isn't in selectors.csv."""
    act, base = "+", desc
    for prefix, a in PREFIX:
        if desc.startswith(prefix):
            act, base = a, desc[len(prefix):]
            break
    hit = selectors.get(norm(desc)) or selectors.get(norm(base))
    return (*hit, act) if hit else ("?", "?", act)


def calc_for(item: dict, room: dict | None) -> str:
    if item.get("calc"):
        return str(item["calc"])
    q = float(item.get("quantity", 0))
    if room:
        floor, walls = room.get("floor_sf"), room.get("wall_sf")
        ceil = room.get("ceiling_sf") or floor   # read_scan.py writes null when it's the same as the floor
        pf, pc = room.get("floor_perimeter_lf"), room.get("ceiling_perimeter_lf")
        unit = item.get("unit")
        cands = [("F", floor), ("W", walls), ("WC", (walls or 0) + (ceil or 0) if walls else None)] if unit == "SF" \
            else [("PF", pf), ("PC", pc)] if unit == "LF" else []
        for name, v in cands:
            if v and abs(q - float(v)) < 0.011:
                return name
    return f"{q:g}"


def rows_for(data: dict, selectors: dict):
    """Yields ("room", name) / ("group", name) / ("item", n, cat, sel, act, calc, unit, description)."""
    rooms = {r["name"]: r for r in data.get("rooms", [])}
    n = 0
    for sec in data.get("sections", []):
        label = sec["name"] + (f"  (optional: {sec['option']})" if sec.get("option") else "")
        yield ("room", label)
        by = {g: [] for g in GROUP_ORDER}
        for g, i in zip(groups_in(sec.get("items", [])), sec.get("items", [])):
            by.setdefault(g, []).append(i)
        for g, items in by.items():
            if not items:
                continue
            yield ("group", g)
            for i in items:
                n += 1
                cat, sel, act = code_for(i["description"], selectors)
                yield ("item", n, cat, sel, act, calc_for(i, rooms.get(sec["name"])), i.get("unit", ""), i["description"])


def render(data: dict, path: Path, selectors: dict | None = None) -> dict:
    selectors = selectors if selectors is not None else load_selectors()
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=8, leading=9.5)
    code = ParagraphStyle("c", fontName="Courier-Bold", fontSize=9.5, leading=11)
    head = [Paragraph(f"<b>{h}</b>", body) for h in ("#", "CAT", "SEL", "ACT", "CALC", "Unit", "Description (confirms the code)")]
    table, style, unknown, count = [head], [("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black)], [], 0
    for row in rows_for(data, selectors):
        r = len(table)
        if row[0] == "room":
            table.append([Paragraph(f"<b>{escape(row[1])}</b>", ParagraphStyle("r", fontName="Helvetica-Bold", fontSize=10.5, leading=13))] + [""] * 6)
            style += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), colors.HexColor("#B7C9E2")), ("TOPPADDING", (0, r), (-1, r), 5)]
        elif row[0] == "group":
            table.append([Paragraph(f"<b><i>{escape(row[1])}</i></b>", body)] + [""] * 6)
            style += [("SPAN", (0, r), (-1, r)), ("BACKGROUND", (0, r), (-1, r), colors.HexColor("#E7EEF7"))]
        else:
            _, n, cat, sel, act, calc, unit, desc = row
            count += 1
            table.append([str(n), *(Paragraph(escape(x), code) for x in (cat, sel, act, calc)), unit, Paragraph(escape(desc), body)])
            style.append(("LINEBELOW", (0, r), (-1, r), 0.25, colors.HexColor("#BBBBBB")))
            if sel == "?":
                unknown.append(desc)
                style.append(("BACKGROUND", (1, r), (2, r), colors.HexColor("#FFF2A8")))
    t = Table(table, colWidths=[0.35 * inch, 0.5 * inch, 0.95 * inch, 0.4 * inch, 0.95 * inch, 0.4 * inch, 3.95 * inch], repeatRows=1)
    t.setStyle(TableStyle(style + [("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, -1), 8),
                                   ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    title = escape(f"Xactimate entry sheet: {data.get('customer', '')}, {data.get('address', '')}")
    claim = f"Claim {escape(str(data['claim_number']))}   " if data.get("claim_number") else ""
    blank = f"<b>{len(unknown)} of {count} lines have no code on file.</b>   " if unknown else ""
    sub = (f"Estimate {escape(str(data.get('estimate_number') or ''))}   {claim}Price list {escape(str(data.get('price_list') or ''))}   {blank}"
           "ACT: + replace, - remove, &amp; R&amp;R, R detach and reset, I install.   "
           "CALC: F floor, W walls, WC walls and ceiling, PF floor perimeter; a number is typed as is.   "
           "Shaded ? = no code on file, look it up by the description.")
    doc = SimpleDocTemplate(str(path), pagesize=letter, leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                            topMargin=0.5 * inch, bottomMargin=0.5 * inch, title="Xactimate entry sheet")
    doc.build([Paragraph(f"<b>{title}</b>", ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=11, leading=14)),
               Paragraph(sub, ParagraphStyle("s", fontName="Helvetica-Oblique", fontSize=7.5, leading=9, textColor=colors.HexColor("#555555"))),
               Spacer(1, 6), t])
    return {"lines": count, "unknown": unknown}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("estimate", type=Path)
    ap.add_argument("--out", type=Path, default=Path("."))
    ap.add_argument("--name", help="file name stem (default: the customer's last name)")
    a = ap.parse_args(argv)
    from check_estimate import load, shape
    raw = load(a.estimate)
    if bad := shape(raw):
        print("\n".join("WRONG: " + b for b in bad), file=sys.stderr)
        return 1
    data = apply_choice(raw)     # just what the customer picked, if he has
    stem = safe(a.name) or file_stem(data)
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{stem} - Xactimate Entry Sheet.pdf"
    res = render(data, path)
    print(f"-> {path}")
    print(f"{res['lines']} lines, {len(res['unknown'])} without a code on file")
    for d in dict.fromkeys(res["unknown"]):
        print(f"  ? {d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
