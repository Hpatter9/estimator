#!/usr/bin/env python3
"""Which trades are under their labor minimum, and the line to add for each.

    python labor_minimums.py estimate.json
    python labor_minimums.py estimate.json --list COBO8X_OCT26     # another market than the estimate's price_list
    python labor_minimums.py estimate.json --json

For each trade it prints the labor found, the minimum on the price list, what it is short by, and the line to paste into
estimate.json with the room it goes in. When a trade can't be worked out it says so and names the lines that hold it up.

How the labor on a line is found, first answer wins:
  1. the line's own "material" (material cost per unit, looked up by the estimator): labor = price - material;
  2. references/trade_summary.csv, Xactimate's own material per unit (loaded on Hunter's PC only): labor = price - material;
  3. the wording: detach & reset, reset, remove, tear out, install-only and per-hour lines are all labor;
  4. a lab-matched "per specs from independent ... analysis" line: the list's price for it is the installation alone;
  5. references/component_costs.csv, for a line counted by EA that is one part with the same name (a cover plate, a towel
     bar) or one of the few in PARTS below: labor = price - that part.
Anything else (most drywall, baseboard and flooring lines when there is no trade summary) has no known split. Then:
  - all of the trade's price together is still under the minimum: it is short for certain, the amount needs the split;
  - the lines that are surely labor already reach the minimum: it is fine;
  - all of it together is five times the minimum or more, in a trade where labor is never a small part (MOSTLY_LABOR):
    taken as fine, and said so;
  - in between: can't be worked out.
Give those lines a "material" and run it again. For the common ones (batts, drywall, MDF base) it prints an approximate
cost and what the answer would be with it: a starting point, not a price on file.

Rules (references/pricing.md, "Labor minimums"): one per trade, minimum less the labor already there. Every unit of a bid split by unit
counts together. Options are checked apart from the base, and only for a trade the base doesn't have. The line goes in the
room with the most of that trade's work. Insulation isn't on the list, so its minimum comes from Forefront's history.
Painting, cleaning, contents, demolition and doors have no minimum. Light fixtures count as electrical, laminate as wood
floor covering, bath accessories and mirrors as finish hardware. The flooring crew does its own small things, so with new floor
on the job these count with it and owe no minimum of their own: T-moldings and reducers, a vapor barrier, light grinding of the
slab, and cement board under floor tile (in a room with floor tile and no wall tile). A trade that only tears out is demolition.
"minimum_ok": {"Electrical": "why"} in estimate.json leaves a trade's minimum off on purpose, and the reason is printed here.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import price_lookup as pl  # noqa: E402
from render import apply_choice, money, r2  # noqa: E402
from xactimate_pdf import GOES_WITH_THE_FLOOR, category_of, group_of  # noqa: E402

# Xactimate category (as xactimate_pdf.category_of names it) -> the trade, named as its minimum is on the price list
TRADE = {
    "DRYWALL": "Drywall", "ELECTRICAL": "Electrical", "LIGHT FIXTURES": "Electrical", "PLUMBING": "Plumbing", "CABINETRY": "Cabinetry",
    "FINISH CARPENTRY / TRIMWORK": "Finish Carpentry", "FRAMING & ROUGH CARPENTRY": "Framing", "FLOOR COVERING - CARPET": "Carpet",
    "FLOOR COVERING - VINYL": "Vinyl Floor Covering", "FLOOR COVERING - WOOD": "Wood Floor Covering",
    "FLOOR COVERING - LAMINATE - SIMULATED WOOD": "Wood Floor Covering", "FLOOR COVERING - CERAMIC TILE": "Tile Floor Covering",
    "FLOOR COVERING - STONE": "Stone Floor Covering", "TILE": "Tile / Marble", "HEAT, VENT & AIR CONDITIONING": "Heat, Vent, & Air Conditioning",
    "FINISH HARDWARE": "Finish Hardware", "TOILET & BATH ACCESSORIES": "Finish Hardware", "MIRRORS & SHOWER DOORS": "Finish Hardware",
    "INSULATION": "Insulation", "CONCRETE & ASPHALT": "Miscellaneous Concrete"}
LABOR_ONLY = re.compile(r"(detach (&|and) (reset|relay)|remove (&|and) reset|- (reset|detach)\b|per hour\b|labor only|labor minimum)|"
                        r"^(remove|tear out|detach|install|lay existing) ", re.I)
# EA lines that are one part under another name: the line -> the component's code
PARTS = {"angle stop valve": "PLMSTOP", "plumbing fixture supply line": "PLMFCG2"}


CEMENT_BOARD = re.compile(r"cement board|backer ?board", re.I)
MOSTLY_LABOR = {"Drywall", "Finish Carpentry", "Framing", "Insulation", "Carpet", "Vinyl Floor Covering", "Wood Floor Covering",
                "Tile Floor Covering", "Tile / Marble"}


# These trades' tear-out is demolition: with nothing going back there is no crew to owe a minimum to.
DEMO_IF_ONLY_REMOVED = {t for t in TRADE.values() if "Floor Covering" in t} | {"Drywall", "Carpet", "Finish Carpentry", "Insulation", "Tile / Marble", "Cabinetry"}
TAKEN_OUT = re.compile(r"^(remove|tear ?out|demo(lish)?)\b(?!.* (&|and) (reset|replace))", re.I)
FLOOR_CREW = re.compile(GOES_WITH_THE_FLOOR.pattern + r"|vapor barrier|concrete grinding|grind.*(concrete|slab)", re.I)
IS_FLOOR = lambda t: "Floor Covering" in t or t == "Carpet"
# Usual material cost per unit, for when nothing on file has the split. Approximate: printed as a suggestion, never used by itself.
USUAL = [(re.compile(p, re.I), u, m) for p, u, m in [
    (r"^(r&r )?batt insulation.*\br-?1[135]\b", "SF", 0.55), (r"^fill holes created", "EA", 0.05), (r"^mask per square foot", "SF", 0.05),
    (r"^mask wall|^mask and prep", "LF", 0.15), (r"^texture drywall - machine", "SF", 0.08), (r"^tape joint for new", "LF", 0.40), (r"drywall per lf - up to 2'", "LF", 1.60), (r"drywall per lf - up to 4'", "LF", 2.90),
    (r"^(r&r )?5/8\".*(drywall|gypsum)", "SF", 0.75), (r"^(r&r )?1/2\".*(drywall|gypsum)", "SF", 0.65),
    (r"^(r&r )?baseboard - [345].*(mdf|paint)|^(r&r )?baseboard - [345] ?(1/[24])?\"$", "LF", 1.25)]]


def usual(i: dict) -> float | None:
    """The approximate material cost of a common line; None for the rest."""
    unit, price = str(i.get("unit") or "").upper(), float(i.get("unit_price") or 0)
    return next((m for rx, u, m in USUAL if u == unit and m < price and rx.search(i["description"].strip())), None)


def is_minimum(desc: str) -> bool:
    return bool(re.search(r"labor minimum|minimum charge", desc, re.I))


def trade_of(item: dict) -> str:
    """The trade whose minimum this line's labor counts toward; "" when there is none."""
    d = item["description"].lower()
    if is_minimum(d):
        key = pl._same_minimum(d)
        return next((t for t in dict.fromkeys([*TRADE.values(), "Overhead Door", "Acoustic Ceiling (popcorn) Texture"]) if key == pl._same_minimum(f"{t} - labor minimum")),
                    "Drywall" if d.startswith("drywall repair") else "")
    if d.startswith("seal "):
        return ""                   # sealing studs or subfloor for odor is painting
    if "overhead" in d and "door" in d:
        return "Overhead Door"
    if "acoustic ceiling (popcorn)" in d:
        return "Acoustic Ceiling (popcorn) Texture"
    if "carpenter" in d and "hour" in d:
        return "Framing" if "framer" in d else "Finish Carpentry"
    return TRADE.get(category_of(item).upper(), "")


