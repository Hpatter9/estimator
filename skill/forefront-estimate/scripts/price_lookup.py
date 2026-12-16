#!/usr/bin/env python3
"""Search Forefront's prices: the current Xactimate price list plus every line item Forefront has used.

    python price_lookup.py drywall 1/2              # items matching all the words
    python price_lookup.py "baseboard" --unit LF
    python price_lookup.py vanity --limit 40
    python price_lookup.py snaplock --list COBO8X_OCT26   # only the Boulder list
    python price_lookup.py --components laminate     # material / equipment / labor component costs
                                                     # (component_costs.csv + hand-entered component_costs_manual.csv)
    python price_lookup.py --budget 5.51             # homeowner's shopping budget for a $5.51/SF approved material

One price column per Xactimate price list in references/xactimate_prices.csv (CODE8X_OCT26 = Denver,
COBO8X_OCT26 = Boulder, ...); `now` / `median` / `last used` / `used` come from Forefront's past estimates
(references/price_book.csv): `now` is what to charge today (the last 12 months' prices, or an older price raised by
Forefront's own yearly increase). `labor hr` / `material` (when the trade summary is loaded) split Xactimate's price
per unit into labor hours and material cost. Prices are per unit, before O&P. Copy the description and unit exactly into
estimate.json and price it from the job's market list when the item is on it (price_source "price_list");
otherwise use `now` (price_source "price_book").
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from datetime import date
from pathlib import Path

REF = Path(__file__).resolve().parent.parent / "references"
BOOK = REF / "price_book.csv"
# Xactimate's price files are loaded on Hunter's PC (import-pricelist) and kept off GitHub; FOREFRONT_PRICE_DIR points
# somewhere else (the tests' sample prices).
PRICES = Path(os.environ["FOREFRONT_PRICE_DIR"]) if os.environ.get("FOREFRONT_PRICE_DIR") else REF
LIST = PRICES / "xactimate_prices.csv"
COMPONENTS = PRICES / "component_costs.csv"
MANUAL_COMPONENTS = REF / "component_costs_manual.csv"   # costs entered by hand; import-pricelist never touches it
TRADE = PRICES / "trade_summary.csv"   # Xactimate's trade summary: labor hours and material per unit, per item


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _match(text: str, words: list[str]) -> int:
    return sum(1 for w in words if w in text)


def components(words: list[str], unit: str | None, limit: int, plist: str | None) -> int:
    rows = [r for r in _read(MANUAL_COMPONENTS) + _read(COMPONENTS) if not plist or r.get("price_list", "") == plist]
    hits = [r for r in rows if _match((r["code"] + " " + r["description"]).lower(), words) == len(words)
            and (not unit or r["unit"].upper() == unit.upper())]
    if not hits:
        print(f"No component costs match {' '.join(words)!r}.")
        return 1
    print(f"{'code':<14} {'description':<56} {'unit':<4} {'price':>10}  list")
    for r in hits[:limit]:
        print(f"{r['code']:<14} {r['description'][:56]:<56} {r['unit']:<4} {float(r['unit_price']):>10,.2f}  "
              f"{r.get('price_list', '')}")
    if len(hits) > limit:
        print(f"... {len(hits) - limit} more; add words or --limit")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("words", nargs="*")
    p.add_argument("--unit")
    p.add_argument("--limit", type=int, default=25)
    p.add_argument("--components", action="store_true", help="search material/equipment/labor component costs")
    p.add_argument("--list", dest="plist", help="only this price list, e.g. COBO8X_OCT26 (Boulder)")
    p.add_argument("--budget", type=float, metavar="PRICE",
                   help="approved material price per unit -> the homeowner's shopping budget: O&P added, then Forefront's "
                        "material margin taken out (material_margin_pct in assets/company.json, 30%% unless --margin)")
    p.add_argument("--margin", type=float, help="material margin %% for --budget")
    a = p.parse_args(argv)
    if a.budget is not None:
        company = REF.parent / "assets" / "company.json"
        cfg = json.loads(company.read_text(encoding="utf-8")) if company.exists() else {}
        margin = a.margin if a.margin is not None else cfg.get("material_margin_pct", 30.0)
        op = cfg.get("overhead_pct", 10.0) + cfg.get("profit_pct", 10.0)
        with_op = a.budget * (100 + op) / 100
        # O&P on, then margin off; rounded down so the margin is never below target
        budget = math.floor(a.budget * (100 + op) * (100 - margin) / 100 + 1e-9) / 100
        print(f"approved material ${a.budget:.2f}  +{op:g}% O&P = ${with_op:.2f}  "
              f"-{margin:g}% margin  ->  homeowner budget ${budget:.2f}")
        return 0
    if not a.words:
        p.error("give the words to search for (or --budget PRICE)")
    words = [w.lower() for w in a.words]
    if a.components:
        return components(words, a.unit, a.limit, a.plist)

    book = {(r["description"].lower(), r["unit"].upper()): r for r in _read(BOOK)}
    lists: dict[str, dict] = {}
    for r in _read(LIST):
        if not a.plist or r["price_list"] == a.plist:
            lists.setdefault(r["price_list"], {})[(r["description"].lower(), r["unit"].upper())] = r
    names = sorted(lists)
    plist = {k: v for name in names for k, v in lists[name].items()}
    hits = []
    for key in set(book) | set(plist):
        desc, unit = key
        if a.unit and unit != a.unit.upper():
            continue
        score = _match(desc, words)
        if not score or (score < len(words) and len(words) == 1):
            continue
        used = int(book[key]["times_used"]) if key in book else 0
        rank = (0 if score == len(words) else 1, -score, -used, 0 if key in plist else 1, len(desc))
        hits.append((rank, key))
    hits.sort()
    if not hits:
        print(f"No items match {' '.join(a.words)!r}. Try fewer or different words "
              "(Xactimate wording, e.g. 'R&R', 'Detach & reset', 'drywall - hung').")
        return 1
    trade = {}
    for r in _read(TRADE):
        if not a.plist or r.get("price_list") == a.plist:
            trade.setdefault((r["description"].lower(), r["unit"].upper()), r)
    head = "".join(f" {n[:12]:>12}" for n in names)
    extra = f" {'labor hr':>8} {'material':>9}" if trade else ""
    print(f"{'description':<62} {'unit':<4}{head} {'now':>9} {'median':>9} {'last used':>10} {'used':>5}{extra}")
    for _, key in hits[:a.limit]:
        b = book.get(key)
        name = (b or plist[key])["description"]
        fmt = lambda r, k, w=9: f"{float(r[k]):>{w},.2f}" if r and r.get(k) not in (None, "") else f"{'-':>{w}}"
        cols = "".join(" " + fmt(lists[n].get(key), "price", 12) for n in names)
        now = fmt(b, "now_price") if b and b.get("now_price") else fmt(b, "median_price")
        t = trade.get(key)
        tr = (f" {float(t['hours_per_unit']):>8.3f} {float(t['material_per_unit']):>9,.2f}" if t else f" {'-':>8} {'-':>9}") if trade else ""
        print(f"{name[:62]:<62} {key[1]:<4}{cols} {now} {fmt(b, 'median_price')} {(b.get('last_used') or '-') if b else '-':>10} "
              f"{(b['times_used'] if b else '0'):>5}{tr}")
    if len(hits) > a.limit:
        print(f"... {len(hits) - a.limit} more; add words or --limit")
    stale = stale_lists(names)
    if stale:
        print(f"\nNOTE: the Xactimate price list loaded is from {stale}. Prices have probably gone up since: tell Hunter "
              "the new month's list should be loaded (export the PRICELIST estimate from Xactimate as a PDF; "
              "Keystone loads it).")
    return 0


MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


def stale_lists(names: list[str], today: date | None = None) -> str:
    """The loaded price lists more than a month behind today ("CODE8X_OCT26" in December), as words; "" when current."""
    today = today or date.today()
    old = []
    for n in names:
        m = re.search(r"_([A-Z]{3})(\d{2})$", n)
        if not m or m.group(1) not in MONTHS:
            continue
        behind = (today.year - (2000 + int(m.group(2)))) * 12 + today.month - MONTHS[m.group(1)]
        if behind > 1:
            old.append(f"{m.group(1).title()} 20{m.group(2)} ({n})")
    return ", ".join(old)


if __name__ == "__main__":
    sys.exit(main())
