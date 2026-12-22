# estimate.json - what render.py reads

One file holds the whole job: the Xactimate-style line items (by room) plus the customer-facing wording.

```json
{
  "customer": "Jane Doe",
  "address": "123 Main St, Denver, CO 80211",
  "estimate_number": "DOE_123_REC",
  "date": "2026-10-09",
  "claim_number": "",
  "carrier": "",
  "intro": "",
  "markup_pct": null,
  "overhead_pct": 10,
  "profit_pct": 10,
  "tax_pct": 0,
  "file_name": "",
  "payment_schedule": true,
  "preliminary": false,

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
     "picture": "/path/to/photo.jpg", "caption": "DuraLux Lorraine Sienna — Beige",
     "viewed": "Online only (not viewed in person)"}
  ],
  "questions": ["Is the carpet pad wet, or only the carpet?"]
}
```

## Fields

- **sections**: one per room (plus "General Conditions"). `option` is "" for the base scope, or the name of
  an optional add-on priced separately. Every item needs `description`, `quantity`, `unit`, `unit_price` (per
  unit, before O&P) and `trade` (see house_style.md). Optional: `tax`, `note`, `price_source`
  ("price_list" from the current Xactimate list, "price_book" from history, "itel" from an ITEL report, "estimated", or "xactimate" when it
  came from an existing Xactimate PDF). `printed` comes from `read_xactimate.py` (the O&P on the source PDF's line):
  leave it as it is. It's ignored as soon as the line's quantity, price or tax changes.
- Two more item fields, for the checks only (they never print): `material`, the line's material cost per unit, so
  labor_minimums.py can work out the labor; and `checked`, why a price or quantity that check_estimate.py calls wrong is
  really right ("special order, supplier quote in files").
- **units**: optional. `true` makes each `option` a unit or area of the same job (one bid split by tenant):
  each gets its own section and subtotal, and all of them add into the Total Job Price instead of being optional
  add-ons. An empty base scope is left out. Give each unit its own "General Conditions" section, with the unit's `option`
  and `area`: it then counts in that unit's total in every PDF.
- **carrier**: the insurance company's name, on a claim. Prints on the Itemized Estimate's cover. **project**: with no claim,
  what prints there instead ("Kitchen repair"); without it, "<type_of_estimate> repair".
- **material_labor**: `true` splits the Itemized Estimate's amounts into material and labor. It prints only when every line has a
  split (`material`, or the trade summary); render.py names the lines that don't. Only when someone asks for it.
- **minimum_ok**: `{"Electrical": "why"}` leaves that trade's labor minimum off on purpose. Never prints.
- **tax_pct**: sales tax rate for the job, figured on every line (labor and material) and included in all four documents.
  A line with its own `tax` amount uses that instead. Leave it 0 unless the job is to be taxed this way.
- **file_name**: optional; what the PDFs are called ("Maple Court - Unit 12"). Without it, the customer's last name, or a
  company's or association's whole name.
- **payment_schedule**: `false` leaves the deposit and payment table off the Estimate, and the deposit sentence off the
  Xactimate PDF (a property manager still looking at the price). Keep deposits out of the bullets and `intro` too. It never changes the Agreement.
- **preliminary**: `true` prints a plain "Preliminary, before demolition" line at the top of the Estimate and the Itemized
  Estimate. Take it off once the walls are open and the quantities are checked.
- **accepted_options** / **owner_doing**: set only once the customer has picked. Option names they took (`[]` = base only)
  and `owner_can_do` labels they'll do themselves (`[]` = none). Accepted options join the base, the others drop out, the
  owner's lines come off, in every document. Leave both out until then.
- **trades**: the customer bullets, one entry per trade per option. `trade` must be spelled exactly as on the items;
  render.py warns when an entry matches none. A trade without an entry falls back to its
  line-item descriptions, which reads badly, so write one for every trade that has items.
- **scopes**: the "areas" line under Base Scope / each optional add-on (only printed when there are add-ons).
- **intro**: the "How this estimate is organized." box, printed on the Agreement only (the Estimate's packages say it); leave "" unless there are optional add-ons.
- **areas**: optional; the rows of the "What's in each package" grid on the Estimate. Each is
  `{"name": "Kitchen & Dining", "option": ""}` with
  `option` set to the add-on name for optional areas. Without it the grid has one row per scope.
- **owner_supplied**: optional list of what the owner buys ("Pergo Outlast+ flooring and matching stair nosing").
- **owner_supplied** and **timeline** print on the Estimate and the Agreement.
- **timeline**: optional `{"lead": "About 2 weeks after approval", "duration": "About 3 weeks"}`.
- Item **owner_can_do**: optional label on a base-scope line the owner could do instead (appliance detach &
  reset, utility sink). Lines with the same label are summed into the Estimate's "Items you can handle yourself"
  table with the savings for each and for all of them; the prices stay in the totals until the owner opts out.
- **markup_pct**: null uses the company default from assets/company.json. Applies to the customer documents
  only; the Xactimate-style PDF is at price-book prices.
- **selections**: optional; the Agreement and the sign-off sheet print them. Leave out when there are none. `picture` is the
  path of an image shown beside that selection (older files call it `image`): always fill it when the product came from a
  website, with a `["Source", "<web address>"]` field. See selections.md.
- **rooms**: optional; adds dimensions to the Xactimate-style PDFs. Use the rooms from
  `read_scan.py --json`, or work them out from DocuSketch's floor plans.
- **questions**: a record of what is still open. No document prints it, so ask them in the chat.
- Use these names exactly (`quantity`, not `qty`; `customer` is text). `python scripts/check_estimate.py estimate.json` lists what is
  wrong before you render.
- The Agreement and the sign-off sheet carry the customer's signature block only. Don't add one for Forefront.
- **estimate_number**: printed under JOB on the Estimate. Use the Xactimate estimate name when there is one
  (e.g. SMITH_123_REC), otherwise LASTNAME_STREETNUMBER_REC.

## Totals (render.py does all the math)

- O&P per line = extended × (overhead + profit), rounded once per line. A line read from
  an Xactimate PDF keeps the O&P printed on it.
- Trade total on the customer documents = sum of line totals with O&P × (1 + markup).
- Scope total = sum of its trade totals. Billing = 50% / 40% / 10% (company.json), rounded half-up, the final
  payment takes the remainder.

## Xactimate-format PDF fields (xactimate_pdf.py)

The Xactimate PDF always uses Forefront's Xactimate export layout: letterhead (logo, "Forefront Building &
Restoration", Corporate Office, address, phone, IICRC) on every page; cover with Client / Property / Operator /
Estimator / Type of Estimate / Price List / Estimate, Total Estimate, the 50% deposit line and the policy wording;
line items by room; Grand Total Areas; Recap by Room;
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
overrides its Recap by Category line. Normally leave both out: they are worked out from the description. Set `group` only when
a line lands somewhere wrong ("Thermostat - Detach & reset" needs `"group": "Electrical"`).
Sub-headings print in this order: General, Demolition, Framing, Insulation, Drywall, Electrical, Light Fixtures,
Plumbing, Tub and Surround, Vanity, Cabinets, Appliances, Paint, Baseboard, Snaplock Laminate, Vinyl Plank,
Vinyl Flooring, Hardwood, Carpet, Tile, Doors and Casing, Window Trim, Shelving, Mirrors, Bath Accessories, HVAC, Contents,
Cleaning. Paint for baseboard prints under Baseboard and paint for doors under Doors and Casing, like Xactimate.

`rooms[].name` must match the section name exactly for the dimension block (SF Walls, SF Walls & Ceiling,
SY Flooring, LF Ceil. Perimeter, SF Ceiling, SF Floor, LF Floor Perimeter, Height) to print. Optional room keys:
`ceiling_sf` (defaults to floor_sf) and `ceiling_perimeter_lf` (defaults to floor_perimeter_lf, which is too short in a room with
doorways: copy it from `read_scan.py`, or use the full 2 x (L + W)).

"Source - ..." over the line items says where the sizes came from: DocuSketch, or "Room Scan" when a sketch is a
`room-scan-...` picture. For anything else set `"xactimate": {"source_area": "Source - Field Measurements"}`.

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
and look at the result. If a fill leaks, the script marks a dot at the point instead; add a cut or use `area`. When it says the shading covers most of the plan, that's
only right for a plan of a single room.
A room with no entry simply prints without the shaded plan.