@lru_cache(maxsize=None)
def _materials() -> dict:
    out = {}
    for r in pl._read(pl.TRADE):
        out.setdefault((r["description"].lower(), r["unit"].upper()), {})[r.get("price_list", "")] = float(r["material_per_unit"])
    return out


@lru_cache(maxsize=None)
def _parts() -> dict:
    out = {}
    for r in pl._read(pl.COMPONENTS):
        for k in (r["description"].lower(), r["code"]):
            out.setdefault((k, r["unit"].upper()), {})[r.get("price_list", "")] = float(r["unit_price"])
    return out


@lru_cache(maxsize=None)
def _list_prices() -> dict:
    out = {}
    for r in pl.list_rows():
        out.setdefault((r["description"].lower(), r["unit"].upper()), {})[r["price_list"]] = float(r["price"])
    return out


@lru_cache(maxsize=None)
def _printed_prices() -> dict:
    out = {}
    for r in pl.list_rows():
        out.setdefault((r["description"].lower(), r["unit"].upper()), {})[r["price_list"]] = r["printed"]
    return out


def _pick(found: dict | None, plist: str):
    """The list's own figure, else the same market's other month; None when neither is loaded."""
    if not found:
        return None
    return found.get(plist, next((v for k, v in found.items() if k.split("_")[0] == plist.split("_")[0]), None))


