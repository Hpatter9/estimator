#!/usr/bin/env python3
"""Production handoff for a job: what the work really is, for the PM who builds work orders and POs.

    python scripts/handoff.py estimate.json --out <dir>

Writes "<Last Name> - Production Handoff.txt" from estimate.json. Its line items, quantities, notes and
trade totals come from the estimate itself; the job facts an estimate doesn't carry come from the
optional "handoff" block (see references/estimate_format.md):

    "handoff": {
      "job_number": "3293", "version": 1,
      "payer": "Owner, out of pocket", "claim": "Auto-Owners 300-0689360-2026 ...",
      "contacts": ["Dennis Bartolo (owner) 303-378-4309, windowguy114@yahoo.com"],
      "access": "Owner home, call before arriving",
      "materials": [{"item": "Pergo Outlast+ Soft Oak Glazed", "spec": "LF000997, 19.63 SF/case",
                     "qty": 7, "unit": "cases", "vendor": "Home Depot", "note": "119.71 SF w/ waste"}],
      "trade_notes": {"Plumbing": "Valve box goes in while the wall is open, before drywall."},
      "sequence": ["Plumbing rough-in at fridge wall", "Insulation", "Drywall", ...],
      "site_notes": ["Ceilings are two layers of 1/2\\" drywall"],
      "open_items": ["Field-verify the transition length"],
      "changes": [{"version": 2, "date": "2026-12-12", "summary": "Added ..."}]
    }

Markdown on purpose: the PM's Claude reads it to draft work orders and POs, and people read it in
Homebase's Documents tab. Upload it to the job each time the agreement goes for signature, and again,
with the next version number, whenever the scope changes and is resent.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render import Job, money, r2, trade_key  # noqa: E402

SKILL = Path(__file__).resolve().parent.parent


def fmt_qty(q) -> str:
    q = float(q)
    return f"{q:,.0f}" if q == int(q) else f"{q:,.2f}"


def build(data: dict, company: dict) -> str:
    job = Job(data, company)
    h = data.get("handoff", {}) or {}
    last = data["customer"].split()[-1]
    version = h.get("version", 1)
    scopes = job.scopes()
    base = scopes[0] if scopes else {"total": 0, "trades": []}
    total = r2(sum(s["total"] for s in scopes if not s["option"] or job.units))

    out: list[str] = []
    w = out.append
    w(f"# {last} – Production Handoff (v{version})")
    w("")
    w(f"Written from the estimate signed off for production. For the project manager building work orders "
      f"and POs: what the job really entails, by trade, with quantities and the reasons behind them.")
    w("")
    w("## Job")
    w("")
    rows = [
        ("Customer", data.get("customer", "")),
        ("Address", data.get("address", "")),
        ("Job #", h.get("job_number", "")),
        ("Estimate", f"{data.get('estimate_number', '')} – {job.date.isoformat()}"),
        ("Contract total", money(total) + (" (base scope)" if job.options and not job.units else "")),
        ("Who pays", h.get("payer", "")),
        ("Claim", h.get("claim", "") or data.get("claim_number", "")),
        ("Type of loss", data.get("type_of_estimate", "")),
        ("Price list", data.get("price_list", "")),
        ("Access", h.get("access", "")),
    ]
    for k, v in rows:
        if v:
            w(f"- **{k}:** {v}")
    for c in h.get("contacts", []):
        w(f"- **Contact:** {c}")
    w("")

    w("## Trades at a glance")
    w("")
    w("| Trade | Estimate value (with O&P) | Rooms |")
    w("|---|---:|---|")
    rooms_by_trade = defaultdict(list)
    for s, i in job.items(""):
        t = i.get("trade") or "Demolition & General Conditions"
        if s["name"] not in rooms_by_trade[t]:
            rooms_by_trade[t].append(s["name"])
    for t in base["trades"]:
        w(f"| {t['name']} | {money(t['total'])} | {', '.join(rooms_by_trade[t['name']])} |")
    w(f"| **Total** | **{money(base['total'])}** | |")
    w("")
    w("Estimate values are the customer price for each trade. Sub and material budgets come out of these.")
    w("")

    if h.get("materials"):
        w("## Materials to order (POs)")
        w("")
        w("| Item | Spec / SKU | Qty | Vendor | Note |")
        w("|---|---|---:|---|---|")
        for m in h["materials"]:
            qty = f"{fmt_qty(m['qty'])} {m.get('unit', '')}".strip() if m.get("qty") not in (None, "") else ""
            w(f"| {m.get('item', '')} | {m.get('spec', '')} | {qty} | {m.get('vendor', '')} | {m.get('note', '')} |")
        w("")

    w("## Work orders by trade")
    w("")
    notes = h.get("trade_notes", {})
    by_trade = defaultdict(list)
    for s, i in job.items(""):
        by_trade[i.get("trade") or "Demolition & General Conditions"].append((s, i))
    texts = {t["trade"]: t for t in data.get("trades", []) if not t.get("option")}
    for trade in sorted(by_trade, key=trade_key):
        lines = by_trade[trade]
        value = r2(sum(job.line_total(i) for _, i in lines) * (1 + job.markup / 100))
        w(f"### {trade} – {money(value)}")
        w("")
        for b in texts.get(trade, {}).get("bullets", []):
            w(f"- {b}")
        if trade in notes:
            w(f"- **PM note:** {notes[trade]}")
        w("")
        w("| Room | Line item | Qty | Note |")
        w("|---|---|---:|---|")
        for s, i in lines:
            note = (i.get("note") or "").replace("|", "/")
            w(f"| {s['name']} | {i['description']} | {fmt_qty(i['quantity'])} {i['unit']} | {note} |")
        w("")

    if h.get("sequence"):
        w("## Suggested sequence")
        w("")
        for n, step in enumerate(h["sequence"], 1):
            w(f"{n}. {step}")
        w("")

    if h.get("site_notes"):
        w("## Site notes")
        w("")
        for n in h["site_notes"]:
            w(f"- {n}")
        w("")

    sels = data.get("selections", [])
    if sels:
        w("## Owner selections (from the Agreement)")
        w("")
        for sel in sels:
            w(f"**{sel['title']}**")
            for k, v in sel.get("fields", []):
                w(f"- {k}: {v}")
            if sel.get("viewed"):
                w(f"- Viewed: {sel['viewed']}")
            w("")

    if data.get("rooms"):
        w("## Room measurements")
        w("")
        w("| Room | Height | Floor SF | Wall SF | Floor perimeter LF |")
        w("|---|---:|---:|---:|---:|")
        for r in data["rooms"]:
            w(f"| {r['name']} | {fmt_qty(r.get('height_ft', 0))}' | {fmt_qty(r.get('floor_sf', 0))} | "
              f"{fmt_qty(r.get('wall_sf', 0))} | {fmt_qty(r.get('floor_perimeter_lf', 0))} |")
        w("")

    if h.get("open_items"):
        w("## Open items to confirm on site")
        w("")
        for o in h["open_items"]:
            w(f"- {o}")
        w("")

    if h.get("changes"):
        w("## Revision history")
        w("")
        for c in h["changes"]:
            w(f"- v{c.get('version', '')} ({c.get('date', '')}): {c.get('summary', '')}")
        w("")

    return "\n".join(out).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("estimate")
    ap.add_argument("--out", default=".")
    a = ap.parse_args()
    data = json.loads(Path(a.estimate).read_text(encoding="utf-8"))
    company = json.loads((SKILL / "assets" / "company.json").read_text(encoding="utf-8"))
    text = build(data, company)
    last = data["customer"].split()[-1]
    out = Path(a.out) / f"{last} - Production Handoff.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
