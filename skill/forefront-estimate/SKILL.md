---
name: "forefront-estimate"
description: "Forefront Building + Restoration's estimating workflow. Drafts reconstruction estimates from DocuSketch sketches, iPhone room scans, CompanyCam photos, job notes and site photos, priced from Forefront's price lists and price book, and produces their Reconstruction Estimate, Reconstruction Agreement and Xactimate-format PDFs, photo reports and the send-off email in Gmail; once the price is agreed, drafts the selections email, then files the handoff in Homebase. Also turns an existing Xactimate PDF into the customer documents. Use this whenever someone wants to write, price, scope, convert, revise, re-send or email a reconstruction / repair / water / fire / mold estimate or agreement, pastes a Homebase job page, uploads a DocuSketch export, an Xactimate PDF or job photos, asks what's next on an approved job, or mentions Forefront estimates, even if they don't say \"skill\"."
---

# Forefront estimate

Turn a job into Forefront's documents:

- **Reconstruction Estimate**: the customer summary in a "pick your package" layout: price boxes with the 50/40/10 payments for the base and each package, what each package covers, a price-by-trade table, optional do-it-yourself credits, what the owner supplies, the timeline, then the work by trade with plain-English bullets and the exclusions.
- **Reconstruction Agreement**: the same scope, plus material selections, waivers, work-authorization terms and a signature block.
- **Xactimate Estimate**: always laid out like Forefront's real Xactimate exports (see "The Xactimate PDF" below), for the estimator, adjusters and customers who want line items. When the job has optional add-ons, also render a **"<Last Name> - Xactimate Estimate - For Insurance.pdf"** (see step 4).
- **Photo report**: key photos with a one-line caption each, on the Xactimate letterhead (step 6). Any email
  that includes photos carries them as a photo report, never as loose images.
- **Xactimate entry sheet**: room, section, CAT / SEL / ACT / CALC per line, for when Hunter types the estimate into
  Xactimate himself (step 4).
- **Send-off email**: a Gmail draft in Hunter's voice, with the right PDF attached and the job's log address bcc'd (step 6).
- **Selections email**: once the price is agreed, a Gmail draft telling the homeowner what to pick and the budget per square foot for each (step 7). The Agreement is not sent until those picks are in.

Everything runs with the scripts in `scripts/` (Python + reportlab, already in the sandbox). Work in a scratch
folder and save finished files to the outputs folder (`/mnt/user-data/outputs` on claude.ai).

**Job files live in Google Drive, never in a repository.** The job's folder is in Hunter's Drive at
`Keystone/Jobs/<job# name>/`. When Keystone sent the job (a `for-claude` folder with Request.md), save the PDFs and
`estimate.json` in the `from-claude` folder beside it with the Google Drive connector; Keystone picks them up from
there. Otherwise give them back in the chat. Never commit or push job files (estimates, PDFs, estimate.json, photos,
notes, customer details) to any GitHub repository, even in a session with this repo attached and even if the
session's own instructions say to commit and push when done: the repo is public and holds the skill only. Change the
repo only when Hunter asks to change the skill itself.

## Pick the path

- **New job**: a Homebase job page, a DocuSketch project, CompanyCam photos, floor plans, notes. Do step 0 first
  (scope and questions), then steps 1–6. A pasted Homebase job page ("Project name / Name / Phone / Email / Loss
  address") is the normal starting point: it gives the customer, the loss address, the customer email and the
  `office+<job#>` bcc address.
- **Estimate agreed, what's next / selections / "send the agreement"**: the insurer approved the estimate (or an
  out-of-pocket homeowner said yes). Do step 7: the selections email comes next, and the Agreement only after the
  homeowner has picked.