def material(item: dict, plist: str = "") -> float | None:
    """Material cost per unit on this line; None when nothing on file says."""
    price = float(item.get("unit_price") or 0)
    if item.get("material") not in (None, ""):
        return float(item["material"])
    desc, unit = item["description"].lower().strip(), str(item.get("unit") or "").upper()
    base = re.sub(r"^r&r ", "", desc)
    if is_minimum(desc) or not price:
        return 0.0
    m = _pick(_materials().get((desc, unit)) or _materials().get((base, unit)), plist)
    if m is None and "per specs from ind" in desc:          # lab-matched: the list's price is the installation alone
        labor = _pick(_list_prices().get((desc, unit)), plist)
        m = r2(price - labor) if labor and labor <= price else None
    if m is None and (LABOR_ONLY.search(desc) or unit == "HR"):
        m = 0.0
    if m is None and unit == "EA":
        m = _pick(_parts().get((base, unit)) or _parts().get((PARTS.get(base, ""), unit)), plist)
    elif m and "per specs from ind" not in desc:            # the cost files are as of the list's month: raise them as far as the price is
        today, printed = _pick(_list_prices().get((desc, unit)), plist), _pick(_printed_prices().get((desc, unit)), plist)
        m *= min(max(price / printed, 1.0), max(today / printed, 1.0)) if printed and today else 1.0
    return m if m is not None and m <= price else None


def ext(i: dict) -> float:
    return r2(float(i.get("quantity") or 0) * float(i.get("unit_price") or 0))


def minimum_for(trade: str, plist: str) -> tuple[float | None, str, str]:
    """(amount, the item's wording, where it came from)."""
    key = pl._same_minimum(f"{trade} - labor minimum")
    rows = [r for r in pl.list_rows() if pl._same_minimum(r["description"]) == key]
    for r in rows:
        if r["price_list"] == plist:
            return float(r["price"]), r["description"], "price_list"
    for r in rows:
        if r["price_list"].split("_")[0] == plist.split("_")[0]:
            return float(r["price"]), r["description"], f"price_list ({r['price_list']}; {plist or 'the list'} isn't loaded)"
    if trade == "Insulation":
        for r in pl._read(pl.BOOK):
            if pl._same_minimum(r["description"]) == key:
                return float(r.get("now_price") or r["median_price"]), r["description"], "price_book"
    return None, "", ""


def printed_minimum(trade: str, plist: str) -> float | None:
    """The minimum as the job's own list prints it, before it is brought up to today."""
    key = pl._same_minimum(f"{trade} - labor minimum")
    return next((r["printed"] for r in pl.list_rows(plist) if pl._same_minimum(r["description"]) == key), None) if plist else None


