# estimate.json - what render.py reads

One file holds the whole job: the Xactimate-style line items (by room) plus the customer-facing wording.

```json
{
  "customer": "Jane Doe",
  "address": "123 Main St, Denver, CO 80211",
  "estimate_number": "DOE_123_REC",
  "date": "2026-10-09",
  "claim_number": "",
  "intro": "",
  "markup_pct": null,
  "overhead_pct": 10,
  "profit_pct": 10,
  "tax_pct": 0,

  "rooms": [
    {"name": "Kitchen", "height_ft": 8, "floor_sf": 153.36, "wall_sf": 362.91, "floor_perimeter_lf": 46.29}
  ],

  "sections": [
    {"name": "General Conditions", "option": "", "items": [
      {"description": "Haul debris - per pickup truck load - including dump fees", "quantity": 1, "unit": "EA",
       "unit_price": 211.64, "trade": "Demolition & General Conditions", "price_source": "price_book"}
    ]},
    {"name": "Kitchen", "option": "", "items": [
      {"description": "1/2\" drywall - hung, taped, ready for texture", "quantity": 187, "unit": "SF",
       "unit_price": 2.72, "trade": "Drywall", "price_source": "price_book",
       "note": "2 ft flood cut x 46.29 LF, rounded up to full sheets"}
    ]},
    {"name": "Pantry", "option": "Pantry Repairs", "items": []}
  ],

  "trades": [
    {"trade": "Drywall", "option": "", "bullets": [
      "Mask walls and protect floors and surrounding finishes during drywall work",
      "Replace damaged drywall — 1/2\", hung, taped, ready for texture"],
     "note": "Texture is matched to blend with the existing surface. An exact match is not always achievable on a repair, and there can be some variation between new and existing texture."}
  ],
  "scopes": [{"option": "", "areas": "Kitchen and Hallway"}, {"option": "Pantry Repairs", "areas": "Pantry"}],

  "selections": [
    {"title": "Vinyl Plank Flooring — Bathroom",
     "fields": [["Brand", "DuraLux Performance (Floor & Decor)"], ["Product", "Lorraine Sienna LVP"],
                ["SKU / Color", "101058436 / Beige"], ["Size", "7 in x 48 in, 5 mm"]],
     "image": "/path/to/photo.jpg", "caption": "DuraLux Lorraine Sienna — Beige",
     "viewed": "Online only (not viewed in person)"}
  ],
  "questions": ["Is the carpet pad wet, or only the carpet?"]
}
```

## Fields

- **sections**: one per room (plus "General Conditions"). `option` is "" for the base scope, or the name of
  an optional add-on priced separately. Every item needs `description`, `quantity`, `unit`, `unit_price` (per
  unit, before O&P) and `trade` (see house_style.md). Optional: `tax`, `note`, `price_source`
  ("price_list" from the current Xactimate list, "price_book" from history, "estimated", or "xactimate" when it
  came from an existing Xactimate PDF).
- **units**: optional. `true` makes each `option` a unit or area of the same job (one bid split by tenant):
  each gets its own section and subtotal, and all of them add into the Total Job Price instead of being optional
  add-ons. An empty base scope is left out.
- **trades**: the customer bullets, one entry per trade per option. A trade without an entry falls back to its
  line-item descriptions, which reads badly, so write one for every trade that has items.
