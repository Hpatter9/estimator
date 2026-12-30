#!/usr/bin/env python3
"""Search Forefront's prices: the current Xactimate price list plus every line item Forefront has used.

    python price_lookup.py drywall 1/2              # items matching all the words
    python price_lookup.py "drywall per lf" "paint baseboard" "carpet pad"     # several searches in one call: quote each
                                                    # loose words are one search; when nothing has them all, each is run alone
    python price_lookup.py "baseboard" --unit LF
    python price_lookup.py vanity --limit 40
    python price_lookup.py "toilet reset" "angle stop" --json     # to copy from without retyping
    python price_lookup.py snaplock --list COBO8X_OCT26   # only the Boulder list
    python price_lookup.py --components laminate     # material / equipment / labor component costs
                                                     # (component_costs.csv + hand-entered component_costs_manual.csv)

One price column per Xactimate price list in references/xactimate_prices.csv (CODE8X_OCT26 = Denver,
COBO8X_OCT26 = Boulder, ...), **already brought up to today**: 0.2% is added for every month since the list came out, and a
price marked + is what newer Xactimate estimates on file charge (references/price_updates.csv). Use it as shown. `now` / `median` / `last used` / `used` come from Forefront's past estimates
(references/price_book.csv): `now` is what to charge today (the last 12 months' prices, or an older price raised by
Forefront's own yearly increase). A `now` marked * is only the all-time median, because this copy of the price book has no
current prices; the note under the table says so. With --list, items on that list come first. `labor hr` / `material` (when the trade summary is loaded) split Xactimate's price
per unit into labor hours and material cost. Prices are per unit, before O&P. Items that match only some of the words are shown just when none matches
them all. The description is printed whole, last on the line. Copy the description and unit exactly into
estimate.json and price it from the job's market list when the item is on it (price_source "price_list");
otherwise use `now` (price_source "price_book").
"""
from __future__ import annotations

import argparse
import csv
import json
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
UPDATES = PRICES / "price_updates.csv"         # prices off newer Xactimate estimates (python -m estimator newer-prices)
TRADE = PRICES / "trade_summary.csv"   # Xactimate's trade summary: labor hours and material per unit, per item


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


MONTHLY = 0.002        # Denver list prices, matched item by item over 2026, went up about this much a month (Hunter's yes, Dec 2026)
MOST_MONTHS = 12       # a list older than this isn't raised further: it has to be replaced
MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


def today() -> date:
    """Today, or FOREFRONT_TODAY (the tests' fixed day)."""
    return date.fromisoformat(os.environ["FOREFRONT_TODAY"]) if os.environ.get("FOREFRONT_TODAY") else date.today()


def list_month(name: str) -> int | None:
    """The month a price list is for, counted in months: CODE8X_OCT26, CODE8X_02MAY26. None when the name has none."""
    m = re.search(r"_(?:\d\d)?([A-Z]{3})(\d{2})$", str(name).strip().upper())
    return (2000 + int(m.group(2))) * 12 + MONTHS[m.group(1)] if m and m.group(1) in MONTHS else None


def behind(name: str, on: date | None = None) -> int:
    """Whole months from a price list's month to today; 0 when it's current or has no month."""
    on, month = on or today(), list_month(name)
    return max(0, on.year * 12 + on.month - month) if month is not None else 0


def raised(price: float, name: str, on: date | None = None) -> float:
    """A price off that list, brought up to today."""
    return round(price * (1 + MONTHLY) ** min(behind(name, on), MOST_MONTHS) + 1e-9, 2)


def _item(r) -> tuple[str, str]:
    return r["description"].lower(), r["unit"].upper()


