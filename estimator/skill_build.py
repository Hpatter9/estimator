"""Build the shareable Claude skill (skill/forefront-estimate) from this program.

    py -m estimator build-skill            # -> dist/forefront-estimate.skill (upload it to Claude)

What it does:
  1. Regenerates the skill's reader scripts from estimator/ingest (so reader fixes reach the skill).
  2. Writes your price book (every line item you've used, the prices you charged - no customer
     names or addresses), your most-used items, and your typical markup from the local library.
  3. Zips skill/forefront-estimate into dist/forefront-estimate.skill.
"""
from __future__ import annotations

import csv
import io
import json
import re
import statistics
import zipfile
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skill" / "forefront-estimate"
PKG = Path(__file__).resolve().parent

MODEL_SHIM = '''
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
'''

XACT_HEADER = '''#!/usr/bin/env python3
"""Read an Xactimate estimate PDF into line items - no AI. (Generated from estimator/ingest/xactimate_pdf.py;
edit that file and run `py -m estimator build-skill`, not this one.)

    python read_xactimate.py estimate.pdf                 # summary + room checks
    python read_xactimate.py estimate.pdf --json est.json # write sections/items for render.py

It also reads insurance carriers' estimates: State Farm, American Family, Sedgwick and Country Financial (Xactimate)
and Liberty Mutual / Safeco (Cotality). Their lines carry "line_no", "rcv", "depreciation", "acv", "op" and "tax".

Every room's items are checked against the printed totals, and the whole against the estimate's total. When nothing
could be read, or a total doesn't tie, it says so and exits 1: read the pages by eye instead, and say you did.
"""
'''

XACT_MAIN = '''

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
'''


def generated_read_xactimate() -> str:
    src = (PKG / "ingest" / "xactimate_pdf.py").read_text(encoding="utf-8")
    src = src.split('"""', 2)[2]  # drop the package docstring
    src = src.replace("from ..models import Estimate, LineItem, Room, Section\n", MODEL_SHIM)
    return XACT_HEADER + src.lstrip("\n").rstrip() + "\n" + XACT_MAIN


def generated_read_esx() -> str:
    """read_esx.py = the package's geometry code + a small command line."""
    src = (PKG / "ingest" / "esx.py").read_text(encoding="utf-8")
    geo = src[src.index("UNITS_PER_FT = 1524.0"):src.index("def read_esx")]
    start, end = geo.index("    def to_room(self)"), geo.index("def _sketch_xml")
    geo = geo[:start].rstrip() + "\n\n\n" + geo[end:]
    body = src[src.index("def read_esx"):src.index("def load_esx_rooms")]
    template = (SKILL / "scripts" / "_read_esx_cli.py.txt").read_text(encoding="utf-8")
    head, tail = template.split("# @@GEOMETRY@@\n")
    return head + geo + body.rstrip() + "\n" + tail


# ---------------- price book from the local library ----------------

def _as_date(d) -> date | None:
    if isinstance(d, date):
        return d
    try:
        return date.fromisoformat(str(d)[:10])
    except ValueError:
        return None


USUAL_TREND = 0.024     # Denver list prices over 2026, item by item; the skill's price_lookup.py raises a list by the same 0.2% a month


def price_trend(uses_by_item: dict, min_items: int = 20) -> float:
    """How fast Xactimate's prices are going up per year, from the estimates on file: {item: [(price, price list, job)]}.
    The same item is compared with itself, on the same city's list, 6 to 14 months apart, and only at a price that two
    or more jobs agree on for that month, so a price changed by hand on one job never counts. 0.024 is 2.4% a year, which
    is also the answer when fewer than `min_items` items can be compared."""
    agreed: dict = defaultdict(dict)
    for item, uses in uses_by_item.items():
        jobs: dict = defaultdict(set)
        for price, plist, job in uses:
            month = _price_lookup().list_month(plist or "")
            if month and price > 0:
                jobs[(plist.strip().upper().split("_")[0], month, round(price, 2))].add(job)
        for (market, month, price), who in sorted(jobs.items(), key=lambda x: len(x[1])):
            if len(who) >= 2:
                agreed[(item, market)][month] = price
    newest = max((m for months in agreed.values() for m in months), default=0)
    steps = []
    for months in agreed.values():
        pairs = [(a, b) for a in months for b in months if 6 <= b - a <= 14 and a >= newest - 14]
        if pairs:
            a, b = max(pairs, key=lambda p: (p[1], -abs(p[1] - p[0] - 12)))
            step = (months[b] / months[a]) ** (12 / (b - a)) - 1
            if abs(step) < 0.5:         # a different item under the same words
                steps.append(step)
    return round(min(0.08, max(0.0, statistics.median(steps))), 4) if len(steps) >= min_items else USUAL_TREND


