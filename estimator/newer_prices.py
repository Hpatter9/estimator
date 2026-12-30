"""Prices off newer Xactimate estimates: what corrects the skill's loaded price list between rate sheets.

    python -m estimator newer-prices "G:/My Drive/Keystone/Jobs"

Reads (never changes) the Xactimate PDFs in the job folders, ours and the carriers', that were priced from a newer month
of a loaded list, and writes skill/forefront-estimate/references/price_updates.csv: item, price, list and how many jobs.
No names, addresses or totals go in it. A price counts only when
  - the estimate as a whole sits at list price (so a marked-up or discounted one is left out), and
  - two or more jobs agree on it (the same estimate filed in two folders is one job), in the newest month that has two.
What was read is remembered in data/newer_prices.json, so the next run opens only new files.
"""
from __future__ import annotations

import csv
import hashlib
import io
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


def _read_pdf(path: Path, data: bytes, wanted) -> dict | None:
    """{list, who, items} of an Xactimate estimate priced from a list `wanted` says yes to; None for any other PDF."""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        head = "\n".join(p.extract_text() or "" for p in pdf.pages[:3])
    if not any(wanted(c) for c in CODE.findall(head)):
        return None                             # quick: most PDFs name no newer list at all
    read = parse_xactimate(path)
    code = (read.estimate.price_list or "").strip().upper()     # its own "Price List:" line, not a list a note mentions
    if read.problem() or not CODE.fullmatch(code) or not wanted(code):
        return None
    claim = re.sub(r"\W", "", read.estimate.claim_number or "").upper()
    return {"list": code, "who": hashlib.sha256(claim.encode()).hexdigest()[:16] if len(claim) >= 5 else "",
            "items": [[i.description, i.unit.upper(), i.unit_price, i.quantity] for _, i in read.estimate.all_items() if i.unit_price > 0]}


def collect(root: Path, loaded: dict[str, int], cache_file: Path) -> tuple[list[dict], bool]:
    """([{job, list, items}] for every estimate under `root` on a newer month of a loaded market ({market: month}), and
    whether every file could be read)."""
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

    out, opened, here, whole = [], 0, {}, True
    pdfs = sorted(p for p in root.rglob("*") if p.suffix.lower() == ".pdf")
    if not pdfs:
        return [], False                        # Google Drive isn't connected: keep what was read before
    for f in pdfs:
        parts = f.relative_to(root).parts
        try:
            st = f.stat()
        except OSError:
            whole = False
            continue
        if len(parts) < 2 or st.st_mtime < since:
            continue
        key = f"{'/'.join(parts)}|{st.st_size}|{int(st.st_mtime)}"
        if key in cache["files"]:
            got = cache["files"][key]
        else:
            try:
                data = f.read_bytes()           # first, on its own: a file Drive can't hand over isn't a bad PDF
            except OSError:
                whole = False
                continue                        # not down from Drive yet, or open somewhere: next time
            try:
                got = _read_pdf(f, data, wanted)
            except Exception:                   # damaged, locked, or not a PDF
                got = None
            cache["files"][key] = got
            opened += 1
            if opened % 25 == 0:
                save()
        here[key] = got
        if got:
            out.append({"job": parts[0], **got})
    if whole:
        cache["files"] = here                   # forgets files that are gone
    save()
    return out, whole


def agreed_prices(found: list[dict], rows: list[dict]) -> list[dict]:
    """The price each item is at on the newer lists, from `found` (collect) against `rows` (price_lookup.list_rows())."""
    pl = _price_lookup()
    by_market: dict = defaultdict(dict)
    for r in rows:
        by_market[r["price_list"].split("_")[0]].setdefault((_norm(r["description"]), r["unit"].upper()), r)
    up = lambda price, frm, to: price * (1 + pl.MONTHLY) ** max(-pl.MOST_MONTHS, min(pl.MOST_MONTHS, to - frm))
    seen: dict = defaultdict(list)              # (market, item) -> [(month, price, job, list)]
    copies: dict = {}                           # the same claim, or the same lines, in another folder: the same job
    for e in found:
        same = tuple(sorted(map(tuple, e["items"])))
        job = copies.get(e.get("who") or same) or copies.get(same) or copies.get(e["job"]) or e["job"]
        copies.update({k: job for k in (e.get("who"), same, e["job"]) if k})
        market, month = e["list"].split("_")[0], pl.list_month(e["list"])
        lines = []
        for desc, unit, price, *_ in e["items"]:
            r = by_market[market].get((_norm(desc), unit))
            if r and not NOT_A_PRICE.search(desc):
                lines.append(((market, _norm(desc), unit), price, price / up(r["printed"], pl.list_month(r["price_list"]), month) if r["printed"] else 9))
        # The whole estimate has to be at list price: not marked up, not discounted, not another city's numbers.
        if len(lines) < 8 or not 0.98 <= statistics.median(x[2] for x in lines) <= 1.02:
            continue
        for key, price, ratio in lines:
            if 1 / 3 < ratio < 3:
                seen[key].append((month, price, job, e["list"]))
    out = {}
    for key, uses in seen.items():
        newest, r = max(u[0] for u in uses), by_market[key[0]][key[1:]]
        listed = up(r["printed"], pl.list_month(r["price_list"]), newest)
        now = [(up(price, month, newest), job, month, price, name) for month, price, job, name in uses]
        groups = []
        for x in now:
            same = [y for y in now if abs(y[0] - x[0]) <= max(0.011, x[0] * 0.006)]
            last = sorted((max(y[2] for y in same if y[1] == job) for job in {y[1] for y in same}), reverse=True)
            if len(last) >= 2:                  # the month its second job is from, how many jobs, how near the list
                groups.append((last[1], len(last), -abs(x[0] - listed), same))
        if groups:
            jobs, same = max(groups, key=lambda g: g[:3])[1::2]
            newest_use = max(same, key=lambda y: y[2])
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
            # Each half moves as far as its own line did. (The R&R's halves aren't always the plain lines' prices.)
            price = 0.0
            for h, name, col in zip(halves, (base, f"Remove {base}"), ("replace", "remove")):
                half = float(r[col])
                price += half * up(float(h["price"]), pl.list_month(h["price_list"]), to) / items[(_norm(name), unit)]["printed"] if h else up(half, pl.list_month(r["price_list"]), to)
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
    found, whole = collect(root, loaded, cache_file)
    new = agreed_prices(found, rows)
    if not whole and (refs / "price_updates.csv").exists():     # some files couldn't be read: nothing is taken away
        have = {(n["price_list"].split("_")[0], n["description"], n["unit"]) for n in new}
        known = {(r["price_list"].split("_")[0], r["description"], r["unit"]) for r in rows}
        with open(refs / "price_updates.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                k = (r["price_list"].split("_")[0], r["description"], r["unit"])
                if k in known and k not in have and (pl.list_month(r["price_list"]) or 0) > loaded.get(k[0], 10 ** 9):
                    new.append({**r, "price": float(r["price"]), "jobs": int(r["jobs"])})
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
