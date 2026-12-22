#!/usr/bin/env python3
"""Write "<Last> - Supplement Request <n>.pdf" from supplement.json (references/supplements_format.md).

    python supplement_pdf.py supplement.json --out DIR [--check] [--no-prices] [--draft]

Looks like our Itemized Estimate. What we're asking for is in bold; the carrier's own lines are printed beside it in
regular type, with their line numbers, for reference only and never in the total.

It stops, and says why, when an ask hasn't been checked, when one failed a check and Hunter hasn't OK'd it, when a photo
number is missing, or when there is no photo report. --check only lists what's open and writes nothing. --draft writes
"<Last> - DRAFT Supplement Request <n>.pdf" for Hunter to read while questions are open: every page says DRAFT and each open
question is printed in red under its item. It never goes to the carrier. What is listed under FIX FIRST stops it too.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import OrderedDict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import itemized_pdf as look
from file_names import file_stem
from itemized_pdf import (BIG, FOOT, HAIR, INK, LAB, LABR, NAVY, NUM, NUMB, P, PALE, PB, ROOM, ROOMR, RULE, SKY, SUB, VAL, W, WHY, esc, inch,
                          money, plain, qty, up)
from our_wording import ours
from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, Spacer, Table, TableStyle

OPEN = look.S("open", fontName="Helvetica-Bold", fontSize=7.8, leading=10.2, textColor=look.colors.HexColor("#b42318"))
CHECKS = OrderedDict([
    ("existed", "Was it there before the loss?"),
    ("photo", "Does a clear photo show it?"),
    ("caused", "Did this loss cause it?"),
    ("unpaid", "Is it still unpaid (not in mitigation's bill, not part of another line)?"),
    ("like_for_like", "Is it like for like, not an upgrade?"),
    ("confirmed", "Is it confirmed as done, planned or needed, and by whom?"),
])
ACTIONS = ("add", "change", "remove")
ANSWERS = ("open", "approved", "refused", "conceded")


def r2(x: float) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def refs(lines: list[dict]) -> str:
    ns = [str(c["line"]) for c in lines if c.get("line")]
    return "" if not ns else ("line " if len(ns) == 1 else "lines ") + ", ".join(ns)


def photos(item: dict) -> str:
    ns = [str(n) for n in item.get("photos") or []]
    return "" if not ns else ("Photo " if len(ns) == 1 else "Photos ") + ", ".join(ns)


def asking(d: dict) -> list[dict]:
    """What this request asks for: items still open. Refused, approved and conceded ones stay in the file and off the paper."""
    return [i for i in d.get("items") or [] if (i.get("status") or "open") == "open"]


class Money:
    """A line's money, O&P rounded once per line like every Forefront document. A change is the new line less theirs."""

    def __init__(self, d: dict):
        self.pct = float(d.get("overhead_pct", 10)) + float(d.get("profit_pct", 10))

    def whole(self, i: dict) -> tuple[float, float, float]:
        ext = r2(float(i.get("quantity") or 0) * float(i.get("unit_price") or 0))
        tax = r2(float(i.get("tax") or 0))
        op = 0.0 if i.get("no_op") else r2(ext * self.pct / 100)
        return ext, tax, op

    def line(self, i: dict) -> dict:
        ext, tax, op = self.whole(i)
        total = r2(ext + tax + op)
        theirs = r2(sum(float(c.get("rcv") or 0) for c in i.get("carrier_lines") or []))
        action = i.get("action") or "add"
        if action == "change":
            return {"ext": ext, "tax": tax, "op": op, "total": total, "theirs": theirs, "ask": r2(total - theirs)}
        if action == "remove":
            return {"ext": 0.0, "tax": 0.0, "op": 0.0, "total": 0.0, "theirs": theirs, "ask": -theirs}
        replaced = r2(sum(float(c.get("rcv") or 0) for c in i.get("replaces") or []))
        return {"ext": ext, "tax": tax, "op": op, "total": total, "theirs": replaced, "ask": r2(total - replaced)}