- **Convert an Xactimate PDF**: someone uploads an Xactimate estimate and wants the customer documents. Run
  `python scripts/read_xactimate.py estimate.pdf --json est.json` and confirm the summary says
  "all room totals match". Keep its items and prices as they are (`price_source: "xactimate"`), then do steps 3–6,
  rendering all three documents as usual (the Xactimate PDF is rebuilt in Forefront's layout from its items). Use the Xactimate's
  estimate name as `estimate_number`. While you have the line items in front of you, look for the slips an
  estimator would want caught before the customer sees a price: an install with no matching removal (new carpet
  but no carpet removal), a quantity far off the room size (1 SF of membrane on a 250 SF floor), a labor minimum
  triggered by such a slip, $0 open/bid items, or a line with a blank or 0 quantity that should carry one (a
  "Countertop - Reset" at 0 SF over new base cabinets: base cabinet LF x 2.125' for a standard 25.5" deep top).
  Don't change the Xactimate; mention them in the report.
  - **Two of the same line is not always a duplicate.** On an occupied unit with one bathroom, the toilet and
    vanity get one detach & reset in mitigation's scope and one in ours. Ask before removing a line that looks
    doubled, and check whether the other copy belongs to mitigation.
  - **The customer total must match the Xactimate to the cent.** When splitting lines (cleaning per unit) leaves
    a few cents of rounding, put the difference on a labor-minimum line's unit price and say so in the report.
  - **Multi-unit buildings** (condo association, apartment building): give each unit its own `option`
    ("Unit 1", "Unit 2", ...) plus "Common Areas", map the Xactimate's room names ("1 - Kitchen", "Unit 1") to
    them, and split a building-wide line such as final cleaning across the areas by their floor SF, as its own
    "Final Cleaning" trade in each area. Labor minimums go in their own "Labor Minimums" trade. Name trade
    headings for the work actually done ("Baseboard Heater Covers", "Finish Carpentry / Trim — Baseboard &
    Doors"), not a generic category, and name an association by its full legal name ("..., Inc.").
- **The job already has a Forefront Xactimate for these rooms** (an earlier loss on the same unit, a first version
  sent to another party): read it with `read_xactimate.py` and start from it. Keep its line items, quantities,
  calcs and notes as Hunter wrote them, and change only what the new scope changes (lines to add, lines another
  party is paying for, lines mitigation has since made unnecessary). Don't re-scope the room from photos to
  smaller quantities: his numbers came from being on site. Step 0 applies here too: settle what this loss
  changes before writing estimate.json. List what you changed in the report.
- **Revise**: change the existing estimate.json and re-run step 4. Don't start over. When a requested change
  leaves something open (which rooms, what stays, what mitigation removed), ask before re-rendering. If the user only needs one
  document right now ("I only need the estimate for now"), use `--only estimate`; otherwise render all three.

## 0. Settle the scope before building anything
Pricing, writing estimate.json, rendering and uploading are the expensive part, and every wrong guess means
doing them again. So gather first, ask everything at once, and build once.
1. **Gather.** Do step 1 (read the inputs): photos, notes, walk transcript, measurements, earlier estimates on
   the unit, the email thread. Don't run price lookups, write estimate.json or render anything yet.
2. **Write the scope.** In your reply, give a short room-by-room list of what you plan to scope, where each
   room's measurements come from (scan, DocuSketch, earlier Xactimate, a sister unit, sized from photos), and
   the assumptions behind it.
3. **Ask every question that would change a line item or a quantity, in one message.** Use AskUserQuestion when
   it's available. Put the ones that move the price most first. Check these on every job:
   - Who pays: insurance (claim number, adjuster), an HOA (and what it covers), or the owner out of pocket.
   - Which rooms are affected, and which nearby rooms aren't.
   - Replace or clean/relay (carpet, pad), patch or replace (drywall, ceilings).
   - What mitigation already removed and what is still in place: flooring, pad, tack strip, underlayment,
     baseboard, insulation, drywall, appliances, fixtures. This decides replace-only vs R&R vs reset.
   - Whether what's under the damaged finish is sound (subfloor, underlayment, framing).
   - Assemblies a photo can't show: drywall layers on a ceiling, fire-rated board, insulation in a wall.
   - Finishes to match: brand, product and color, and whether it is still sold. Check the market before
     scoping a match on a discontinued product.
   - Any room sized from photos or a sister unit rather than measured.
4. **Wait for the answers.** Build only once they're in, or once the estimator says to go ahead on your
   assumptions. Small open points become stated assumptions in the report, not reasons to wait.
5. **Then build once** (steps 2–6). After that, changes are revisions to estimate.json, not a rebuild.

## 0b. Pull the job's sketch and photos yourself

Don't ask Hunter to download and upload anything that can be fetched. Do both of these first, in this order,
and say in one line what came back (e.g. "DocuSketch: 1 floor, 6 scan positions. CompanyCam: 23 photos.").

### DocuSketch (built-in browser)

DocuSketch has no API or connector; the export is pulled through the **built-in browser** (the
`mcp__remote-devices__Claude_Browser__*` tools when the session is linked to Hunter's computer; load them all with
one ToolSearch on that prefix, and read the `built-in-browser` skill first).

1. `preview_start` with `https://app.docusketch.com`. If it answers that the site isn't allowed yet, call
   `request_access` for `https://app.docusketch.com` with scope `site`, then retry.
2. `get_page_text`. If it's the sign-in page, tell Hunter to sign in in the browser pane (never type credentials)
   and wait for "done". The sign-in persists, so this is a one-time step.
3. The Projects list (`/portal-cc/projects`) shows each project card with ID, name, floors, rooms, 360° image
   count and the buttons `Download sketch`, `Generate report`, `Download`, `Share`. Projects are usually named by
   last name only ("Williams"), sometimes `Name - address - city - Recon`. Find the card by name; if it isn't on
   page 1, use the page controls or the search box.
4. Trigger the downloads with `javascript_tool` so the click lands on the right card (every card has identical
   button labels, so `find` refs are ambiguous). Pattern:
   ```js
   // hook downloads so we can see what fired
   window.__cap=[]; const oo=XMLHttpRequest.prototype.open;
   XMLHttpRequest.prototype.open=function(m,u){window.__cap.push({m,u:String(u)});return oo.apply(this,arguments)};
   const oc=URL.createObjectURL; URL.createObjectURL=function(b){window.__cap.push({blob:b.size,type:b.type});return oc.apply(this,arguments)};
   // click "Download sketch" on the card that contains the project ID
   const b=[...document.querySelectorAll('button')].filter(x=>x.textContent.trim()==='Download sketch')
     .find(x=>{let c=x;for(let i=0;i<10&&c;i++){if(c.textContent.includes('<PROJECT ID>'))return true;c=c.parentElement}return false});
   b.click(); await new Promise(r=>setTimeout(r,4000)); window.__cap
   ```
   `Download sketch` downloads the sketches zip directly (an XHR to `.../sketch/order/<id>/get/sketches/pdf`, then
   a ~100–400 KB `application/octet-stream` blob). Then click the card's `Download` button the same way: a
   dialog opens with **Sketches** (Download all / Sketches / Sketches with measurements / Verisk (Xactimate)
   sketches), **Images** (Download all / 360° images / Cubic images), Scoping, Reports and Comments. Click
   **Images → Download all** (screenshot the dialog and click the link to the right of the "Images" heading);
   it fires `.../tour/<id>/images/all` and a zip of 20–70 MB. Wait ~6 s and check `window.__cap` for the blob.
5. The browser saves to Hunter's Downloads folder, not the workspace. Call `get_device_info`, request
   `~/Downloads` with `device_request_folder_access` (one request, reason "pick up the DocuSketch export"), then
   `device_list_dir` and `device_stage_files` on:
   - `Tour_<projectId>_Order_<orderId>_all_sketches<digits>.zip` (take the newest one; repeated clicks make
     duplicates with different digits)
   - `<projectId>_<Project name>_all_images.zip`
   They land under `/mnt/user-data/uploads/Downloads/`. Extract each zip into its own empty folder.
6. What's inside:
   - sketches zip: `<id>v2.ESX`, `common_<floor>.png/jpg`, `measurements_<floor>.png/jpg` (room name + L x W),
     `image_wall_measurements_<floor>.png/jpg` (every wall length, doors and windows). The ESX is normally the
     **encrypted** kind, so expect `read_esx.py` to say "no sketch found" and take measurements from the two plan
     images (see step 1). DocuSketch labels rooms by the scan-position name ("Master Bed", "Master Bed #2"...
     even when #4 is the bathroom and #5 is the hall), so rename rooms by what the photos show.
   - images zip: one equirectangular 360° JPG per scan position at the top level (`<Room> <floor>.JPG`,
     ~5 MB each) and six cube faces per position under `<floor>/<Room>/`. Downsize the panos to ~1600x800
     with PIL and view every one; they are the fastest way to see finishes, damage extent and what was pulled.
7. A DocuSketch share link (`app.docusketch.com/player/...`) is only the 360° viewer; use the project in the
   Projects list instead.

If the built-in browser isn't available (session not linked to his computer, or the tools can't reach the
desktop app), say so in one line and ask for the two zips.

### CompanyCam (connector)

Use the **CompanyCam connector** (`mcp__CompanyCam__*`), not the browser. Projects are named
`<job#> - <Last name> - <street> - <city> - <type>` (e.g. `3234 - Williams - 20021 E 48th Place - Denver - Recon`).

1. `search_projects` with the house number or job number (a last name like "Williams" matches dozens of unrelated
   projects and the result is huge). Note the project `id` and `photo_count`. Also look for a sibling mitigation
   project at the same address (`- WTR`, `- MIT`, `- Mold`): its photos show the pre-demo finishes. `photo_count`
   can read 0 right after a job is created; if it does, re-check before concluding there are no photos, and
   `list_projects` (newest first) shows the current counts.
2. `list_project_photos` with the project id. The result is large (3 KB per photo); when it's saved to a file
   instead of returned, parse it with Python and keep only `id`, `captured_at`, `creator_name`, `description` and
   the `web` URI per photo.
3. `view_photos` in batches of 10 ids (`variant: "web"`) and look at every photo. Note for the scope: what was
   removed (carpet strips, toe kick, baseboard, drywall cuts), materials and profiles, and anything the notes
   don't mention (dog damage, a different carpet on the stairs). Keep the photo ids: the adjuster photo report in
   step 6 is built from them.
4. Gallery links (`app.companycam.com/galleries/...`) still work in the browser when the connector isn't
   present: open the link, click a thumbnail, step through the lightbox. Never report that a link couldn't be
   used without trying.

What the photos can't show (a garage ceiling that wasn't scanned, baseboard quantities) is asked for in one
AskUserQuestion before pricing, since those answers move the number most. If Hunter is away, assume the typical
case (a 20' x 20' two-car garage, baseboard at the vanity/toilet only) and flag it.

## 1. Read the inputs

- **Measurements (iPhone scan, use first)**: when the job has a Keystone Scan file (`room-scan-<job>-<date>.json`,
  usually in `sketch/`), run `python scripts/read_scan.py <file> --json rooms.json`. It prints each room's ceiling
  height, floor SF, wall SF (doors, windows and openings taken out), floor perimeter LF (doorways out: the baseboard
  run) and ceiling perimeter LF, measured with the iPhone's LiDAR, plus the doors, windows and the fixtures it saw
  (tub, toilet, vanity...). Use those numbers as they are; the heights are measured, so no 8' assumption. If the user
  gives a different height, pass `--height "Kitchen=9"`. Its "Room notes" lines are what Hunter typed on a room in the
  app (damage, materials, what's being replaced): use them with the walk transcript, and ask when they leave something
  open. Curved walls are measured along the curve, and a wall with a sloped or vaulted top counts its real area.
  Stairs, railings and anything else the scanner can't see are listed under the room as Hunter added them (steps,
  width and rise; railing LF, baluster count and height): use those counts for the stairs and railing lines, and ask
  when stairs or a railing show in the photos or transcript but not in the scan. The matching `room-scan-....png` is the floor plan with
  every wall's length: use it as the job's sketch page (`sketches`). Rooms that weren't scanned still come from the
  DocuSketch floor plans below.
- **Measurements (DocuSketch floor plans)**: DocuSketch's .ESX is encrypted and can't be read, so don't open or ask
  for it. Take the measurements from the floor-plan images (`measurements_<floor>.png` for room sizes,
  `image_wall_measurements_<floor>.png` for wall lengths) or DocuSketch's PDF: rooms are length x width, floor
  perimeter is 2 x (L + W), walls are perimeter x height minus doors and windows. DocuSketch draws every room at an
  8' ceiling: if the user gave real heights use them, otherwise carry on at 8' and list it as an assumption, because
  walls change with height and floors don't. Check the images are actually this property (room names and layout
  match the photos) before using them; a mismatched image has come through before. Watch for rooms whose
  labelled rectangles overlap (an L-shaped living/dining) or that include a stairwell (deduct the stair opening
  from a hall/landing), and don't count the overlap twice.
- **DocuSketch photos in the job folder**: when Hunter hasn't walked the job, the DocuSketch 360° panoramas
  saved in the Keystone job's `sketch/` folder (`<Room>__<n>_<floor>.JPG`, plus six cube faces per shot) are the
  best view of the whole space. Download them, make a contact sheet, and crop the panoramas where detail is
  needed. Work scope questions out from these and the CompanyCam photos (mitigation's annotated measurements
  included) before asking Hunter; ask only what the photos can't answer.
- Downloaded DocuSketch 360 photos come as six cube faces per shot (`f/b/l/r/u/d` jpgs). The `d` face shows the
  floor (carpet, pad, tack strip); `f/b/l/r` show the walls. Leave out frames with occupants when picking photos.
- The **claim number** is often written on a notebook or the whiteboard in a CompanyCam photo: search the
  project's photos' AI descriptions for "claim" before asking.
- **Photos**: for a zip or several images, run `python scripts/photo_sheets.py photos.zip --out photos/` and view
  the contact sheets. Open single `photo_###.jpg` files only where you need detail. Note what the photos show
  that matters for scope: materials, damage extent, texture, trim profile, cabinets, flooring type.
  **Look at the framing in every post-demo photo** where a wall is open: bottom track/plate, stud bottoms, sill
  plates and corners. Rust on steel studs or track, track pulled loose or bent, studs no longer fastened to
  the floor, and rotted, stained or delaminated wood plates are structural repairs that drywall line items don't
  cover. Scope them (see "Framing" in the scoping rules). AI summaries of CompanyCam photos mention framing only
  in passing ("a loose, bent piece of metal track lies on the floor"), so open the photos of open walls and look.
- **CompanyCam**: a shared gallery link (`app.companycam.com/galleries/...`) opens without a login; a project link
  (`/projects/...`) needs the user signed in. The gallery is built by JavaScript, so a plain WebFetch only returns
  the page shell: open it in the browser (built-in browser or Chrome), click a thumbnail to get the lightbox,
  and step through every photo. Always do this when a link is given; don't report that it couldn't be opened
  without trying the browser. CompanyCam projects usually include **before-loss photos** (furnished rooms);
  those settle the original finishes: flooring type and color, closet door style, wall texture, ceiling texture,
  mirrors, tub surround. Prefer what they show over guesses from post-demo photos.
  **Picking the right CompanyCam project**: projects are created on the mitigation side, so the number at the
  front of the name ("3288 - Henry Group Management - 15352 E Ida Dr - Centennial - WTR 12-26") is the
  **mitigation** job number. It will not match the reconstruction job number in Homebase/Keystone (#3294 there),
  and that's expected, not a typo. Don't flag it, and never use it for the `office+<job#>` Bcc. Match the project
  by address and loss instead: the suffix (`WTR 12-26`) is the loss type and month-year, so pick the project
  whose suffix matches the job's date of loss. An address can have older projects from earlier losses (an
  August "Henry Group - 15352 E Ida Dr - WTR" with no number), and Keystone's `companycamProjectId` has pointed
  at the old one before. When the linked project's dates don't fit the date of loss, use the newer project and
  say so.
- **Notes**: the estimator's notes say which rooms are affected and what's being done. They win over
  assumptions. Notes often arrive mid-task ("the homeowner also wants a price for..."); fold them in as options.
- **Walk transcript** (`notes/walks/<date> walk.md`, Hunter's recorded job walk with the customer): read the whole
  transcript, not only its summary, on every new job and every revision after a walk. Pull out every damaged
  item or condition said out loud, including offhand ones repeated in passing ("the bottom plate is out", "that's
  pretty messed up", "the studs are rusted", "it's getting wet forever"), and every fix discussed. Make a
  checklist from it. Before rendering, each line on that list must be a priced line item, a question, or an
  exclusion stated in the estimate. Never drop one silently. Something mentioned more than once is part of the
  scope, not small talk. The summary at the top of the file is machine-written and leaves things out.
- **ITEL report**: a lab analysis (Itel Laboratories) the carrier orders on a damaged material, usually flooring:
  it names the sample it tested (e.g. "Bedroom 2 carpet"), the like-kind-and-quality replacement it matched, and
  a unit price. It arrives by email from the adjuster or ITEL; Keystone saves it in the job's `files/ITEL/` with a
  summary next to it. Read every ITEL report on the job before pricing, and use each one only for the material and
  rooms it covers (see "ITEL pricing" in step 2).
- **Xactimate price list (.PLX)**: encrypted by Xactware and can't be read. Prices come from
  `references/xactimate_prices.csv` instead, which is imported each month from a rate-sheet PDF exported from
  Xactimate (`py -m estimator import-pricelist`). Pick the list for the job's market (Boulder County address ->
  COBO8X, Denver metro -> CODE8X) and set `price_list` to it. If the job's market isn't loaded (e.g. Colorado
  Springs), use the nearest one and say so in the report.

## 2. Scope the line items

Read `references/scoping_guide.md` (quantity rules, items Forefront usually includes) and skim
`references/common_items.md` (most-used items and typical prices). For each item:
`python scripts/price_lookup.py <words> [--unit SF] [--list COBO8X_OCT26]`, then copy its description and unit
exactly. It shows one price column per Xactimate price list loaded (CODE8X = Denver metro, COBO8X = Boulder County).
Price from the list for the job's market whenever the item is on it (`price_source: "price_list"`), and set
`price_list` in estimate.json to that list; use `now` from Forefront's history (`price_source: "price_book"`)
only when the item isn't on the list (`now` is the last 12 months' price, or an older one raised by Forefront's own
yearly increase; never the all-time `median`, which lags behind rising prices). If the lookup says the price list is
out of date, say so in your summary to Hunter. When two wordings exist for
the same work, pick the one on the list. Items with neither get a realistic price and
`price_source: "estimated"`. The user needs to check those, so they are flagged in the PDF and the summary.
`python scripts/price_lookup.py --components <words>` shows material / equipment / labor component costs, for
pricing a bid item or explaining a price. Run the lookups in one Bash loop and filter the output; the full
output of twenty lookups is too long to read. When Xactimate's trade summary is loaded, the lookup also shows each list
item's labor hours and material cost per unit: use them to build a price for work that isn't on the list (labor hours
x the matching labor rate from `--components`, plus material), to sanity-check a quantity of labor, and to explain
to an adjuster what a line covers.

**ITEL pricing.** When an ITEL report covers a material, that material's replacement line in the rooms the report
covers follows the report, not the price list:
- Keep the price-list description and unit for the line (e.g. the carpet or vinyl plank line), use the report's
  price as `unit_price`, set `price_source: "itel"`, and put the matched product and the report in the item note
  ("Priced per ITEL report 4412-883: Shaw Endura Plus, Amber Oak, $3.14/SF").
- ITEL prices are often material only, while price-list flooring lines are installed prices. When the report
  doesn't say it includes installation, ask before using its price on an installed line.
- Everything else stays priced as usual: removal, pad, underlayment, transitions, other materials, other rooms.
- Add the house-style sentence for it to that trade's notes ("Vinyl plank is priced per the ITEL flooring
  analysis at $3.14/SF.").
- Ask when it doesn't line up: the sample is a different material or room than the line, two reports cover the
  same material, or the report's unit doesn't convert cleanly (per SY vs per SF: 1 SY = 9 SF).

Only scope the affected rooms; sketches often cover the whole house. Group items into sections by room, plus
"General Conditions". When the notes call something optional or priced separately, give those sections an
`option` name. When something important is unclear, scope the likely answer and add a question.

Follow the General Conditions rules in the scoping guide: no supervision hours on residential jobs (any size), electrical as device
line items in each room (never electrician hours), and masking in the room it protects, not General Conditions.

Item notes print on the Xactimate PDF under the line, the way Forefront's Xactimate notes do, so write them for
an adjuster (reason or measurement), not as reminders to yourself.

### Labor minimums (every job, Hunter's rule)

Small jobs only pay properly when labor minimums are on them, so check every estimate for them before rendering,
new jobs and revisions alike. Add one **only** to a category whose own labor falls short of its minimum; a
category that reaches its minimum on its own gets none.

1. Group the line items by Xactimate category (the CAT in `references/selectors.csv` or the Recap by Category:
   Drywall, Electrical, Plumbing, Cabinetry, Finish Carpentry, Framing, Painting, Flooring...). An hourly
   carpenter line counts under Finish Carpentry (or Framing for a framer), and backing/blocking under Framing.
2. Work out each category's labor: price minus material. Use the labor hours x labor rate from the lookup when
   the trade summary is loaded; otherwise take the material cost from `price_lookup.py --components` (the
   device, board, lumber) and treat the rest of the price as labor. Detach & reset, reset and hourly lines are all
   labor. Round to the cent and keep the numbers for the note.
3. Find the minimum on the job's price list: `python scripts/price_lookup.py labor minimum --list <market>` gives
   "<Category> - Labor Minimum" (Drywall, Electrical, Plumbing, Cabinetry, Finish Carpentry, Framing, Carpet,
   Vinyl, Tile, Wood, HVAC, Finish Hardware...). Categories with no minimum on the list (painting, cleaning,
   contents, demolition, doors) get none.
4. Where the category's labor is under the minimum, add the list item in the room with that work, at
   **minimum less the labor already in the category**, the way Xactimate applies it, quantity 1 EA,
   `price_source: "price_list"`, and set `category` (e.g. "ELECTRICAL") and `group` so it prints with that trade.
   Note the math for the adjuster: "Labor minimum $322.48 less $53.02 electrical labor in the line items above".
   Its customer `trade` is the trade of the work it covers; no customer bullet of its own.
   The customer Reconstruction Estimate prints a note under any trade that carries a labor minimum
   ("Includes a $X labor minimum ...") automatically, so the trade total higher than its line items is explained.
5. When a category is close to its minimum (within about 10%) but over it, add none and say so in the report:
   Xactimate will add it when Hunter enters the estimate if its labor split comes out under.

On a converted Xactimate PDF the minimums are already Xactimate's: don't add more, but flag a small category that
shows none.

### Forefront scoping rules (these override the general guide)

- **Paint only the affected walls, per typical insurance rules — not every wall in the room.** A wall is
  affected when drywall on it was removed or patched, or when the ceiling drywall was pulled all the way to
  that wall (the corner tape and texture make the wall a repair too). A bathroom with half its ceiling pulled
  and one wall strip removed gets its ceiling and the two walls those repairs tie into, not four walls. Once a
  wall or ceiling is affected, paint that whole continuous surface (into adjoining rooms if it continues with
  no break), never just a patch. State in the line-item note which walls are counted and why.
- **Flooring**: when flooring is replaced, replace all continuous flooring of that material on that level in
  the base scope, not as an option. Don't scope flooring at all when the photos/notes show it wasn't affected.
  A different carpet (color or style) on the stairs or in another room is a break, not continuous flooring.
  **The insurance Xactimate always carries the full continuous run in the base scope** (the adjuster has to
  say no to it); the line note says the carpet runs continuously with no seam or transition and is replaced
  through to the next break. When the homeowner asks for the rest of the floor priced separately so they can
  decide, the customer documents may show that part as an option, but the insurance Xactimate still includes it.
- **Step edges get matching nosing.** Where new hard flooring (LVP/LVT, laminate, wood) ends at a step down,
  such as a sunken or raised entry or a landing, use "Stair nosing - for wood flooring" (LF) on every step edge,
  not a reducer, plus a color-matched nosing for the selected product (the manufacturer's flush stair nose,
  usually 94" pieces). Price it as a per-piece material upgrade until the supplier quotes it, and name it in the
  flooring selection. Check the photos for steps on each side of the area.
- **Garage ceilings**: 5/8" drywall, batt insulation (R-30 unless told otherwise) even when the original was
  blown-in, tape joint at the perimeter, texture, PVA seal + two coats, detach & reset lights and the opener,
  contents large room, mask per SF. Leave the overhead door and track in place unless told otherwise, and ask.
- **Non-insurance extras** the homeowner asks about (pet damage, upgrades) are options on the customer
  documents and are left out of the insurance Xactimate.
- **Insulation always gets its labor minimum.** Insulation work on a repair is almost always small, so add
  "Insulation labor minimum" (`price_lookup.py "insulation labor minimum"`) in the room with the work, worked out
  as in "Labor minimums" above.
- **Framing under a flood cut**: when the photos or walk show damaged framing (rusted or loose steel bottom
  track, rusted stud ends, rotted wood bottom plate), price its repair in its own **Framing** trade, in the room
  where it is:
  - Steel: "R&R Metal studding, 3 5/8\" wide, 16\" OC, 20 gauge" (match the width, spacing and gauge in the
    photos) for the cut length x the height of the stud damage, usually the 2' cut. This covers new track and
    new stud sections. Add "Carpenter - General Framer - per hour" for splicing the new sections to the
    existing studs under the board that stays: about 1 hour per 5 studs, 8 hours minimum for a wall run.
  - Wood: R&R the bottom plate and sister or replace the damaged stud ends with the wood framing items on the
    list, plus framer hours the same way.
  - Customer wording: what is removed, what goes back, and the note "If more of the studs are rusted above
    the cut than we can see now, we will show you and price it before continuing."
  - In a wet area (wash bay, shower, mop sink) that keeps getting wet, rust and rot at the floor are expected.
    Check the framing even when no one mentions it.
- **FRP and other sheet wall finishes** (FRP, PVC wall panels, sheet surrounds): a cut through the lower wall
  can't be patched watertight into the existing sheets. Replace the full sheet height (usually 8') on every wall
  that was cut, and remove what's left of the old sheets above the cut.
- **Whatever is mounted on a wall that's being replaced or re-paneled** has to come off and go back. Go through
  the photos of each such wall and price every item: wall cabinets, dispensers, surface-mount boxes and conduit,
  surface piping, shelving, hose reels, signage, and appliances pushed against it (washer, dryer).
- **Toilets are reset, not replaced.** A toilet is porcelain and cleans up fine, even after a Cat 3 loss, so
  don't count on insurance replacing it. Scope "Toilet - Detach & reset" when we pull it for the work, or
  "Toilet - Reset" when mitigation already pulled it, with new angle stop and supply line as usual. Replace a
  toilet only when it is cracked or broken, or when the estimator says to.
- **Tackless strip**: the Xactimate "Carpet" line already includes tackless strip, so never add "Tackless
  strip - per LF" alongside new carpet. On a repair (carpet relaid, pad replaced) never remove or R&R tack strip
  that is still down: mitigation usually lifts the carpet off it and leaves it. Price "Tackless strip - per LF"
  only for strip that was actually removed (check the mitigation invoice and photos).
- **Doors**: bypass (sliding) and interior doors are not detached for drywall or paint work; detach & reset
  them only when flooring is being replaced under them.
- **Keep paint prep simple.** Don't list hardware detach & reset for painting (towel bars, mirrors, outlet and
  switch covers, thermostats, registers, recessed-light trims, fan covers, vanity lights). Masking covers
  that. Do keep electrical items that the drywall work itself requires, such as a recessed light in a removed
  ceiling section, or garage lights and the opener when a garage ceiling is replaced.
