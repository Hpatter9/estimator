# Pricing

Contents: lookup, where the price comes from, labor minimums, ITEL pricing, sub bids and specialty work, company
minimum, pricing to a target, markup, mitigation estimates, small adds.

## Look items up

`python scripts/price_lookup.py "tape joint" "drywall per lf up to 2" "paint baseboard" [--unit SF] [--list CODE8X_OCT26] [--json]`

- Put several searches in one call, **each in its own quotes**. Loose words are one search. Copy the description and the unit **exactly** (use `--json` to avoid retyping).
- It shows one column per Xactimate list loaded (CODE8X = Denver metro, COBO8X = Boulder County), then Forefront's
  history: `now`, `median`, `last used`, `used`. `references/common_items.md` lists the most-used items.
- **The list prices shown are already today's** (Hunter): the lookup adds 0.2% for every month since the list came out,
  and a price marked + comes from newer Xactimate estimates that two or more jobs agree on. Use the number as shown.
  Never raise it again, and never take a price straight from `xactimate_prices.csv`. Leave `price_list` as the list's own name.
- `--components <words>` shows material, equipment and labor component costs, for a bid item or an allowance.
- When Xactimate's trade summary is loaded, each list item also shows labor hours and material per unit. Use them to
  build a price for work that isn't on the list (labor hours x labor rate, plus material), to check a labor quantity,
  and to explain to an adjuster what a line covers.

## Where the price comes from, in this order

1. **The job's market list** whenever the item is on it: `price_source: "price_list"`, and set `price_list` in
   estimate.json to that list. When two wordings exist for the same work, use the one on the list. R&R items are also
   there split into install-only and "Remove ..." rows.
2. **`now` from Forefront's history**, only when the list lacks the item (painting, batt insulation, light fixtures and
   some cleaning): `price_source: "price_book"`. Never the all-time `median`, which lags. A `now` marked * means only
   an undated median is known: still use it, and name those lines in the report.
3. **`estimated`**: a realistic local Xactimate price when neither has it. Name each one in the report. Never present
   it as history.
4. An existing Xactimate PDF keeps its own prices: `price_source: "xactimate"`.

If the job's market isn't loaded, use the nearest list and say so. If the lookup says to load this month's list, say so: raising by the month
misses the items that jump, and an adjuster prices from a newer list.
A Xactimate .PLX file is encrypted and can't be read; lists are loaded on the office PC from a rate-sheet PDF.

## Labor minimums (every job, Hunter's rule)

Small jobs only pay properly with labor minimums. Do this after 2b, because the scope changes the answer, on new jobs
and on revisions.

1. Run `python scripts/labor_minimums.py estimate.json --list <market>`. For each trade it prints the labor found, the
   list minimum, how much it is short, the line to add with its note, and the room. Add those lines.
   It already knows: a trade that only tears out is demolition and owes none; with new floor on the job, a vapor barrier,
   light slab grinding, T-moldings and cement board under floor tile are the flooring crew's.
2. It says plainly which trades it can't work out, with the usual material cost of common lines and the answer that
   cost would give. Check those costs, put them on the lines as `material`, run it again, and call them approximate in the
   report. Do the rest by hand:
   - Group the lines by Xactimate category (Drywall, Electrical, Plumbing, Cabinetry, Finish Carpentry, Framing,
     Flooring by material, HVAC, Finish Hardware ...). An hourly carpenter counts under Finish Carpentry, a framer and
     backing under Framing.
   - Labor = price less material. Use labor hours x rate when the trade summary is loaded, else take the material from
     `--components`. Detach & reset, reset and hourly lines are all labor. Say in the report that it is approximate.
   - The script reads a line's own `material` (material cost per unit): once you have it, put it on the line and run again.
   - `price_lookup.py "labor minimum" --list <market>` gives each category's minimum. Use the list, never an old one
     from history, except insulation, which isn't on the list and comes from history.
3. **Add one only where the category's own labor falls short**, for the shortfall: minimum less labor already there,
   1 EA, `price_source: "price_list"` ("price_book" for insulation), `category` and `group` set so it prints with its
   trade. Note the math: "Labor minimum $322.48 less $53.02 electrical labor in the line items above".
4. Put it **in the room with that work** (the room with the most of it), not in a section of its own. Its `trade` is the
   trade it covers. No customer bullet for it.
   To leave one off on purpose (Hunter's call, or an owner's small add with a crew already there), put
   `"minimum_ok": {"Electrical": "<why>"}` in estimate.json and say so in the report.
