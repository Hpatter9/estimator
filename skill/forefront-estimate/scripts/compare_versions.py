#!/usr/bin/env python3
"""What changed between two versions of an estimate, room by room, with the total before and after.

    python compare_versions.py old.json new.json
    python compare_versions.py old.json new.json --json

Lines are matched inside a room by description. "Removed" and "less" lines need a reason before the new version goes out.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import ASSETS, Job, money, r2  # noqa: E402

FIELDS = ("customer", "address", "price_list", "overhead_pct", "profit_pct", "tax_pct", "markup_pct", "claim_number", "type_of_estimate",
          "estimate_number", "accepted_options", "owner_doing", "payment_schedule", "preliminary")


def norm(s) -> str:
    return " ".join(re.sub(r"[^a-z0-9/\"'&.]+", " ", str(s or "").lower()).split())


def shown(i: dict) -> str:
    return f"{i['description']}, {float(i['quantity']):g} {i.get('unit') or ''}".rstrip()


def by_room(job: Job) -> OrderedDict:
    """{(option, room): [items]}, in the estimate's order; two sections with one name are one room."""
    out = OrderedDict()
    for s in job.d["sections"]:
        out.setdefault((norm(s.get("option")), norm(s["name"])), {"name": s["name"], "option": s.get("option") or "", "items": []})["items"] += s.get("items") or []
    return out


def total(job: Job) -> float:
    """What the customer documents print as the price."""
    return r2(sum(s["total"] for s in job.scopes() if not s["option"] or job.units))


def pair(old: list, new: list) -> tuple[list, list, list]:
    """(pairs, removed, added): same description first, closest quantity and price when it is there more than once."""
    pairs, left, rest, gone = [], list(new), [], []
    alike = lambda o, n: norm(n["description"]) == norm(o["description"]) and all(float(o[k]) == float(n[k]) for k in ("quantity", "unit_price"))
    for o in old:                               # unchanged lines first, so a neighbour of the same name can't take their place
        n = next((n for n in left if alike(o, n)), None)
        if n:
            left = [x for x in left if x is not n]
            pairs.append((o, n))
        else:
            rest.append(o)
    for o in rest:
        same = [n for n in left if norm(n["description"]) == norm(o["description"])]
        if same:
            n = min(same, key=lambda x: (abs(float(x["quantity"]) - float(o["quantity"])), abs(float(x["unit_price"]) - float(o["unit_price"]))))
            left = [x for x in left if x is not n]
            pairs.append((o, n))
        else:
            gone.append(o)
    return pairs, gone, left


def changes(a: Job, b: Job, o: dict, n: dict) -> list[str]:
    out = []
    if float(o["quantity"]) != float(n["quantity"]):
        out.append(f"quantity {float(o['quantity']):g} -> {float(n['quantity']):g} {n.get('unit') or ''}".rstrip())
    if (o.get("unit") or "").upper() != (n.get("unit") or "").upper():
        out.append(f"unit {o.get('unit')} -> {n.get('unit')}")
    if float(o["unit_price"]) != float(n["unit_price"]):
        out.append(f"price {money(float(o['unit_price']))} -> {money(float(n['unit_price']))}")
    if (o.get("trade") or "") != (n.get("trade") or ""):
        out.append(f"trade {o.get('trade')} -> {n.get('trade')}")
    if norm(o.get("note")) != norm(n.get("note")):
        out.append("note removed" if not n.get("note") else f"note now \"{n['note']}\"")
    if not out and a.line_total(o) != b.line_total(n):
        out.append("O&P or tax")
    return out


