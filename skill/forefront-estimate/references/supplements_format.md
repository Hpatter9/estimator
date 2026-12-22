# Supplement files: what the scripts read and write

How to decide what to ask for is in `supplements.md`. This is the file format behind it.

```
python scripts/read_xactimate.py theirs.pdf --json theirs.json
python scripts/compare_estimates.py estimate.json theirs.json --rooms aliases.json --out compare.json
python scripts/supplement_pdf.py supplement.json --out <outputs> --check      # lists what's open, writes nothing
python scripts/supplement_pdf.py supplement.json --out <outputs>              # "<Last> - Supplement Request <n>.pdf"
python scripts/supplement_pdf.py supplement.json --out <outputs> --draft      # for Hunter only: marked DRAFT, open questions in red
```

## Carrier estimates the reader knows

| Layout | Read |
|---|---|
| State Farm, two lines per item (with or without the O&P column) and the one-line form | Yes |
| American Family, Sedgwick, Country Financial | Yes. American Family's name is only in its logo, so `carrier` comes back blank: fill it in |
| Liberty / Safeco (priced from Cotality, not Xactimate) | Yes. Compare scope and quantity, not unit price |
| Our own Xactimate-format PDF and past Xactimate PDFs | Yes. "Optional:" sections come back with `option` set, outside the base |
| Summary of loss (totals, no lines) | No. Ask the adjuster for the full line-item estimate |
| A scan or picture | No. Read the pages by eye |
| Farmers, USAA, Allstate, Travelers and the rest | Not tried on a real one. Many print the same Xactimate layout; trust it only if it says every total ties |

It adds up every room, the whole estimate, tax, O&P, depreciation and actual cash value against what's printed. **If anything is
off, or it finds no lines, it says so and exits 1: don't use that JSON** (`compare_estimates.py` refuses it). Each line keeps `line_no`, `rcv`, `depreciation`,
`acv`, `op` and `tax`. A line marked "PER ESTIMATE" has no price of its own: a bid on another line pays for it.

## aliases.json

Our room name, then theirs (one or a list): `{"Primary Bath": "Master Bathroom", "Hall": ["Hallway", "Hall Closet"]}`. A name that
is on neither estimate is said in the warnings.

## compare.json

Lists: `removed_not_put_back`, `missing_from_theirs`, `short`, `priced_low`, `own_prices` (their estimate against itself),
`covered_differently` (`fewer_coats` marks paint), `theirs_higher`, `ours_to_check`, `not_reconstruction` (theirs) and
`not_reconstruction_ours`. Also `price_month` (one
total for differences that come only from the month), `op`, `rooms`, `warnings`, and both reconstruction totals. An entry's room,
description, quantity, unit, unit_price and tax can be copied into a supplement item; `their_lines` are their line numbers and
`pushback` is what carriers usually answer.

It matches words, not work. Nothing on a list is an ask until a person has looked at it. The script never knows whether a room was
damaged, whether a photo is clear, or whether mitigation billed it.

## supplement.json

```json
{
  "number": 1,
  "customer": "Jordan Sample",
  "address": "100 Example St, Denver, CO 80000",
  "date": "2026-01-15",
  "photo_report": "Sample - Photo Report.pdf",
  "carrier": {"name": "Example Mutual", "claim_number": "00-TEST-1", "estimate_number": "SAMPLE1", "estimate_date": "1/5/2026",
              "price_list": "CODE8X_JAN26", "date_of_loss": "12/1/2025", "total": 21450.10, "agreed": false},
  "conceding": [{"text": "Supervision can come off.", "hunter_ok": true}],
  "corrections": ["Our stair carpet should read 60 SF, not 6 SF."],
  "items": [
    {"action": "add", "room": "Kitchen", "description": "Cabinetry - lower (base) units", "quantity": 12, "unit": "LF",
     "unit_price": 250, "tax": 0,
     "reason": "Your estimate resets the sink and dishwasher but has no cabinets for them to sit on",
     "photos": [1, 2],
     "carrier_lines": [{"line": 21, "description": "Sink - Detach & reset", "quantity": 1, "unit": "EA", "rcv": 192.00}],
     "checks": {"existed": "yes", "photo": "yes", "caused": "yes", "unpaid": "yes", "like_for_like": "yes", "confirmed": "yes"},
     "source": "Before photo 1; mitigation invoice line 14 for the tear-out",
     "status": "open"}
  ],
  "op_request": {"base": 8000.00, "trades": ["drywall", "painting", "flooring", "plumbing"], "lines": [4, 5, 9],
                 "sequence": ["Drywall and paint finish before the flooring goes in, then plumbing resets."],
                 "reasons": []}
}
```

**Items**
- `action`: `add` (default), `change` (their line, corrected) or `remove`. A change prints the new line, their line, and the
  difference; only the difference is in the total. `change` and `remove` need `carrier_lines`, each with its `line` and `rcv`.
  One of their lines can be changed, removed or replaced once: a second time stops the script.
- `carrier_lines`: their related lines, for reference. Printed in regular type with their numbers and never added in.
- `description` as the price files have it; the PDF prints Forefront's wording. `tax` is the line's tax in dollars. O&P goes on each line
  at `overhead_pct` + `profit_pct` (10 and 10); `"no_op": true` leaves it off a line.
- `bid` and `replaces`: a specialty company's bid (`"bid": "Example Railing Co."`) with the lines of theirs it takes the place of,
  written like carrier_lines. Their price for those comes off, so nothing is paid twice.
- `their_own_mismatch: true` on a change that only corrects their own price or quantity: it needs no damage photo.
- **Never guess a size.** An item with no quantity stops the script. A room nobody measured is a question for Hunter.

**The six checks** answer yes, no or unknown: `existed` before the loss, a clear `photo` shows it, this loss `caused` it, it is `unpaid`
(not in mitigation's bill, not part of another line), it is `like_for_like`, and it is `confirmed` as done, planned or needed. Write
who or what confirmed it in `source`. The script stops on every unknown or no and prints them as questions for Hunter. After he
answers, fill them in, or set `"hunter_ok": true` on an item he wants in anyway. **Only his own answer sets that**, for items and
for `conceding`.

**O&P they didn't pay** (`op_request`): `base` is their approved work without O&P. Leave out the lines this supplement changes,
replaces or removes: those carry their own. Name the trades really left in it. Fewer than three stops the script.

**Other switches**: `"no_prices": true` (or `--no-prices`) prints scope and quantities only. `--draft` writes
`<Last> - DRAFT Supplement Request <n>.pdf` while checks or concessions are still open, with each open question under its item; what
is listed under FIX FIRST still stops it.

## Rounds

Keep one supplement.json per job and add to it. When an answer comes, set each item's `status`:
- `approved`;
- `refused`, with their reason in `answer`;
- `conceded`, once Hunter agrees;
- `open`, still being asked.

Only open items print, and the script lists the rest. Raise `number` for the next request. To ask again for something refused, set
`"asked_before": true` and say what is new in `new_evidence`; without it the script stops.

After the estimate is agreed, set `carrier.agreed` to true and use `remove` and `add` against the agreed line numbers. The PDF then
says that nothing else on it changes.

## Two versions of one job

The carrier's version is the house as it was before the loss. What the owner wants instead (drywall for paneling, a better floor)
goes in a separate estimate with its own `file_name`, and never to the carrier. Say which one you are comparing. If the owner's
version comes out above the approved amount, tell Hunter. When he asks to match a number, find real scope or price differences:
never move a quantity to land on it. If the accurate total is different, give him both.
