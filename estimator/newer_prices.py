"""Prices off newer Xactimate estimates: what corrects the skill's loaded price list between rate sheets.

    python -m estimator newer-prices "G:/My Drive/Keystone/Jobs"

Reads (never changes) the Xactimate PDFs in the job folders, ours and the carriers', that were priced from a newer month
of a loaded list, and writes skill/forefront-estimate/references/price_updates.csv: item, price, list and how many jobs.
No names, addresses or totals go in it. A price counts only when
  - the estimate as a whole sits at list price (so a marked-up or discounted one is left out), and
  - two or more jobs (job folders) agree on it.
What was read is remembered in data/newer_prices.json, so the next run opens only new files.
"""
from __future__ import annotations

import csv
import json
import re
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pdfplumber

from .ingest.xactimate_pdf import parse_xactimate
from .skill_build import _norm, _price_lookup

CODE = re.compile(r"\b([A-Z]{4}\d[A-Z0-9]_(?:\d\d)?[A-Z]{3}\d\d)\b")
NOT_A_PRICE = re.compile(r"labor minimum|specs from ind", re.I)     # billed in part, or with a lab's material price added
FIELDS = ["description", "unit", "price", "price_list", "jobs"]


def _read_pdf(path: Path, wanted) -> dict | None:
    """{list, items} of an Xactimate estimate priced from a list `wanted` says yes to; None for any other PDF."""
    with pdfplumber.open(path) as pdf:
        head = "\n".join(p.extract_text() or "" for p in pdf.pages[:3])
    code = next((c for c in CODE.findall(head) if wanted(c)), None)
    if not code:
        return None
    read = parse_xactimate(path)
    if read.problem():
        return None
    return {"list": code, "items": [[i.description, i.unit.upper(), i.unit_price] for _, i in read.estimate.all_items() if i.unit_price > 0]}


def collect(root: Path, loaded: dict[str, int], cache_file: Path) -> list[dict]:
    """[{job, list, items}] for every estimate under `root` on a newer month of a loaded market ({market: month})."""
    pl = _price_lookup()
    wanted = lambda c: (pl.list_month(c) or 0) > loaded.get(c.split("_")[0], 10 ** 9)
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    lists = json.dumps(loaded, sort_keys=True)
    if cache.get("loaded") != lists:            # another list was loaded: what counts as newer has changed
        cache = {"loaded": lists, "files": {}}
    first = min(loaded.values())                # nothing saved before the oldest list came out can be newer than it
    since = datetime((first - 1) // 12, (first - 1) % 12 + 1, 1).timestamp()

    def save():
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache), encoding="utf-8")

    out, opened, here = [], 0, {}
    for f in sorted(p for p in root.rglob("*") if p.suffix.lower() == ".pdf"):
        parts = f.relative_to(root).parts
        try:
            st = f.stat()
        except OSError:
            continue
        if len(parts) < 2 or st.st_mtime < since:
            continue
        key = f"{'/'.join(parts)}|{st.st_size}|{int(st.st_mtime)}"
        if key in cache["files"]:
            got = cache["files"][key]
        else:
            opened += 1
            try:
                got = _read_pdf(f, wanted)
            except OSError:
                continue                        # not down from Drive yet, or open somewhere: next time
            except Exception:                   # damaged, locked, or not a PDF
                got = None
        here[key] = cache["files"][key] = got
        if opened and opened % 25 == 0:
            save()
        if got:
            out.append({"job": parts[0], **got})
    cache["files"] = here
    save()
    return out


