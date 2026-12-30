#!/usr/bin/env python3
"""Read an Xactimate estimate PDF into line items - no AI. (Generated from estimator/ingest/xactimate_pdf.py;
edit that file and run `py -m estimator build-skill`, not this one.)

    python read_xactimate.py estimate.pdf                 # summary + room checks
    python read_xactimate.py estimate.pdf --json est.json # write sections/items for render.py

It also reads insurance carriers' estimates: State Farm, American Family, Sedgwick and Country Financial (Xactimate)
and Liberty Mutual / Safeco (Cotality). Their lines carry "line_no", "rcv", "depreciation", "acv", "op" and "tax".

Every room's items are checked against the printed totals, and the whole against the estimate's total. When nothing
could be read, or a total doesn't tie, it says so and exits 1: read the pages by eye instead, and say you did.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber


# ---- minimal stand-ins for the estimator package's data models (keeps this script standalone) ----
@dataclass
class Room:
    name: str
    height_ft: float | None = None
    floor_sf: float | None = None
    ceiling_sf: float | None = None
    wall_sf: float | None = None
    perimeter_lf: float | None = None
    ceiling_perimeter_lf: float | None = None


@dataclass
class LineItem:
    description: str
    quantity: float = 0.0
    unit: str = "EA"
    unit_price: float = 0.0
    tax: float = 0.0
    note: str = ""
    group: str = ""
    price_source: str = ""
    printed_op: float | None = None
    line_no: int | None = None
    rcv: float | None = None
    depreciation: float | None = None
    acv: float | None = None


@dataclass
class Section:
    name: str
    room: Room | None = None
    option: str = ""
    items: list = field(default_factory=list)


@dataclass
class Estimate:
    title: str = ""
    customer: str = ""
    address: str = ""
    claim_number: str = ""
    carrier: str = ""
    date_of_loss: str = ""
    loss_type: str = ""
    price_list: str = ""
    summary: str = ""
    source_file: str = ""
    overhead_pct: float = 10.0
    profit_pct: float = 10.0
    sections: list = field(default_factory=list)

UNITS = r"[A-Z]{2}"  # SF, LF, EA, HR, BF, PL, ... Xactimate units are always two capitals
MONEY = r"\(?-?[\d,]+\.\d{2}\)?"
# Quantity: large ones are cut off at the column edge ("13,513."), and some items print no quantity.
ITEM_RE = re.compile(rf"^(?P<n>[\d,]+)\.\s+(?P<desc>.*?)\s*(?P<qty>-?[\d,]+\.\d{{0,2}})?\s*(?P<unit>{UNITS})\s+(?P<nums>(?:{MONEY}\s*){{3,6}})$")
TOTALS_RE = re.compile(rf"^Totals:\s+(?P<name>.+?)\s+(?P<tax>{MONEY})\s+(?:(?P<op>{MONEY})\s+)?(?P<total>{MONEY})$")
AREA_TOTAL_RE = re.compile(rf"^Total:\s+(?P<name>.+?)\s+(?P<tax>{MONEY})\s+(?:(?P<op>{MONEY})\s+)?(?P<total>{MONEY})$")
UNREAD = -1.0       # the "printed" side of a check that failed because something could not be read at all
GRAND_RE = re.compile(rf"^Line Item Totals:\s+.+?\s+(?P<tax>{MONEY})\s+(?:(?P<op>{MONEY})\s+)?(?P<total>{MONEY})$")
DIM_PATTERNS = {
    "wall_sf": r"([\d,]+\.\d+)\s*SF Walls(?! &)",
    "ceiling_sf": r"([\d,]+\.\d+)\s*SF Ceiling",
    "floor_sf": r"([\d,]+\.\d+)\s*SF Floor",
    "perimeter_lf": r"([\d,]+\.\d+)\s*LF Floor Perimeter",
    "ceiling_perimeter_lf": r"([\d,]+\.\d+)\s*LF Ceil\. Perimeter",
}
TIGHT = 12.5  # max gap (pt) between an item line and its wrapped continuation
NOTE_GAP = 22  # max gap between lines of the same note


def money(s: str) -> float:
    s = s.replace(",", "")
    neg = s.startswith("(") or s.startswith("-")
    v = float(s.strip("()-"))
    return -v if neg else v


def feet(s: str) -> float | None:
    m = re.match(r"\s*(\d+)'\s*(?:(\d+)(?:\s+(\d+)/(\d+))?\")?", s)
    if not m:
        return None
    inches = float(m[2] or 0) + (float(m[3]) / float(m[4]) if m[3] else 0)
    return round(int(m[1]) + inches / 12, 2)


@dataclass
class Line:
    text: str
    top: float
    font: str
    size: float

    @property
    def regular(self) -> bool:
        return "Bold" not in self.font and "Italic" not in self.font

    @property
    def group(self) -> bool:
        return "BoldItalic" in self.font or ("Bold" in self.font and "Italic" in self.font)

    @property
    def bold(self) -> bool:
        return "Bold" in self.font and not self.group


@dataclass
class ParseResult:
    estimate: Estimate
    checks: list[tuple[str, float, float]] = field(default_factory=list)  # (section, parsed, printed)
    printed_total: float | None = None
    kind: str = ""  # what a carrier's document is; "" for an Xactimate estimate in our own layout
    notes: list[str] = field(default_factory=list)  # things worth telling the reader

    @property
    def ok(self) -> bool:
        return all(abs(a - b) < 0.05 for _, a, b in self.checks) and bool(self.checks)

    def report(self) -> str:
        bad = [n if b == UNREAD else f"{n}: parsed {a:,.2f} vs printed {b:,.2f}" for n, a, b in self.checks if abs(a - b) >= 0.05]
        return "all room totals match" if self.ok else ("; ".join(bad) or "no room totals found")

    def problem(self) -> str:
        """Why this read can't be used, in plain words; "" when every room and the total tie."""
        if not any(s.items for s in self.estimate.sections):
            return (self.kind or "no line items found in this layout") + ". Read the pages by eye and say so."
        if not self.ok:
            return self.report()
        if not self.kind and self.printed_total is not None:
            base = round(sum(b for (_, _, b), s in zip(self.checks, self.estimate.sections) if not s.option), 2)
            if abs(base - self.printed_total) >= 0.05:
                return f"the rooms add up to {base:,.2f} but the PDF's total is {self.printed_total:,.2f}"
        return ""


