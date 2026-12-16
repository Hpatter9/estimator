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
- **scopes**: the "areas" line under Base Scope / each optional add-on (only printed when there are add-ons).
- **intro**: the "How this estimate is organized." box; leave "" unless there are optional add-ons.
- **areas**: optional; the rows of the "What's in each package" grid on the Estimate. Each is
  `{"name": "Kitchen & Dining", "sections": ["Kitchen", "Dining Room"], "bullets": [...], "option": ""}` with
  `option` set to the add-on name for optional areas. Without it the grid has one row per scope.
- **owner_supplied**: optional list of what the owner buys ("Pergo Outlast+ flooring and matching stair nosing").
- **timeline**: optional `{"lead": "About 2 weeks after approval", "duration": "About 3 weeks"}`.
- Item **owner_can_do**: optional label on a base-scope line the owner could do instead (appliance detach &
  reset, utility sink). Lines with the same label are summed into the Estimate's "Items you can handle yourself"
  table with the savings for each and for all of them; the prices stay in the totals until the owner opts out.
- **markup_pct**: null uses the company default from assets/company.json. Applies to the customer documents
  only; the Xactimate-style PDF is at price-book prices.
- **selections**: optional; only the Agreement prints them. Leave out when there are none.
- **selections[].image / caption**: the product picture printed with the selection. Required when the
  product came from a website (save the product image; add a ["Source", "<url>"] field).
- **handoff**: optional; read only by scripts/handoff.py for the Production Handoff sent to Homebase with the
  Agreement. Keys: `job_number`, `version` (bump on every resend), `payer`, `claim`, `contacts` [str],
  `access`, `materials` [{item, spec, qty, unit, vendor, note}], `trade_notes` {trade: note}, `sequence` [str],
  `site_notes` [str], `open_items` [str], `changes` [{version, date, summary}].
- **rooms**: optional; adds dimensions to the Xactimate-style PDF. Paste from `read_esx.py --json`.
- **file_name** (optional): the name the PDF files start with, for a commercial customer ("Henry Group"). Default is the customer's last name.
- **itemized**: optional. `true` adds itemized pages after the Reconstruction Estimate (each room's lines with
  QTY / UNIT / UNIT PRICE / MATERIAL / LABOR / TOTAL and notes, a summary with material, labor and O&P, and a
  floor plan page). Use it when an adjuster wants the estimate in our form but itemized with measurements,
  labor and material, instead of sending the Xactimate PDF. The price list code is not printed.
  - `claim_number`: printed at the top of the itemized pages.
  - `measurements`: `{"<section name>": "<one line: size, ceiling, floor SF, perimeter, walls SF, what was measured>"}`.
  - per item `material` (material cost per unit) and `material_est` (true when it is Forefront's estimate of the
    material inside the unit price; printed with *). Reset, relay, hourly and labor-minimum lines are material 0.
  - `floor_plan`: path to a floor-plan image (relative to estimate.json); `floor_plan_title` optional.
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