- **Texture**: price the texture that matches the existing surface (skim coat for smooth, machine/orange peel,
  knockdown), but the customer wording and line notes say "texture to match existing" — don't promise
  "smooth" or a specific finish.
- Basic masking goes in the room it protects, never in General Conditions.
- **Cove base pulled for drying** (commercial rubber / vinyl base, common on restaurant and retail jobs). When
  mitigation peels the base and drills drying holes but cuts no drywall:
  - New cove base for every run that came off, the same kind and height that was there. Don't upsize the base
    to hide damage; the owner goes back with what they had.
  - **Torn paper = a small patch.** Pulling glued base tears the drywall paper. Add "Drywall patch / small
    repair, ready for paint" for each wall or counter face where the paper is torn, and list the faces in the note.
  - **Fill the drying holes.** Count them from the photos, or assume one hole per foot of cove base removed
    from existing drywall. Price it as drywall finisher hours with the hole count in the note. Runs where the
    drywall itself is being replaced have no holes to fill.
  - **Paint only when the damage shows above the new base.** Look at each face at full resolution: when the
    torn paper, peeled paint or holes stay within the base height, the new base hides the repair and the face
    isn't painted. When it rises above the base line, paint that whole continuous face. Say in the report which
    faces are painted, which aren't, and why.
  - Wallcovering and murals above the base: check them in the photos and say whether they were affected.
    Don't price them unless they were.
  - The removed back of a rubber base, with paint and paper stuck to the glue, can look like painted wood base
    in a photo. Find a photo of base still on the wall before deciding what kind it is.
