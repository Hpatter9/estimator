#!/usr/bin/env python3
"""Check estimate.json before anything is rendered or sent.

    python check_estimate.py estimate.json

"WRONG:" lines are mistakes: fix them (exit 1; render.py runs the same checks first and writes nothing while there is one).
"LOOK:" lines are things to look at once: right on some jobs, a slip on others (exit 0).

A price or quantity that is called wrong but really is right (a bid, a special order): put "checked": "<why it is right>"
on that line and it is only listed under LOOK.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from datetime import date
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import price_lookup as pl  # noqa: E402
from file_names import ATTN, ORG  # noqa: E402

SOURCES = {"price_list", "price_book", "estimated", "xactimate", "itel", "sub_bid", "bid"}
# wrong name -> the one render.py reads
ITEM_KEYS = {"qty": "quantity", "amount": "quantity", "price": "unit_price", "rate": "unit_price", "unitprice": "unit_price", "unit_cost": "unit_price",
             "unitcost": "unit_price", "cost": "unit_price", "desc": "description", "name": "description", "item": "description",
             "uom": "unit", "units": "unit", "category_trade": "trade"}
JOB_KEYS = {"client": "customer", "customer_name": "customer", "homeowner": "customer", "property_address": "address", "property": "address",
            "line_items": "sections", "items": "sections"}


def _num(v) -> float | None:
    """A number, or text that is one ("2.72"); None for anything else."""
    if isinstance(v, bool):
        return None
    try:
        n = float(v)
        return n if n == n and abs(n) != float("inf") else None
    except (TypeError, ValueError):
        return None


def _some(names, n=6) -> str:
    names = list(OrderedDict.fromkeys(names))
    return "; ".join(names[:n]) + (f"; and {len(names) - n} more" if len(names) > n else "")


def shape(d) -> list[str]:
    """Wrong field names or shapes: what would crash a document or price a line at zero."""
    if not isinstance(d, dict):
        return ["estimate.json isn't an estimate: it should be one { } with customer, address and sections"]
    out = []
    for k in ("customer", "address"):
        v = d.get(k)
        if isinstance(v, (dict, list)):
            out.append(f"{k} should be plain text, not {'a group of fields' if isinstance(v, dict) else 'a list'}: \"{k}\": \"...\"")
        elif not str(v or "").strip():
            other = next((a for a, b in JOB_KEYS.items() if b == k and d.get(a)), "")
            if other or k == "customer":        # a blank address is only pointed out: some converted PDFs carry none
                out.append(f"{k} is missing" + (f": found {other!r}, use {k!r}" if other else ""))
    for k in ("overhead_pct", "profit_pct", "tax_pct", "markup_pct"):
        if d.get(k) is not None and _num(d[k]) is None:
            out.append(f"{k} should be a number, not {d[k]!r}")
    if d.get("date"):
        try:
            date.fromisoformat(d["date"])
        except (TypeError, ValueError):
            out.append(f"date should look like 2026-10-09, not {d['date']!r}")
    secs = d.get("sections")
    if not isinstance(secs, list) or not secs:
        hint = next((k for k in ("line_items", "items") if d.get(k)), "")
        if not hint and any(isinstance(r, dict) and r.get("items") for r in (d.get("rooms") if isinstance(d.get("rooms"), list) else [])):
            hint = "rooms[].items"
        out.append("there are no line items: \"sections\" is missing or empty" + (f". Found them under {hint!r}: move them to sections[].items" if hint else ""))
        return out
    count = 0
    for n, s in enumerate(secs, 1):
        if not isinstance(s, dict) or not isinstance(s.get("name"), str) or not s["name"].strip():
            out.append(f"section {n} needs a \"name\" (the room)")
            continue
        if "items" in s and not isinstance(s["items"], list):
            out.append(f"{s['name']}: items should be a list")
            continue
        for m, i in enumerate(s.get("items") or [], 1):
            count += 1
            if not isinstance(i, dict):
                out.append(f"{s['name']}, line {m}: should be {{ }} with description, quantity, unit, unit_price and trade")
                continue
            what = str(i.get("description") or f"line {m}")[:60]
            for k in ("description", "quantity", "unit", "unit_price"):
                if i.get(k) not in (None, ""):
                    continue
                other = next((x for x in i if ITEM_KEYS.get(x.lower().replace(" ", "_")) == k and i[x] not in (None, "")), "")
                if other:
                    out.append(f"{s['name']}, {what}: found {other!r}, use {k!r}")
                elif k != "unit":
                    out.append(f"{s['name']}, {what}: no {k}")
            for k in ("quantity", "unit_price", "tax", "material"):
                if i.get(k) not in (None, "") and _num(i[k]) is None:
                    out.append(f"{s['name']}, {what}: {k} should be just a number, not {i[k]!r}")
            if (m_cost := _num(i.get("material"))) is not None and m_cost > (_num(i.get("unit_price")) or 0) >= 0:
                out.append(f"{s['name']}, {what}: material ({m_cost:,.2f}) is more than the unit price; it is the material cost per unit")
            for k in ("description", "note", "our_description", "trade", "unit"):
                if isinstance(i.get(k), (dict, list)):
                    out.append(f"{s['name']}, {what}: {k} should be plain text")
    if not count:
        out.append("there are no line items: every section is empty")
    for k, need in (("trades", "trade"), ("rooms", "name"), ("sketches", None), ("selections", None), ("scopes", None), ("areas", None)):
        v = d.get(k)
        if v is None:
            continue
        if not isinstance(v, list) or any(not isinstance(x, dict) for x in v):
            out.append(f"{k} should be a list of {{ }}")
            continue
        for x in v:
            if need and not str(x.get(need) or "").strip():
                out.append(f"{k}: an entry has no {need!r}" + (": found 'name', use 'trade'" if need == "trade" and x.get("name") else ""))
            if k == "trades" and x.get("bullets") is not None and not isinstance(x["bullets"], list):
                out.append(f"trades, {x.get('trade', '?')}: bullets should be a list of sentences")
            if k == "rooms":
                out += [f"rooms, {x.get('name', '?')}: {f} should be a number, not {x[f]!r}" for f in
                        ("floor_sf", "wall_sf", "ceiling_sf", "floor_perimeter_lf", "ceiling_perimeter_lf", "height_ft")
                        if x.get(f) not in (None, "") and _num(x[f]) is None]
            if k == "trades" and any(not isinstance(b, str) for b in (x.get("bullets") if isinstance(x.get("bullets"), list) else [])):
                out.append(f"trades, {x.get('trade', '?')}: every bullet should be plain text")
            if k == "sketches" and x.get("rooms") is not None and (not isinstance(x["rooms"], dict) or any(not isinstance(r, dict) for r in x["rooms"].values())):
                out.append("sketches: rooms should be {\"Kitchen\": {\"at\": [0.5, 0.5]}}")
            if k == "selections" and x.get("fields") is not None and not (isinstance(x["fields"], list) and all(
                    (isinstance(f, (list, tuple)) and len(f) == 2) or (isinstance(f, dict) and {"label", "value"} <= set(f)) for f in x["fields"])):
                out.append(f"selections, {x.get('title', '?')}: fields should be a list of pairs: [[\"Brand\", \"...\"], [\"Color\", \"...\"]]")
    for k in ("carrier", "project", "file_name"):
        if isinstance(d.get(k), (dict, list)):
            out.append(f"{k} should be plain text")
    ok = d.get("minimum_ok")
    if ok is not None and not (isinstance(ok, dict) and all(isinstance(v, str) and v.strip() for v in ok.values())):
        out.append("minimum_ok should be {\"Electrical\": \"why its labor minimum is left off\"}")
    for k in ("accepted_options", "owner_doing", "owner_supplied"):
        if d.get(k) is not None and not isinstance(d[k], list):
            out.append(f"{k} should be a list")
    if quoted := [k for k in ("payment_schedule", "preliminary", "units", "material_labor") if isinstance(d.get(k), str)]:
        out.append(f"{' and '.join(quoted)}: true or false, without quotes")
    if d.get("timeline") is not None and not isinstance(d["timeline"], dict):
        out.append("timeline should be {\"lead\": \"...\", \"duration\": \"...\"}")
    return list(OrderedDict.fromkeys(out))


# ---------------------------------------------------------------- prices

@lru_cache(maxsize=None)
def _lists() -> dict:
    """{list: {(description, unit): (today's price, the lowest it has been, the highest)}}. An estimate is right anywhere
    between: it was priced on some day since the list came out."""
    out = {}
    for r in pl.list_rows():
        out.setdefault(r["price_list"], {})[(r["description"].lower(), r["unit"].upper())] = (r["price"], min(r["price"], r["printed"]), max(r["price"], pl.raised(r["printed"], r["price_list"])))
    return out


@lru_cache(maxsize=None)
def _book() -> dict:
    return {(r["description"].lower(), r["unit"].upper()): r for r in pl._read(pl.BOOK)}


def _key(i):
    return (" ".join(i["description"].split()).lower(), str(i.get("unit") or "").upper())


LAB = re.compile(r"(per )?specs from ind|\bitel\b", re.I)


def _open_bid(i) -> bool:
    return bool(re.search(r"\bbid\b|no charge|no cost|included in|at no|pending|by owner|allowance|quote|credit",
                          f"{i['description']} {i.get('note') or ''}", re.I))


def prices(d, lines, plist):
    from labor_minimums import is_minimum
    wrong, look = [], []
    lists = _lists()
    market = plist.split("_")[0]
    same = plist if plist in lists else next((n for n in lists if n.split("_")[0] == market and market), "")
    here, off, absent, nothing, unknown, minus = lists.get(same, {}), [], [], [], [], []
    for room, i in lines:
        src, price, q = i.get("price_source"), _num(i["unit_price"]), _num(i["quantity"])
        what = f"{room}, {i['description'][:70]}"
        say = look if i.get("checked") else wrong
        if src == "xactimate":              # another estimate's own figures, kept as printed
            if not price or not q:
                nothing.append(f"{what}: comes to $0")
            continue
        if not price or not q:
            nil = "quantity is 0" if not q else "price is $0"
            if _open_bid(i) or src not in ("price_list", "price_book"):
                nothing.append(f"{what}: {nil}")
            else:
                say.append(f"{what}: {nil}")
            continue
        if price * q < 0:
            minus.append(what)
            continue
        if LAB.search(f"{i['description']} {i.get('note') or ''}"):
            continue                        # a lab-matched material: the list has the labor only, the report has the price
        k = _key(i)
        listed, least, most = here.get(k) or (None, None, None)
        if is_minimum(i["description"]):
            if listed and price > most * 1.02:
                look.append(f"{what}: ${price:,.2f} is more than the list's whole minimum, ${listed:,.2f}")
            continue
        if src == "price_list":
            if listed is None:
                if here:
                    absent.append(i["description"][:70])
            elif price > listed * 3 or price < listed / 3:
                say.append(f"{what}: priced ${price:,.2f} per {i.get('unit')}, the {same} list has ${listed:,.2f}")
            elif same == plist and not least - max(0.011, listed * 0.005) <= price <= most + max(0.011, listed * 0.005):
                off.append(f"{i['description'][:60]} (${price:,.2f}, list ${listed:,.2f})")
        else:
            past = _book().get(k)
            top = max([float(past["max_price"])] if past else [0], default=0)
            low = float(past["min_price"]) if past else 0
            if listed:
                top, low = max(top, listed), min(low or listed, listed)
            # "estimated" is the writer's own figure, so a big difference there is only pointed out
            if top and (listed or int(past["times_used"]) >= 5) and (price > top * 3 or price < low / 3):
                (look if src == "estimated" else say).append(f"{what}: priced ${price:,.2f} per {i.get('unit')}, Forefront has never charged more than ${top:,.2f} or less than ${low:,.2f}")
            elif src == "price_book" and not past and not listed and (here or not lists):
                unknown.append(i["description"][:70])
            elif listed and src == "price_book":
                off.append(f"{i['description'][:60]} (${price:,.2f} from history; it is on the list at ${listed:,.2f})")
    if nothing:
        look.append(f"lines that add nothing to the total (open bids?): {_some(nothing)}")
    if minus:
        look.append(f"lines that take money off the total (credits?): {_some(minus)}")
    if unknown:
        look.append(f"marked price_book, but not in Forefront's history under that wording and unit: {_some(unknown)}")
    if off:
        look.append(f"{len(off)} lines aren't at the {same} price: {_some(off)}")
    if absent:
        look.append(f"marked price_list, but not on the {same} list under that wording and unit: {_some(absent)}")
    if plist and lists and plist not in lists and any(i.get("price_source") == "price_list" for _, i in lines):
        look.append(f"price list {plist} isn't loaded here" + (f", so prices were only compared roughly with {same}" if same else ", so list prices weren't checked"))
    if not plist and lists and any(i.get("price_source") != "xactimate" for _, i in lines):
        look.append("price_list is blank (e.g. CODE8X_OCT26), so prices and labor minimums weren't checked against a list")
    if blank := [i["description"][:70] for _, i in lines if not i.get("price_source")]:
        look.append(f"{len(blank)} lines don't say where their price came from (price_source): {_some(blank, 3)}")
    odd = [str(i.get("price_source")) for _, i in lines if i.get("price_source") and i["price_source"] not in SOURCES]
    if odd:
        look.append(f"unknown price_source {_some(map(repr, odd))}: use price_list, price_book, estimated, itel or xactimate")
    return wrong, look


# ---------------------------------------------------------------- quantities and rooms

WHOLE = re.compile(r"general conditions|debris|\bsetup\b|dust control|labor minimum|whole (job|house)|exterior|general|stair|misc", re.I)
FLOORISH = re.compile(r"^(r&r |remove |install )?(.*(flooring|floor covering|laminate|vinyl plank|carpet|underlayment|floor prep|final cleaning|vapor barrier|floor protection))", re.I)
RUNS = re.compile(r"stud|lumber|wire|wiring|pipe|piping|duct|conduit|plate|track|furring|joist|rafter|cable|gutter|fenc", re.I)
MORE = re.compile(r"includ|also|continu|closet|adjoin|\bhall|waste|stair|both|\ball |coat|x 1\.|\bsides?\b|total|shared|layer|plus|\+|ceil", re.I)


def _own_room(d, s) -> bool:
    """Should this section have its own measurements and its own place on the plan? Not whole-job lines, and not an option
    for part of a room that is already measured ("Kitchen - Two More Walls")."""
    if not s.get("items") or WHOLE.search(s["name"]):
        return False
    low = lambda x: str(x).strip().lower()
    rooms = {low(r["name"]) for r in d.get("rooms") or []}
    return not (s.get("option") and low(s["name"]) not in rooms and any(re.match(re.escape(r) + r"\b", low(s["name"])) for r in rooms if r))


def quantities(d, lines):
    wrong, look = [], []
    rooms = {r["name"].strip().lower(): r for r in d.get("rooms") or []}
    big = []
    sizes = ("floor_sf", "wall_sf", "ceiling_sf", "floor_perimeter_lf", "ceiling_perimeter_lf")
    house = {k: sum(_num(r.get(k)) or 0 for r in rooms.values()) for k in sizes} if rooms else None
    for room, i in lines:
        n = room.strip().lower()
        r = rooms.get(n) or house
        q, unit = _num(i["quantity"]) or 0, str(i.get("unit") or "").upper()
        if not r:
            continue
        sure = n in rooms                   # else the measured rooms together, which may not be the whole job: never WRONG on that alone
        g = lambda k: _num(r.get(k)) or 0
        floor, walls = g("floor_sf"), g("wall_sf")
        around = max(g("floor_perimeter_lf"), g("ceiling_perimeter_lf"))
        sf = q * 9 if unit == "SY" else q
        what = f"{room}, {i['description'][:70]}: {q:,g} {unit}"
        say = look if i.get("checked") or i.get("price_source") == "xactimate" or not sure else wrong
        if unit in ("SF", "SY") and floor and walls:
            every = floor + walls + (g("ceiling_sf") or floor)
            if sf > every * 3:
                say.append(f"{what}, but every surface in {'the room' if sure else 'all the measured rooms'} together is {every:,.0f} SF")
            elif sure and not MORE.search(str(i.get("note") or "")) and (sf > every * 1.25 or (FLOORISH.search(i["description"]) and sf > floor * 1.4 + 15)):
                big.append(f"{what} (floor {floor:,.0f} SF, walls {walls:,.0f} SF)")
        elif unit == "LF" and around and not RUNS.search(i["description"]):
            if q > around * 8 and q > 100:
                say.append(f"{what}, but {'the room is' if sure else 'all the measured rooms together are'} only {around:,.0f} LF around")
            elif sure and q > around * 2.2 + 10 and not MORE.search(str(i.get("note") or "")):
                big.append(f"{what} (the room is {around:,.0f} LF around)")
    if big:
        look.append(f"more than the room's size, with no note saying why: {_some(big, 5)}")
    if rooms:
        names = OrderedDict((s["name"], 1) for s in d["sections"] if _own_room(d, s))
        lost = [n for n in names if n.strip().lower() not in rooms]
        if lost:
            used = {n.strip().lower() for n in names}
            spare = [r["name"] for k, r in rooms.items() if k not in used]
            look.append(f"no measurements print for {_some(map(repr, lost))}: the name matches no room"
                        + (f". Measured rooms not used: {_some(map(repr, spare))}" if spare else ""))
    return wrong, look


# ---------------------------------------------------------------- pictures

def find_image(path, folder) -> Path | None:
    """The picture where the estimate says it is, or the same file name beside estimate.json or in its sketch / photos
    folders (an estimate written in another session keeps that session's paths)."""
    if not path:
        return None
    folder = Path(folder or ".")
    p = Path(str(path))
    name = re.split(r"[\\/]", str(path))[-1]
    for f in (p, folder / p, folder / name, folder / "sketch" / name, folder / "photos" / name):
        try:
            if f.is_file() and _opens(f):
                return f
        except OSError:
            pass
    return None


@lru_cache(maxsize=None)
def _opens(f: Path) -> bool:
    """A web page saved as .jpg (a blocked store site) is not a picture."""
    from PIL import Image
    try:
        with Image.open(f) as im:
            im.load()
        return True
    except Exception:
        return False


def pictures(d, folder):
    look = []
    gone = [str(s.get("image")) for s in d.get("sketches") or [] if s.get("image") and not find_image(s["image"], folder)]
    if gone:
        look.append(f"floor plan picture not found (or not a picture), so it is left out of the PDFs: {_some(gone)}")
    gone = [str(s.get("picture") or s.get("image")) for s in d.get("selections") or []
            if (s.get("picture") or s.get("image")) and not find_image(s.get("picture") or s.get("image"), folder)]
    if gone:
        look.append(f"selection picture not found (or not a picture), so it is left out: {_some(gone)}")
    for s in d.get("sketches") or []:
        if s.get("rooms"):
            have = {k.strip().lower() for k in s["rooms"]}
            level = str(s.get("title") or "").strip().lower()
            miss = [x["name"] for x in d["sections"] if _own_room(d, x) and x["name"].strip().lower() not in have
                    and (len(d["sketches"]) == 1 or str(x.get("area") or d.get("level") or "").strip().lower() == level)]
            if miss:
                look.append(f"no place on the {s.get('title') or 'floor'} plan (sketches[].rooms), so not shaded: {_some(miss)}")
    return look


# ---------------------------------------------------------------- wording

NEVER = [(re.compile(r"amounts? includes? overhead", re.I), "the overhead and profit note is never printed"),
         (re.compile(r"verify before sending|price estimated|not in forefront.s price history", re.I), "a note to ourselves"),
         (re.compile(r"\bmark-?up\b", re.I), "never mention markup")]
SELF = re.compile(r"\b(TODO|TBD|FIXME|ask hunter|per hunter|hunter (said|says|to|wants)|confirm with hunter|placeholder|double.check|not sure)\b", re.I)
OPTION = re.compile(r"\boptional\b|unless accepted|if (you )?(accepted|choose it)|only included if", re.I)
MAYBE_OPTION = re.compile(r"if (chosen|elected)|not included in the (total|base)|priced separately", re.I)     # also said of other people's work


def texts(d):
    """(where, text) for everything that prints in a customer or adjuster document."""
    yield "intro", d.get("intro")
    for t in d.get("trades") or []:
        for b in t.get("bullets") or []:
            yield f"{t['trade']} bullets", b
        yield f"{t['trade']} note", t.get("note")
    for s in d.get("scopes") or []:
        yield "scopes", s.get("description")
    for s in d.get("selections") or []:
        yield "selections", s.get("title")
        yield "selections", s.get("caption")
        for f in s.get("fields") or []:
            yield "selections", " ".join(map(str, f if isinstance(f, (list, tuple)) else f.values()))
    for x in d.get("owner_supplied") or []:
        yield "owner_supplied", x
    for s in d["sections"]:
        for i in s.get("items") or []:
            yield s["name"], i["description"]
            yield s["name"], i.get("our_description")
            yield s["name"], i.get("note")


def _hits(rx, pairs, skip=None):
    out = []
    for where, t in pairs:
        m = rx.search(str(t or ""))
        if m and not (skip and skip.search(str(t))):
            a = max(0, m.start() - 25)
            out.append(f"{where}: \"{'...' if a else ''}{str(t)[a:m.end() + 25].strip()}{'...' if m.end() + 25 < len(str(t)) else ''}\"")
    return out


def wording(raw, d):
    wrong, look = [], []
    for rx, why in NEVER:
        if h := _hits(rx, texts(d)):
            wrong.append(f"{why}: {_some(h)}")
    if h := _hits(SELF, texts(d)):
        look.append(f"reads like a note to ourselves, and it prints: {_some(h)}")
    options = [s for s in d["sections"] if s.get("option")]
    skip = re.compile(r"declined|turned down|not taken", re.I)
    if raw.get("accepted_options") is not None:
        if h := _hits(OPTION, texts(d), skip):
            wrong.append(f"the options are settled (accepted_options), but this still reads as optional: {_some(h)}")
        if h := _hits(MAYBE_OPTION, texts(d), skip):
            look.append(f"the options are settled: is this left over from one? {_some(h)}")
    elif not options:
        if h := _hits(OPTION, texts(d), skip):
            look.append(f"there are no options in this estimate, but this reads as optional: {_some(h)}")
    if raw.get("claim_number") and "mold" not in str(raw.get("type_of_estimate") or "").lower():
        if h := _hits(re.compile(r"\b(mold|mould|moldy)\b(?! remediation)", re.I), texts(d)):
            look.append(f"\"mold\" is left out of documents to adjusters (say what is wet or damaged; tell Hunter if mold really is the "
                        f"work): {_some(h)}")
    if raw.get("payment_schedule") is False:
        if h := _hits(re.compile(r"\bdeposit\b|\b(50|40|10) ?%[^.]*\b(start|complet|due)", re.I), texts(d), re.compile(r"no deposit", re.I)):
            look.append(f"payment_schedule is false, but this still talks about a deposit or payments: {_some(h)}")
    if raw.get("claim_number") and not raw.get("carrier"):
        look.append("there is a claim number and no \"carrier\": put the insurance company's name there, it prints on the Itemized Estimate")
    if ATTN.search(str(raw["customer"])):
        look.append("the customer has an \"Attn\" line: a company customer goes by the company's name alone")
    return wrong, look


# ---------------------------------------------------------------- scope rules

GONE = re.compile(r"stor|on.?site|garage|basement|living|already|pull|remov|mitigat|detach|sitting|set aside|taken|off |out |saved|disconnect|loose|unhook|moved|currently|left|\bin the\b|reus|existing", re.I)
NOT_THE_CUT = re.compile(r"ceiling|soffit|slope|greenboard|water ?rock|by the sf|full.height|opening|patch|partition|fireplace|crack|surround|upper", re.I)


def scope(d, lines):
    look = []
    rooms = OrderedDict()
    for room, i in lines:
        rooms.setdefault(room, []).append(i)
    if not ORG.search(d["customer"]):
        if any(re.search(r"supervision|project management", i["description"], re.I) for _, i in lines):
            look.append("supervision hours on a residential job: Forefront leaves them off, whatever its size")
    if any(re.search(r"electrician.*hour", i["description"], re.I) for _, i in lines):
        look.append("electrician hours: write the devices in each room instead (outlet or switch - detach & reset, light fixture...)")
    bare = [f"{room}: {i['description']}" for room, i in lines if re.search(r"- reset\b", i["description"], re.I)
            and i.get("price_source") != "xactimate" and not GONE.search(str(i.get("note") or ""))]
    if bare:
        look.append(f"reset lines whose note doesn't say where the item is now (photo or walk): if it's gone or broken, price it new: {_some(bare)}")
    joints, caulks, pads, tack = [], [], [], []
    words = " ".join(str(t or "") for _, t in texts(d))
    attached = re.search(r"(attached|pre-?attached|built-in) (foam |cork |rubber |ixpe |eva )?(pad|underlay)|(pad|underlayment|foam|cork)[- ]?(is |already |pre-?)*attached|"
                         r"(foam pad|pad|cork) on the back", words, re.I) and not re.search(r"no attached (pad|underlay)|without (an )?attached", words, re.I)
    for room, items in rooms.items():
        has = lambda rx: [i for i in items if re.search(rx, i["description"], re.I)]
        cuts, sheets = has(r"drywall per lf"), has(r"(drywall|water rock|greenboard).*hung")
        joints += [f"{room} ({i['quantity']:g} LF)" if isinstance(i["quantity"], (int, float)) else room for i in has(r"^tape joint for new")
                   if cuts and not sheets and not NOT_THE_CUT.search(str(i.get("note") or ""))]
        painted = has(r"paint(ing)? .*baseboard|paint baseboard")
        caulks += [room for i in has(r"^caulking - (acrylic|latex)") if painted
                   and not re.search(r"tub|vanity|shower|window|counter|sink|casing|crown", str(i.get("note") or ""), re.I)]
        plank = has(r"vinyl plank|laminate|floating")
        if attached and plank and not has(r"^(r&r |install )?carpet\b(?! pad)"):
            pads += [f"{room}: {i['description']}" for i in has(r"^(r&r )?underlayment - (rubber|foam|cork)|^(r&r )?carpet pad")]
        if has(r"^(r&r |install )?carpet( - (high|premium|standard|economy|per specs)| tile)?\b(?! pad)(?!.*(transition|relay|detach))"):
            tack += [room for i in has(r"^(r&r )?tackless") if not re.search(r"relaid|relay|exist", str(i.get("note") or ""), re.I)]
    if joints:
        look.append(f"tape joint where the only new drywall is the per-LF flood cut, which already includes tying in to the old board: {_some(joints)}")
    if caulks:
        look.append(f"separate caulking next to a paint-baseboard line, which already includes it: {_some(caulks)}")
    if pads:
        look.append(f"pad or underlayment under plank described as having its own pad (a second one can void the warranty; on concrete use a vapor barrier): {_some(pads)}")
    if tack:
        look.append(f"tackless strip next to new carpet, which already includes it: {_some(tack)}")
    return look


def minimums(d, plist):
    from labor_minimums import converted, work_out
    if converted(d) or not pl._read(pl.LIST):
        return []
    look = []
    rows = work_out({**d, "accepted_options": None, "owner_doing": None}, plist)      # d is already the package picked
    say = lambda r: r["trade"] + (f" (option {r['option']!r})" if r["option"] else "")
    add = [f"{say(r)} is short by ${r['short']:,.2f}" for r in rows if r["status"] == "add"]
    add += [f"{say(r)} is short by at least ${r['minimum'] - r['labor_high']:,.2f}" for r in rows if r["status"] == "short"]
    if add:
        look.append(f"under the labor minimum with no labor minimum line: {_some(add, 12)}. Run labor_minimums.py for the lines to add")
    if none := [say(r) for r in rows if r["status"] == "has one" and r["idle"]]:
        look.append(f"labor minimum with no work of that trade on the estimate: {_some(none, 12)}")
    if twice := [say(r) for r in rows if r["status"] == "has one" and r["lines"] > 1 and not d.get("units")]:
        look.append(f"more than one labor minimum line for a trade (one per trade is enough): {_some(twice, 12)}")
    if dont := [say(r) for r in rows if r["status"] == "unknown"]:
        look.append(f"labor minimum not on the estimate and can't be worked out from what's on file, check by hand: {_some(dont, 12)}")
    off = [f"{say(r)} is ${r['line_total']:,.2f}, the math gives ${r['short']:,.2f}" for r in rows
           if r["status"] == "has one" and r["short"] is not None and not r["idle"] and abs(r["short"] - r["line_total"]) > max(2, r["minimum"] * 0.05)]
    if off:
        look.append(f"labor minimum lines that don't match the labor on the estimate: {_some(off, 12)}")
    return look


def check(raw: dict, folder=None) -> tuple[list[str], list[str]]:
    """(wrong, look). With a wrong shape only that is reported: nothing else can be read."""
    if bad := shape(raw):
        return bad, []
    from render import Job, apply_choice, money
    try:
        d = apply_choice(raw)
    except SystemExit as e:
        return [str(e)], []
    lines = [(s["name"], i) for s in d["sections"] for i in s.get("items") or []]
    plist = str(raw.get("price_list") or "").strip().upper()
    wrong, look = [], []
    for w, k in (prices(d, lines, plist), quantities(d, lines), wording(raw, d)):
        wrong += w
        look += k
    if not str(raw.get("address") or "").strip():
        look.append("address is blank, and it prints on every document")
    look += pictures(d, folder) + scope(d, lines) + minimums(d, plist)
    if not raw.get("claim_number") and lines:
        job = Job(raw, json.loads((pl.REF.parent / "assets" / "company.json").read_text(encoding="utf-8")))
        total = sum(s["total"] for s in job.scopes())
        if 0 < total < 1000:
            look.append(f"the total is {money(total)}: Forefront's minimum for an out-of-pocket job is $1,000")
    return wrong, look


def load(path: Path) -> dict:
    """estimate.json, or a plain message when it isn't there or can't be read."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        print(f"WRONG: {path.name} can't be read: {e}", file=sys.stderr)
        raise SystemExit(1) from None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("estimate", type=Path)
    a = p.parse_args(argv)
    try:
        raw = json.loads(a.estimate.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        print(f"WRONG: {a.estimate.name} can't be read: {e}")
        return 1
    wrong, look = check(raw, a.estimate.resolve().parent)
    for w in wrong:
        print("WRONG: " + w)
    for k in look:
        print("LOOK: " + k)
    if not wrong and not look:
        print("Nothing wrong found.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