def open_checks(i: dict) -> list[tuple[str, str]]:
    """(check, "no" or "unknown") for each check on this item Hunter still has to settle."""
    action, checks = i.get("action") or "add", i.get("checks") or {}
    if i.get("hunter_ok") is True or action == "remove":
        return []
    skip = ("existed", "photo", "caused") if action == "change" and i.get("their_own_mismatch") else ()      # their line, their price
    said = [(k, str(checks.get(k) or "unknown").strip().lower()) for k in CHECKS if k not in skip]
    return [(k, a) for k, a in said if a in ("no", "unknown")]


def review(d: dict) -> tuple[list[str], list[str]]:
    """(what stops it, questions for Hunter)."""
    stop, ask = [], []
    if not str(d.get("customer") or "").strip():
        stop.append("customer is blank")
    if not (d.get("carrier") or {}).get("claim_number"):
        stop.append("carrier.claim_number is blank")
    if not str(d.get("number") or "").isdigit() or not int(d["number"]):
        stop.append("number must be the round: 1 for the first request, 2 for the next")
    try:
        dt.date.fromisoformat(d["date"]) if d.get("date") else None
    except (TypeError, ValueError):
        stop.append(f"date {d['date']!r} must look like 2026-01-15")
    items, prices = asking(d), not d.get("no_prices")
    if not items and not d.get("op_request"):
        stop.append("nothing in items is open, so there is nothing to ask for")
    seen: dict = {}         # their line -> the item that already changes, removes or replaces it
    asked: dict = {}
    for n, i in enumerate(d.get("items") or [], 1):
        what = f"item {n} ({i.get('room') or 'no room'}: {i.get('description') or 'no description'})"
        status = i.get("status") or "open"
        if status not in ANSWERS:
            stop.append(f"{what}: status {status!r} must be one of {', '.join(ANSWERS)}")
        if status == "refused" and not i.get("answer"):
            stop.append(f"{what}: refused, but \"answer\" doesn't say why")
        if status != "open":
            continue
        action = i.get("action") or "add"
        if action not in ACTIONS:
            stop.append(f"{what}: action {action!r} must be add, change or remove")
        if not i.get("room") or not i.get("description"):
            stop.append(f"{what}: needs a room and a description")
        if not str(i.get("reason") or "").strip():
            stop.append(f"{what}: needs a one-sentence reason")
        if action != "remove" and (not float(i.get("quantity") or 0) or not i.get("unit")):
            stop.append(f"{what}: has no quantity. Measure it; don't guess a size")
        if action in ("change", "remove") and not i.get("carrier_lines"):
            stop.append(f"{what}: a {action} needs carrier_lines, the lines on their estimate it is about")
        if action != "remove":
            if float(i.get("quantity") or 0) < 0 or float(i.get("unit_price") or 0) < 0:
                stop.append(f"{what}: quantity and price can't be below zero. To take a line off, use remove")
            if not float(i.get("unit_price") or 0) and prices:
                stop.append(f"{what}: has no unit price")
        if action != "add" and i.get("replaces"):
            stop.append(f"{what}: replaces is only for an add. A {action} names their line in carrier_lines")
        key = (str(i.get("room")).strip().lower(), str(i.get("description")).strip().lower(), action)
        if action == "add" and key in asked:
            stop.append(f"{what}: item {asked[key]} already asks for this in the same room. Put them on one line")
        asked.setdefault(key, n)
        for c in (i.get("replaces") if action == "add" else i.get("carrier_lines")) or []:      # their price for these comes off
            if prices and c.get("rcv") in (None, ""):
                stop.append(f"{what}: their line {c.get('line') or '(no number)'} has no rcv, so the difference would come out wrong. It's in the carrier's JSON")
            if not c.get("line"):
                stop.append(f"{what}: one of their lines has no line number")
            elif str(c["line"]) in seen:
                stop.append(f"{what}: line {c['line']} is already changed, removed or replaced by {seen[str(c['line'])]}, so its price would come off twice")
            else:
                seen[str(c["line"])] = what
        checks = i.get("checks") or {}
        ask += [f"{what}: {CHECKS[k]}" if a == "unknown" else f"{what}: the answer to \"{CHECKS[k]}\" is no. Leave it out, or does Hunter want it in anyway?"
                for k, a in open_checks(i)]
        for key in CHECKS:
            if action == "remove" or (action == "change" and i.get("their_own_mismatch") and key in ("existed", "photo", "caused")):
                continue        # their line, their price: nothing new to prove
            a = str(checks.get(key) or "unknown").strip().lower()
            if a not in ("yes", "no", "unknown"):
                stop.append(f"{what}: checks.{key} must be yes, no or unknown")
        if action != "remove" and not (action == "change" and i.get("their_own_mismatch")) and str(checks.get("photo") or "").lower() == "yes" and not i.get("photos"):
            stop.append(f"{what}: says a photo shows it, but photos is empty. Give the numbers from the photo report")
        if i.get("asked_before") and not i.get("new_evidence"):
            stop.append(f"{what}: they already refused this. Say what's new in new_evidence, or leave it out")
        if re.search(r"mitigation|water extract|dehumidif|air mover|air scrub|pack ?-?out|abatement|asbestos", str(i.get("description")), re.I):
            stop.append(f"{what}: this isn't reconstruction. The mitigation team sends its own supplement")
    for c in d.get("conceding") or []:
        if not (isinstance(c, dict) and c.get("hunter_ok") is True):
            ask.append(f"conceding \"{c.get('text') if isinstance(c, dict) else c}\": does Hunter agree?")
    if op := d.get("op_request"):
        if len(op.get("trades") or []) < 3:
            stop.append("op_request: name the trades left in the approved scope. With one or two, don't ask for O&P")
        if prices and float(op.get("base") or 0) <= 0:
            stop.append("op_request: base is the approved work without O&P, from compare_estimates.py")
        if both := [str(n) for n in op.get("lines") or [] if str(n) in seen]:
            stop.append(f"op_request: line {', '.join(both)} is also changed, replaced or removed by an item, which carries its own O&P. Take it out of lines and out of base")
    if any(i.get("photos") for i in items) and not d.get("photo_report"):
        stop.append("photo_report is blank. A supplement always goes with a photo report, never a CompanyCam link")
    if re.search(r"companycam\.com", json.dumps(d), re.I):
        stop.append("there is a CompanyCam link in it. Use photo numbers from the photo report")
    return stop, ask