- **A soffit or bulkhead face with any repair in it** (even one inspection cut) is painted for its full length.
- **What mitigation already pulled is only reset.** When mitigation or abatement has already removed an item
  and it is being put back, scope the reset / install / replace-only line, not detach & reset or R&R: a sink,
  disposal, dishwasher, range or refrigerator sitting in the living room is "Reset"; a countertop stored on site
  is a reset; doors already off their track are "Reset"; flooring, vapor barrier, tile and a medicine cabinet that
  are already gone are replace-only. Use detach & reset or R&R only for what is still in place when Forefront
  starts (angle stops and supply lines on the wall, baseboard still on, a shower valve trim in a wall being tiled).
  Check the latest photos item by item before choosing.
- **Flooring replacement carries the whole room's trim and cleaning**: baseboard detach & reset and paint
  baseboard on the full floor perimeter (new baseboard only where it was cut out or damaged), a detach & reset
  for each baseboard heat cover, and final cleaning in every room worked in.
- **Tile floors**: the tile quantity is the open floor, not the room's F: take out the tub or shower pan
  footprint (a standard tub is about 13.5 SF). No backer board under floor tile that sets directly on a slab.
- **Prep for wall tile stays with the tile**: the "Drywall patch / small repair" skim patches that give tile a
  flat wall are part of the tile scope, even on a job where someone else pays for drywall.
- **Use the specific item** when Xactimate has one: mirrored closet sliders are "Bypass mirrored door set",
  not the plain bypass door.
- **Carrier-facing line notes** give the reason or the measurement in Hunter's usual wording. No loss labels
  ("first loss"), no commentary about what another party is paying, unless Hunter asks for it. One scope by room
  unless he asks for it split.
- **A vanity mitigation discards is a new cabinet only.** Insurance usually pays for the vanity cabinet itself;
  the top and faucet are reused. Scope "Vanity" (cabinet, LF) plus "Install Vanity top - one sink - cultured
  marble" (or the matching top) to put the existing top and faucet back on it, keep the P-trap detach & reset,
  angle stops and supply lines. Don't add a new top, faucet or new trap unless the photos show them damaged.
- **Hardwood sand and refinish carries a standard package**, and each piece holds up when an adjuster pushes
  back. With every sand and refinish:
  - "Additional coats of finish (per coat)" on the refinished SF. NWFA calls for a sealer and then topcoats, so
    even the low end is three coats.
  - Baseboard detach & reset plus paint baseboard on the refinished rooms' perimeter, not masking: NWFA prep is
    to remove the base, and the edger has to run to the wall.
  - "Dust Containment" (8 HR per unit or work area) with Hunter's note, plus "Add for dustless floor sanding" on
    the refinished SF.
  When an adjuster asks to drop one, answer with the NWFA wording in `references/nwfa_guidelines.md`.
- **Carpet waste: scope it at F x 1.15.** Xactimate's roll-and-cut waste can run well past that, and adjusters
  (Sedgwick, for one) ask for F x 1.15 on carpet and glue-down carpet. Hunter accepts it, so start there and
  skip the revision round.
- **Measurement backup**: when someone asks why a quantity is bigger than the room, it is usually sub-rooms in
  the sketch (closets, lockers, a hall section, a vanity area) counted with the room, or carpet waste. List the
  sketch areas that add up to the quantity.

### Condos and HOA jobs

Condo jobs split between the association (and its carrier) and the unit owner (and theirs), and every
association's rules differ. Ask Hunter what the HOA covers on this job; don't assume. What is known so far:
- The first association worked this way: inside a unit the HOA covers drywall and baseboard replacement only.
  Texture, paint, flooring, tile, cabinets and plumbing are the unit owner's. Confirm it per association.
- When one unit gets both an HOA document and an owner document, no line may be on both. Build the owner scope
  as "everything in the full repair that the HOA document does not carry", and check the HOA carrier's approved
  estimate line by line: what it already paid (it has included final cleaning and heat cover resets) comes off
  the owner's.
