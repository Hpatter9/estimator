# Scoping a reconstruction job the Forefront way

The Xactimate-style line items are the backbone: they set quantities and prices, and the customer documents are
built from them. Write them in Xactimate wording, using items from the price book wherever one fits.

## Quantities from the measurements (the iPhone scan with read_scan.py, else DocuSketch's floor plans)

| Work | Quantity |
|---|---|
| Wall drywall, texture, paint (full height) | Wall SF (already minus doors/windows) |
| Flood cut / partial-height drywall | Floor perimeter LF × cut height, or the "per LF - up to 2' tall" items in LF |
| Ceiling drywall/texture/paint | Ceiling SF (= floor SF) |
| Flooring, floor prep, underlayment, floor protection, final cleaning | Floor SF |
| Baseboard, quarter round, base shoe | Floor perimeter LF |
| Masking walls (per LF) | Ceiling perimeter LF |

- A Keystone Scan has real heights. DocuSketch draws every room at an 8' ceiling: if the user gives real heights, work
  the walls out again with them (`read_scan.py --height "Room=10"` for a scan); walls change, floors don't. If you don't
  know, list the 8' heights as an assumption.
- Only scope rooms the notes/photos say are affected. Large sketches include the whole house.
- Flooring that runs continuously into unaffected rooms usually has to be replaced through to a break (doorway,
  transition) — scope the continuous area and say so in a line-item note.
- Use measured quantities; don't add waste on top unless the price-book item is a waste-free material item and
  past jobs added it. Mention any unusual waste (pattern matching, diagonal installs) in a line-item note.
- Round quantities sensibly (SF to whole numbers or the measured 2 decimals as past estimates do; LF to 2 decimals).

## Items Forefront usually includes

**General Conditions** (its own section, not a room): haul debris (per pickup truck load), dust containment
for sanding, delivery fees for materials that need acclimation (wood), HVAC service after construction dust.
- No supervision / project management hours on residential jobs, whatever their size: never add "Residential
  Supervision / Project Management - per hour" (Hunter's rule). Supervision hours belong only on commercial jobs
  (an HOA's common areas, a commercial building), and only when the schedule is long enough to need it.
- Masking and protection are not General Conditions: put "Mask and prep for paint", floor masking and floor
  protection in the room they protect (windows, sliders, fireplace, cabinets in that room).
- Electrical is never "Electrician - per hour". Write the work as line items in the room where it happens:
  "Outlet or switch - Detach & reset" and "Outlet or switch cover" per device in rebuilt walls,
  "Detach & Reset Light fixture" per fixture, smoke/CO detectors, fan covers.

**Each affected room**, as applicable:
- Framing: check the bottom track/plate and stud ends in every open wall (photos and walk transcript). Rusted or
  loose steel track, rusted stud ends, or rotted wood plates get their own Framing line items (SKILL.md,
  "Framing under a flood cut"). Drywall items don't include them.
- Drywall: mask wall (per LF), mask per SF for drywall work, drywall (hung, taped, ready for texture), tape joint
  for new to existing (per LF), texture to match, PVA primer before texture on skim coat areas.
- Painting: mask/prep for paint, mask the floor, seal/prime then paint repaired area (two coats on patches),
  paint the rest of the affected wall/ceiling one coat, paint baseboard.
- Trim: detach & reset or replace baseboard/casing as the notes say; quarter round with flooring.
- Carpet: carpet + pad (plus step charges on stairs). No separate tackless strip with new carpet; the carpet
  line includes it. Tackless strip only when the strip was pulled and the existing carpet is relaid.
- Plumbing near any cabinet/vanity/toilet that's disturbed: R&R angle stops and supply lines, P-trap, detach &
  reset or reinstall fixtures.
- Toilets: detach & reset (or reset, if mitigation already pulled it), never replace by default, even after a
  Cat 3 loss. Porcelain cleans up and insurance generally won't pay for a new one unless it is cracked or broken.
- Final cleaning - construction - Residential (floor SF of the room).
- Contents: protect/cover or move out and back.

Labor minimums: always check every Xactimate category and add one where the category's labor falls short (SKILL.md,
"Labor minimums"). Never add one to a category whose own labor already reaches its minimum.

## Prices

1. Search: `python scripts/price_lookup.py <words> [--unit SF] [--list COBO8X_OCT26]`. It shows each item's price
   on every loaded Xactimate price list (CODE8X_OCT26 = Denver, COBO8X_OCT26 = Boulder) next to Forefront's
   history (`now`, `median`, `last used`, `used`). Use the list for the job's market. The most-used items are
   listed in `references/common_items.md`.
2. Use the item's description and unit exactly. Price from the market's list when the item is on it (`price_source: "price_list"`);
   otherwise at `now`, never `median` (`price_source: "price_book"`; SKILL.md step 2 covers a `now` marked *). The list's R&R items are split into install-only and
   "Remove ..." rows priced from its REPLACE and REMOVE columns, so "Snaplock Laminate - simulated wood flooring"
   and "Remove Snaplock Laminate - ..." both have list prices.
3. The list doesn't cover every trade (painting, insulation, light fixtures and some cleaning items aren't on it);
   those come from history.
4. If nothing fits either, estimate a realistic Denver-area Xactimate price, set `price_source: "estimated"`, and
   list it for the user to check. Never present an estimated price as history.
5. `python scripts/price_lookup.py --components <words>` searches material / equipment / labor component costs.

## When the scope is unclear

Scope the most likely option, keep going, and put it on the open-questions list. Before asking, go back through
the photos, transcript, texts and notes for the answer (SKILL.md step 2b); only what they don't settle goes in
`questions` (e.g. "Is the carpet pad wet, or only the carpet?"). Don't invent damage the notes, photos and measurements don't show.

## Photos

Look at the contact sheets (`photo_sheets.py`) before scoping. Use them to confirm materials (flooring type,
texture, baseboard profile, cabinet type), the extent of damage, and anything the notes don't mention — and
say what you saw that changed the scope.