def render(d: dict, company: dict, path: Path, draft: bool = False) -> dict:
    m, items, prices = Money(d), asking(d), not d.get("no_prices")
    carrier, n = d.get("carrier") or {}, int(d["number"])
    x = company.get("xactimate", {})
    look.TITLE = f"{'DRAFT ' if draft else ''}Supplement Request {n}"
    date = dt.date.fromisoformat(d["date"]) if d.get("date") else dt.date.today()
    when = f"{date:%B} {date.day}, {date.year}"
    claim = f"Claim {carrier['claim_number']}"
    sub = " · ".join(v for v in (claim, d.get("customer"), when) if v)

    asked = r2(sum(m.line(i)["ask"] for i in items))
    request = d.get("op_request") or {}
    op_amount = r2(float(request.get("base") or 0) * m.pct / 100)
    total = r2(asked + op_amount)

    def table(rows, widths, extra):
        return plain(Table(rows, colWidths=widths, repeatRows=1), [("LINEBELOW", (0, 0), (-1, 0), 0.8, INK), *extra])

    def header(name, right=""):
        t = Table([[Paragraph(esc(name), ROOM), Paragraph(right, ROOMR)]], colWidths=[W * 0.7, W * 0.3])
        t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 2, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    # ---- who and what
    theirs = [f"Estimate {carrier['estimate_number']}" if carrier.get("estimate_number") and carrier["estimate_number"] != carrier["claim_number"] else "",
              f"dated {carrier['estimate_date']}" if carrier.get("estimate_date") else "", f"price list {carrier['price_list']}" if carrier.get("price_list") else ""]
    facts = [("Property owner", d.get("customer"), esc(d.get("address"))),
             ("Claim", carrier["claim_number"], "<br/>".join(esc(v) for v in (carrier.get("name"), f"Date of loss {carrier['date_of_loss']}" if carrier.get("date_of_loss") else "") if v)),
             ("Their estimate", money(float(carrier["total"])) if carrier.get("total") and prices else (carrier.get("estimate_date") or "On file"),
              "<br/>".join(esc(v) for v in theirs if v)),
             ("Estimator", d.get("estimator") or x.get("estimator") or company.get("estimator", ""),
              "<br/>".join(esc(v) for v in (x.get("business_phone") or company.get("phone"), x.get("email") or company.get("email")) if v))]
    cells = [[[Paragraph(up(a), LAB), Paragraph(esc(b), VAL), Paragraph(c, SUB)] for a, b, c in facts]]
    story = [plain(Table(cells, colWidths=[W * 0.27, W * 0.23, W * 0.24, W * 0.26]),
                   [("BOX", (0, 0), (-1, -1), 0.7, RULE), ("LINEAFTER", (0, 0), (-2, -1), 0.7, RULE), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]),
             Spacer(1, 9)]
    how = ["<b>Supplement items are in bold.</b> Lines in regular type are already on your estimate. They are here for reference, with your line numbers, "
           "and are not in the supplement total."]
    if prices and any((i.get("action") or "add") != "add" or i.get("replaces") for i in items):
        how.append("Where we change or replace one of your lines, only the difference is asked for.")
    if carrier.get("agreed"):
        how.append("These are changes to the agreed estimate. Nothing else on it changes.")
    if d.get("photo_report"):
        how.append("Photo numbers are from the attached photo report.")
    left: list = [Paragraph(" ".join(how), SUB)]
    if draft:
        left.insert(0, Paragraph("DRAFT for Hunter. Not for the carrier: the questions in red are still open.", OPEN))
    if d.get("conceding"):
        left += [Spacer(1, 7), Paragraph("WE AGREE WITH", LAB)] + [Paragraph("- " + esc(c["text"] if isinstance(c, dict) else c), SUB if not draft or (isinstance(c, dict) and c.get("hunter_ok") is True) else OPEN) for c in d["conceding"]]
    if d.get("corrections"):
        left += [Spacer(1, 7), Paragraph("CORRECTIONS TO OUR OWN ESTIMATE", LAB)] + [Paragraph("- " + esc(c), SUB) for c in d["corrections"]]
    if prices:
        parts = [f"{len(items)} item{'' if len(items) == 1 else 's'} {money(asked) if asked >= 0 else '-' + money(-asked)}"]
        if op_amount:
            parts.append(f"Overhead and profit on your approved work {money(op_amount)}")
        big = [Paragraph("TOTAL SUPPLEMENT REQUESTED", LAB), Paragraph(money(total) if total >= 0 else "-" + money(-total), BIG), Spacer(1, 3), Paragraph("<br/>".join(parts), SUB)]
        box = Table([[big]], colWidths=[W * 0.36])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE), ("LINEBEFORE", (0, 0), (0, -1), 3, SKY), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                                 ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
        both = Table([[left, "", box]], colWidths=[W * 0.58, W * 0.06, W * 0.36])
        both.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(both)
    else:
        story += left
    story.append(Spacer(1, 12))

    # ---- the items, by room
    widths = [W - 4.02 * inch, 0.72 * inch, 0.8 * inch, 0.85 * inch, 0.75 * inch, 0.9 * inch] if prices else [W - 1.1 * inch, 1.1 * inch]
    names = ("WHAT WE'RE ASKING FOR", "QUANTITY", "UNIT PRICE", "AMOUNT", "O&amp;P", "TOTAL") if prices else ("WHAT WE'RE ASKING FOR", "QUANTITY")
    by_room: OrderedDict = OrderedDict()
    for i in items:
        by_room.setdefault(i["room"], []).append(i)
    number, any_tax = 0, False
    signed = lambda v: money(v) if v >= 0 else "-" + money(-v)
    for room, its in by_room.items():
        rows = [[Paragraph(h, LAB if c == 0 else LABR) for c, h in enumerate(names)]]
        style: list = []
        blank = [""] * (len(widths) - 1)
        for i in its:
            number += 1
            v, action = m.line(i), i.get("action") or "add"
            any_tax = any_tax or v["tax"] > 0
            verb = {"add": "", "change": "Change to: ", "remove": "Remove: "}[action]
            what = [Paragraph(f"{number}. {verb}{esc(ours(i) if action != 'remove' else i['description'])}", PB)]
            tail = ". ".join(t for t in (str(i["reason"]).strip().rstrip("."), photos(i), f"Bid from {i['bid']} attached" if i.get("bid") else "") if t) + "."
            what.append(Paragraph(esc(tail), WHY))
            if draft:
                what += [Paragraph(esc(f"Hunter to confirm: {CHECKS[k]}" + (" We have it as no." if a == "no" else "")), OPEN) for k, a in open_checks(i)]
            first = len(rows)
            amount = f"{qty(i['quantity'])} {esc(i['unit'])}" if action != "remove" else ""
            if prices and action != "remove":
                rows.append([what, Paragraph(amount, NUMB), Paragraph(money(float(i.get("unit_price") or 0)), NUMB), Paragraph(money(v["ext"]), NUMB),
                             Paragraph(money(v["op"]), NUMB), Paragraph(money(v["total"]), NUMB)])
            elif prices:
                rows.append([what, "", "", "", "", Paragraph(signed(v["ask"]), NUMB)])
            else:
                rows.append([what, Paragraph(amount, NUMB)])
            taken = i.get("replaces") if action == "add" else i.get("carrier_lines")
            for c in [*(i.get("carrier_lines") or []), *(i.get("replaces") or [])]:
                off = c in (taken or [])
                word = "Your estimate" if not off else {"add": "Replaces your estimate", "change": "Your estimate", "remove": "Your estimate"}[action]
                ref = f"{word}, line {c['line']}: {c.get('description', '')}" if c.get("line") else f"{word}: {c.get('description', '')}"
                q = f"{qty(c['quantity'])} {esc(c.get('unit', ''))}" if c.get("quantity") else ""
                row = [Paragraph(esc(ref), SUB), Paragraph(q, NUM)]
                if prices:
                    row += [Paragraph(money(float(c["unit_price"])) if c.get("unit_price") else "", NUM), "", "",
                            Paragraph(money(float(c["rcv"])) if c.get("rcv") is not None else "", NUM)]
                rows.append(row)
                style.append(("LEFTPADDING", (0, len(rows) - 1), (0, len(rows) - 1), 16))
            if prices and action != "remove" and v["theirs"]:
                rows.append([Paragraph("Difference requested", PB), "", "", "", "", Paragraph(signed(v["ask"]), NUMB)])
                style.append(("LEFTPADDING", (0, len(rows) - 1), (0, len(rows) - 1), 16))
            style += [("LINEBELOW", (0, len(rows) - 1), (-1, len(rows) - 1), 0.5, HAIR), ("NOSPLIT", (0, first), (-1, len(rows) - 1))]
        if prices:
            rows.append([Paragraph(f"{esc(room)}, supplement items", PB), *blank[:-1], Paragraph(signed(r2(sum(m.line(i)["ask"] for i in its))), NUMB)])
            style.append(("LINEABOVE", (0, len(rows) - 1), (-1, len(rows) - 1), 1, INK))
        t = table(rows, widths, style)
        story += ([KeepTogether([header(room), t])] if len(rows) <= 12 else [CondPageBreak(2.2 * inch), header(room), t]) + [Spacer(1, 12)]

    # ---- overhead and profit on what they already approved
    if request:
        trades = [str(t) for t in request["trades"]]
        body = [header("Overhead and profit", money(op_amount) if prices else "")]
        lead = f"<b>Add {float(d.get('overhead_pct', 10)):g}% overhead and {float(d.get('profit_pct', 10)):g}% profit"
        body.append(Paragraph(lead + (f" on {money(float(request['base']))} of approved work: {money(op_amount)}.</b>" if prices else " to the approved work.</b>"), P))
        body.append(Spacer(1, 3))
        body.append(Paragraph(esc(f"The approved scope takes {len(trades)} trades: {', '.join(trades[:-1])} and {trades[-1]}. "
                                  "Forefront schedules, supervises and warranties all of it as the general contractor."), SUB))
        for t in [*(request.get("sequence") or []), *(request.get("reasons") or [])]:
            body.append(Paragraph("- " + esc(t), SUB))
        if request.get("lines"):
            body.append(Paragraph(esc("Your lines without it: " + ", ".join(map(str, request["lines"])) + "."), SUB))
        story += [KeepTogether(body), Spacer(1, 12)]

    if prices:
        rows = [[Paragraph("SUMMARY", LAB), Paragraph("SUPPLEMENT", LABR)]]
        rows += [[Paragraph(esc(room), P), Paragraph(signed(r2(sum(m.line(i)["ask"] for i in its))), NUM)] for room, its in by_room.items()]
        if op_amount:
            rows.append([Paragraph("Overhead and profit on your approved work", P), Paragraph(money(op_amount), NUM)])
        rows.append([Paragraph("Total Supplement Requested", PB), Paragraph(signed(total), NUMB)])
        end = [("LINEBELOW", (0, 1), (-1, -2), 0.5, HAIR), ("LINEABOVE", (0, -1), (-1, -1), 1, INK)]
        note = f"Prices include labor and materials. Overhead and profit ({m.pct:g}% in all) is shown on each line" + (", and sales tax is included in the line's total where it applies." if any_tax else ".")
        note += " Reconstruction only: mitigation is billed separately."
        story.append(KeepTogether([header("Supplement total"), table(rows, [W - 1.4 * inch, 1.4 * inch], end), Spacer(1, 8), Paragraph(note, FOOT)]))
    look.make_doc(path, company, sub).build(story)
    return {"items": asked, "op": op_amount, "total": total, "count": len(items)}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("json", type=Path)
    p.add_argument("--out", type=Path, default=Path("."))
    p.add_argument("--check", action="store_true", help="list what is open and write nothing")
    p.add_argument("--no-prices", action="store_true", help="scope and quantities only")
    p.add_argument("--draft", action="store_true", help="for Hunter only: write it marked DRAFT with the open questions on it")
    a = p.parse_args()
    d = json.loads(a.json.read_text(encoding="utf-8"))
    if a.no_prices:
        d["no_prices"] = True
    stop, ask = review(d)
    for title, rows in (("FIX FIRST", stop), ("ASK HUNTER", ask)):
        if rows:
            print(f"{title}:\n" + "\n".join(f"  - {r}" for r in rows))
    old = [i for i in d.get("items") or [] if (i.get("status") or "open") != "open"]
    for s in ANSWERS[1:]:
        if these := [i for i in old if i.get("status") == s]:
            print(f"{s.capitalize()}, not on this request: " + "; ".join(f"{i.get('room')}: {i.get('description')}" + (f" ({i['answer']})" if i.get("answer") else "") for i in these))
    report = d.get("photo_report")
    if report and not any((f / Path(report).name).exists() for f in (a.json.parent, a.out)):
        print(f"! {Path(report).name} isn't beside supplement.json or in the output folder. Make it, and attach it, before this goes out.")
    if stop or (ask and (a.check or not a.draft)):
        print("Nothing was written." + ("" if stop else " When Hunter has answered, put his answers in checks (or \"hunter_ok\": true on the item) and run it again. "
                                                        "To show him what is ready now, run it with --draft."))
        return 1
    if a.check:
        print("Ready to write.")
        return 0
    company = json.loads((look.ASSETS / "company.json").read_text(encoding="utf-8"))
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{file_stem(d)} - {'DRAFT ' if a.draft else ''}Supplement Request {int(d['number'])}.pdf"
    t = render(d, company, path, a.draft)
    if a.draft:
        print("DRAFT, for Hunter only. Don't attach it to anything for the carrier.")
    print(f"Wrote {path}\n{t['count']} item{'' if t['count'] == 1 else 's'}" + ("" if d.get("no_prices") else f", {'-' if t['items'] < 0 else ''}{money(abs(t['items']))}" + (f" + O&P {money(t['op'])}" if t["op"] else "")
                                                  + f". Total supplement requested {'-' if t['total'] < 0 else ''}{money(abs(t['total']))}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