def _lines(pdf) -> list[list[Line]]:
    pages = []
    for page in pdf.pages:
        out = []
        for l in page.extract_text_lines():
            chars = [c for c in l["chars"] if c["text"].strip()]
            if not chars:
                continue
            fonts: dict[tuple[str, float], int] = {}
            for c in chars:
                k = (c["fontname"].split("+")[-1], round(c["size"], 1))
                fonts[k] = fonts.get(k, 0) + 1
            font, size = max(fonts, key=fonts.get)
            text = l["text"].strip()
            if any(abs(c["size"] - size) > 1 for c in chars):
                text = _clean_line(chars, size) or text
            out.append(Line(text, l["top"], font, size))
        pages.append(out)
    return pages


def _clean_line(chars: list[dict], size: float) -> str:
    """Rebuild a line from only the characters of its main font size.

    Some estimates print a small floor-plan sketch on the item pages; its 6pt room labels land in the
    middle of 9pt item lines ("Vinyl plank flooring 3.90 SF HHaallllwwaa0yy.00 ...")."""
    out, prev = "", None
    for c in sorted((c for c in chars if abs(c["size"] - size) <= 1), key=lambda c: c["x0"]):
        if prev is not None and c["x0"] - prev["x1"] > 0.2 * size:
            out += " "
        out += c["text"]
        prev = c
    return out.strip()


def _room_name(text: str) -> str:
    name = text.split("Height:")[0].replace("Subroom:", "")
    tokens = [t for t in name.split() if not re.search(r"\d['\"]|['\"]\d|^\d+['\"]?$", t)]
    return " ".join(tokens).strip()


