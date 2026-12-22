# Photo report

Any email with photos carries them as this PDF. Every email that takes an estimate, a revision or a supplement to an
adjuster has one (Hunter's rule). Property managers and companies get one with their estimate too.

1. **Pick the photos that make the point.**
   - Adjuster: the 6 to 12 that justify the scope: damage, extent of removal, before-loss finishes that set the
     replacement.
   - Supplement: at least one photo per ask, caption starting with the item and the estimate line number it supports,
     a wide shot and a close one. A blurry photo loses the ask.
   - Sub: the equipment or area to be priced, with every label and data plate.
   - Leave out frames with people in them.
2. **Write one plain line per photo** for the reader: "Ceiling drywall removed above the tub, approx. 4' x 6'"; "A/C coil
   data plate: model ..., serial ...". Say only what the photo shows. If one of our photos works against an ask, tell
   Hunter before anything goes out.
3. Put them in `picks.json` (format at the top of the script) and run
   `python scripts/photo_report.py picks.json --photos photos/ --estimate estimate.json --out <outputs>`.

It writes `<Last Name> - Photo Report.pdf`, 2 photos a page (`--per-page 4` for many). Add `"date_of_loss"` when known.
The date on it is the estimate's; set `"date"` in picks.json for another one.
Without an estimate.json, put `customer`, `address` and the rest in picks.json. Set `title` when it is about one thing
("Photo Report - Furnace"), and leave the claim number off a report for a sub. USAA has limited attachment size: keep it
under 7 MB there.