- Customer is the management company for HOA documents and the unit owner for theirs. Name multi-party files by
  property and unit ("<Property> - Unit <number> - ...") so the parties' copies can be told apart.
- More rules get added here as jobs teach them.

### When Forefront did the mitigation (reconcile with their invoice)

Mitigation's invoice is the record of what came out, and mitigation often misses things on it. Pull it before
scoping a recon that follows our own mitigation, and reconcile line by line.
- **Find it in Homebase**: `GET /api/v1/projects?q=<last name>` lists both jobs (mitigation and recon have
  separate job numbers). `GET /projects/{id}/documents` lists the files; download one with
  `GET /api/v1/documents/{id}` (there is no `/download` route). Read the invoice detail PDF; the dry log and
  HotKey CSVs give drilled-hole counts and extraction areas.
- **Map rooms** by mitigation's room names and sizes (their "Hall Bathroom" may be DocuSketch "Main #4"), and
  say both names in the line note.
- **Never repeat a mitigation tear-out.** If they tore out the toe kick, pad or baseboard, we only install new.
- **Carpet pad** = mitigation's pad tear-out SF, priced as "Carpet pad" to match the existing pad (never High
  grade unless Hunter says so). **Carpet relay is bigger than the pad**: about 2' past the cut edge, so the old
  pad can be cut back to straight lines and the new pad seamed in. **Clean and deodorize** covers their whole
  extracted area.
- **Tack strip**: left in place when mitigation lifts carpet, so don't scope it (see the tackless rule above).
- **Baseboard**: assume new baseboard for everything mitigation removed, torn out or "detached", unless the
  saved baseboard is seen on site. Seal and paint it all.
- **Drying holes**: every hole mitigation drilled behind the baseboard gets "Fill holes created by wall cavity
  drying" (EA). Holes where nothing will cover them (closets with no base) get a drywall patch and paint
  instead, and come out of the fill count.
- **Seen on site but not on their invoice** (other rooms' baseboard, bifolds off the track, supply lines
  disconnected): keep it, with the note "Not on the mitigation invoice; seen on site."
- Cite their quantity in each line note ("their invoice: 15 LF") and recompute labor minimums afterwards.

## 3. Write the customer wording

Read `references/house_style.md`. Give every line item a `trade`, then write one `trades` entry per trade
(per option) with bullets in Forefront's wording and the standard note where one applies. Add `scopes` areas
and an `intro` only when there are optional add-ons. Agreements only: add `selections` when the user gives
product details (brand, product, SKU/color, size, photo). When the owner still has to pick finishes (flooring,
tile, doors, cabinets), add a `selections` entry per finish as an allowance: the owner's budget per unit (the
approved material cost plus O&P, less Forefront's material margin, see step 7), starting from
`price_lookup.py --components <words> --list <market>` (e.g. carpet: "Cut pile carpet - 36 oz." plus
"Carpet pad - rebond, 6 lb"; hand-entered costs such as snaplock laminate live in
`references/component_costs_manual.csv`), the quantity with waste, the allowance total, the pre-loss finish,
"Brand / product / color: To be selected by Owner", what happens over allowance, and `"viewed": "To be selected"`.

**Selection allowance pricing (always, whenever Hunter asks what the owner can spend).** The allowance is not
the raw component cost. Work it out per unit like this:
1. Material component cost from `price_lookup.py --components` for the item on the estimate.
2. Full material price = component x (1 + the estimate's material sales tax) x (1 + O&P). With 9.15% tax and
   10/10 O&P that is component x 1.3098. This is what the estimate actually bills for the material.
3. Allowance = full material price x 0.70, so Forefront keeps a 30% profit margin on it (margin on the selling
   price, not a 30% markup on cost).
Example: laminate component $2.51/SF -> full $3.29/SF -> allowance $2.30/SF. Round to the cent, multiply by the
estimate's quantity for the total, and show both the full price and the allowance when reporting to Hunter. Give
the owner only the allowance. Use the tax rate on the estimate (0 when it carries none) and say which price
list the component costs came from when it isn't the estimate's.
The owner's selections are every finish the estimate replaces new (flooring, tile, cabinets, vanity, medicine
cabinet, bath accessories, plus grout and paint colors). Items being reset (countertops, sinks, faucets,
appliances, toilets, doors) are not selections; neither is anything another party is paying for.

**Product picture for website selections (always).** When a selection's product comes from a website (Home
Depot, Lowe's, Floor & Decor, a manufacturer page, a link the owner or Hunter sent), the Agreement shows its
picture: save the product image (the swatch or room shot from the product page) to the job's scratch folder and
set `image` and `caption` on that `selections` entry (caption: brand, product, color, SKU), and put the page in a
`["Source", "<url>"]` field. If the site can't be reached from the session, ask Hunter for a screenshot or the
image file before sending the Agreement; don't send it without the picture and don't swap in a different product's
image. Selections viewed in person can use Hunter's photo of the sample the same way.

Signature blocks: the Reconstruction Agreement and any Material Selection Approval sheet carry only the
Customer / Homeowner signature block — no Forefront representative signature line.

**Selections sign-off**: when the owner needs to approve finishes before ordering (or asks for a selection sheet), fill `selections` in estimate.json as in step 3 and run `python scripts/render.py estimate.json --out <dir> --only selections`. It writes `<Last Name> - Material Selection Approval.pdf`: each selection with an owner-initials line, the selection acknowledgments from company.json, and the customer signature block only. It is separate from the three documents and isn't sent unless asked.

## 4. Build the documents

Write `estimate.json` in the format in `references/estimate_format.md`, including the Xactimate fields:
`level` (e.g. "1st Floor"), `type_of_estimate` (Water / Fire / Mold), `price_list`, `sketches` (the Keystone Scan floor plan `room-scan-....png` when there is one, else the DocuSketch
floor-plan image per floor, preferably `image_wall_measurements_<floor>.png`), and `rooms` whose names match the
section names exactly. Rooms on another level (a garage or entry on the main level when the loss is upstairs)
get `"area": "Main Level"` on their section. Then:

```
python scripts/render.py estimate.json --out /mnt/user-data/outputs
```

The skill folder is read-only; copy `scripts/` and `assets/` to the scratch folder first and run from there,
which is also where the two edits below go.

Always produce all three documents - Reconstruction Estimate, Reconstruction Agreement and Xactimate Estimate - on
every job and every revision, and deliver all three to the estimator. The Agreement at this stage is a working
copy for Forefront: it never goes to the homeowner until the price is agreed and their selections are picked
(step 7). Use `--only` only when the user explicitly asks for just one
or two. Before reporting back, confirm the script printed three `->` lines. The script prints the totals by
trade; check that they look sane (no trade at $0, no missing trades, warnings about items without a trade).

**Insurance Xactimate.** When estimate.json has option sections, also write `estimate_insurance.json` from it:
drop the non-insurance options (pet damage, upgrades) and their trades; fold any continuous-flooring option into
the base scope (`option: ""`) with adjuster-facing notes; clear `scopes` and `intro`. Render it with
`--only xactimate` into a separate folder and save it as `<Last Name> - Xactimate Estimate - For Insurance.pdf`.
That is the file the adjuster gets; the full Xactimate (with the options labelled) stays for Hunter. Keep
`estimate_insurance.json` in the outputs too.

**Insurance Xactimate.** When estimate.json has option sections, also write `estimate_insurance.json` from it:
drop the non-insurance options (pet damage, upgrades) and their trades; fold any continuous-flooring option into
the base scope (`option: ""`) with adjuster-facing notes; clear `scopes` and `intro`. Render it with
`--only xactimate` into a separate folder and save it as `<Last Name> - Xactimate Estimate - For Insurance.pdf`.
That is the file the adjuster gets; the full Xactimate (with the options labelled) stays for Hunter. Keep
`estimate_insurance.json` in the outputs too.

Markup applies to the Estimate and Agreement only, using `markup_pct` from `assets/company.json` unless the
user gives one or estimate.json sets it ("bump it up by 15%" = `"markup_pct": 15`). Say which markup you used.

### Customer-document layout rules

- **Never print the "All amounts include overhead and profit" note** (company.json `amounts_note`) on the
  Estimate or Agreement. render.py no longer prints it; don't add it back.
- **The Agreement has no half-empty pages.** render.py lets the scope, Material Selections, totals/billing and
  Waivers sections flow on without page breaks, keeps each section heading on the same page as its first block,
  and only reserves the photo column on a selection when it has a photo. Don't add `PageBreak()`s back. After
  rendering, tile all pages (`pdftoppm -r 40 -png`, paste side by side with PIL) and check that no page ends with
  more than about a quarter of it blank except the last; if one does, tighten the block that got pushed over.
- **Selections the owner has chosen are priced in, not optional.** Once the owner has picked an upgrade (a
  product, pad, paneling or paint color change), fold it into the base scope (`option: ""`) under the trade it
  belongs to and say "included in Agreement Amount" in its selection. Keep `option` sections only for things the
  owner hasn't decided on yet.
- **A short estimate goes on one page.** The Job Total & Billing block may sit at the very bottom of page 1:
  use a 0.3" bottom margin with the footer at 0.12", H2 spaceBefore 6 on that heading, 3pt table padding and
  1pt spacers in the exclusions list. Rasterize (`pdftoppm -r 60 -png`) and confirm the page count. An
  estimate with two options runs three pages; that's fine.