def list_rows(plist: str | None = None) -> list[dict]:
    """The loaded price lists with `price` as of today. `printed` is the list's own price; `newer` is the newer list the
    price was seen on, "" when it is only raised by the month."""
    seen = {(r["price_list"].split("_")[0], *_item(r)): r for r in _read(UPDATES)}
    out = []
    for r in _read(LIST):
        name = r["price_list"]
        if plist and name != plist:
            continue
        r["printed"], r["newer"] = float(r["price"]), ""
        new = seen.get((name.split("_")[0], *_item(r)))
        if new and (list_month(new["price_list"]) or 0) > (list_month(name) or 10 ** 9):
            r["newer"] = new["price_list"]
        r["price"] = raised(float(new["price"]), new["price_list"]) if r["newer"] else raised(r["printed"], name)
        out.append(r)
    return out


SAME = {"lace": ("lace", "lacing"), "lacing": ("lacing", "lace")}      # one job, two spellings on the lists


def _match(text: str, words: list[str]) -> int:
    return sum(1 for w in words if any(x in text for x in SAME.get(w, (w,))))


def _same_minimum(text: str) -> str:
    """"Electrical - Labor Minimum" (the price list) and "Electrical labor minimum" (past estimates) as one key; "" for
    anything that isn't a labor minimum."""
    t = " ".join(re.sub(r"[^a-z&]+", " ", text.lower().replace("cond.", "conditioning")).split())
    return t if t.endswith("labor minimum") else ""


# A line printed over itself in an old PDF ("LLaauunnddrryy RRo", "BBeeddrroooomm"): real words don't double four letters running.
GARBLED = re.compile(r"(?:([A-Za-z])\1){4}|[a-z][A-Z]{2}[a-z]+[A-Z][a-z]*[A-Z]")


def searches(words: list[str]) -> list[list[str]]:
    """The searches in the arguments. A quoted phrase is one of its own; loose words belong together."""
    if not any(" " in w.strip() for w in words):
        return [[w.lower() for w in words]]
    out, loose = [], []
    for w in words:
        if " " in w.strip():
            out.append(w.lower().split())
        else:
            loose.append(w.lower())
    return out + ([loose] if loose else [])


def components(words: list[str], unit: str | None, plist: str | None) -> list[dict]:
    rows = [r for r in _read(MANUAL_COMPONENTS) + _read(COMPONENTS) if not plist or r.get("price_list", "") == plist]
    return [r for r in rows if _match((r["code"] + " " + r["description"]).lower(), words) == len(words)
            and (not unit or r["unit"].upper() == unit.upper())]


def print_components(hits: list[dict], limit: int) -> None:
    print(f"{'code':<14} {'unit':<4} {'price':>10}  {'list':<13} description")
    for r in hits[:limit]:
        print(f"{r['code']:<14} {r['unit']:<4} {float(r['unit_price']):>10,.2f}  {r.get('price_list', ''):<13} {r['description']}")
    if len(hits) > limit:
        print(f"... {len(hits) - limit} more; add words or --limit")
    twice = {}
    for r in hits[:limit]:
        twice.setdefault((r["code"], r.get("price_list")), set()).add(r["unit_price"])
    if any(len(v) > 1 for v in twice.values()):
        print("(A code listed twice at two prices is Xactimate's own: use the higher.)")