def _price_lookup():
    """The skill's own price_lookup.py: how a list's month is read and a price brought up to today live only there."""
    import sys
    folder = str(SKILL / "scripts")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import price_lookup
    return price_lookup


def price_book_rows(library, today: date | None = None) -> tuple[list[dict], dict]:
    """Every distinct line item with the prices you've charged, and when (no customer data). Besides the all-time
    median: `recent_price`, the median over the 12 months before your newest estimate; `last_used`; and `now_price`,
    what to charge today: the median of the recent prices (or the latest, for an item not charged in the last year), each
    first brought up to today by the yearly price increase. Returns the rows and {as_of, trend_pct_per_year}."""
    groups: dict[tuple[str, str], list] = defaultdict(list)
    trade_votes: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for r in library.list():
        est = library.get(r["id"])
        for _, item in est.all_items():
            if item.unit_price <= 0:
                continue
            desc = FOOTER.sub("", item.description)
            key = (_norm(desc), item.unit.upper())
            groups[key].append((desc, item.unit_price, item.quantity, _as_date(est.estimate_date), est.price_list,
                                est.address.strip().lower() or est.customer.strip().lower() or r["id"]))
            if item.group:
                trade_votes[key][item.group] += 1
    dated = [u[3] for uses in groups.values() for u in uses if u[3]]
    as_of = max(dated) if dated else (today or date.today())
    today = today or date.today()
    trend = price_trend({k: [(u[1], u[4], u[5]) for u in uses] for k, uses in groups.items()})
    year_ago = as_of - timedelta(days=365)
    rows = []
    for key, uses in groups.items():
        prices = [u[1] for u in uses]
        latest = max(uses, key=lambda u: u[3] or date.min)
        recent = [u[1] for u in uses if u[3] and u[3] >= year_ago]
        last = latest[3]
        now = statistics.median(u[1] * (1 + trend) ** (max(0, (today - u[3]).days) / 365.25 if u[3] else 0)
                                for u in ([u for u in uses if u[3] and u[3] >= year_ago] or [latest]))
        rows.append({
            "description": latest[0], "unit": key[1],
            "median_price": round(statistics.median(prices), 2), "latest_price": round(latest[1], 2),
            "min_price": round(min(prices), 2), "max_price": round(max(prices), 2),
            "times_used": len(uses), "typical_qty": round(statistics.median(u[2] for u in uses), 2),
            "xactimate_group": trade_votes[key].most_common(1)[0][0] if trade_votes[key] else "",
            "recent_price": round(statistics.median(recent), 2) if recent else "",
            "last_used": last.isoformat() if last else "",
            "now_price": round(now, 2),
        })
    rows.sort(key=lambda r: (-r["times_used"], r["description"]))
    return rows, {"as_of": as_of.isoformat(), "trend_pct_per_year": round(trend * 100, 2)}


# A past estimate's page footer ("SMITH_123_REC 7/9/2026 Page: 94") read as the end of an item. It names a customer.
FOOTER = re.compile(r"\s+\S+\s+\d{1,2}/\d{1,2}/\d{4}\s+Page:?\s*\d+\s*$")


def _norm(d: str) -> str:
    d = re.sub(r"^\s*[\d,]+\.\s*", "", d.lower())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9/\"' ]+", " ", d)).strip()