def parse_xactimate(path: Path) -> ParseResult:
    path = Path(path)
    with pdfplumber.open(path) as pdf:
        pages = _lines(pdf)
    flat_text = "\n".join(l.text for p in pages for l in p)
    if (kind := carrier_layout(flat_text)) is not None:
        return parse_carrier(path, pages, flat_text, kind)

    est = Estimate(source_file=path.name, title=path.stem)
    _header(flat_text, est)

    rooms: dict[str, Room] = {}
    pending: list[LineItem] = []
    checks: list[tuple[str, float, float]] = []
    printed_total = None
    item_totals: dict[int, float] = {}  # id(item) -> printed line total incl. O&P
    group = ""
    has_op = True
    option = ""  # our own PDFs list optional add-ons after the total, each under its own heading

    for lines in pages:
        in_table = False
        last_kind, last_top = "", 0.0
        dim_room: Room | None = None
        for n, ln in enumerate(lines):
            t = ln.text
            if ln.bold and t.startswith("Optional: "):
                name = t
                for more in lines[n + 1:n + 4]:  # a long name wraps; the next sentence says what this is
                    if more.text.startswith("Priced separately"):
                        option = name.removeprefix("Optional: ").strip()
                        break
                    name += " " + more.text
                if option:
                    in_table = False
                    continue
            if ln.bold and "Height:" in t:
                in_table = False
                if t.startswith("Subroom:"):
                    dim_room = None
                    continue
                dim_room = Room(name=_room_name(t), height_ft=feet(t.split("Height:")[1]))
                rooms[dim_room.name.lower()] = dim_room
                continue
            if dim_room is not None and ln.regular and ln.size >= 9.5:
                for key, pat in DIM_PATTERNS.items():
                    m = re.search(pat, t)
                    if m and getattr(dim_room, key) is None:
                        setattr(dim_room, key, float(m[1].replace(",", "")))
                continue
            if t.startswith("DESCRIPTION") and "QTY" in t:
                in_table, dim_room = True, None
                has_op = "O&P" in t  # mitigation estimates and invoices have no O&P column
                last_kind = "header"
                continue
            if m := GRAND_RE.match(t):
                printed_total = money(m["total"])
                continue
            if m := TOTALS_RE.match(t):
                name = m["name"].strip()
                parsed = round(sum(item_totals.get(id(i), 0.0) for i in pending), 2)
                checks.append((name, parsed, money(m["total"])))
                est.sections.append(Section(name=name, room=rooms.get(name.lower()), option=option, items=pending))
                pending, group, in_table, last_kind = [], "", False, "totals"
                continue
            if m := AREA_TOTAL_RE.match(t):
                # "Total: 1st Floor" closes items listed on a level/area itself (e.g. final cleaning for
                # the whole floor). The bold "Total:" after an area's rooms has nothing pending: skip it.
                if pending:
                    name = m["name"].strip()
                    parsed = round(sum(item_totals.get(id(i), 0.0) for i in pending), 2)
                    checks.append((name, parsed, money(m["total"])))
                    est.sections.append(Section(name=name, room=rooms.get(name.lower()), option=option, items=pending))
                    pending, group, in_table, last_kind = [], "", False, "totals"
                continue
            if not in_table:
                continue
            if ln.group:
                group, last_kind = t, "group"
            elif (ln.regular or ln.bold) and (m := ITEM_RE.match(t)):  # bid items print in bold
                nums = [money(x) for x in re.findall(MONEY, m["nums"])]
                if has_op:
                    *prices, tax, op, total = nums
                else:
                    op, (*prices, tax, total) = None, nums
                item = LineItem(description=m["desc"].strip(), quantity=money(m["qty"]) if m["qty"] else 0.0,
                                unit=m["unit"],
                                unit_price=round(sum(prices), 2), tax=tax, group=group, price_source="history",
                                printed_op=op)
                item_totals[id(item)] = total
                pending.append(item)
                last_kind = "item"
            elif ln.regular and pending:
                gap = ln.top - last_top
                if last_kind in ("item", "cont") and gap <= TIGHT:
                    pending[-1].description += " " + t
                    last_kind = "cont"
                elif last_kind in ("item", "cont", "note") and gap <= NOTE_GAP:
                    pending[-1].note = (pending[-1].note + "\n" + t).strip()
                    last_kind = "note"
                else:
                    last_kind = "other"
            last_top = ln.top

    if est.sections:
        n_items = sum(len(s.items) for s in est.sections)
        est.summary = est.summary or f"{n_items} line items across {', '.join(s.name for s in est.sections)}."
    return ParseResult(est, checks, printed_total)


def _header(text: str, est: Estimate) -> None:
    def grab(label: str) -> str:
        m = re.search(rf"^{label}:\s*(.+)$", text, re.M)
        return m[1].strip() if m else ""

    est.customer = grab("Client")
    prop = re.search(r"^Property:\s*(.+)\n(.+)$", text, re.M)
    if prop:
        est.address = f"{prop[1].strip()}, {prop[2].strip()}"
    # Xactimate prints the policy number and type of loss on the claim number's line.
    est.claim_number = re.split(r"\s*(?:Policy Number|Type of (?:Loss|Estimate)):", grab("Claim Number"))[0]
    # Older exports say "Type of Loss" (sometimes at the end of the claim number's line); Forefront's say "Type of Estimate".
    kind = re.search(r"Type of (?:Loss|Estimate):[ \t]*(\S.*)$", text, re.M)
    est.loss_type = kind[1].strip() if kind else ""
    name = grab("Estimate")
    if name:
        est.title = name
    est.price_list = re.split(r"[\s,]", grab("Price List"))[0]
    m = re.search(r"Overhead \((\d+(?:\.\d+)?)%\)\s+Profit \((\d+(?:\.\d+)?)%\)", text)
    if m:
        est.overhead_pct, est.profit_pct = float(m[1]), float(m[2])


# ---------------- insurance carriers' estimates ----------------

# "QUANTITY UNIT PRICE TAX GCO&P RCV AGE/LIFE DEPREC. ACV" (numbers under the description), or the same with
# DESCRIPTION first (numbers on the description's line). O&P and the depreciation columns are only there when used.
CARRIER_HEAD = re.compile(r"^(?P<one>DESCRIPTION\s+)?QUANTITY\s+UNIT(?:\s+PRICE)?\s+TAX\s+(?P<op>(?:GC)?O&P\s+)?RCV"
                          r"(?P<dep>\b.*\bACV)?$")