class Prices:
    """The price list(s), Forefront's history and the trade summary, matched up by description and unit."""

    def __init__(self, plist: str | None = None):
        self.market = plist
        self.book = {(r["description"].lower(), r["unit"].upper()): r for r in _read(BOOK)}
        self.lists: dict[str, dict] = {}
        for r in list_rows(plist):
            self.lists.setdefault(r["price_list"], {})[_item(r)] = r
        self.names = sorted(self.lists)
        self.listed = {k: v for name in self.names for k, v in self.lists[name].items()}
        # A labor minimum is worded differently on the list: show its history on the list's line, not as a second, older price.
        current = {(_same_minimum(d), u): (d, u) for d, u in self.listed if _same_minimum(d)}
        for key in list(self.book):
            on_list = current.get((_same_minimum(key[0]), key[1]))
            if on_list and on_list != key:
                self.book.setdefault(on_list, self.book.pop(key))
        self.trade: dict = {}
        for r in _read(TRADE):
            if not plist or r.get("price_list") == plist:
                self.trade.setdefault((r["description"].lower(), r["unit"].upper()), r)

    def find(self, words: list[str], unit: str | None = None) -> tuple[list, bool]:
        """(keys best first, whether they match every word). Near misses come back only when nothing matches them all."""
        hits = []
        for key in set(self.book) | set(self.listed):
            desc, u = key
            if unit and u != unit.upper():
                continue
            score = _match(desc, words)
            if not score or (key not in self.listed and GARBLED.search(self.book[key]["description"])):
                continue
            used = int(self.book[key]["times_used"]) if key in self.book else 0
            hits.append(((-score, 0 if self.market and key in self.listed else 1, -used, 0 if key in self.listed else 1, len(desc)), key))
        hits.sort()
        whole = [k for r, k in hits if r[0] == -len(words)]
        return (whole, True) if whole or len(words) == 1 else ([k for _, k in hits], False)

    def row(self, key) -> dict:
        """One item, for --json."""
        b, t = self.book.get(key), self.trade.get(key)
        num = lambda r, k: float(r[k]) if r and r.get(k) not in (None, "") else None
        return {"description": (self.listed.get(key) or b)["description"], "unit": key[1],
                "list": {n: self.lists[n][key]["price"] for n in self.names if key in self.lists[n]},
                "newer": {n: self.lists[n][key]["newer"] for n in self.names if key in self.lists[n] and self.lists[n][key]["newer"]},
                "now": num(b, "now_price"), "median": num(b, "median_price"), "last_used": (b or {}).get("last_used") or None,
                "used": int(b["times_used"]) if b else 0, "labor_hours": num(t, "hours_per_unit"), "material": num(t, "material_per_unit")}

    def undated(self, key) -> bool:
        """From history with no current price (a price book that was never refreshed)."""
        return key in self.book and not self.book[key].get("now_price")

    def table(self, keys: list, limit: int) -> None:
        names, shown = self.names, keys[:limit]
        head = "".join(f" {n[:12]:>12}" for n in names)
        extra = f" {'labor hr':>8} {'material':>9}" if self.trade else ""
        late = any(self.undated(k) for k in shown)
        print(f"{'unit':<4}{head} {'now':>9} {'median':>9}{'    latest' if late else ''} {'last used':>10} {'used':>5}{extra}  description")
        fmt = lambda r, k, w=9: f"{float(r[k]):>{w},.2f}" if r and r.get(k) not in (None, "") else f"{'-':>{w}}"
        for key in shown:
            b, t = self.book.get(key), self.trade.get(key)
            cols = ""
            for n in names:
                r = self.lists[n].get(key)
                cols += " " + (fmt(r, "price", 11) + "+" if r and r["newer"] else fmt(r, "price", 12))
            now = fmt(b, "median_price", 8) + "*" if self.undated(key) else fmt(b, "now_price")
            latest = " " + fmt(b, "latest_price") if late else ""
            tr = (f" {float(t['hours_per_unit']):>8.3f} {float(t['material_per_unit']):>9,.2f}" if t else f" {'-':>8} {'-':>9}") if self.trade else ""
            print(f"{key[1]:<4}{cols} {now} {fmt(b, 'median_price')}{latest} {(b.get('last_used') or '-') if b else '-':>10} "
                  f"{(b['times_used'] if b else '0'):>5}{tr}  {(self.listed.get(key) or b)['description']}")
        if len(keys) > limit:
            print(f"... {len(keys) - limit} more; add words or --limit")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("words", nargs="+", help="words to find; put each search in quotes to do several at once")
    p.add_argument("--unit")
    p.add_argument("--limit", type=int, help="how many to show per search (25, or 12 each when there are several)")
    p.add_argument("--components", action="store_true", help="search material/equipment/labor component costs")
    p.add_argument("--list", dest="plist", help="only this price list, e.g. COBO8X_OCT26 (Boulder)")
    p.add_argument("--json", action="store_true", help="the same as JSON: one entry per search")
    a = p.parse_args(argv)
    a.plist = a.plist.strip().upper() if a.plist else None
    if a.plist and not a.components and a.plist not in (have := sorted({r["price_list"] for r in _read(LIST)})):
        print(f"NOTE: {a.plist} isn't loaded here, so only Forefront's history is shown. Loaded: {', '.join(have) or 'none'}.", file=sys.stderr)
    todo = searches(a.words)
    if len(todo) == 1 and len(a.words) > 1 and not _any_whole(a, todo[0]):
        if not a.json:
            print(f"Nothing has all of these words: {' '.join(todo[0])}. Each one searched alone (quote the words that belong together):")
        todo = [[w] for w in todo[0]]
    limit = a.limit or (25 if len(todo) == 1 else 12)
    try:
        return _run(a, todo, limit)
    except BrokenPipeError:                     # "| head" stopped reading
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


