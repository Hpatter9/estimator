# Paths other than a plain new estimate

Contents: convert, earlier Forefront Xactimate, revise, two versions, after approval, customer picked a package, several
units, before demolition, after hours, second bids and property managers, sub bid package, entry sheet.

## Convert a Forefront Xactimate PDF

1. If the job's `estimate.json` exists, use it instead: the PDF loses the add-ons.
2. `python scripts/read_xactimate.py estimate.pdf --json est.json`. It must say "all room totals match". If it exits with
   an error, stop: read the pages by eye and say so.
3. Look for "Optional: ..." headings and make sure those sections kept their `option`. render.py says when the rebuilt
   total differs from the printed one: find the line before you go on. **The customer total must match the
   Xactimate to the cent.** If splitting a line leaves a few cents, put them on a labor-minimum line and say so.
4. Keep its items, quantities and prices (`price_source: "xactimate"`) and use its estimate name as `estimate_number`.
5. Do 2b, then 4 to 6 (wording, check, render all four, report, email).
6. Report slips; don't fix them in his Xactimate: an install with no removal, a quantity far off the room, a labor
   minimum triggered by such a slip, a small category with no minimum, a $0 or 0-quantity line, something reset that the
   photos show is gone. Ask before calling two alike lines a duplicate.

**When Hunter sends back the Xactimate he entered**, compare it with your estimate line by line, both ways, before it
goes to an adjuster: `python scripts/compare_estimates.py ours.json his.pdf`. List each line missing, smaller, at 0, or
reset instead of new in his, with the dollar effect, and ask. The rest may be his corrections: a scoping rule to learn.

## A Forefront Xactimate already exists for these rooms

An earlier loss on the unit, or a first version for another party. Read it and start from it. Keep its lines, quantities,
calcs and notes, and change only what the new scope changes: lines to add, lines another party pays for, lines mitigation
made unnecessary. Don't re-scope from photos to smaller quantities: his came from being on site. List what you changed.

## Revise

1. **Start from the last `estimate.json` and edit it in place.** Keep the room names and the estimate number. Check its total
   against the last PDF that was sent; if they differ, rebuild from the sent PDF or ask.
2. List every owner, adjuster and Hunter message and every walk since that version. Make a table: each request, and where
   it landed (in, option, declined, question).
3. Do 2b for what the change touches. Ask before you build when something is open.
4. Remove old lines that break a current rule (supervision on a residential job, tackless strip with new carpet).
5. Copy the old file first, then run `python scripts/compare_versions.py old.json new.json`. Every line removed or reduced
   needs a reason. Report old total, new total and what moved it.
6. **Removing a finish** (no sub for it, or the owner does it): take out its material, install, upgrade line, selection
   card and bullets. Keep the prep Forefront still does.
7. Rebuild all the documents together. Say which drafts and documents still show the old total. Show Hunter first, then
   save over the old set once he agrees, and name the superseded files.
8. **Added after the customer agreed to a price**: draft the short email about it first and hold the Agreement
   (SKILL.md, section 6).

## Two versions on an insurance job (Hunter's way)

1. **The carrier's version comes first** and gets everything covered that the loss supports, like for like, matching
   included. Don't trim it for the owner's preferences or savings.
2. **The owner's version** is what they actually want done: cheaper methods, changes, owner-paid work. It has its own file
   name, usually comes after approval, and never goes to the carrier. Ask whether to write it now or later.
- Before owner-paid extras, it shouldn't come out higher than the carrier's version or the approved amount. Show extras
  apart from it.
- If estimate.json has owner options, make a copy for the carrier: drop the owner's options and their trades, fold
  any continuous-flooring option into the base, clear `scopes` and `intro`, set `"file_name": "<Last> - For Insurance"`,
  render it to its own folder and send its Itemized Estimate.

## After the carrier approves

1. Start from the approved scope. Remove what the owner keeps or does. Price goods they buy as install only, and match
   debris, contents and protection to it. List what others do as not included.
2. If they want extras: an "Insurance Scope" section and an "Owner-Requested Additions" section with one priced line per
   area, both in the total (`"units": true` with those two `option` names).
3. Give Hunter the total against the approved amount, the gap and the deductible.
4. Where they have choices, draft an email with a heading per area, what is included, the added price of each option, the
   honest cheaper way, the total against the approved amount, and one closing request for their decisions.
5. Walk again before pricing upgrades nobody has measured; say so if it hasn't happened.

## The customer picked a package

1. Set `"accepted_options"` to the names they took (`[]` for base only) and `"owner_doing"` to the `owner_can_do` labels they
   will do (`[]` for none).
2. Remove from bullets, `selections` and `owner_supplied` everything they turned down or are doing themselves.
3. Render. Every document carries only what was picked, at the price quoted.
4. Read the total from each PDF, and search them for "optional", "see Optional", "unless accepted" and each removed item.
Don't delete sections or lines from estimate.json: the next change of mind needs them.

## Several units in one job

- `"units": true`, one `option` per unit plus "Common Areas", one total at the end. Map the source's room names to them.
- Split a building-wide line such as final cleaning over the areas by floor SF, as its own "Final Cleaning" trade.
- Labor minimums there go in their own "Labor Minimums" trade.
- Name trades for the work actually done ("Baseboard Heater Covers"), and an association by its full legal name.

## Before demolition

Set `"preliminary": true`: it prints a plain line at the top. Assume 2' flood cuts. When demolition is done, go over every
quantity against the photos and mitigation's papers and take the flag off.

## An open business

Ask: during hours or after hours? If undecided, make two estimates that differ only in supervision and after-hours labor,
with clear file names.

## Property managers, companies and second bids

- Search the request for specific asks (separate costs, a cheaper way, how the fix is tested, limits). Answer each in the
  estimate or the email, and price areas separately with `units`.
- `"payment_schedule": false` leaves the deposit and payment table off the Estimate until the price is agreed. Ask Hunter for
  a property manager. The Agreement always keeps it.
- They get the Reconstruction Estimate and a photo report, not the Itemized or Xactimate unless asked. Add the floor plan
  when the work is in several areas.

## Sub bid package

When Hunter needs a price from a sub, make a short document (never with Forefront's prices): what to price, with options
broken out and nothing else split unless he asks; SF or LF by area, no waste, "field verify"; what stays; transitions;
plans; a photo report of the areas; access. Settle the room names first (measurements.md). Then price from the bid by "Sub
bids" in pricing.md.

## Entry sheet: Hunter builds the Xactimate himself

Only Xactimate can write an ESX, so a request for one means he types it in, or imports the adjuster's own ESX and types
only the supplements. `python scripts/entry_sheet.py estimate.json --out <outputs>` writes
`<Last Name> - Xactimate Entry Sheet.pdf`: room, section, CAT, SEL, ACT, CALC and description. No prices or notes.
- Codes come from `references/selectors.csv`. A line without one prints a shaded "?". **Never fill in a selector from
  memory.** Tell him how many are blank.
- Set an item's `calc` when the quantity is a formula (`F-13.5`, `PF/2`, `(8*6)*2`).
- His rough draft (the print with CAT / SEL / ACT) has the codes: list new ones for `selectors.csv`.