def work_out(data: dict, plist: str | None = None) -> list[dict]:
    """One entry per trade (and per option for what an option adds). status: ok, likely ok, has one, add, short, unknown, no minimum."""
    data = apply_choice(data)
    plist = str(plist or data.get("price_list") or "").strip().upper()
    market, loaded = plist.split("_")[0], {r["price_list"].split("_")[0] for r in pl._read(pl.LIST)}
    groups = OrderedDict()
    floors = {}
    for i in (i for s in data["sections"] for i in s.get("items") or []):
        if IS_FLOOR(t := trade_of(i)) and not FLOOR_CREW.search(i["description"]) and not is_minimum(i["description"]) and not TAKEN_OUT.search(i["description"]):
            floors[t] = floors.get(t, 0) + ext(i)
    for s in data["sections"]:
        o = "" if data.get("units") else s.get("option") or ""
        new = [i for i in s.get("items") or [] if not TAKEN_OUT.search(i["description"])]
        under_tile = any(trade_of(i) == "Tile Floor Covering" for i in new) and not any(
            trade_of(i) == "Tile / Marble" and not CEMENT_BOARD.search(i["description"]) for i in new)
        for i in s.get("items") or []:
            t = trade_of(i)
            if floors and FLOOR_CREW.search(i["description"]) and (IS_FLOOR(t) or t == "Miscellaneous Concrete") and not is_minimum(i["description"]):
                t = max(floors, key=floors.get)
            elif under_tile and t == "Tile / Marble" and not is_minimum(i["description"]):
                t = "Tile Floor Covering"
            if t and (ext(i) or is_minimum(i["description"])):
                groups.setdefault(o, OrderedDict()).setdefault(t, []).append((s["name"], i))
    out = []
    for o in sorted(groups, key=bool):
        for t, lines in groups[o].items():
            if o and t in groups.get("", {}):
                continue            # the crew is already there for the base
            work = [(room, i) for room, i in lines if not is_minimum(i["description"])]
            have = r2(sum(ext(i) for _, i in lines if is_minimum(i["description"])))
            has_one = any(is_minimum(i["description"]) for _, i in lines)
            low = high = 0.0
            need, by_room, guess = [], OrderedDict(), 0.0       # guess: the labor with the usual material costs; None when one has none
            for room, i in work:
                e, m = ext(i), material(i, plist)
                lab = None if m is None else r2(e - r2(float(i["quantity"]) * m))
                if guess is not None:
                    about = usual(i) if lab is None else None
                    guess = guess + lab if lab is not None else None if about is None else guess + r2(e - r2(float(i["quantity"]) * about))
                low, high = low + (lab or 0), high + (e if lab is None else lab)
                by_room[room] = by_room.get(room, 0) + (e if lab is None else lab)
                if lab is None and i["description"] not in need:
                    need.append(i["description"])
            low, high = max(0.0, r2(low)), max(0.0, r2(high))       # credits never make a minimum bigger
            amount, wording, source = minimum_for(t, plist)
            r = {"trade": t, "option": o, "list_loaded": market in loaded, "labor": low if not need else None, "labor_low": low, "labor_high": high, "minimum": amount,
                 "source": source, "line_total": have if has_one else None, "short": None, "need": need, "line": None,
                 "room": max(by_room, key=by_room.get) if by_room else lines[0][0],
                 "customer_trade": next((i.get("trade") for _, i in work if i.get("trade")), "")}
            r["about"] = r2(guess) if need and guess is not None else None
            r["usual"] = {i["description"]: usual(i) for _, i in work if i["description"] in need and usual(i) is not None}
            r["left_off"] = next((str(v) for k, v in (data.get("minimum_ok") or {}).items() if k.strip().lower() == t.lower()), "")
            r["idle"], r["lines"] = not work, sum(is_minimum(i["description"]) for _, i in lines)
            if amount is None:
                r["status"] = "no minimum"
            elif has_one:
                r["status"] = "has one"
                r["short"] = max(0.0, r2(amount - low)) if not need else None
                # Written earlier, when the minimum was a little lower: still right.
                was = printed_minimum(t, plist)
                if r["short"] and was and min(was, amount) - low - 0.02 <= have <= max(was, amount) - low + 0.02:
                    r["short"] = have
            elif t in DEMO_IF_ONLY_REMOVED and all(TAKEN_OUT.search(i["description"]) for _, i in work):
                r["status"] = "tear-out only"
            elif r["left_off"]:
                r["status"] = "left off"
            elif low >= min(amount, printed_minimum(t, plist) or amount):      # reached it as the list printed it: still right
                r["status"] = "ok"
            elif not need:
                r["status"], r["short"] = "add", r2(amount - low)
                first = max((i for _, i in work), key=ext)
                r["line"] = {"description": wording, "quantity": 1, "unit": "EA", "unit_price": r["short"], "trade": r["customer_trade"],
                             "category": category_of(first), "group": group_of(first), "price_source": source.split(" ")[0],
                             "note": f"Labor minimum {money(amount)} less {money(low)} {t.lower()} labor in the line items above"}
            else:
                r["status"] = "short" if high < amount else "likely ok" if t in MOSTLY_LABOR and high >= amount * 5 else "unknown"
            out.append(r)
    return out