def _any_whole(a, words: list[str]) -> bool:
    """Is there an item with every one of these words?"""
    return bool(components(words, a.unit, a.plist)) if a.components else Prices(a.plist).find(words, a.unit)[1]


def _run(a, todo: list[list[str]], limit: int) -> int:
    prices = None if a.components else Prices(a.plist)
    out, found, star, plus = [], 0, False, False
    for words in todo:
        said = " ".join(words)
        if len(todo) > 1 and not a.json:
            print(f"{chr(10) if out else ''}== {said}")
        out.append({"search": said})
        if a.components:
            hits = components(words, a.unit, a.plist)
            out[-1]["items"] = [{**r, "unit_price": float(r["unit_price"])} for r in hits[:limit]]
            if not a.json:
                print_components(hits, limit) if hits else print(f"No component costs match {said!r}. Don't borrow another material's: ask for the cost.")
        else:
            hits, every = prices.find(words, a.unit)
            out[-1].update(matches_every_word=every, items=[prices.row(k) for k in hits[:limit]])
            star = star or any(prices.undated(k) for k in hits[:limit])
            plus = plus or any(lst[k]["newer"] for k in hits[:limit] for lst in prices.lists.values() if k in lst)
            if a.json:
                pass
            elif not hits:
                print(f"No items match {said!r}. Try fewer or different words (Xactimate wording, e.g. 'R&R', 'Detach & reset', 'drywall - hung').")
            else:
                if not every:
                    print("Nothing has all of these words; the nearest:")
                prices.table(hits, limit if every else min(limit, 10))
        found += bool(hits)
    if a.json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 0 if found else 1
    if star:
        print("\nNOTE: * is not today's price: only the median of every price ever charged is on file. Use the list's column when there is one; "
              "else use it and tell Hunter which lines were priced that way.")
    if prices and (note := raised_note(prices.names)):
        print(f"\nNOTE: {note}" + (" + is the price on newer Xactimate estimates." if plus else ""))
    if stale := stale_lists(prices.names) if prices else "":
        print(f"\nNOTE: the Xactimate price list loaded is from {stale}. Raising it by the month misses the items that jump: tell Hunter "
              "to load this month's list (Keystone loads its PDF).")
    return 0 if found else 1


def raised_note(names: list[str]) -> str:
    """How far the lists' prices were raised, as words; "" when the lists are this month's."""
    up = [(n, min(behind(n), MOST_MONTHS)) for n in names]
    said = [f"{n} by {((1 + MONTHLY) ** m - 1) * 100:.1f}%" for n, m in up if m]
    return f"list prices are already brought up to today ({', '.join(said)}). Use them as shown; never raise them again." if said else ""


def stale_lists(names: list[str], today: date | None = None) -> str:
    """The loaded price lists three months or more behind ("CODE8X_OCT26" in January), as words; "" when none is."""
    old = [n for n in names if behind(n, today) >= 3]
    return ", ".join(f"{month.title()} {(list_month(n) - 1) // 12} ({n})" for n in old
                     for month, i in MONTHS.items() if i == (list_month(n) - 1) % 12 + 1)


if __name__ == "__main__":
    sys.exit(main())