def agreed_prices(found: list[dict], rows: list[dict]) -> list[dict]:
    """The price each item is at on the newer lists, from `found` (collect) against `rows` (price_lookup.list_rows())."""
    pl = _price_lookup()
    by_market: dict = defaultdict(dict)
    for r in rows:
        by_market[r["price_list"].split("_")[0]].setdefault((_norm(r["description"]), r["unit"].upper()), r)
    up = lambda price, frm, to: price * (1 + pl.MONTHLY) ** max(-pl.MOST_MONTHS, min(pl.MOST_MONTHS, to - frm))
    seen: dict = defaultdict(list)              # (market, item) -> [(month, price, job, list)]
    for e in found:
        market, month = e["list"].split("_")[0], pl.list_month(e["list"])
        lines = []
        for desc, unit, price in e["items"]:
            r = by_market[market].get((_norm(desc), unit))
            if r and not NOT_A_PRICE.search(desc):
                lines.append(((market, _norm(desc), unit), price, price / up(r["printed"], pl.list_month(r["price_list"]), month) if r["printed"] else 9))
        # The whole estimate has to be at list price: not marked up, not discounted, not another city's numbers.
        if len(lines) < 8 or not 0.98 <= statistics.median(x[2] for x in lines) <= 1.02:
            continue
        for key, price, ratio in lines:
            if 1 / 3 < ratio < 3:
                seen[key].append((month, price, e["job"], e["list"]))
    out = {}
    for key, uses in seen.items():
        newest = max(u[0] for u in uses)
        now = [(up(price, month, newest), job, month, price, name) for month, price, job, name in uses]
        groups = []
        for x in now:
            same = [y for y in now if abs(y[0] - x[0]) <= max(0.011, x[0] * 0.006)]
            groups.append((len({y[1] for y in same}), max(y[2] for y in same), same))
        jobs, month, same = max(groups, key=lambda g: g[:2])
        if jobs >= 2:
            newest_use = max(same, key=lambda y: y[2])
            r = by_market[key[0]][key[1:]]
            out[key] = {"description": r["description"], "unit": r["unit"], "price": round(newest_use[3], 2), "price_list": newest_use[4], "jobs": jobs}
    # "R&R x" is the removal plus the install, so it follows them when it wasn't seen itself.
    for market, items in by_market.items():
        for (desc, unit), r in items.items():
            if not r["description"].startswith("R&R ") or (market, desc, unit) in out or not (float(r["remove"] or 0) and float(r["replace"] or 0)):
                continue
            base = r["description"][4:]
            halves = [out.get((market, _norm(base), unit)), out.get((market, _norm(f"Remove {base}"), unit))]
            if not any(halves):
                continue
            last = max((h for h in halves if h), key=lambda h: pl.list_month(h["price_list"]))
            to = pl.list_month(last["price_list"])
            price = sum(up(float(h["price"]), pl.list_month(h["price_list"]), to) if h else up(float(r[col]), pl.list_month(r["price_list"]), to)
                        for h, col in zip(halves, ("replace", "remove")))
            out[(market, desc, unit)] = {"description": r["description"], "unit": r["unit"], "price": round(price, 2), "price_list": last["price_list"], "jobs": last["jobs"]}
    return sorted(out.values(), key=lambda r: (r["price_list"], r["description"]))


def refresh(root: Path, refs: Path, cache_file: Path) -> dict:
    """Scans `root` and writes price_updates.csv beside the price list. {estimates, prices, moved: [(item, list says, now)]}"""
    pl = _price_lookup()
    with open(refs / "xactimate_prices.csv", newline="", encoding="utf-8") as fh:
        rows = [{**r, "printed": float(r["price"])} for r in csv.DictReader(fh)]
    loaded: dict[str, int] = {}
    for r in rows:
        if m := pl.list_month(r["price_list"]):
            loaded[r["price_list"].split("_")[0]] = m
    if not loaded:
        return {"estimates": 0, "prices": 0, "moved": []}
    found = collect(root, loaded, cache_file)
    new = agreed_prices(found, rows)
    tmp = refs / "price_updates.csv.tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(new)
    tmp.replace(refs / "price_updates.csv")
    was = {(r["price_list"].split("_")[0], r["description"], r["unit"]): r for r in rows}
    moved = []
    for n in new:
        r = was[(n["price_list"].split("_")[0], n["description"], n["unit"])]
        expect = r["printed"] * (1 + pl.MONTHLY) ** (pl.list_month(n["price_list"]) - pl.list_month(r["price_list"]))
        if abs(n["price"] - expect) > max(0.011, expect * 0.02):
            moved.append((n["description"], r["printed"], n["price"]))
    return {"estimates": len(found), "prices": len(new), "moved": moved}