COTALITY_HEAD = re.compile(r"^Description\s+Quantity\s+Unit Price\s+Per\s+Total O&P\s+Total Taxes\s+RC\s+Depreciation\s+ACV$")
CARRIERS = ["State Farm", "American Family", "Sedgwick", "Country Financial", "Liberty Mutual", "Safeco", "Farmers",
            "Allstate", "USAA", "Travelers", "Nationwide", "Progressive", "Chubb", "The Hartford", "Auto-Owners",
            "Shelter", "Encompass", "Amica", "Crawford"]
NUMBERED = re.compile(r"^(?:\*\s*)?(?P<n>\d+)\.\s+(?P<rest>.*[A-Za-z].*)$")  # not a note's wrapped date, "2026. *"; "* 41." is a bid
# Quantity and unit are joined ("35.14SF"); a price can carry a mark ("0.83*", "3,179.31EN").
AMOUNTS = re.compile(r"(?P<qty>-?[\d,]+\.\d\d)\s*(?P<unit>[A-Z]{2})\s+(?P<nums>[-(\d].*|[A-Z][A-Z.\s]+)$")
PAGE_FOOT = re.compile(r"\bPage:\s*\d+$")
STATUS = re.compile(r"^(?:PER ESTIMATE|INCL|INCLUDED|OPEN|OPEN ITEM|REVISED|BID ITEM|PAID|DENIED)\.?$", re.I)
COTALITY_ITEM = re.compile(r"^(?P<n>\d+)\s+(?P<desc>\S.*?)\s+(?P<qty>-?[\d,]+(?:\.\d+)?)\s+\$\s?(?P<price>[\d,]+\.\d+)\s+"
                           r"(?P<unit>[A-Z](?:\s?[A-Z]){0,2})\s+(?P<nums>(?:\(?-?\$?\s?\(?-?[\d,]+\.\d\d\)?\s*){5})$")
COTALITY_SUBTOTAL = re.compile(r"^(?P<name>.+?)\s+-\s+Subtotal \(\d+ items?\)\s+(?P<nums>.*)$")
LABELS = (r"(?:Insured|INSURED|Named Insured|Property|Home|Home phone|Business|Business phone|Cellular|Mobile phone|Phone|Address|"
          r"Loss address|Claim Number|CLAIM NO\.|Policy Number|Policy No\.|Type of Loss|Type of Claim|Estimate|Price List|"
          r"Date [A-Z][A-Za-z. ]*|Deductible|E-mail|Email|Claim Rep\.|Estimator|Year Built|Contact)")


def carrier_layout(text: str) -> str | None:
    """What a carrier's document is, or None when it isn't one we know (then it's read as our own Xactimate layout)."""
    lines = text.split("\n")
    if any(CARRIER_HEAD.match(l) for l in lines):
        return "Carrier estimate (Xactimate)"
    if any(COTALITY_HEAD.match(l) for l in lines):
        return "Carrier estimate (Cotality, not Xactimate: compare scope and quantities, not unit prices)"
    if any(l.startswith("DESCRIPTION") and "QTY" in l for l in lines):
        return None
    if len(re.sub(r"\W", "", text)) < 200:
        return "This PDF is a scan or pictures: it has no text to read"
    if re.search(r"^Summary of loss$", text, re.M | re.I):
        return "This is a summary of loss with no line items. Ask the adjuster for the full line-item estimate"
    return None


def parse_carrier(path: Path, pages: list[list[Line]], text: str, kind: str) -> ParseResult:
    est = Estimate(source_file=path.name, title=path.stem, overhead_pct=0, profit_pct=0)
    est.sections = []
    result = ParseResult(est, kind=kind)
    # State Farm's guide page shows a made-up estimate with its own price list, totals and O&P. Never read it.
    pages = [p for p in pages if not _guide_page(p)]
    text = "\n".join(l.text for p in pages for l in p)
    _carrier_header(text, est)
    if "Cotality" in kind:
        _cotality_items(pages, result)
    elif kind.startswith("Carrier"):
        _carrier_items(pages, result)
    items = [i for s in est.sections for i in s.items]
    if not items:
        return result
    _carrier_op(text, est, items)
    for i in items:
        want = i.quantity * i.unit_price + i.tax + (i.printed_op or 0)
        if i.rcv and abs(want - i.rcv) > 0.06:
            result.notes.append(f"Line {i.line_no}: {i.quantity:g} {i.unit} x {i.unit_price:,.2f} + tax + O&P is {want:,.2f}, "
                                f"but the carrier printed {i.rcv:,.2f}.")
    numbers = sorted(i.line_no for i in items if i.line_no)
    gone = [n for n in range(numbers[0], numbers[-1]) if n not in set(numbers)] if numbers else []
    twice = sorted({n for n in numbers if numbers.count(n) > 1})
    if gone:
        result.notes.append((f"Line number {gone[0]} isn't" if len(gone) == 1 else f"Line numbers {', '.join(map(str, gone[:15]))}{' and more' if len(gone) > 15 else ''} aren't")
                            + " on it. The totals tie without that: "
                            "most likely the adjuster deleted it.")
    if twice:
        result.notes.append(f"Line numbers {', '.join(map(str, twice))} are on it more than once: name the room when you quote one.")
    per = [i for i in items if "PER ESTIMATE" in i.note]
    if per:
        paid = [i for i in items if i.rcv]
        result.notes.append(f"{len(per)} of {len(items)} lines are priced \"PER ESTIMATE\" (no amount of their own)."
                            + (f" The money is on line {paid[0].line_no}, \"{paid[0].description}\": a bid accepted as one line."
                               if len(paid) == 1 else ""))
    est.summary = f"{len(items)} line items across {', '.join(s.name for s in est.sections)}."
    return result


