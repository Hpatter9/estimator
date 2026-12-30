#!/usr/bin/env python3
"""Compare our estimate with the carrier's, room by room, and list what is worth asking for. No AI, no guessing.

    python compare_estimates.py ours.json theirs.pdf
    python compare_estimates.py ours.pdf theirs.json --rooms aliases.json --out compare.json

Either side can be a PDF (read with read_xactimate.py) or the JSON it saves; ours can be estimate.json.
aliases.json is for rooms with different names: {"Primary Bath": "Master Bathroom", "Hall": ["Hallway", "Hall Closet"]}
(our name first). Rooms that couldn't be matched are listed at the top; add them and run it again.

The lists it prints, and saves with --out:
    missing_from_theirs   on ours, not on theirs
    removed_not_put_back  they pay to remove it (or to reset things onto it) and never pay to put it back
    short                 they have it, with less quantity
    priced_low            the same item at a lower price than ours
    covered_differently   the same work under another item, with both amounts (paint coats above all)
    own_prices            their own estimate disagrees with itself: price, or a step some rooms have and others don't
    theirs_higher         more than ours, or not on ours at all: ours may be the one that's wrong
    ours_to_check         gaps inside our own estimate
    price_month           differences that come only from another month's price list: one number, don't argue it
    op                    their overhead and profit, and the lines without it
    not_reconstruction    mitigation, contents and abatement money, left out of the comparison (theirs; ours is not_reconstruction_ours)

It compares words and numbers only. Every line is still a question to check against photos, notes and the homeowner.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path

import price_lookup as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))

WHOLE = "Whole job"

# ---------------------------------------------------------------- what a line is

# (kind, words). First match wins, so the particular ones come before the general ones.
KINDS = [(k, re.compile(p)) for k, p in [
    ("final cleaning", r"final clean"),
    ("supervision", r"supervision|project management"),
    ("contents", r"\bcontents?\b.*(move|manipulation)|content manipulation|block and pad furniture"),
    ("protect contents", r"protect contents"),
    ("floor protection", r"floor protection|mask the floor"),
    ("dust containment", r"dust contain|containment barrier"),
    ("debris haul", r"haul debris|dumpster|dump truck|trucking & hauling|debris removal"),
    ("mask and prep for paint", r"mask (and|&) prep for paint"),
    ("mask wall", r"mask wall"),
    ("mask for drywall", r"mask per square foot|mask (and|&) prep for drywall"),
    ("mask light fixture", r"mask and cover"),
    ("odor seal", r"seal underlayment"),
    ("paint cabinets", r"(paint|seal|stain).*cabinet"),
    ("paint baseboard", r"(paint|seal|stain).*(baseboard|base molding)"),
    ("paint casing", r"(paint|seal|stain).*(casing|trim & jamb)"),
    ("paint door opening", r"(paint|seal|stain).*(door or window|door/window)"),
    ("paint doors", r"(paint|seal|stain).*door"),
    ("paint other trim", r"(paint|seal|stain).*(crown|chair rail|stringer|shelv|paneling|stair)"),
    ("paint walls and ceiling", r"(paint|seal|prime).*(walls and ceiling|walls & ceiling|more than the ceiling)"),
    ("paint ceiling", r"(paint|seal|prime).*ceiling"),
    ("paint walls", r"(paint|seal|prime).*(wall|surface area|floor perimeter|drywall)"),
    ("tape joint", r"tape joint"),
    ("texture", r"^texture|texture drywall|(?<!ready for )texture$"),
    ("cement board", r"cement board|backer ?board"),
    ("furnace", r"furnace"), ("evaporator coil", r"evaporat|\bac coil"), ("ductwork", r"duct ?work|clean duct"),
    ("drywall patch", r"drywall patch"),
    ("drywall", r"drywall|greenboard|water rock|sheetrock"),
    ("insulation", r"insulation"),
    ("vapor barrier", r"vapor barrier"),
    ("toe kick", r"toe ?kick"),
    ("cove base", r"cove base"),
    ("baseboard heat", r"baseboard heat"),
    ("baseboard", r"baseboard|base molding"),
    ("casing", r"casing"),
    ("tub or shower faucet", r"(tub|shower).*faucet"),
    ("faucet", r"faucet"),
    ("supply line", r"supply line"),
    ("shutoff valve", r"angle stop|stop valve"),
    ("p-trap", r"p-trap"),
    ("disposal", r"disposal|disposer"),
    ("dishwasher", r"dishwasher"),
    ("sink", r"\bsink\b"),
    ("toilet accessory", r"toilet paper"),
    ("toilet flange", r"toilet flange|wax ring"),
    ("toilet", r"toilet"),
    ("backsplash", r"backsplash|mosaic"),
    ("countertop deck", r"subdeck"),
    ("vanity", r"vanity"),
    ("countertop", r"countertop"),
    ("wall cabinets", r"cabinet.*upper"),
    ("base cabinets", r"cabinet.*lower"),
    ("full height cabinets", r"cabinet.*full"),
    ("shower pan", r"shower (pan|base)"),
    ("shower surround", r"tile shower|shower unit|tub surround"),
    ("shower door", r"shower door"),
    ("carpet stairs", r"step charge"),
    ("carpet pad", r"carpet pad|\bpad\b.*carpet"),
    ("transition strip", r"transition strip|t- ?molding|reducer strip"),
    ("tackless strip", r"tackless"),
    ("clean carpet", r"clean.*carpet"),
    ("carpet", r"carpet"),
    ("tile trim", r"tile.*metal trim"),
    ("tile membrane", r"uncoupling|waterproof membrane"),
    ("mortar bed", r"mortar bed"),
    ("grout sealer", r"grout sealer"),
    ("clean floor", r"clean floor"),
    ("tile", r"tile floor|ceramic|porcelain|\btile\b"),
    ("floor prep", r"floor prep"),
    ("stair nosing", r"stair nosing"),
    ("sand and finish floor", r"sand, stain|floor sanding"),
    ("vinyl floor", r"vinyl plank|vinyl floor|\bvinyl\b.*(plank|sheet)|\blvp\b"),
    ("laminate floor", r"laminate.*floor|snaplock"),
    ("wood floor", r"wood floor|oak floor|hardwood"),
    ("subfloor", r"subfloor|underlayment"),
    ("outlet cover", r"(outlet|switch) cover|cover plate"),
    ("outlet or switch", r"outlet|switch"),
    ("recessed light", r"recessed light"),
    ("light fixture", r"light fixture"),
    ("register", r"register"),
    ("refrigerator", r"refrigerator"),
    ("range", r"\brange\b(?!.*microwave)(?<!over range)|\bstove\b"),
    ("microwave", r"microwave"),
    ("washer", r"washer|washing machine"),
    ("dryer", r"dryer"),
    ("water heater", r"water heater"),
    ("mirror", r"mirror(?!ed)"),
    ("door hardware", r"door knob|door lock|door track"),
    ("bifold door", r"bifold"),
    ("bypass door", r"bypass"),
    ("interior door", r"interior door"),
    ("shelving", r"shelving"),
]]
PAINT = re.compile(r"^paint ")
MASKING = {"mask wall", "mask and prep for paint"}
SURFACES = {"paint walls", "paint ceiling", "paint walls and ceiling"}
FLOORS = {"tile", "vinyl floor", "laminate floor", "wood floor", "carpet"}
# Removed for good, or the removal is the whole job.
BACK = FLOORS | {"tile membrane", "cement board", "carpet pad", "baseboard", "cove base", "base cabinets", "wall cabinets",
                 "full height cabinets", "countertop", "backsplash", "drywall", "insulation", "toilet", "vanity", "casing",
                 "subfloor", "toe kick", "supply line", "shutoff valve", "shower pan", "shower surround"}
SWAPS = [FLOORS, {"baseboard", "cove base"}, {"vanity", "base cabinets"}]
NOT_RECON = [("mitigation", re.compile(r"mitigation|water extract|remediation|dehumidif|air mover|air scrub|drying|\bdry ?out|"
                                       r"equipment (setup|decon)|monitoring|emergency service|anti-?microbial|wet carpet|"
                                       r"bag for disposal|negative air|moisture (meter|check|test|map|content|reading|inspect|monitor)|\bcat(egory)? ?[23]\b", re.I)),
             ("contents", re.compile(r"pack ?-?out|storage vault|contents? (inventory|storage)|pack and move", re.I)),
             ("abatement", re.compile(r"abatement|asbestos|lead (test|paint removal)", re.I))]
# "Fill holes - drying - drywall" puts the wall back: it is the repair, whatever made the hole.
PUTS_BACK = re.compile(r"^(r&r )?(fill|patch|repair|replace|tape|texture|paint|seal)\b(?!.*(mitigation|anti-?microbial|equipment))", re.I)
# What carriers usually answer, so the reason is ready or the line is left out. A warning, not a rule.
PUSHBACK = {
    "final cleaning": "often refused as not owed: say what the repair leaves behind in this room",
    "supervision": "usually expected to be in overhead and profit",
    "p-trap": "often called part of the sink line",
    "supply line": "often called part of the faucet or toilet line; install only if the old one is already gone",
    "shutoff valve": "install only if mitigation already took the old one out",
    "floor protection": "refused where the floor itself goes in last",
    "tape joint": "already in the \"drywall per LF\" item; only ask for it with drywall by the SF",
    "casing": "included in a pre-hung door unit",
    "door hardware": "included in a bifold door set",
    "tackless strip": "included in the carpet line",
    "floor prep": "\"heavy\" needs a photo of the uneven floor",
    "clean floor": "called a repeat when final cleaning is paid",
    "tile trim": "called an upgrade unless a photo shows it was there",
    "insulation": "needs a photo of insulation in that wall, or mitigation's tear-out line",
    "tile membrane": "needs proof it was there, or the tile standard that calls for it",
    "shower surround": "needs a before photo: tile, or a panel or liner",
}
GRADE = re.compile(r"\s*-?\s*\b(standard|high|average|premium|economy) grade\b", re.I)


def norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9/\"'&() ]+", " ", s.lower()).split())


def split_action(desc: str) -> tuple[frozenset, str]:
    """({"remove", "install", "reset"}, the item itself)."""
    d = desc.strip().rstrip("*").strip()
    for pat, does in [
            (r"^R&R;?\s+", {"remove", "install"}), (r"^(Detach (&|and) Reset|Rem/Reset)\s*-?\s*", {"reset"}),
            (r"\s*-\s*(Detach|Remove) (&|and) reset\b", {"reset"}), (r"\s*-\s*Reset\b", {"reset"}), (r"^Reset\s+", {"reset"}),
            (r"\s*-\s*Detach\b", {"detach"}), (r"^(Remove|Tear ?out|Demo(lish)?)\s*-?\s+", {"remove"}),
            (r"^(Install|Replace)\s*-?\s+", {"install"})]:
        if re.search(pat, d, re.I):
            return frozenset(does), re.sub(pat, "", d, count=1, flags=re.I).strip()
    return frozenset({"install"}), d


def coats(desc: str) -> int:
    """Paint coats on the line, not counting primer; 0 when it doesn't say."""
    words = {"one": 1, "two": 2, "three": 3, "1": 1, "2": 2, "3": 3}
    m = re.search(r"paint\s*\((\d) coats?\)", desc, re.I) or re.search(r"\b(one|two|three|\d) coats?\b(?!\))", desc, re.I)
    return words.get(m[1].lower(), 0) if m else 0