def compare(old: dict, new: dict) -> dict:
    company = json.loads((ASSETS / "company.json").read_text(encoding="utf-8"))
    a, b = Job(old, company), Job(new, company)
    ra, rb = by_room(a), by_room(b)
    rooms = []
    for key in list(ra) + [k for k in rb if k not in ra]:
        o, n = ra.get(key), rb.get(key)
        pairs, gone, added = pair(o["items"] if o else [], n["items"] if n else [])
        r = {"room": (n or o)["name"], "option": (n or o)["option"], "whole_room": "added" if not o else "removed" if not n else "",
             "added": [{"line": shown(i), "total": b.line_total(i)} for i in added],
             "removed": [{"line": shown(i), "total": a.line_total(i)} for i in gone],
             "changed": [{"line": x["description"], "what": c, "before": a.line_total(x), "after": b.line_total(y)}
                         for x, y in pairs if (c := changes(a, b, x, y))]}
        if r["added"] or r["removed"] or r["changed"] or r["whole_room"]:
            r["difference"] = r2(sum(b.line_total(i) for i in (n or {"items": []})["items"]) - sum(a.line_total(i) for i in (o or {"items": []})["items"]))
            rooms.append(r)
    # The same line gone from one room and new in another was moved, not dropped.
    for r in rooms:
        for x in r["removed"]:
            to = next((q["room"] + (f", option {q['option']!r}" if q["option"] else "") for q in rooms if q is not r and any(y["line"] == x["line"] for y in q["added"])), "")
            if to:
                x["moved_to"] = to
    opts = lambda job: {s["option"]: s["total"] for s in job.scopes() if s["option"]} if not job.units else {}
    before, after = total(a), total(b)
    return {"rooms": rooms, "options": {k: [opts(a).get(k), opts(b).get(k)] for k in OrderedDict.fromkeys([*opts(a), *opts(b)])
                                        if opts(a).get(k) != opts(b).get(k)},
            "fields": {k: [old.get(k), new.get(k)] for k in FIELDS if old.get(k) != new.get(k)},
            "bullets": (old.get("trades") or []) != (new.get("trades") or []), "before": before, "after": after, "difference": r2(after - before)}


def signed(v: float) -> str:
    return ("+" if v >= 0 else "-") + money(abs(v))


def report(c: dict) -> list[str]:
    out = [f"Total before {money(c['before'])}, now {money(c['after'])} ({signed(c['difference'])}). Amounts below include overhead and profit, not markup."]
    out += [f"{k}: {'(none)' if a in (None, '') else a} -> {'(none)' if b in (None, '') else b}" for k, (a, b) in c["fields"].items()]
    for k, (a, b) in c["options"].items():
        out.append(f"Option {k!r}: " + (f"new, {money(b)}" if a is None else f"gone, was {money(a)}" if b is None else f"{money(a)} -> {money(b)}"))
    for r in c["rooms"]:
        out += ["", f"{r['room']}{' (option ' + repr(r['option']) + ')' if r['option'] else ''}: {signed(r['difference'])}"
                + (f" (room {r['whole_room']})" if r["whole_room"] else "")]
        out += [f"  removed  {x['line']}  {signed(-x['total'])}" + (f"  (now in {x['moved_to']})" if x.get("moved_to") else "") for x in r["removed"]]
        out += [f"  added    {x['line']}  {signed(x['total'])}" for x in r["added"]]
        for x in r["changed"]:
            word = "less   " if x["after"] < x["before"] else "more   " if x["after"] > x["before"] else "changed"
            out.append(f"  {word}  {x['line']}: {'; '.join(x['what'])}" + (f"  {signed(r2(x['after'] - x['before']))}" if x["after"] != x["before"] else ""))
    if not c["rooms"]:
        out.append("No line was added, removed or changed.")
    if c["bullets"]:
        out += ["", "The customer bullets changed too."]
    elif c["rooms"]:
        out += ["", "The customer bullets are the same as before: check that they still say what is in the estimate."]
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("old", type=Path)
    p.add_argument("new", type=Path)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    from check_estimate import load, shape
    both = [load(f) for f in (a.old, a.new)]
    for f, d in zip((a.old, a.new), both):
        if bad := shape(d):
            print("\n".join(f"WRONG: {f.name}: {b}" for b in bad))
            return 1
    c = compare(*both)
    print(json.dumps(c, indent=1, ensure_ascii=False) if a.json else "\n".join(report(c)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