def _guide_page(lines: list[Line]) -> bool:
    t = "\n".join(l.text for l in lines)
    return "Building Estimate Summary Guide" in t or "Understanding Your Property Estimate" in t or "ILBL8F_MAR 13" in t


def _carrier_header(text: str, est: Estimate) -> None:
    def grab(*labels: str) -> str:
        for label in labels:
            for m in re.finditer(rf"(?<![A-Za-z])(?<!Net ){re.escape(label)}:[ \t]*(.*?)(?=\s+{LABELS}:|$)", text, re.M):
                if m[1].strip():
                    return m[1].strip()
        return ""

    head = text[:6000]
    named = [(m.start(), c) for c in CARRIERS if (m := re.search(re.escape(c), head, re.I))]
    est.carrier = min(named)[1] if named else ""
    est.customer = grab("Insured", "INSURED", "Named Insured")
    m = re.search(rf"(?:^|\s)(?:Property|Loss address|Address):[ \t]*(\d.*?)(?:\s+{LABELS}:.*)?\n(.+?)(?:\s+{LABELS}:.*)?$", text, re.M)
    if m:
        est.address = f"{m[1].strip()}, {m[2].strip()}"
    est.claim_number = grab("Claim Number", "CLAIM NO.")
    est.loss_type = grab("Type of Loss", "Type of Claim")
    est.price_list = (re.split(r"\s", grab("Price List"))[0] or
                      " ".join(re.findall(r"(?:January|February|March|April|May|June|July|August|September|October|November|"
                                          r"December) \d{4}(?= \()", text)[:1]))
    est.loss_type = est.loss_type.removesuffix("Restoration/Service/Remodel").strip()
    est.title = grab("Estimate") or est.claim_number or est.title
    est.date_of_loss = re.split(r"\s", grab("Date of Loss"))[0]


