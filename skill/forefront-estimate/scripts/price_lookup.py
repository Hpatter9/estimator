#!/usr/bin/env python3
"""Search Forefront's prices: the current Xactimate price list plus every line item Forefront has used.

    python price_lookup.py drywall 1/2              # items matching all the words
    python price_lookup.py "baseboard" --unit LF
    python price_lookup.py vanity --limit 40
    python price_lookup.py snaplock --list COBO8X_OCT26   # only the Boulder list
    python price_lookup.py --components laminate     # material / equipment / labor component costs
                                                     # (component_costs.csv + hand-entered component_costs_manual.csv)

One price column per Xactimate price list in references/xactimate_prices.csv (CODE8X_OCT26 = Denver,
COBO8X_OCT26 = Boulder, ...); `now` / `median` / `last used` / `used` come from Forefront's past estimates
(references/price_book.csv): `now` is what to charge today (the last 12 months' prices, or an older price raised by
Forefront's own yearly increase). A `now` marked * is only the all-time median, because this copy of the price book has no
current prices; the note under the table says so. With --list, items on that list come first. `labor hr` / `material` (when the trade summary is loaded) split Xactimate's price
per unit into labor hours and material cost. Prices are per unit, before O&P. Copy the description and unit exactly into
estimate.json and price it from the job's market list when the item is on it (price_source "price_list");
otherwise use `now` (price_source "price_book").
"""
from __future__ import annotations

import argparse
import csv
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


def _same_minimum(text: str) -> str:
    """"Electrical - Labor Minimum" (the price list) and "Electrical labor minimum" (past estimates) as one key; "" for
    anything that isn't a labor minimum."""
    t = " ".join(re.sub(r"[^a-z&]+", " ", text.lower().replace("cond.", "conditioning")).split())
    return t if t.endswith("labor minimum") else ""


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
    p.add_argument("words", nargs="+")
    p.add_argument("--unit")
    p.add_argument("--limit", type=int, default=25)
    p.add_argument("--components", action="store_true", help="search material/equipment/labor component costs")
    p.add_argument("--list", dest="plist", help="only this price list, e.g. COBO8X_OCT26 (Boulder)")
    a = p.parse_args(argv)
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
    # A labor minimum is worded differently on the list: show its history on the list's line, not as a second, older price.
    current = {(_same_minimum(d), u): (d, u) for d, u in plist if _same_minimum(d)}
    for key in list(book):
        on_list = current.get((_same_minimum(key[0]), key[1]))
        if on_list and on_list != key:
            book.setdefault(on_list, book.pop(key))
    hits = []
    for key in set(book) | set(plist):
        desc, unit = key
        if a.unit and unit != a.unit.upper():
            continue
        score = _match(desc, words)
        if not score or (score < len(words) and len(words) == 1):
            continue
        used = int(book[key]["times_used"]) if key in book else 0
        rank = (0 if score == len(words) else 1, -score, 0 if a.plist and key in plist else 1, -used, 0 if key in plist else 1, len(desc))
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
    # An item from history with no current price (a price book that was never refreshed): mark it, don't pass it off as today's.
    undated = any(key in book and not book[key].get("now_price") for _, key in hits[:a.limit])
    late = f" {'latest':>9}" if undated else ""
    print(f"{'description':<62} {'unit':<4}{head} {'now':>9} {'median':>9}{late} {'last used':>10} {'used':>5}{extra}")
    for _, key in hits[:a.limit]:
        b = book.get(key)
        name = (plist.get(key) or b)["description"]
        fmt = lambda r, k, w=9: f"{float(r[k]):>{w},.2f}" if r and r.get(k) not in (None, "") else f"{'-':>{w}}"
        cols = "".join(" " + fmt(lists[n].get(key), "price", 12) for n in names)
        now = fmt(b, "now_price") if not b or b.get("now_price") else fmt(b, "median_price", 8) + "*"
        latest = " " + fmt(b, "latest_price") if undated else ""
        t = trade.get(key)
        tr = (f" {float(t['hours_per_unit']):>8.3f} {float(t['material_per_unit']):>9,.2f}" if t else f" {'-':>8} {'-':>9}") if trade else ""
        print(f"{name[:62]:<62} {key[1]:<4}{cols} {now} {fmt(b, 'median_price')}{latest} {(b.get('last_used') or '-') if b else '-':>10} "
              f"{(b['times_used'] if b else '0'):>5}{tr}")
    if len(hits) > a.limit:
        print(f"... {len(hits) - a.limit} more; add words or --limit")
    if undated:
        print("\nNOTE: * is not today's price. This copy of Forefront's price book has no current prices or dates, so the figure is "
              "the median of every price ever charged, of unknown age, and may be low. Use the price list's column when the "
              "item is on it. Where only a * price exists, use it and tell Hunter which lines were priced that way.")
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