def kind_of(item: str) -> str:
    d = re.sub(r"\s*-?\s*estimate provided by.*", "", item.lower())
    if "labor minimum" in d or "minimum charge" in d:
        return "labor minimum: " + re.sub(r"\W*(labor )?minimum.*", "", d).strip(" -")
    for kind, pat in KINDS:
        if pat.search(d):
            return kind
    return norm(GRADE.sub("", item))


# ---------------------------------------------------------------- reading the two sides

def r2(x: float) -> float:
    from decimal import ROUND_HALF_UP, Decimal
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def money(v: float) -> str:
    return f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}"


def qty(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def load(path: Path) -> dict:
    if path.suffix.lower() != ".pdf":
        d = json.loads(path.read_text(encoding="utf-8"))
        bad = d.get("problem") or (d["check"] if d.get("check") not in (None, "all room totals match") else "")
        if bad:
            raise SystemExit(f"{path.name}: read_xactimate.py couldn't make this one tie, so it can't be compared: {bad}")
        if not any(s.get("items") for s in d.get("sections") or []):
            raise SystemExit(f"{path.name} has no lines in it, so there is nothing to compare.")
        return d
    from read_xactimate import parse_xactimate, to_json
    r = parse_xactimate(path)
    if problem := r.problem():
        raise SystemExit(f"{path.name}: {problem}")
    for note in r.notes:
        print(f"! {path.name}: {note}")
    return to_json(r)


def whole_job(name: str, d: dict) -> bool:
    n = norm(name)
    return (n in {norm(str(d.get(k) or "-")) for k in ("estimate_number", "claim_number")}
            or bool(re.search(r"general (conditions?|items?)|labor minimum|debris removal|^mitigation$|^sketch ?\d*$|^source\b|"
                              r"^(main|upper|lower|ground|\d\w\w|first|second|third) (level|floor)$|_|^\d\d \d", n)))


def lines_of(d: dict) -> list[dict]:
    """Every base line with what it is, its room and its money."""
    pct = float(d.get("overhead_pct") or 0) + float(d.get("profit_pct") or 0)
    out = []
    n = 0
    units: dict = defaultdict(set)      # one bid split by unit: "Bathroom" in Unit 1 isn't "Bathroom" in Unit 2
    for s in d.get("sections", []) if d.get("units") else []:
        units[norm(s["name"])].add(s.get("option") or "")
    for s in d.get("sections", []):
        name = f"{s['option']} - {s['name']}" if s.get("option") and len(units[norm(s["name"])]) > 1 else s["name"]
        if s.get("option") and not d.get("units"):
            continue
        for i in s.get("items", []):
            n += 1
            q, p = float(i.get("quantity") or 0), float(i.get("unit_price") or 0)
            ext, was = r2(q * p), i.get("printed") or {}
            tax = r2(float(i.get("tax") or 0) or ext * float(d.get("tax_pct") or 0) / 100)
            op = i.get("op") if i.get("op") is not None else was.get("op")
            if op is None:
                op = r2(ext * pct / 100)
            total = float(i["rcv"]) if i.get("rcv") is not None else r2(ext + tax + op)
            does, item = split_action(i["description"])
            words = f"{s['name']} {i['description']} {i.get('group') or ''}" + (f" {i.get('note')}" if "*" in i["description"] else "")
            out.append({"line": i.get("line_no") or n, "room": WHOLE if whole_job(s["name"], d) else name,
                        "description": i["description"], "item": item, "kind": kind_of(item), "does": does, "quantity": q,
                        "unit": str(i.get("unit") or "").upper(), "unit_price": p, "tax": tax, "op": float(op), "total": total,
                        "note": i.get("note") or "", "coats": coats(i["description"]),
                        "per_estimate": "PER ESTIMATE" in (i.get("note") or ""), "ext": ext,
                        "unpaid": q > 0 and not total,
                        "other": "" if PUTS_BACK.search(i["description"]) else next((k for k, pat in NOT_RECON if pat.search(words)), "")})
    return out


def match_rooms(ours: list[str], theirs: list[str], aliases: dict) -> tuple[dict, list, list]:
    """{their room: our room}, ours with no match, theirs with no match."""
    def key(s):
        return re.sub(r"\bbed room\b", "bedroom", re.sub(r"\b(the|area)\b", "", norm(s))).replace("primary", "master").strip()

    def words(s):
        return {re.sub(r"(?<=bath)room$|way$|s$", "", w) for w in re.split(r"[\s/&]+", key(s)) if w and w != "room"}

    def nouns(s):       # what kind of room it is: "Hall Bathroom" is a bath and "Bedroom Closet" a closet
        parts = [[w for w in re.split(r"\s+", p) if w and w != "room" and not re.search(r"\d", w)] for p in re.split(r"[/&]| and ", key(s))]
        return {re.sub(r"(?<=bath)room$|way$|s$", "", p[-1]) for p in parts if p}

    given = {}
    for a, b in aliases.items():
        for x in ([b] if isinstance(b, str) else b):
            given[norm(x)] = next((o for o in ours if norm(o) == norm(a)), a)
    out = {}
    for t in theirs:
        if norm(t) in given:
            out[t] = given[norm(t)]
        elif same := [o for o in ours if key(o) == key(t)]:
            out[t] = same[0]
    left = [o for o in ours if o not in out.values()]
    scored = sorted(((len(words(o) & words(t)) / len(words(o) | words(t)), o, t) for o in left for t in theirs
                     if t not in out and nouns(o) & nouns(t)
                     and {w for w in words(o) if w.isdigit()} == {w for w in words(t) if w.isdigit()}), reverse=True)
    for score, o, t in scored:
        ties = [x for x in scored if x[0] == score and (x[1] == o) != (x[2] == t)]
        if score >= 0.5 and t not in out and o not in out.values() and not ties:
            out[t] = o
    return out, [o for o in ours if o not in out.values()], [t for t in theirs if t not in out]


# ---------------------------------------------------------------- the comparison

def group(lines: list[dict]) -> "OrderedDict[tuple, dict]":
    """One entry per room and item, with the same item on several lines added up."""
    out: OrderedDict = OrderedDict()
    for l in lines:
        g = out.setdefault((l["room"], l["kind"], l["does"], norm(l["item"]), l["unit"]), {**l, "lines": [], "quantity": 0.0, "tax": 0.0, "op": 0.0, "total": 0.0, "ext": 0.0,
                                                                                                   "prices": set()})
        g["lines"].append(l["line"])
        g["prices"].add(l["unit_price"])
        for k in ("quantity", "tax", "op", "total", "ext"):
            g[k] = round(g[k] + l[k], 2)
        g["unpaid"] = not g["total"] and g["quantity"] > 0
        if len(g["prices"]) > 1 and g["quantity"]:      # the same item at two prices: the average is what it comes to
            g["unit_price"] = round(g["ext"] / g["quantity"], 4)
    return out


def entry(g: dict, **more) -> dict:
    """A line the way supplement.json wants it."""
    return {"room": g["room"], "description": g["description"], "quantity": g["quantity"], "unit": g["unit"],
            "unit_price": g["unit_price"], "tax": g["tax"], "total": g["total"], "lines": g["lines"], **more}


def compare(a: dict, b: dict, aliases: dict | None = None) -> dict:
    ours, theirs = lines_of(a), lines_of(b)
    names = lambda ls: list(dict.fromkeys(l["room"] for l in ls if l["room"] != WHOLE and not l["other"]))
    rooms, ours_only, theirs_only = match_rooms(names(ours), names(theirs), aliases or {})
    names_b = names(theirs)
    for l in theirs:
        l["their_room"], l["room"] = l["room"], rooms.get(l["room"], l["room"])

    apart = [l for l in theirs if l["other"]]
    recon_a, recon_b = [l for l in ours if not l["other"]], [l for l in theirs if not l["other"]]
    # "The walls and ceiling" on one side and only "the walls" on the other: compare the room's paint as one job.
    for room in {l["room"] for l in recon_a}:
        paint = [[l for l in ls if l["room"] == room and l["kind"] in SURFACES] for ls in (recon_a, recon_b)]
        kinds = [{l["kind"] for l in ls} for ls in paint]
        if all(kinds) and kinds[0] != kinds[1] and "paint walls and ceiling" in kinds[0] | kinds[1]:
            for l in paint[0] + paint[1]:
                l["kind"] = "paint walls and ceiling"
        # Masking the walls by the foot, or masking and prepping them to paint: one job under two names, when each side has only one of them.
        mask = [[l for l in ls if l["room"] == room and l["kind"] in MASKING] for ls in (recon_a, recon_b)]
        kinds = [{l["kind"] for l in ls} for ls in mask]
        if all(len(k) == 1 for k in kinds) and kinds[0] != kinds[1]:
            for l in mask[0] + mask[1]:
                l["kind"] = "mask wall"
    A, B = group(recon_a), group(recon_b)
    cotality = "Cotality" in str(b.get("kind") or "")
    lists = {str(d.get("price_list") or "").upper() for d in (a, b)}
    other_month = len(lists - {""}) == 2
    raise_share = (1 + pl.MONTHLY) ** min(pl.behind(a.get("price_list") or ""), pl.MOST_MONTHS) - 1
    out: dict = {k: [] for k in ("missing_from_theirs", "removed_not_put_back", "short", "priced_low", "covered_differently", "own_prices",
                                 "theirs_higher", "ours_to_check")}
    month = {"amount": 0.0, "items": 0}

    def in_room(side, room, kind):
        return [g for g in side.values() if g["room"] == room and g["kind"] == kind]

    used: set = set()        # their groups that answer one of ours
    left = {k: t["quantity"] for k, t in B.items()}     # a line for the whole house answers several of our rooms, until it runs out
    paid_rooms = {g["room"] for g in B.values()}

    is_exact = lambda g, t: (t["room"] == g["room"] and t["kind"] == g["kind"] and t["does"] & g["does"] and t["unit"] == g["unit"]
                             and norm(t["item"]) == norm(g["item"]))
    taken = {k for k, t in B.items() if any(is_exact(g, t) for g in A.values())}
    meets = lambda g, t: t["does"] & g["does"] or (t["does"] | g["does"] == {"install", "reset"})
    for g in A.values():
        if not g["total"]:
            continue
        cand = [(k, t) for k, t in B.items() if t["room"] == g["room"] and t["kind"] == g["kind"] and meets(g, t)]
        exact = [(k, t) for k, t in cand if is_exact(g, t)]
        if not exact:       # a line that answers another of ours word for word isn't the answer to this one too
            cand = [(k, t) for k, t in cand if k not in taken]
        where = ""
        if not cand:        # on a level, on the whole job, or in a room of theirs that ours doesn't have
            cand = [(k, t) for k, t in B.items() if t["kind"] == g["kind"] and meets(g, t) and k not in taken
                    and (left[k] > 0 if t["unit"] == g["unit"] else k not in used or t["room"] == WHOLE)
                    and (WHOLE in (t["room"], g["room"]) or t["room"] in theirs_only) and t["room"] != g["room"]]
            exact, where = [], ", ".join(dict.fromkeys(t["room"] for _, t in cand))
            if g["kind"].startswith("labor minimum") or (where and sum(left[k] for k, _ in cand) < g["quantity"] * 0.5):
                cand = []
        if not cand:
            out["missing_from_theirs"].append(entry(g, kind=g["kind"], pushback=PUSHBACK.get(g["kind"], "")))
            continue
        used.update(k for k, _ in cand)
        exact_only = exact or cand
        their_qty = round(sum(t["quantity"] for _, t in exact_only), 2)
        their_total = round(sum(t["total"] for _, t in exact_only), 2)
        apart_from = set()
        if exact:       # "Remove" on one line and the new one on another: each half has its own quantity
            each = {a: round(sum(t["quantity"] for _, t in exact if a in t["does"]), 2) for a in g["does"]}
            for half in each:      # ours has it on an R&R line and an install line: each answers for its share
                all_ours = sum(x["quantity"] for x in in_room(A, g["room"], g["kind"]) if is_exact(g, x) and half in x["does"])
                if all_ours > g["quantity"] > 0:
                    each[half] = round(each[half] * g["quantity"] / all_ours, 2)
            apart_from = {a for a, v in each.items() if v <= 0}
            their_qty = min((v for v in each.values() if v > 0), default=min(each.values()))
        if where:
            need, all_there = g["quantity"], their_qty
            for k, x in cand:
                if x["unit"] == g["unit"]:
                    take = min(left[k], need)
                    left[k], need = round(left[k] - take, 2), need - take
            if all(x["unit"] == g["unit"] for _, x in cand) and their_qty > g["quantity"] > 0:       # only this room's share of it
                their_qty, their_total = g["quantity"], round(their_total * g["quantity"] / their_qty, 2)
        their_lines = [n for _, t in exact_only for n in t["lines"]]
        t = exact_only[0][1]
        lines_kw = dict(their_lines=their_lines, their_quantity=their_qty, their_unit=t["unit"], their_description=t["description"], their_total=their_total)
        if any(x["per_estimate"] for _, x in exact_only):
            continue
        if all(x["unpaid"] for _, x in exact_only) or apart_from:
            said = " ".join(sorted({x["note"].split("\n")[0] for _, x in exact_only if x["note"]}))[:60]
            why = (f"their line has no money on it{f' ({said})' if said else ''}" if not apart_from else
                   "theirs doesn't have the " + " or ".join(sorted(apart_from)) + " part"
                   + (f", and only {qty(their_qty)} of {qty(g['quantity'])} {g['unit']}" if 0 < their_qty < g["quantity"] * 0.95 else ""))
            out["covered_differently"].append(entry(g, kind=g["kind"], **lines_kw, why=why, difference=round(g["total"] - their_total, 2), fewer_coats=False))
            continue
        ours_same = [x for x in in_room(A, g["room"], g["kind"]) if x["does"] == g["does"]]
        # Several of ours answered by several of theirs under other wording: compare the work as a whole, once.
        if not exact:
            ours_same = [x for x in ours_same if not any(is_exact(x, y) for y in B.values())]
            if g is not ours_same[0] and not where:
                continue
            my_qty = round(sum(x["quantity"] for x in ours_same if x["unit"] == g["unit"]), 2) if not where else g["quantity"]
            my_total = round(sum(x["total"] for x in ours_same), 2) if not where else g["total"]
            fewer = PAINT.match(g["kind"]) and g["coats"] > t["coats"] > 0
            why = ""
            if fewer:
                why = f"ours is {g['coats']} coats, theirs is {t['coats']}"
            elif where:
                why = f"theirs is under {where}" + (f", {qty(all_there)} {t['unit']} there in all" if all_there > their_qty * 1.05 else "")
            elif t["unit"] != g["unit"]:
                why = f"ours is by the {g['unit']}, theirs by the {t['unit']}"
            elif not t["does"] & g["does"]:
                why = "one of us installs it new and the other resets the old one"
            elif g["does"] - set().union(*(x["does"] for _, x in cand)):
                why = "theirs doesn't have the " + " or ".join(sorted(g["does"] - set().union(*(x["does"] for _, x in cand)))) + " part"
            row = entry(g, kind=g["kind"], **lines_kw, why=why, difference=round(my_total - their_total, 2), fewer_coats=bool(fewer))
            row["quantity"], row["total"] = my_qty, my_total
            if not where and len(ours_same) > 1:
                row["description"] = " + ".join(dict.fromkeys(x["description"] for x in ours_same))
            out["covered_differently"].append(row)
            continue
        if their_qty < g["quantity"] * 0.95:
            gap = round(g["quantity"] - their_qty, 2)
            worth = round(g["total"] * gap / g["quantity"], 2)
            if any(x["does"] != g["does"] for _, x in exact):       # they already pay for the other half
                worth = max(0.0, min(worth, round(g["total"] - their_total, 2)))
            out["short"].append(entry(g, **lines_kw, ask_quantity=gap, ask_total=worth,
                                      pushback=PUSHBACK.get(g["kind"], "")))
        elif their_qty > g["quantity"] * 1.05 and their_total - g["total"] > 5:
            out["theirs_higher"].append(entry(g, **lines_kw, why="they have more of it"))
        my_price, their_price, row = g["unit_price"], t["unit_price"], g
        if any(x["does"] != g["does"] for _, x in exact):       # R&R on one side, remove and install on two lines on the other
            mine = [x for x in in_room(A, g["room"], g["kind"]) if norm(x["item"]) == norm(g["item"]) and x["unit"] == g["unit"]]
            all_of = [x for x in B.values() if any(is_exact(y, x) for y in mine)]
            halves = [sorted(a for x in side for a in x["does"]) for side in (mine, all_of)]
            if g is not mine[0] or halves[0] != halves[1] or len(set(halves[0])) != len(halves[0]):
                continue
            my_price, their_price = (round(sum(x["unit_price"] for x in side), 4) for side in (mine, all_of))
            row = {**g, "description": f"R&R {g['item']}", "unit_price": my_price}
            lines_kw["their_lines"] = [n for x in all_of for n in x["lines"]]
        if not cotality and my_price and their_price:
            step, both = my_price - their_price, min(g["quantity"], their_qty)
            worth = round(step * both, 2)
            if abs(step) < 0.005:
                continue
            # Ours can be the same list brought up to today: higher by that raise and no more (nothing in the list's own month).
            if other_month and abs(step) <= 0.07 * their_price or 0 < step <= their_price * raise_share + (0.011 if raise_share else 0):
                month["amount"], month["items"] = round(month["amount"] + worth, 2), month["items"] + 1
            elif step > 0:
                out["priced_low"].append(entry(row, **lines_kw, their_price=their_price, ask_total=worth))
            else:
                out["theirs_higher"].append(entry(row, **lines_kw, why=f"their price is {money(their_price)}, ours {money(my_price)}"))
    for k, t in B.items():
        if k not in used and t["total"]:
            out["theirs_higher"].append({"room": t["room"], "description": t["description"], "quantity": 0, "unit": t["unit"], "unit_price": 0, "tax": 0,
                                         "total": 0, "lines": [], "their_lines": t["lines"], "their_quantity": t["quantity"], "their_unit": t["unit"],
                                         "their_description": t["description"], "their_total": t["total"], "why": "not on ours" if t["total"] > 0 else "a credit: they take this money off, and ours doesn't"})

    out["removed_not_put_back"] = not_put_back(B, apart, A, out["missing_from_theirs"] + [x for x in out["covered_differently"] if "doesn't have the" in x["why"]])
    for row in not_put_back(A, [], None, []):
        out["ours_to_check"].append(row)
    out["own_prices"] = disagreements(recon_b, B) if not cotality else steps_missing(B)
    out["own_prices"] += pad_and_carpet(B)
    out["ours_to_check"] += pad_and_carpet(A) + unmeasured(a, recon_a) + more_than_came_out(A, B)

    spent = lambda ls: round(sum(l["total"] for l in ls), 2)
    return {
        "ours": {"estimate": a.get("estimate_number") or "", "price_list": a.get("price_list") or "", "total": spent(ours), "reconstruction": spent(recon_a)},
        "theirs": {"carrier": b.get("carrier") or "", "estimate": b.get("estimate_number") or "", "price_list": b.get("price_list") or "",
                   "kind": b.get("kind") or "", "total": spent(theirs), "reconstruction": spent(recon_b)},
        "rooms": {"matched": {o: [t for t, x in rooms.items() if x == o] for o in dict.fromkeys(rooms.values())},
                  "ours_only": ours_only, "theirs_only": theirs_only},
        **out,
        "price_month": {**month, "ours": a.get("price_list") or "", "theirs": b.get("price_list") or ""},
        "op": overhead(a, b, recon_b),
        "not_reconstruction": [{"what": l["other"], "line": l["line"], "room": l["their_room"], "description": l["description"], "total": l["total"]}
                               for l in apart if l["total"]],
        "not_reconstruction_ours": [{"what": l["other"], "line": l["line"], "room": l["room"], "description": l["description"], "total": l["total"]}
                                    for l in ours if l["other"] and l["total"]],
        "warnings": markets(a, b) + names_wrong(aliases or {}, names(ours), names_b) + twice(b) + warnings(recon_a, recon_b, cotality),
    }


def not_put_back(side: dict, mitigation: list[dict], ours: dict | None, missing: list[dict]) -> list[dict]:
    out = []
    by_room: dict = defaultdict(list)
    for g in side.values():
        by_room[g["room"]].append(g)
    covers = lambda kind: next((s for s in SWAPS if kind in s), {kind})
    for room, gs in by_room.items():
        back = {g["kind"] for g in gs if g["does"] & {"install", "reset"}}
        for g in gs:
            if g["does"] == {"remove"} and g["kind"] in BACK and not back & covers(g["kind"]):
                mine = [m for m in missing if m["room"] == room and m["kind"] == g["kind"] and split_action(m["description"])[0] & {"install"}]
                out.append({"room": room, "what": g["kind"], "lines": g["lines"], "removed": f"{qty(g['quantity'])} {g['unit']}",
                            "ask": mine, "why": f"line {', '.join(map(str, g['lines']))} removes {qty(g['quantity'])} {g['unit']} of it and nothing puts it back"})
        # New tops, or a sink, disposal and dishwasher being reset, with no cabinets under them. Only when ours has the cabinets.
        for base in ("base cabinets", "vanity"):
            if ours is None or base in back:
                continue
            mine = [m for m in missing if m["room"] == room and m["kind"] == base and split_action(m["description"])[0] & {"install", "reset"}]
            on_top = [g for g in gs if g["kind"] in ("countertop", "sink", "disposal", "dishwasher", "faucet") and g["does"] & {"install", "reset"}]
            if mine and on_top:
                out.append({"room": room, "what": base, "lines": [n for g in on_top for n in g["lines"]], "removed": "", "ask": mine,
                            "why": "they pay for " + ", ".join(dict.fromkeys(g["kind"] for g in on_top)) + f" (lines {', '.join(str(n) for g in on_top for n in g['lines'])}) "
                                   f"with no {base} for them to sit on"})
    everywhere = {g["kind"] for g in side.values() if g["does"] & {"install", "reset"}}
    seen = set()
    for l in mitigation:        # torn out by mitigation, and never priced anywhere in the repair
        if l["does"] == {"remove"} and l["kind"] in BACK and not everywhere & covers(l["kind"]) and l["kind"] not in seen:
            seen.add(l["kind"])
            out.append({"room": l["their_room"], "what": l["kind"], "lines": [l["line"]], "removed": f"{qty(l['quantity'])} {l['unit']}",
                        "ask": [m for m in missing if m["kind"] == l["kind"]],
                        "why": f"mitigation line {l['line']} removed {qty(l['quantity'])} {l['unit']} of it and nothing in the repair puts it back"})
    return out


def more_than_came_out(A: dict, B: dict) -> list[dict]:
    """We put back clearly more hard floor than they took out: our size may still have the tub, vanity or cabinets in it."""
    out = []
    for g in A.values():
        if g["kind"] in ("tile", "cement board", "vinyl floor", "laminate floor", "wood floor") and "install" in g["does"] and g["unit"] == "SF":
            theirs = [t for t in B.values() if t["room"] == g["room"] and t["kind"] == g["kind"] and "remove" in t["does"] and t["unit"] == "SF"]
            took = round(sum(t["quantity"] for t in theirs), 2)
            if theirs and 0 < took < g["quantity"] * 0.85:
                out.append({"room": g["room"], "what": g["kind"], "lines": g["lines"],
                            "why": f"we put back {qty(g['quantity'])} SF and they took out {qty(took)} SF (line {', '.join(str(n) for t in theirs for n in t['lines'])}). "
                                   f"Check whether ours still has the tub, vanity or cabinets in it; if so use {qty(took)} SF"})
    return out


def disagreements(lines: list[dict], B: dict) -> list[dict]:
    by: dict = defaultdict(list)
    for l in lines:
        if l["unit_price"] and l["unit"] not in ("HR",) and "minimum" not in l["description"].lower():
            by[(l["does"], norm(l["item"]), l["unit"])].append(l)
    out = []
    for ls in by.values():
        prices = sorted({l["unit_price"] for l in ls})
        if len(prices) > 1 and prices[-1] > prices[0] * 1.02:
            low = [l for l in ls if l["unit_price"] < prices[-1] * 0.98]
            out.append({"what": ls[0]["description"], "unit": ls[0]["unit"],
                        "prices": [{"price": l["unit_price"], "line": l["line"], "room": l["room"], "quantity": l["quantity"]} for l in ls],
                        "worth": round(sum((prices[-1] - l["unit_price"]) * l["quantity"] for l in low), 2),
                        "why": "; ".join(f"{money(p)} on line {', '.join(str(l['line']) for l in ls if l['unit_price'] == p)}" for p in prices)})
    return out + steps_missing(B)


def steps_missing(B: dict) -> list[dict]:
    """A step their estimate has in some rooms with new drywall and not in others."""
    rooms: dict = defaultdict(dict)
    for g in B.values():
        if g["does"] & {"install", "reset"}:
            rooms[g["room"]].setdefault(g["kind"], []).extend(g["lines"])
    walls = {r: k for r, k in rooms.items() if "drywall" in k}
    out = []
    for step, kinds in (("texture", {"texture"}), ("paint", {"paint walls", "paint ceiling", "paint walls and ceiling"}), ("final cleaning", {"final cleaning"})):
        has = [r for r, k in walls.items() if kinds & set(k)]
        lacks = [r for r in walls if r not in has]
        if has and lacks and not (step == "final cleaning" and "final cleaning" in rooms.get(WHOLE, {})):
            out.append({"what": step, "unit": "", "prices": [], "worth": 0.0, "rooms": lacks,
                        "why": f"new drywall in {', '.join(lacks)} has no {step}; {', '.join(has)} {'has' if len(has) == 1 else 'have'} it"})
    return out


def pad_and_carpet(side: dict) -> list[dict]:
    out = []
    by: dict = defaultdict(lambda: defaultdict(list))
    for g in side.values():
        if g["kind"] in ("carpet", "carpet pad") and g["does"] & {"install"} and g["unit"] == "SF":
            by[g["room"]][g["kind"]].append(g)
    for room, k in by.items():
        c, p = (round(sum(g["quantity"] for g in k[x]), 2) for x in ("carpet", "carpet pad"))
        lines = [n for x in k.values() for g in x for n in g["lines"]]
        if p and not c:
            out.append({"room": room, "what": "carpet", "lines": lines, "why": f"{qty(p)} SF of pad with no carpet on it", "worth": 0.0, "prices": [], "unit": "SF"})
        elif c and p and c < p * 0.75:
            out.append({"room": room, "what": "carpet", "lines": lines, "why": f"{room}: carpet is {qty(c)} SF but the pad under it is {qty(p)} SF",
                        "worth": 0.0, "prices": [], "unit": "SF"})
    return out


def overhead(a: dict, b: dict, lines: list[dict]) -> dict:
    ours = float(a.get("overhead_pct") or 0) + float(a.get("profit_pct") or 0)
    paid = [l for l in lines if l["total"]]
    without = [l for l in paid if not l["op"]]
    if sum(l["per_estimate"] for l in lines) > len(lines) / 2:      # they took a whole bid: its O&P is inside it
        without = []
    theirs = float(b.get("overhead_pct") or 0) + float(b.get("profit_pct") or 0) if any(l["op"] for l in paid) else 0.0
    trades = list(dict.fromkeys(l["kind"] for l in paid if not l["kind"].startswith("labor minimum")))
    return {"ours_pct": ours, "theirs_pct": theirs, "lines_without": [l["line"] for l in without] if theirs else "all",
            "base_without": round(sum(l["total"] for l in without), 2), "worth": round(sum(l["total"] for l in without) * ours / 100, 2),
            "kinds_of_work": len(trades)}


def names_wrong(aliases: dict, ours: list[str], theirs: list[str]) -> list[str]:
    """A name in the --rooms file that is on neither estimate does nothing, or hides a room."""
    a, b = {norm(x) for x in ours}, {norm(x) for x in theirs}
    out = [f"\"{k}\" in the --rooms file isn't a room on our estimate ({', '.join(ours)}). Our name goes first." for k in aliases if norm(k) not in a]
    return out + [f"\"{x}\" in the --rooms file isn't a room on their estimate ({', '.join(theirs)})."
                  for v in aliases.values() for x in ([v] if isinstance(v, str) else v) if norm(x) not in b]


def twice(d: dict) -> list[str]:
    names = [s["name"] for s in d.get("sections", []) if s.get("items") and not s.get("option") and not whole_job(s["name"], d)]
    return [f"Their estimate has {names.count(n)} rooms called \"{n}\". They're added together here, so check their quantities room by room."
            for n in dict.fromkeys(names) if names.count(n) > 1]


def markets(a: dict, b: dict) -> list[str]:
    """COCS and CODE are different cities' price lists, not just different months."""
    city = [(re.match(r"[A-Z]{4}(?=\d)", str(d.get("price_list") or "").upper()) or [""])[0] for d in (a, b)]
    if all(city) and city[0] != city[1]:
        return [f"The price lists are for different cities ({a['price_list']} and {b['price_list']}), so most unit prices will differ. Check which is right for the address "
                "before asking about any price."]
    return []


def unmeasured(d: dict, lines: list[dict]) -> list[dict]:
    """Rooms priced by the foot with no measurement behind them, when the estimate gives the other rooms' sizes."""
    sized = {norm(r.get("name") or "") for r in d.get("rooms") or [] if any(float(r.get(k) or 0) for k in ("floor_sf", "wall_sf", "floor_perimeter_lf"))}
    if not sized or "check" in d:       # a PDF read back can miss a size the paper has
        return []
    by: dict = defaultdict(list)
    for l in lines:
        if l["room"] != WHOLE and l["unit"] in ("SF", "LF", "SY") and norm(l["room"]) not in sized:
            by[l["room"]].append(l["line"])
    return [{"room": r, "what": "size", "lines": ls, "why": f"lines {', '.join(map(str, ls))} are priced by the foot and the estimate has no measurement for this room. "
             "Measure it or ask Hunter; don't send a guessed size"} for r, ls in by.items()]


def warnings(ours: list[dict], theirs: list[dict], cotality: bool) -> list[str]:
    out = []
    per = [l for l in theirs if l["per_estimate"]]
    if per:
        out.append(f"{len(per)} of their lines are priced \"PER ESTIMATE\": a bid on another line pays for them. They're treated as covered.")
    if len(per) > len(theirs) / 2:
        out.append("They accepted a bid as one price, so there is little to compare line by line: check that the bid is ours, its newest version, and paid in full.")
    for side, ls in (("our", ours), ("their", theirs)):
        bids = [l for l in ls if re.search(r"\bbid\b|estimate provided by|per (their|the) (bid|proposal)", f"{l['description']} {l['note']}", re.I) and l["total"] > 1000]
        for l in bids:
            same = [x for x in ls if x is not l and x not in bids and x["room"] == l["room"] and x["total"] and x["kind"] == l["kind"]]
            if same:
                out.append(f"Line {l['line']} on {side} estimate is a bid for {l['description']} and lines {', '.join(str(x['line']) for x in same)} may be the "
                           "same work. Check it isn't counted twice.")
    if cotality:
        out.append("Their estimate is priced from Cotality, not Xactimate, so unit prices were not compared. Only scope and quantities were.")
    return out


# ---------------------------------------------------------------- printing

def show(c: dict) -> str:
    o, t = c["ours"], c["theirs"]
    L = [f"Ours:   {o['estimate']}  price list {o['price_list'] or '?'}  {money(o['total'])}, reconstruction {money(o['reconstruction'])}",
         f"Theirs: {t['carrier'] or 'carrier not named'} {t['estimate']}  price list {t['price_list'] or '?'}  {money(t['total'])}, reconstruction {money(t['reconstruction'])}",
         f"Reconstruction only, ours is {money(abs(round(o['reconstruction'] - t['reconstruction'], 2)))} "
         + ("more." if o["reconstruction"] >= t["reconstruction"] else "LESS than theirs. Tell Hunter before a lower number goes to anyone.")]
    L += [f"! {w}" for w in c["warnings"]]
    r = c["rooms"]
    if r["ours_only"] or r["theirs_only"]:
        L.append(f"! Rooms not matched - ours: {', '.join(r['ours_only']) or 'none'}; theirs: {', '.join(r['theirs_only']) or 'none'}. "
                 "If two are the same room, put them in a --rooms file and run this again.")
    renamed = {a: b for a, b in r["matched"].items() if [a] != list(dict.fromkeys(b))}
    if renamed:
        L.append("Rooms matched by a different name: " + "; ".join(f"{a} = {', '.join(b)}" for a, b in renamed.items()))

    def head(title, rows, why=""):
        L.append("")
        L.append(f"{title} ({len(rows)})" + (f" - {why}" if why and rows else ""))

    what = lambda x: f"{x['room']}: {x['description']}, {qty(x['quantity'])} {x['unit']}"
    nums = lambda ns: f"line {ns[0]}" if len(ns) == 1 else f"lines {', '.join(map(str, ns))}"
    head("REMOVED BUT NOT PUT BACK", c["removed_not_put_back"], "ask for these first, they need no price argument. Each ask is also in a list below: count it once")
    for x in c["removed_not_put_back"]:
        L.append(f"  {x['room']}: {x['what']}: {x['why']}" + "".join(f"\n      ask: {i['description']}, {qty(i['quantity'])} {i['unit']} ({money(i['total'])})" for i in x["ask"]))
    head("MISSING FROM THEIRS", c["missing_from_theirs"])
    by: OrderedDict = OrderedDict()
    for x in c["missing_from_theirs"]:
        by.setdefault((x["description"], x["unit"]), []).append(x)
    for (d, u), xs in by.items():
        tail = f"  [{xs[0]['pushback']}]" if xs[0]["pushback"] else ""
        L.append(f"  {d}: {money(round(sum(x['total'] for x in xs), 2))} - " + "; ".join(f"{x['room']} {qty(x['quantity'])} {u}" for x in xs) + tail)
    head("SHORT", c["short"])
    L += [f"  {what(x)}; theirs {qty(x['their_quantity'])} ({nums(x['their_lines'])}), short {qty(x['ask_quantity'])} ({money(x['ask_total'])})" for x in c["short"]]
    fewer = [x for x in c["covered_differently"] if x["fewer_coats"]]
    head("FEWER COATS OF PAINT", fewer, f"{money(round(sum(x['difference'] for x in fewer), 2))} in all. Worth asking on new drywall and new trim; "
                                        "look at the areas too, theirs can be larger")
    L += [f"  {what(x)} ({money(x['total'])}); theirs {x['their_description']}, {qty(x['their_quantity'])} {x['their_unit']} "
          f"({nums(x['their_lines'])}, {money(x['their_total'])}); {money(x['difference'])} apart" for x in fewer]
    head("PRICED LOW", c["priced_low"])
    by = OrderedDict()
    for x in c["priced_low"]:
        by.setdefault((x["description"], x["unit_price"], x["their_price"]), []).append(x)
    L += [f"  {d} at {money(p)}; theirs {money(tp)}: {money(round(sum(x['ask_total'] for x in xs), 2))} before O&P - "
          + "; ".join(f"{x['room']} {qty(x['quantity'])} {x['unit']} ({nums(x['their_lines'])})" for x in xs) for (d, p, tp), xs in by.items()]
    head("THEIR ESTIMATE DISAGREES WITH ITSELF", c["own_prices"])
    L += [f"  {x['what']}: {x['why']}" + (f" ({money(x['worth'])} before O&P)" if x["worth"] else "") for x in c["own_prices"]]
    rest = [x for x in c["covered_differently"] if not x["fewer_coats"]]
    head("COVERED DIFFERENTLY", rest, "say which is right, from the photos")
    L += [f"  {what(x)} ({money(x['total'])}); theirs {x['their_description']}, {qty(x['their_quantity'])} {x['their_unit']} ({nums(x['their_lines'])}, "
          f"{money(x['their_total'])})" + (f"; {x['why']}" if x["why"] else "") for x in rest]
    head("THEIRS IS HIGHER, OR OURS IS MISSING IT", c["theirs_higher"], "ours may be the one that's wrong")
    L += [f"  {x['room']}: {x['their_description']}, {qty(x['their_quantity'])} {x['their_unit']} ({nums(x['their_lines'])}, {money(x['their_total'])}): {x['why']}"
          + (f"; ours {qty(x['quantity'])} {x['unit']}" if x["lines"] else "") for x in c["theirs_higher"]]
    head("CHECK OURS", c["ours_to_check"])
    L += [f"  {x['room']}: {x['what']}: {x['why']}" for x in c["ours_to_check"]]
    L.append("")
    m, op = c["price_month"], c["op"]
    if m["items"]:
        why = "only by the month" if not any("different cities" in w for w in c["warnings"]) else "by a few percent, from the city or the month"
        L.append(f"PRICE LISTS: ours {m['ours']}, theirs {m['theirs']}. {m['items']} items differ {why}: {money(m['amount'])} in all before O&P. Don't ask for these one by one.")
    L.append(f"O&P: ours {op['ours_pct']:g}%, theirs {op['theirs_pct']:g}%."
             + ("" if not op["worth"] else f" {'No line has it' if op['lines_without'] == 'all' else 'Lines without it: ' + ', '.join(map(str, op['lines_without']))}: "
                f"{money(op['worth'])} at our rate on {money(op['base_without'])}. Their scope has {op['kinds_of_work']} kinds of work; only argue O&P when several trades are left in it."))
    if n := c["not_reconstruction_ours"]:
        L.append("LEFT OUT OF OURS, not reconstruction: " + "; ".join(f"{x['room']}: {x['description']} {money(x['total'])}" for x in n) + ". Tell Hunter if one of these is the repair.")
    if n := c["not_reconstruction"]:
        by2: dict = defaultdict(float)
        for x in n:
            by2[x["what"]] += x["total"]
        L.append("NOT RECONSTRUCTION, left out of the comparison: " + ", ".join(f"{k} {money(round(v, 2))}" for k, v in by2.items()) + f" (lines {', '.join(str(x['line']) for x in n)}).")
    L += ["", "Before asking for any of it: was it there before the loss, does a clear photo show it, did mitigation already bill it, is it part of another line, "
              "is it an upgrade, and does the homeowner agree it was done or is needed? What you can't answer is a question for Hunter."]
    return "\n".join(L)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("ours", type=Path)
    p.add_argument("theirs", type=Path)
    p.add_argument("--rooms", type=Path, help="room names that differ: {our name: their name or names}")
    p.add_argument("--out", type=Path, help="save the comparison as JSON")
    a = p.parse_args()
    c = compare(load(a.ours), load(a.theirs), json.loads(a.rooms.read_text(encoding="utf-8")) if a.rooms else {})
    print(show(c))
    if a.out:
        a.out.write_text(json.dumps(c, indent=2, default=list), encoding="utf-8")
        print(f"\nSaved to {a.out}")


if __name__ == "__main__":
    main()