- The logo in `assets/logo.png` is 800px wide and makes up most of the PDF's bytes. Before rendering, shrink the
  scratch copy to 260px wide and 64 colors (`im.thumbnail((260,40)); im.quantize(64).convert("RGBA")`); it
  renders identically on screen and keeps the estimate PDF under ~10 KB, which matters for emailing (step 6).

### The Xactimate PDF

`scripts/xactimate_pdf.py` always produces Forefront's Xactimate export layout; don't build a different one:

- Letterhead on every page: logo (`assets/xact_logo.png`), **Forefront Building & Restoration**, Corporate Office,
  address, phone, IICRC number. Footer: estimate name, date, "Page: N".
- Cover (pages 1–2): Client, Property, Operator, Estimator / Position / Company with Business phone and E-mail,
  Type of Estimate, Date Entered, Price List, Labor Efficiency, Estimate; **Total Estimate**; the 50% deposit line;
  and Forefront's policy wording (Xactimate, Please consider the following 1–6). All of it comes from
  `company.json` -> `"xactimate"`; never reword it per job.
- Line items: estimate name and "Source - DocuSketchConverter" centered; General Conditions; then each level
  heading ("1st Floor") with its rooms. Each room has its dimension block, then a DESCRIPTION / QTY / REMOVE /
  REPLACE / TAX / O&P / TOTAL table with items numbered straight through the estimate and **grouped under italic
  sub-headings** (Drywall, Insulation, Electrical, Plumbing, Tub and Surround, Paint, Baseboard, Snaplock
  Laminate, Carpet, Tile, Doors and Casing, Window Trim, Cleaning ...), then "Totals: <room>". Groups come from the
  description automatically; set an item's `group` only when it lands somewhere wrong (e.g. "Thermostat - Detach
  & reset" needs `group: "Electrical"`).
- Then Total for the level, Line Item Totals, Grand Total Areas, Recap by Room, Recap by Category (Xactimate
  category names, overhead and profit, total) with the IICRC closing line, and the landscape sketch pages. No
  Summary for Dwelling or Recap of Taxes pages.

After rendering, look at a few pages (`pdftoppm -r 60 -png`, tile 3–4 pages into one image with PIL to save
reads) to confirm nothing landed in the wrong group.

### Xactimate entry sheet (when Hunter builds the Xactimate himself, or an adjuster asks for an ESX)

Only Xactimate can write an ESX, so an adjuster's request for one means Hunter types the estimate into Xactimate.
Give him the sheet to type from:

```
python scripts/entry_sheet.py estimate.json --out /mnt/user-data/outputs
```

It writes `<Last Name> - Xactimate Entry Sheet.pdf`: each room, the same italic section headings as the Xactimate
PDF, and for every line its number, CAT, SEL, ACT and CALC, with the description alongside to confirm the code.
Keep it that simple; no prices, notes or extra columns. Codes come from `references/selectors.csv`, taken from
Forefront's own rough drafts. A line with no code on file prints a shaded "?": never fill in a selector from
memory. Set an item's `calc` in estimate.json when the quantity is a formula Hunter should type (`F-13.5`,
`PF/2`, `(8*6)*2`); sketch variables (F, W, WC, PF) are filled in when the quantity equals the room's.
When Hunter sends back the rough draft of what he built (the Xactimate print with CAT / SEL / ACT columns), add
any new items to `selectors.csv`, and compare his final against yours: what he added or changed is a scoping rule
to learn.

### When the carrier already has an estimate

Before building or sending anything to an adjuster, read the whole email thread and look for the carrier's own
estimate (often a PDF attached to the adjuster's reply) and the claim number. When there is one:
- Read it with `read_xactimate.py`. Use its claim number, date of loss and price list, and its room names when
  Hunter will be supplementing it.
- Compare line by line. Most of the scope is usually there under different items (laminate where we wrote vinyl
  plank, a fiberglass unit where there was a tile surround, reset where we wrote replace). Report three lists:
  already covered, covered differently (say which is right and why, from the photos), and missing.
- Adjusters ask for supplemental items in **bold**: only the missing and changed lines are supplements.
- The fastest ESX is the adjuster's own: ask for it, so Hunter imports it and types only the supplements.
- Check the thread again right before drafting a reply. Hunter may have sent the last draft and the adjuster
  may have answered since. A draft that is no longer in Drafts (get_draft "not found", delete_draft "Message not
  a draft") was usually sent: search Sent before recreating it, and reply to the sent message. Also check whether Hunter started his own draft in the thread; say so
  rather than leaving two.

### When an adjuster asks for changes

- **Small changes go as line items, not a new ESX.** Unless the adjuster asks for an ESX, list only the lines
  that change, in Xactimate's room and wording: "Remove: <description>, <qty> <unit>" / "Add: ..." / "<line #>
  <description> should be <qty>". No prices or O&P math unless Hunter asks; the adjuster enters them in their
  own estimate.
- **Answer the adjuster's list point by point**, in their numbering. What Hunter accepts: "we can make this
  work." What he holds: say it stays, why, and the source (NWFA wording from `references/nwfa_guidelines.md`
  for hardwood refinish items). Don't commit to or argue a point before Hunter has decided it; ask him.
- **Mitigation questions go to the mitigation team** (see Company details): give the adjuster their contact,
  and in group threads write "I'll let Erick and Jess speak to the mitigation portion".

### File names

render.py names the documents by the customer's last name: `<Last Name> - Reconstruction Estimate.pdf`,
`<Last Name> - Reconstruction Agreement.pdf` and `<Last Name> - Xactimate Estimate.pdf`; add
`<Last Name> - Xactimate Estimate - For Insurance.pdf` when there are options. For a commercial customer whose
name isn't a person's ("Henry Group Management"), set `file_name` in estimate.json ("Henry Group") so the files
aren't named after the last word.

### Production handoff (every time the Agreement goes to Homebase for signature)

Sending the Agreement (or anything else) to Homebase for signature is the handoff to production: Shannon (PM) and
her Claude build the work orders and POs from it. Every time, also put a **Production Handoff** in the job's
Homebase documents:
1. Fill the `handoff` block in estimate.json (see references/estimate_format.md): job number, payer/claim,
   contacts, access, materials to order (item, spec, qty, unit, vendor, note), trade notes, suggested
   sequence, site notes, open items, and a `changes` entry for this version.
2. Run `python scripts/handoff.py estimate.json --out <dir>`. It writes `<Last Name> - Production Handoff.txt`
   (Markdown text; Homebase stores .txt, not .md): job facts, trades at a glance, materials to order, work
   orders by trade with their line items, sequence, site notes, selections, room measurements, open items and
   revision history. The line items, quantities and totals come from the estimate itself.
3. Upload it to the job: `POST /api/v1/projects/<id>/documents` with `kind=scope`,
   `title=<Last Name> - Production Handoff`, `version=<handoff.version>`, an Idempotency-Key and
   `X-Acting-User: Hunter Patterson`. Put a copy in the job's Drive folder with the other outputs.

**Any change after it's sent and resent** (scope, price, selection, schedule note): bump `handoff.version`, add a
`changes` entry saying what changed, regenerate, and upload it again as the new version, alongside the new
Agreement. Never leave Homebase holding a handoff older than the Agreement it sits next to.

## 5. Report back

Keep it short; the estimator reads this between jobs. Cover:
1. The documents created.
2. The total, plus optional add-ons, and the insurance Xactimate total when it differs.
3. Items priced without price-book history.
4. Assumptions, especially 8' ceilings, rooms left out and anything not captured by DocuSketch/CompanyCam.
5. Your questions: the few (about 3) whose answers would change the price most, with a rough dollar swing each.
   Fold the minor ones into the assumptions instead of asking.

Also keep `estimate.json` in the outputs, so changes later are quick.

## 6. Send-off email (Gmail draft)

Every job gets a send-off email drafted in Hunter's Forefront Gmail (`hunter@forefrontteam.com`, the
`Gmail_cfe6ca4b` connector — never the personal account). Create it as a **draft**, never send. Use
`includeSignature: true` so his Gmail signature is appended; if the body has to change afterwards, delete the
draft and create a new one rather than `update_draft` (updating the body strips the signature).

**Addressing**
- To: the customer email from the job page (homeowner version) or the adjuster's email (adjuster version).
- Bcc: the job's log address, `office+<job#>@forefrontteam.com` — it's in the `mailto:` link on the job page
  (e.g. `?bcc=office%2B3226%40forefrontteam.com` → `office+3226@forefrontteam.com`). This files the email to
  the job in Homebase. The job number is also the prefix of the CompanyCam project name. Ask for it if neither
  is available.
- Subject: `Your Reconstruction Estimate – <street address>` for homeowners; `<Insured last name> – <address> –
  Repair Estimate` with the claim number for adjusters.