5. **Categories with no minimum** on the list get none: painting, cleaning, contents, demolition, doors. Insulation is
   the exception and is checked on every job that has any.
6. Within about 10% over its minimum: add none, and say Xactimate may add it when Hunter enters the estimate.
7. Easy to miss: HVAC (two registers off and on), cove base, one small plumbing or cabinet line, a device or two.
8. Options: check the base on its own. Give an option its own minimum only when its category isn't in the base.
9. When the minimum costs more than the work that triggered it, tell Hunter the full added cost before it goes out.
10. On a converted Xactimate the minimums are already there: add none, but flag a small category that shows none.

## ITEL pricing

An ITEL report is a lab analysis of a damaged material, usually flooring: the sample tested, the like-kind match and a
unit price. Keystone saves them in `files/ITEL/`. Read every one before pricing and use each only for the material and
the rooms it covers.

- **The price is usually material only.** Hunter's own estimates bill ITEL material plus the list's install labor. For
  carpet and vinyl plank use the list's item "- per specs from independent carpet analysis" / "- per specs from ind.
  vinyl analysis"; its list price is the installation without the material. A pad price in the report works the same way
  with "Carpet pad - per specs from independent pad analysis". So:
  `unit_price` = ITEL price + that item's list price. Made-up example: ITEL $3.00/SF + $1.09 list = $4.09/SF.
- If the report says installation is included, use its price as it is.
- Set `price_source: "itel"` and put it in the note: "Priced per ITEL report <number>: <product>, $3.00/SF material, plus
  $1.09/SF installation."
- Everything else stays priced as usual: removal, pad (unless the report prices it), underlayment, transitions, rooms
  the report doesn't cover.
- Add to that trade's customer note: "<Material> is priced per the ITEL flooring analysis at $<the report's price>/SF."
- **Ask** when the sample is a different material or room than the line, two reports cover the same material, the unit
  doesn't convert cleanly (1 SY = 9 SF), or it isn't clear whether installation is in.

## Sub bids and specialty work

- **Optional or added work priced from a sub's bid (Hunter): selling price = bid / 0.60**, a true 40% margin, with O&P
  already in it. So `unit_price` = bid / 0.60 / (1 + O&P); at 10/10 that is bid / 0.72. Made-up example: a $3,000 bid
  sells at $5,000 and is entered at $4,166.67. `price_source: "estimated"`; keep the bid and the margin out of every
  note and document, and tell Hunter.
- An insurance base scope stays at list prices. Tell Hunter how the sub's bid compares.
- **A bid is never the whole job.** List what it leaves out and price each as its own line, or ask: removing and hauling
  the old floor, pad and tack strip, prep, transitions, door trimming, base reset and paint, furniture, protection,
  cleaning. A gap must never sit only in a note.
- **Specialty work** (railings, pool tables, custom glass): a real bid from a specialty company beats the Xactimate price
  (Hunter). Attach it and say which lines it replaces, so nothing is counted twice. With no bid, look for one on a
  past job before you estimate.

## Company minimum

$1,000 on an out-of-pocket job (Hunter). Add the labor minimums first. If the total is still under, raise the unit price of
the main trade's labor line until the total is $1,000 (shortfall / (1 + O&P) / that line's quantity), set that line to
`price_source: "estimated"`, and say in the email that it is our minimum charge. Ask before doing it on an insurance estimate.

## Pricing to a target

- **"Match the price"** (to a carrier, to an earlier version): accuracy comes first. Re-measure, price it, and report the
  difference. Close it only with scope that was really missing or a price-list difference. If the honest total differs,
  give both numbers and let Hunter decide. Never nudge a quantity to land on a total.
- **Hunter adjusts a self-pay job by feel** ("add 30%", "get us around X"): only when he asks. Spread the change over the
  labor of the main trade, keep the quantities true, and show him old and new. Never on a carrier's estimate.
- A margin is on the selling price: 40% margin = cost / 0.60, not cost x 1.40.

## Markup

`markup_pct` applies to the Estimate and Agreement only. Leave it null (the company default) unless Hunter gives one
("bump it up by 15%" = 15). Never change it between versions on your own. Report it whenever it isn't the default.

## Mitigation estimates

**No O&P on mitigation (Hunter).** Keep mitigation in its own estimate, with `overhead_pct` and `profit_pct` at 0. Use the water
category the job's records show (mitigation's papers, the cause of loss). If nothing shows it, ask Hunter; never pick one.

## Small adds

Work added while a crew is on site uses the same unit prices, with no new minimum or mobilization. Note what the owner
does first.