def converted(data: dict) -> bool:
    """Read from an Xactimate PDF: its minimums are Xactimate's own."""
    items = [i for s in data.get("sections", []) for i in s.get("items", [])]
    return bool(items) and sum(i.get("price_source") == "xactimate" for i in items) > len(items) / 2


def hints(r: dict) -> list[str]:
    """The lines that need a "material", with the usual cost where there is one, and what the answer would be with it."""
    out = [f"    {d}" + (f"   (usually about {r['usual'][d]:.2f} per unit)" if d in r["usual"] else "") for d in r["need"]]
    if r["about"] is not None and r["minimum"] is not None:
        gap = r2(r["minimum"] - r["about"])
        out.append(f"    With those costs the labor is about {money(r['about'])}: " + (f"short by about {money(gap)}." if gap > 0 else "it reaches the minimum, add none."))
    return out


def report(rows: list[dict]) -> list[str]:
    out = []
    for r in rows:
        listed = r["list_loaded"]
        where = f" (option {r['option']!r})" if r["option"] else ""
        labor = money(r["labor"]) if r["labor"] is not None else f"between {money(r['labor_low'])} and {money(r['labor_high'])}"
        head = f"{r['trade']}{where}: labor {labor}, minimum {money(r['minimum']) if r['minimum'] is not None else 'not on file'}"
        if "isn't loaded" in r["source"]:
            head += f" [{r['source'][12:-1]}]"
        if r["source"] == "price_book":
            head += " (from Forefront's history: it isn't on the list)"
        s = r["status"]
        if s == "ok":
            out.append(f"{head}. Reaches it, add none." + (" Close to it: Xactimate may still add one." if r["labor_low"] < r["minimum"] * 1.1 else ""))
        elif s == "likely ok":
            out.append(f"{head}. Not worked out line by line, but there is enough work here that it surely reaches it: add none.")
        elif s == "no minimum":
            out.append(f"{head}. " + ("It isn't on the job's price list: add none." if listed else "CAN'T BE CHECKED: that price list isn't loaded here."))
        elif s == "tear-out only":
            out.append(f"{r['trade']}{where}: only tear-out here and nothing goes back, so it is demolition: add none.")
        elif s == "left off":
            out.append(f"{head}. Left off on purpose: {r['left_off']}")
        elif s == "has one":
            out.append(f"{head}. There is no {r['trade'].lower()} work on the estimate, so check why its line at {money(r['line_total'])} is there." if r["idle"]
                       else f"{head}. The estimate has a line at {money(r['line_total'])}"
                       + ("." if r["short"] is None else ", which is right." if abs(r["short"] - r["line_total"]) < 0.02
                          else f"; the math gives {money(r['short'])}." if r["short"] else "; the labor reaches the minimum, so it should come off."))
        elif s == "add":
            out += [f"{head}. SHORT by {money(r['short'])}. Add in {r['room']}:", "    " + json.dumps(r["line"], ensure_ascii=False)]
        elif s == "short":
            out += [f"{head}. SHORT for certain (all of its price together is under the minimum), by at least "
                    f"{money(r2(r['minimum'] - r['labor_high']))}. The line goes in {r['room']}. For the amount, put \"material\" (cost per unit) on:"]
            out += hints(r)
        else:
            out += [f"{head}. CAN'T BE WORKED OUT: no labor / material split on file for these. Put \"material\" (cost per unit) on them:"]
            out += hints(r)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("estimate", type=Path)
    p.add_argument("--list", dest="plist", help="the price list to take minimums from (default: the estimate's price_list)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    from check_estimate import load, shape
    data = load(a.estimate)
    if bad := shape(data):
        print("\n".join("WRONG: " + b for b in bad))
        return 1
    rows = work_out(data, a.plist)
    if a.json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
        return 0
    if converted(data):
        print("Most of these lines were read from an Xactimate estimate, which already carries Xactimate's own minimums: don't add "
              "more. Only mention a small trade that shows none.")
    if not pl.TRADE.exists():
        print("No trade summary on this computer (it is only on Hunter's PC), so many lines have no labor / material split.")
    if pl._read(pl.LIST) and not (a.plist or data.get("price_list")):
        print("The estimate has no price_list, so its market isn't known: set it, or use --list.")
    if not pl._read(pl.LIST):
        print("No price list is loaded, so there are no minimums to check against.")
    print("\n".join(report(rows)) or "No trade here has a labor minimum.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