**Voice** (match Hunter's real emails): "Hi <first name>," / "Hey <first name>,", plain and friendly, no bullet
points, no corporate phrasing, closes with "Thanks," and the signature. **Keep it short (Hunter's call): about
60-100 words for a homeowner, three short paragraphs at most.** Say each thing once. Don't walk through the
scope trade by trade (the estimate does that), don't repeat the total, don't add filler ("I hope this finds you
well", "please don't hesitate", "breaks the work down so you can see exactly...", "I'll move things forward on my
end"). Standard homeowner body:

> Hi <First>,
>
> Attached is the reconstruction estimate for <address>. The total is $<total>.
>
> <insurance line: see variants>
>
> Let me know if you have any questions.
>
> Thanks,

**Variants** (recipient × insurance), each one or two sentences:
- *Homeowner, insurance status unknown* (the default when nothing says): "Are you running this through
  insurance? If so, send me the claim number and your adjuster's info and I'll get my estimate and photos to them."
- *Homeowner, insurance claim*: "I've sent the Xactimate version to your adjuster; once they approve it we can
  get you scheduled. Your deductible is due at signing." Add that supplements can change the number if the
  adjuster's scope differs.
- *Homeowner, out of pocket*: "If it looks good, signing the agreement gets you on the calendar." Add one line on
  selections only if the Agreement has allowances.
- *Optional items*: one sentence naming them and their prices, "not in the total unless you want to add them".
- *Adjuster*: brief and professional, about 60-90 words. Claim number and loss address in the subject; in the
  body one or two sentences on anything unusual in the scope (why the walls are included, why the carpet runs
  through, texture to match) and
  a request to review or call. No restating line items, never mention markup, and don't name the price list (it
  is already on the Xactimate cover). Attach the Xactimate Estimate **and
  a photo report** (key photos with a one-line description each); the Reconstruction Estimate is not for
  adjusters. When the job has options, attach the **For Insurance** Xactimate (homeowner options are not for
  adjusters). Homeowner cc only if Hunter says so. Only draft it once there is an adjuster contact.

**Selections come before the job moves forward.** Forefront requires the owner's material selections (carpet,
tile, cabinets, any finish with an allowance) to be in before the Agreement and deposit request go out and
before anything is scheduled. In any email after approval, the next step is the selections: give the allowance
and the quantity to shop for, and say the agreement and scheduling follow once they are in. When a customer
asks whether they have to pick first, the answer is yes; never offer to schedule part of the job (demo,
drywall) ahead of the selections.

**Every email to an adjuster carries a photo report (no exceptions).** Before drafting any email to an
adjuster or carrier (first send-off, revised estimate, supplement), build the photo report and attach it with the
Xactimate Estimate. A draft to an adjuster with no `<Last Name> - Photo Report.pdf` attached is not done; check
the attachments before reporting the draft back. Name the Xactimate attachment
`<Last Name> - Xactimate Estimate - For Insurance.pdf`, and say "photo report" in the body. Save the photo
report with the job's other outputs. When Hunter says to cc the homeowner, cc them; otherwise don't.

**Photos always go out as a photo report.** Whenever an email includes photos — an adjuster send-off, a
quote request to a subcontractor, a reply to a homeowner, anything — build a photo report PDF and attach
that. Never attach loose image files, and say "photo report" in the body, not "photos attached". This holds
even for two or three photos.

**Photo report**: pick the photos that make the point of the email. For an adjuster that is the 6–12 that
justify the scope (damage, the extent of removal, before-loss finishes that set the replacement); for a
subcontractor it is the equipment or area to be priced, with every label and data plate that was
photographed. Write one plain line per photo for the reader ("Ceiling drywall removed above the tub,
approx. 4' x 6'"; "A/C coil data plate: model ..., serial ..."), put them in `picks.json` (format in the
script's docstring) and run:

```
python scripts/photo_report.py picks.json --photos photos/ --estimate estimate.json --out <outputs>
```

It writes `<Last Name> - Photo Report.pdf` on the Xactimate letterhead with client, property and claim number,
2 photos per page (`--per-page 4` for many photos). Add `"date_of_loss"` to picks.json when it's known.
Without an estimate.json, put `customer`, `address` and the rest straight in picks.json; set `title` when
the report is about one thing ("Photo Report - Furnace and Water Heater") and leave the claim number off a
report that goes to a subcontractor.

**Photos from CompanyCam** (CompanyCam connector): find the job with `search_projects` by street address (not
job number: CompanyCam uses the mitigation job number; see "Picking the right CompanyCam project"), list its photos
with `list_project_photos`, and scan them with `view_photos` at `variant: "thumbnail"` (10 per call;
photos usually have no descriptions, so they have to be looked at). Then call `view_photos` with
`variant: "original"` on the picks: each image is saved to a local file whose path is in the result, and
those files are what `picks.json` points at. Downloading the photo URLs directly does not work in a cloud
session (`static.companycam.com` is blocked).

**In the Forefront hub** (a `hub` / `mcp__hub__*` Gmail draft tool is available): pass the PDFs as file paths
in `attachments` and the hub attaches them directly and BCCs the Homebase log address itself. Skip the base64
steps below and the Chrome upload; they are only for claude.ai.

**Attachments**: homeowner gets the Reconstruction Estimate only (not the Agreement unless asked); adjuster gets
the Xactimate Estimate + photo report. If the Gmail connector's `create_draft` describes file references,
attach any file, whatever its size, by setting the attachment's `content` to
`sha256:<sha256sum of the file>:<absolute path>` and skip the rest of this section. Copy files the user uploaded
into the outputs folder first and reference that copy: references to the uploads folder can fail to attach.
Otherwise the connector
takes attachments as inline base64, which has to be typed into the tool call, so:
1. Shrink first: render with a 300–400px logo, then `qpdf --recompress-flate --compression-level=9
   --object-streams=generate in.pdf small.pdf` (aim for under ~15 KB / 20k base64 chars).
2. `base64 -w0 small.pdf > est.b64`, then `fold -w 2000 est.b64 | split -l 1 -d - chunk_` and `cat` the chunks.
3. Re-type the whole string in a Bash heredoc, `tr -d '\n'`, and `cmp` it against `est.b64`; also `base64 -d`
   it and `cmp` against the PDF. A mismatch is usually one inserted or dropped character: find the first
   differing index with Python, print 20 chars either side from both files, fix it with `sed` on the typed
   copy, and re-verify. Only when both match, pass the same string as `attachments[0].content`
   (`mimeType: application/pdf`, `filename: "<Last Name> - Reconstruction Estimate.pdf"`).
4. A decode error from the connector means a transcription slip — don't resend blind; re-verify.
Files too big for that path (Xactimate PDFs with sketches, photo reports): save them to the outputs folder and
attach through Claude in Chrome (`file_upload` into the Gmail compose's file input, which accepts files from the
session's outputs folder) when the extension is connected (`list_connected_browsers` returns it); otherwise
create the draft without them and tell Hunter exactly which file to drag on.

Report the draft in one line (recipient, bcc, subject, what's attached, what still needs attaching).

## 7. After the price is agreed: selections first, then the Agreement

Forefront's order is fixed, and the Agreement never goes out early:

1. Estimate sent (step 6).
2. Price agreed: the adjuster approves the Xactimate (insurance jobs), or the homeowner says yes (out of pocket).
3. **Selections email** to the homeowner: what they need to pick and the budget for each.
4. Homeowner picks. Record each pick in `selections` in estimate.json (brand, product, color, price).
5. Reconstruction Agreement rendered with those selections and sent for signature; deposit and scheduling follow.

So when someone asks "what's next" on an approved job, or asks for the Agreement before the picks are in, draft
the selections email instead and say why. A job with nothing for the owner to choose (drywall and paint to match
existing only) skips steps 3-4; say so rather than inventing selections.

**What goes on the list.** Every finish in the agreed estimate that the owner has to choose: flooring (wood,
laminate, vinyl, carpet, tile), wall tile, cabinets, countertops, doors, fixtures, and paint colors where a
surface is being repainted. Things matched to existing (texture, baseboard profile, ceiling tile, trim paint)
are not selections; name them in one sentence so the owner knows there is nothing to pick there.

**The budget** is what the owner may spend per unit on the material. It is NOT the approved material price.
The math, always in this order:

1. Start from the approved material price per unit (below).
2. Add O&P, because the insurer pays O&P on the material too: x (1 + overhead + profit), 20% at Forefront
   (`overhead_pct` + `profit_pct` in `assets/company.json`).
3. Take out Forefront's material margin: x (1 - `material_margin_pct`), 30% unless Hunter gives another.
4. Round down to the cent.

$5.51 approved -> $6.61 with O&P -> $4.62 budget. `python scripts/price_lookup.py --budget 5.51` prints it.

The approved material price it starts from:
- An ITEL report covers the material: its per-SF price ("Shaw Albright, 5" oak, $5.51/SF").
- Otherwise: the material component for the grade in the estimate line, from
  `price_lookup.py --components <words> --list <market>` (e.g. "Carpet - High grade" -> "Carpet - High grade -
  Allowance"; "Tile floor covering" at average grade -> "Ceramic/porcelain floor tile"; hand-entered costs are in
  `references/component_costs_manual.csv`). Never start from the installed line price; it includes labor.
- If the adjuster approved a different grade or price than Forefront wrote, start from what was approved.

Rules for the number the owner sees:
- Only the budget goes in the email and in the Agreement's `selections` allowance. Never show the approved
  price, the margin, or how the budget was worked out, and never call the budget "what insurance approved".
  Call it "your material budget".
- The budget is the shelf price before sales tax. Forefront pays the tax, so the real margin lands a little
  under the target; if Hunter wants the margin held after tax, divide the budget by (1 + the local rate).
- Pad, underlayment, setting materials and grout are included in the job and are not part of the budget; say so.
- In the report to Hunter (not the email), list approved price -> budget for each selection, and flag any line
  where the owner has already been shown the approved material price (an ITEL price in an Xactimate note they
  were copied on), since they may ask about the difference.

For each selection give: where it goes, the like-kind product or grade, the budget per SF (per LF / EA
where that is the unit), and the area being covered so they can tell a supplier how much (floor SF; mention that
Forefront orders the waste). Paint colors have no budget: ask for the color name/brand or offer to color match.

**The email** is a Gmail draft like step 6 (Forefront account, signature on, bcc `office+<job#>`, never sent).
Subject: `Selections for your repairs – <street address>`. Hunter's voice: open with the news that the estimate
is agreed, say that picking finishes is the next step, then one short paragraph per selection (plain sentences,
no table), then what happens when they go over or under budget (over: we price the difference before ordering
and it is the owner's cost; nothing is ordered until they approve), how to send picks back (reply with brand,
product, color and a link or photo, or ask to see samples), and what comes after (the Agreement with their
selections written in, then deposit and scheduling). Do not attach the Agreement and do not ask for a signature
or deposit in this email. Leave out supplements, markup and anything about payment of other invoices.

When the picks come back, fill `selections`, re-render (`--only agreement`, plus `--only selections` when a
Material Selection Approval sheet is wanted), and draft the Agreement email.

## 8. Production handoff note (Homebase, for Shannon)
Whenever an Agreement is put together or revised for a job going ahead, post a short handoff note to the
job's Homebase feed for Shannon Hoag and her Claude, who run production from it. Do it every time, without
being asked. Post a fresh note when the scope or selections change later, saying what changed.
- **How**: `POST https://homebase.forefrontteam.com/api/v1/projects/<job uuid>/notes` with headers
  `X-Acting-User: Hunter Patterson`, `Idempotency-Key: note-<job#>-handoff-<date>`, `Content-Type:
  application/json`, and body `{"body": "...", "prefix": "🧮 Estimating hub", "mentions": ["Shannon Hoag"]}`.
  The proxy supplies the key. Find the job uuid with `GET /api/v1/projects?q=<job#>`. Post the Agreement to
  the job's Documents first (`POST /projects/<uuid>/documents`, `kind=contract`, a `version` per revision) so
  the note can point to it.
- **What goes in it**: only what a production lead couldn't guess from the line items. Plain text with short
  ALL-CAPS headings and dashes, written to be read by Shannon and parsed by her Claude:
  - **Price / paperwork**: which document is the contract, with its version, total and deposit. If an
    insurance estimate differs from what the homeowner signed, which one we're working to and "invoice only the
    work actually done". Who the owner is, who made the selections, and anything about the customer that
    shapes decisions (selling the house, tight budget).
  - **Unusual scope**: anything that departs from a plain remove-and-replace. For example: re-using materials
    (lifting flooring from one room to patch another, the owner's spare boxes and where they are), items reset
    rather than replaced (toilets), door swing changes, homeowner-requested items that aren't in the insurance
    estimate, and rooms that are deliberately left alone.
  - **Selections**: every finish with brand, product, color, model/SKU, quantity and where it's from, plus the
    hardware finish.
  - **Check before ordering**: anything still to be measured or confirmed on site (drain location, vanity-top
    drilling, base footprint), with what to order for each answer.
  - **Allowances**: which items are expected to run over and go on a change order.
- Report the note in one line (job, who was mentioned, the headings).

## 9. Project Handoff email + project brief (Homebase Documents, for Shannon's Claude)
When the customer has signed and paid and the job goes to production, Hunter sends a **"Project Handoff"**
email. Each time that happens, whether you draft it or Hunter says it went out, also upload a **project
brief** to the job's Homebase Documents. Shannon's Claude reads it to catch up on the whole job in one place.
Do it without being asked.
- **Handoff email** (Gmail draft only, never send). Use Hunter's wording:
  - Opening: "Your project is officially set up and ready to move into the next phase. From here, Shannon will
    be your Project Manager and main point of contact. Shannon will review your contract, get your materials
    ordered, and handle scheduling. She'll keep you updated on timing as things come together. I've copied her
    on this email. Feel free to reply directly to her with any questions going forward. Thanks again for
    trusting us with your project!"
  - Recipients: to the customer; cc the other owner(s), shannon@forefrontteam.com and kristi@forefrontteam.com;
    bcc office+<job#>@forefrontteam.com. Use `includeSignature: true`.
  - Attach the **signed** agreement. It's the `kind=contract` document created by "Homebase" after signing; the
    last page shows the signature. Get it with `GET /api/v1/documents/<id>`.
  - Check Sent mail first, so a handoff isn't drafted twice.
- **Project brief**: upload to `POST /api/v1/projects/<uuid>/documents` with `kind=report`, title
  "<Last name> <job#> - Project Brief (for production)", and an `Idempotency-Key`.
  - Homebase refuses .md files. Write the brief in Markdown but upload it as **.txt** (`text/plain`).
  - Before writing, read the job's Homebase notes, the documents list, the email threads with the customer and
    the final estimate JSON. Check every fact against them.
  - Sections:
    - **TL;DR**: the signed contract version, total and deposit, and that earlier versions are superseded. The
      cause of loss and the rooms affected. The customer's goal and constraints (selling, budget, deadline).
      Contacts and roles. Carrier and claim number, and whether the owner is going ahead before approval.
    - **How we got here**: a dated timeline table covering the walk, each estimate sent, selections, every
      revision and why it changed, signature and deposit, and the handoff.
    - **Two estimates, don't mix them up** (when there's an insurance estimate): both totals, what each
      includes, which items are homeowner-only, ITEL status, and "invoice only the work actually done".
    - **Scope as signed**: by area, with the unusual items called out, then every selection (brand, product,
      SKU, quantity, allowance) and the hardware finish.
    - **Check before ordering / scheduling**: numbered list. Include mismatches inside the signed paperwork,
      such as stale wording left from an earlier version or a line-item size that differs from the selected
      product, and say which one wins.
    - **Where to find things**: Homebase documents and notes by title, and the email thread subjects.
- After uploading, report the document title and id in one line.

## 10. Handover lives in Homebase

**Handover lives in Homebase.** Everything left for whoever picks the job up next (production, Kristi,
Shannon, another person's Claude) goes on the job in Homebase, never in CompanyCam, a local file or a chat reply
alone. Homebase's API is at `https://homebase.forefrontteam.com/api/v1` (`GET /api/v1/docs` is the reference;
the session's proxy adds the key, so send `X-Acting-User: Hunter Patterson` and an
`Idempotency-Key` on every write). Find the job with `GET /projects?q=<job#>` and use its `id`. On a job someone
else worked, read its notes, documents, orders and budget before changing anything.
- **Files go in the job's Documents section.** Upload every finished document there when it is made:
  `POST /projects/:id/documents` as multipart with `file`, `title` and `kind` (`contract` for the Agreement,
  `estimate` for the Estimate and Xactimate, `report` for a photo report, `scope` for scope notes). Emails
  bcc'd to the log address only file their attachments once they are sent, so a draft does not count.
- **Scope notes go in the job's notes.** `POST /projects/:id/notes` with `prefix: "📐 Estimating handover"`.
  Write it to be read cold: the agreed price and how it was reached, the scope room by room including what was
  removed and why, the owner's selections, sub quotes and what was decided, the orders and budget, open risks,
  and the remaining steps. Add a one-line dated update with `POST /projects/:id/hold-notes` while the job is in
  Proposal Submitted.
- **Work orders and purchase orders.** Read `GET /projects/:id/orders` and `/budget` first: production often has
  drafts from the first estimate, and those are revised (`PUT /orders/:orderId/lines`,
  `PATCH /orders/:orderId/details`), not duplicated. Where none exist, raise one draft per sub with
  `POST /projects/:id/orders` (`work_order` for a sub's labor and the materials the sub buys, `purchase_order`
  for materials Forefront buys). Leave `vendorAccountId` null: Kristi and Shannon assign contractors, so name
  any sub who quoted in the order notes instead. Every line carries its quantity, rate and a `details` note
  with the measurement, finish, sequence and anything the sub must not do. Point lines at the budget line for
  their trade and keep the budget lines in step with the orders. Put away (`POST /orders/:orderId/delete`) an
  order the final scope no longer needs and say so in the notes. Never send an order, and never use
  `acceptance/send` (it emails the customer and raises a QuickBooks invoice) unless the estimator says to.

## Company details

`assets/company.json` holds Forefront's name, address, billing schedule, exclusions, waivers, agreement
terms, default markup, and the `"xactimate"` block (letterhead, estimator details, cover wording, IICRC line);
`assets/logo.png` is the customer-document logo and `assets/xact_logo.png` the Xactimate letterhead logo.
`references/price_book.csv` is generated from Forefront's past Xactimate estimates (no customer data) by
`py -m estimator build-skill` on the estimating PC. `references/xactimate_prices.csv` (every line item on the
current Xactimate price list, REMOVE and REPLACE split) and `references/component_costs.csv` come from
`py -m estimator import-pricelist <items.pdf> --components <components.pdf>`. Re-uploading the rebuilt skill
refreshes prices.

**Mitigation team** (questions about mitigation scope, drying, invoices or what mitigation removed go to them):
- Jessica Gustafson, Mitigation Director: jessica@forefrontteam.com, cell 720-415-1174, office 303-660-6216.
- Erick (EQ): eq@forefrontteam.com.