def write_price_book(rows: list[dict], out_dir: Path, markup: float | None, n_estimates: int, history: dict | None = None) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else ["description"])
    w.writeheader()
    w.writerows(rows)
    (out_dir / "price_book.csv").write_text(buf.getvalue(), encoding="utf-8")

    by_group: dict[str, list[dict]] = defaultdict(list)
    for r in rows[:400]:
        by_group[r["xactimate_group"] or "Other"].append(r)
    lines = ["# Most-used line items", "",
             f"From {n_estimates} past Xactimate estimates. The full list is price_book.csv; search it with "
             "`python scripts/price_lookup.py <words>`. Prices are per unit, before O&P. \"Price now\" is what to charge "
             "today (the last 12 months, or older prices raised by Forefront's own yearly increase).", ""]
    if history:
        lines += [f"Prices as of {history['as_of']}; Forefront's prices have risen about "
                  f"**{history['trend_pct_per_year']:.1f}% a year**.", ""]
    if markup is not None:
        lines += [f"Typical markup of customer documents over the Xactimate: **{markup:.1f}%**.", ""]
    for group in sorted(by_group, key=lambda g: -sum(r["times_used"] for r in by_group[g])):
        lines += [f"## {group}", "", "| Item | Unit | Price now | Used |", "|---|---|---|---|"]
        lines += [f"| {r['description']} | {r['unit']} | ${float(r.get('now_price') or r['median_price']):,.2f} | {r['times_used']}x |"
                  for r in by_group[group]]
        lines.append("")
    (out_dir / "common_items.md").write_text("\n".join(lines), encoding="utf-8")
    meta = {"estimates": n_estimates, "line_items": len(rows), "markup_pct": markup, **(history or {})}
    (out_dir / "price_book_info.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def regenerate_scripts() -> None:
    (SKILL / "scripts" / "read_xactimate.py").write_text(generated_read_xactimate(), encoding="utf-8")
    (SKILL / "scripts" / "read_esx.py").write_text(generated_read_esx(), encoding="utf-8")


def package(out: Path, src: Path = SKILL) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(src.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and not f.name.startswith("_"):
                z.write(f, Path(SKILL.name) / f.relative_to(src))
    return out


def build(library, company, out: Path) -> dict:
    """Builds in a copy (dist/forefront-estimate/) so the files tracked in git never change here."""
    import shutil
    from .markup import default_markup, suggested
    stage = out.parent / SKILL.name
    shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(SKILL, stage, ignore=shutil.ignore_patterns("__pycache__", "_*"))
    (stage / "scripts" / "read_xactimate.py").write_text(generated_read_xactimate(), encoding="utf-8")
    (stage / "scripts" / "read_esx.py").write_text(generated_read_esx(), encoding="utf-8")
    rows, history = price_book_rows(library)
    markup = company.markup_pct if company.markup_pct is not None else suggested(library)
    if rows:
        write_price_book(rows, stage / "references", markup, library.count(), history)
    company_data = json.loads(company.model_dump_json())
    company_data["markup_pct"] = default_markup(library, company)
    (stage / "assets" / "company.json").write_text(json.dumps(company_data, indent=2, ensure_ascii=False),
                                                   encoding="utf-8")
    package(out, stage)
    return {"line_items": len(rows), "estimates": library.count(), "markup": company_data["markup_pct"], "file": out}


def refresh_prices(library, company, refs: Path = SKILL / "references") -> dict:
    """Rebuilds the price book in the skill folder itself (the one Keystone and Claude read) from the library on this
    PC: recent prices, last used dates and the yearly increase. Run after importing new estimates, or monthly."""
    from .markup import suggested
    rows, history = price_book_rows(library)
    if not rows:
        return {"line_items": 0, "estimates": library.count(), **history}
    markup = company.markup_pct if company.markup_pct is not None else suggested(library)
    write_price_book(rows, refs, markup, library.count(), history)
    return {"line_items": len(rows), "estimates": library.count(), **history}