def _carrier_op(text: str, est: Estimate, items: list[LineItem]) -> None:
    m = (re.search(r"Overhead \((\d+(?:\.\d+)?)%\)\s+(?:GC )?Profit \((\d+(?:\.\d+)?)%\)", text)
         or re.search(r"^Overhead:\s*(\d+(?:\.\d+)?)%\s*\nProfit:\s*(\d+(?:\.\d+)?)%", text, re.M))
    if m:
        est.overhead_pct, est.profit_pct = float(m[1]), float(m[2])
        return
    # No recap: work it out from the lines. O&P is on the line's price and tax.
    rates = sorted(round(i.printed_op / (i.rcv - i.printed_op) * 100) for i in items if i.printed_op and i.rcv > 20)
    if rates:
        est.overhead_pct = est.profit_pct = rates[len(rates) // 2] / 2


def _money(s: str) -> float:
    """An amount as carriers print it: "(12.34)" and "<12.34>" are depreciation, not credits."""
    v = float(re.sub(r"[^\d.]", "", s))
    return -v if s.lstrip("$ ").startswith("-") else v


def _amounts(m: re.Match, op: bool, dep: bool) -> dict | None:
    """One line's numbers, or None when they aren't the ones this layout prints."""
    out = {"quantity": _money(m["qty"]), "unit": m["unit"]}
    nums = m["nums"].strip()
    if STATUS.match(nums):
        return out | {"note": nums.upper(), "unit_price": 0.0, "tax": 0.0, "printed_op": 0.0 if op else None, "rcv": 0.0,
                      "depreciation": 0.0, "acv": 0.0}
    nums = re.sub(r"\bAvg\.\s*(?:NA|[\d.]+%)|\b\d+/(?:NA|\d+(?:\.\d+)?\s*yrs?)\b", " ", nums)
    got = re.findall(r"[-(<]?[\d,]+\.\d\d[)>]?", nums)
    want = 4 if op else 3
    if len(got) < want or len(got) > want + (2 if dep else 0):
        return None
    price, tax, *mid = got[:want]
    rest = got[want:]
    rcv = _money(mid[-1])
    taken = _money(rest[0]) if len(rest) == 2 else 0.0
    return out | {"unit_price": _money(price), "tax": _money(tax), "printed_op": _money(mid[0]) if op else None,
                  "rcv": rcv, "depreciation": taken, "acv": _money(rest[-1]) if rest else rcv}


def _inline(rest: str, op: bool, dep: bool) -> tuple[re.Match | None, dict | None]:
    """The amounts beside a description. The words can hold a size of their own ("Window blind - 7.10 SF"), so the ones
    that multiply out win."""
    first, at = (None, None), 0
    while m := AMOUNTS.search(rest, at):
        if a := _amounts(m, op, dep):
            if abs(a["quantity"] * a["unit_price"] + a["tax"] + (a["printed_op"] or 0) - a["rcv"]) <= 0.06:
                return m, a
            first = first if first[0] else (m, a)
        at = m.start() + 1
        while at < len(rest) and rest[at] in "0123456789,.":        # never the tail of the same number
            at += 1
    return first


def _carrier_items(pages: list[list[Line]], result: ParseResult) -> None:
    """Xactimate's carrier layouts, with the numbers under the description or beside it."""
    est = result.estimate
    last_room: tuple[str, Room] | None = None  # the measured room above the lines: its heading, and the room
    pending: list[LineItem] = []
    waiting: tuple[int, str, str] | None = None  # line number, description, group: its numbers are on a line below
    group, kind, op, dep, one = "", "", True, True, False
    lost: list[int] = []
    count = lambda: 1 + op + 1 + 2 * dep  # tax, O&P, RCV, depreciation, ACV

    def split_total(t: str) -> tuple[str, list[float]] | None:
        # The room's name can end in a number ("Closet 2"), so only the last amounts are the totals.
        m = re.match(rf"^(.*?)((?:\s+[-(<]?[\d,]+\.\d\d[)>]?){{{count()}}})$", t)
        return (m[1].strip(), [_money(x) for x in m[2].split()]) if m else None

    def close(name: str, nums: list[float]) -> None:
        nonlocal pending, group, waiting, last_room
        # The sketch prints stray numbers around the heading, and a long name is cut off where the totals start.
        room = last_room[1] if last_room and (last_room[0].endswith(name) or _room_name(last_room[0]).startswith(name)) else None
        if room and last_room[0].endswith(name):
            room.name = name
        name = room.name if room else name
        rcv = nums[op + 1]
        result.checks.append((name, round(sum(i.rcv for i in pending), 2), rcv))
        if pending:
            est.sections.append(Section(name=name, room=room, items=pending))
        pending, group, last_room = [], "", None
        if waiting:
            lost.append(waiting[0])
        waiting = None

    def add(n: int, desc: str, amounts: dict, grp: str) -> None:
        pending.append(LineItem(description=desc, line_no=n, group=grp, price_source="carrier", **amounts))

    for lines in pages:
        in_table, last_top = False, 0.0
        dim_room: Room | None = None
        for ln in lines:
            t = ln.text
            if m := CARRIER_HEAD.match(t):
                in_table, dim_room = True, None
                one, op, dep = bool(m["one"]), bool(m["op"]), bool(m["dep"])
                last_top = ln.top
                continue
            if ln.bold and "Height:" in t:
                in_table = False
                if t.startswith("Subroom:") or "Subroom:" in t:
                    dim_room = None
                    continue
                dim_room = Room(name=_room_name(t), height_ft=feet(t.split("Height:")[1]))
                last_room = (t.split("Height:")[0].strip(), dim_room)
                continue
            if dim_room is not None and ln.regular and ln.size >= 8.5:
                for key, pat in DIM_PATTERNS.items():
                    m = re.search(pat, t)
                    if m and getattr(dim_room, key) is None:
                        setattr(dim_room, key, float(m[1].replace(",", "")))
                continue
            if t.startswith("Line Item Totals:"):
                if got := split_total(t):
                    result.printed_total = got[1][op + 1]
                    grand = got[1]
                    items = [i for s in est.sections for i in s.items]
                    for label, mine, printed in [
                            ("whole estimate", sum(i.rcv for i in items), grand[op + 1]), ("sales tax", sum(i.tax for i in items), grand[0]),
                            *([("O&P", sum(i.printed_op or 0 for i in items), grand[1])] if op else []),
                            *([("depreciation", sum(i.depreciation for i in items), grand[-2]), ("actual cash value", sum(i.acv for i in items), grand[-1])]
                              if dep else [])]:
                        result.checks.append((label, round(mine, 2), printed))
                in_table = False
                continue
            if t.startswith("Totals:"):
                if got := split_total(t[7:].strip()):
                    close(*got)
                in_table = False
                continue
            if t.startswith(("Area Totals:", "Grand Total")):
                in_table = False
                continue
            if t.startswith("Total:"):
                # Closes lines listed on a level itself; after a level's rooms there is nothing left to close.
                if pending and (got := split_total(t[6:].strip())):
                    close(*got)
                in_table = False
                continue
            if not in_table or ln.size < 8.5 or t.startswith("CONDITION") or PAGE_FOOT.search(t):
                continue
            gap, last_top = ln.top - last_top, ln.top
            if waiting and (m := AMOUNTS.match(t)) and (a := _amounts(m, op, dep)):
                add(waiting[0], waiting[1], a, waiting[2])
                waiting, kind = None, "item"
            elif m := NUMBERED.match(t):
                if waiting:
                    lost.append(waiting[0])
                    waiting = None
                inline, a = _inline(m["rest"], op, dep) if one else (None, None)
                if a:
                    add(int(m["n"]), m["rest"][:inline.start()].strip(), a, group)
                    kind = "item"
                else:
                    waiting, kind = (int(m["n"]), m["rest"], group), "waiting"
            elif waiting:
                waiting = (waiting[0], f"{waiting[1]} {t}", waiting[2])
            elif ln.bold or ln.group or re.match(r"^\*\*+[^*]+\*\*+$", t):  # State Farm also types headings: "**DOORS**"
                group, kind = t.strip("* "), "group"
            elif re.match(r"^Avg\.\s*(?:NA|[\d.]+%)$", t):
                continue
            elif pending and kind in ("item", "cont") and one and gap <= TIGHT:
                pending[-1].description += " " + t
                kind = "cont"
            elif pending and kind in ("item", "cont", "note"):
                pending[-1].note = (pending[-1].note + "\n" + t).strip()
                kind = "note"
    if pending or waiting:
        result.checks.append(("lines after the last total", round(sum(i.rcv for i in pending), 2), 0.0))
        est.sections.append(Section(name="Not in a room", items=pending))
    if lost:
        result.checks.append((f"line {', '.join(map(str, lost))} has no amounts that could be read", 0.0, UNREAD))
    if result.printed_total is None and est.sections:
        result.checks.append(("whole estimate (no \"Line Item Totals\" found)", 0.0, UNREAD))


def _cotality_items(pages: list[list[Line]], result: ParseResult) -> None:
    """Liberty Mutual / Safeco: numbers beside the description, "[ Room ]" headings and "[ Room ] - Subtotal" lines."""
    est = result.estimate
    pending: list[LineItem] = []
    rooms: dict[str, Room] = {}
    group, kind = "", ""
    clean = lambda s: s.replace("(con't)", "").strip(" []")
    dollars = lambda s: [_money(x) for x in re.findall(r"-?\(?-?[\d,]+\.\d\d\)?", s)]

    for lines in pages:
        in_table, last_top = False, 0.0
        for ln in lines:
            t = ln.text
            if m := re.match(r"^Replacement Cost Value:\s*\$([\d,]+\.\d\d)$", t):
                result.printed_total = _money(m[1])
            if COTALITY_HEAD.match(t):
                in_table = True
                continue
            if not in_table or ln.size < 7.5 or re.match(r"^(ESTIMATE:|Structure Claim|In progress|FLOORPLAN:|Claim \d+ Page)", t):
                continue
            gap, last_top = ln.top - last_top, ln.top
            if m := COTALITY_SUBTOTAL.match(t):
                name, nums = clean(m["name"]), dollars(m["nums"])
                if len(nums) != 5:
                    continue
                if pending:
                    result.checks.append((name, round(sum(i.rcv for i in pending), 2), nums[2]))
                    est.sections.append(Section(name=name, room=rooms.get(name.lower()), items=pending))
                    pending = []
                else:  # the whole floor plan
                    items = [i for s in est.sections for i in s.items]
                    result.checks.append((name, round(sum(i.rcv for i in items), 2), nums[2]))
                group, kind = "", ""
            elif m := COTALITY_ITEM.match(t):
                op, tax, rcv, taken, acv = dollars(m["nums"])
                pending.append(LineItem(description=m["desc"], quantity=_money(m["qty"]), unit=m["unit"].replace(" ", ""), unit_price=_money(m["price"]),
                                        tax=tax, printed_op=op, rcv=rcv, depreciation=taken, acv=acv, line_no=int(m["n"]), group=group,
                                        price_source="carrier"))
                kind = "item"
            elif re.match(r"^\[.*\](?:\(con't\))?$", t):
                name = clean(t)
                rooms.setdefault(name.lower(), Room(name=name))
                kind = "room"
            elif kind == "room" and (got := re.findall(r"(Height|Walls|Floor|Ceiling|Perim \(F\)|Perim \(C\)): ([\d.,]+)?(\d+'\d*\"?)?", t)):
                room = list(rooms.values())[-1]
                for label, num, _ in got:
                    key = {"Walls": "wall_sf", "Floor": "floor_sf", "Ceiling": "ceiling_sf", "Perim (F)": "perimeter_lf",
                           "Perim (C)": "ceiling_perimeter_lf"}.get(label)
                    if key and num:
                        setattr(room, key, float(num.replace(",", "")))
                if m := re.search(r"Height: (\S+)", t):
                    room.height_ft = feet(m[1])
            elif kind == "room":
                group, kind = t, "group"
            elif pending and kind in ("item", "cont") and gap <= TIGHT:
                pending[-1].description += " " + t
                kind = "cont"
            elif re.match(r"^[A-Z][A-Z &/]+$", t) or t.startswith("Supplement"):
                group, kind = t, "group"
            elif pending and kind != "group":
                pending[-1].note = (pending[-1].note + "\n" + t).strip()
                kind = "note"
            else:
                group, kind = t, "group"
    items = [i for s in est.sections for i in s.items]
    if pending:
        result.checks.append(("lines after the last subtotal", round(sum(i.rcv for i in pending), 2), 0.0))
        est.sections.append(Section(name="Not in a room", items=pending))
    if items:
        total = result.printed_total
        result.checks.append(("whole estimate", round(sum(i.rcv for i in items), 2), -1.0 if total is None else total))


def is_xactimate(path: Path) -> bool:
    with pdfplumber.open(path) as pdf:
        head = "\n".join((p.extract_text() or "") for p in pdf.pages[:4])
    return bool(re.search(r"^DESCRIPTION\s+QTY\b", head, re.M)) or "Xactimate" in head


def room_json(s: "Section") -> dict:
    """A room under the names render.py reads (its perimeter is floor_perimeter_lf there)."""
    r = {k: v for k, v in vars(s.room).items() if v is not None and k != "perimeter_lf"}
    if s.room.perimeter_lf is not None:
        r["floor_perimeter_lf"] = s.room.perimeter_lf
    return r | {"name": s.name}


def item_json(i: "LineItem", op_pct: float) -> dict:
    out = {"description": i.description, "quantity": i.quantity, "unit": i.unit, "unit_price": i.unit_price,
           "tax": i.tax, "note": i.note, "group": i.group, "trade": "", "price_source": "xactimate"}
    if i.price_source == "carrier":
        return out | {"price_source": "carrier", "line_no": i.line_no, "op": i.printed_op or 0.0, "rcv": i.rcv,
                      "depreciation": i.depreciation, "acv": i.acv}
    if i.printed_op is not None:
        # The O&P Xactimate printed. render.py uses it while the line is unchanged, and works it out again once it isn't.
        out["printed"] = {"op": i.printed_op, "quantity": i.quantity, "unit_price": i.unit_price, "tax": i.tax, "op_pct": op_pct}
    return out


def to_json(result: "ParseResult") -> dict:
    est = result.estimate
    op_pct = est.overhead_pct + est.profit_pct
    carrier = {"carrier": est.carrier, "date_of_loss": est.date_of_loss, "kind": result.kind} if result.kind else {}
    return carrier | {
        "estimate_number": est.title, "customer": est.customer, "address": est.address,
        "claim_number": est.claim_number, "type_of_estimate": est.loss_type, "price_list": est.price_list,
        "overhead_pct": est.overhead_pct, "profit_pct": est.profit_pct,
        "rooms": [room_json(s) for s in est.sections if s.room],
        "sections": [{"name": s.name, "option": s.option, "items": [item_json(i, op_pct) for i in s.items]}
                     for s in est.sections],
        "check": result.report(), "printed_total": result.printed_total,
    } | ({"problem": problem} if (problem := result.problem()) else {})


if __name__ == "__main__":
    import argparse
    import json
    import sys
    p = argparse.ArgumentParser()
    p.add_argument("pdf", type=Path)
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    r = parse_xactimate(a.pdf)
    data = to_json(r)
    n = sum(len(s["items"]) for s in data["sections"])
    problem = r.problem()
    if not n:
        print(f"COULD NOT READ THIS: {problem}")
        sys.exit(1)
    print(f"{data['estimate_number']}: {n} line items in {len(data['sections'])} sections - {data['check']}")
    if r.kind:
        print(f"{r.kind}. Carrier: {data['carrier'] or 'not named in the text, look at the logo on the pages'}. "
              f"Price list: {data['price_list'] or 'not given'}. O&P: {data['overhead_pct']:g}% + {data['profit_pct']:g}%.")
    print(f"Printed total (incl. O&P): {data['printed_total']}")
    for s in data["sections"]:
        print(f"  {s['name']}: {len(s['items'])} items" + (f" (optional: {s['option']})" if s["option"] else ""))
    for note in r.notes:
        print(f"! {note}")
    if not data["type_of_estimate"] and not r.kind:
        print("! The PDF doesn't say the type of loss: set type_of_estimate (Water / Fire / Mold), or it prints as Water.")
    if a.json:
        a.json.write_text(json.dumps(data, indent=2), encoding="utf-8")
        print(f"Saved to {a.json}")
    if problem:
        print(f"DOES NOT TIE: {problem}")
        sys.exit(1)
    sys.exit(0)