- **scopes**: per option (`""` = base): `areas` (the line under each optional add-on, and its row in "What's in
  each package"), `description` (replaces the default "Optional add-on..." line), and `groups`: the rows that
  option gets in "What's in each package", e.g. `["Kitchen & Dining", "Hallway, Pantry, Laundry & Bathroom",
  "Basement", "Project Costs"]` for the base scope. Without `groups` the base rows are its room sections (General
  Conditions shows as "Project Costs").
- **diy** (on a line item): a short name ("Dishwasher", "Washer and dryer") for something the owner could handle
  themselves (detach before, reset after). Lines with the same name add up into one row of "Items you can handle
  yourself", with what they'd save. Use it for appliances, contents and fixtures the owner can move or reset.
- **owner_supplies**: list of what the owner is buying ("Pergo Outlast+ flooring and matching stair nosing").
  Printed in the "You supply" box.
- **timeline**: list, e.g. `["Start: About 2 weeks after approval", "On site: About 3 weeks"]`. Printed in the
  "Timeline" box. Leave both out when there's nothing to say.
- **estimate_layout**: leave out. `"classic"` prints the older Reconstruction Estimate (cost summary and billing
  table); multi-unit jobs (`units`) always use it.
- **intro**: the "How this estimate is organized." box; leave "" unless there are optional add-ons.
- **markup_pct**: null uses the company default from assets/company.json. Applies to the customer documents
  only; the Xactimate-style PDF is at price-book prices.
- **selections**: optional; only the Agreement prints them. Leave out when there are none.
- **rooms**: optional; adds dimensions to the Xactimate-style PDF. Paste from `read_esx.py --json`.
- **estimate_number**: printed under JOB on the Estimate. Use the Xactimate estimate name when there is one
  (e.g. SMITH_123_REC), otherwise LASTNAME_STREETNUMBER_REC.

## Totals (render.py does all the math)

- O&P per line = extended × (overhead + profit), rounded per line like Xactimate.
- Trade total on the customer documents = sum of line totals with O&P × (1 + markup).
- Scope total = sum of its trade totals. Billing = 50% / 40% / 10% (company.json), rounded half-up, the final
  payment takes the remainder.

## Xactimate-format PDF fields (xactimate_pdf.py)

The Xactimate PDF always uses Forefront's Xactimate export layout: letterhead (logo, "Forefront Building &
Restoration", Corporate Office, address, phone, IICRC) on every page; cover with Client / Property / Operator /
Estimator / Type of Estimate / Price List / Estimate, Total Estimate, the 50% deposit line and the policy wording;
line items by room; Grand Total Areas; Summary for Dwelling; Recap of Taxes, Overhead and Profit; Recap by Room;
Recap by Category; then one landscape sketch page per floor plan. The wording and header live in
`assets/company.json` -> `"xactimate"`; don't rewrite them per job.

Job-level fields it reads (all optional):

```json
"level": "1st Floor",                 // area heading for rooms that don't set "area"
"type_of_estimate": "Water",          // Water | Fire | Mold ...
"price_list": "CODE8X_OCT26",         // the Xactimate price list the prices came from
"sketches": [{"title": "1st Floor", "image": "/path/to/image_wall_measurements_1st floor.png"}]
```

Per section: `"area": "Basement"` puts that room under another level heading. A section named
"General Conditions" prints first, before any level.

Per item: `"group"` overrides the italic sub-heading the item prints under inside its room, and `"category"`
overrides its Recap by Category line. Normally leave both out: they are worked out from the description.
Sub-headings print in this order: General, Demolition, Framing, Insulation, Drywall, Electrical, Light Fixtures,
Plumbing, Tub and Surround, Vanity, Cabinets, Appliances, Paint, Baseboard, Snaplock Laminate, Vinyl Plank,
Hardwood, Carpet, Tile, Doors and Casing, Window Trim, Shelving, Mirrors, Bath Accessories, HVAC, Contents,
Cleaning. Paint for baseboard prints under Baseboard and paint for doors under Doors and Casing, like Xactimate.

`rooms[].name` must match the section name exactly for the dimension block (SF Walls, SF Walls & Ceiling,
SY Flooring, LF Ceil. Perimeter, SF Ceiling, SF Floor, LF Floor Perimeter, Height) to print. Optional room keys:
`ceiling_sf` (defaults to floor_sf) and `ceiling_perimeter_lf` (defaults to floor_perimeter_lf).

Items whose description starts with "Remove" or "Tear out" show their price in REMOVE; everything else in REPLACE.

## The Itemized Estimate (Forefront's own line-item layout)

`render.py` also writes `<Last Name> - Itemized Estimate.pdf` (`--only itemized` for just that one). It is the
line-item document in Forefront's own layout and wording: cover with the floor plans and each room's total, each
level with its plan, each room with its measurements and its lines under trade headings (the item `note` prints
under the line as the reason), then totals by trade. Same money as the Xactimate-format PDF. The Xactimate-format
PDF is still written for anyone who needs that layout.

**Wording.** Keep `description` exactly as the price files have it (prices, checks and the Xactimate-format PDF use
it). The Itemized Estimate prints Forefront's wording from `references/our_wording.csv` (`scripts/our_wording.py`).
For an item that isn't in that file, or reads badly, add `"our_description": "Install new vanity light"` on the
item: action first, plain words, sizes and grades kept, nothing the original doesn't say.

**The floor plan is always in it.** Fill `sketches` on every job that has a plan (DocuSketch's wall-measurement
image per level, or Keystone's scan png), with `title` equal to the level name used in `level` / section `area`.

**Shading each room.** Give every room its place on its level's plan so its section shows the plan with that room
shaded:

```json
"sketches": [{"title": "1st Floor", "image": "/path/image_wall_measurements_1st floor.png",
  "rooms": {
    "Main Floor Bathroom": {"at": [0.80, 0.24]},
    "Dining Room": {"at": [0.35, 0.67], "cuts": [[0.43, 0.44, 0.55, 0.44]]},
    "Kitchen": {"area": [[0.55, 0.40], [0.88, 0.40], [0.88, 0.85], [0.55, 0.85]]}
  }}]
```

Keys are the section names. Numbers are fractions of the picture from its top left (x across, y down). Look at the
plan image to choose them:
- `at`: a point on open floor inside the room (not on a label or a number). The room fills out to its walls. A list
  of points fills several pieces of one room.
- `cuts`: straight lines that close an open side, for an open-plan room with no wall where it meets the next one
  (x1, y1, x2, y2). Without one the fill runs into the next room.
- `area`: the room's corners instead, when filling can't work (stairs, a kitchen crossed by cabinet lines).

Check each one before rendering: `python scripts/highlight_room.py <image> '{"at": [0.8, 0.24]}' /tmp/check.png`
and look at the result. If a fill leaks, the script marks a dot at the point instead; add a cut or use `area`.
A room with no entry simply prints without the shaded plan.
