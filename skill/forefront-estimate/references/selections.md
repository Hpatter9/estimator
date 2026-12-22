# Selections: budgets, picks and upgrades

A selection is any finish the estimate replaces new: flooring, tile, cabinets, countertops, vanity, medicine cabinet,
bath accessories, doors, fixtures, grout and paint colors. **Not selections**: things being reset, things matched to what is
there (texture, trim profile, ceiling tile), and anything another party pays for.

## The owner's budget (allowance)

The budget is what the owner may spend per unit on the finish product itself. It isn't the raw component cost.

1. Material cost per unit, in this order: the ITEL report's price when one covers it; the grade the adjuster approved,
   if it differs from ours; else the material component for that grade from
   `price_lookup.py --components <words> --list <market>` (hand-entered costs are in
   `references/component_costs_manual.csv`). Never the installed line price: it includes labor.
2. Full material price = material x (1 + the estimate's material sales tax) x (1 + O&P).
3. Budget = full material price x 0.70. Forefront keeps a 30% margin on the selling price (not a 30% markup on cost).
   Round to the cent, then times the estimate's quantity for the total.

Example: laminate component $2.51/SF, 9.15% tax, 10/10 O&P: full $3.29/SF, budget $2.30/SF. With no tax on the estimate use 0.

- **No material cost on file** (vinyl plank often has none): ask Hunter for it. Never borrow another material's.
- **Only the finish product is in the budget (Hunter).** Pad, underlayment, thinset, grout, edge trim, backer, transitions
  and tax stay in our price. Don't offer them as money to spend.
- Tell Hunter the full price and the budget, and which price list it came from. **Give the owner only the budget**, called
  "your material budget". Never show the approved price or the margin, how it was worked out, or call it "what
  insurance approved". If an ITEL price was already in a document the owner saw, tell Hunter.

## In estimate.json

One `selections` entry per finish. The Agreement and the sign-off sheet print them.
- Still to pick: budget per unit, quantity, allowance total, the pre-loss finish, "Brand / product / color: To be
  selected by Owner", what happens over the allowance, and `"viewed": "To be selected"`.
- Picked: brand, product, SKU / color, size, room and wall, what it replaces.
- **From a website: always show its picture (Hunter).** Save the product image, set `picture` to its path, add a
  caption and a `["Source", "<web address>"]` field. If the site is blocked, ask Hunter for a screenshot. Never use a
  different product's picture.

## Selections email (after the price is agreed)

A Gmail draft in Hunter's voice (SKILL.md, section 6), Bcc the job's log address. Subject:
`Selections for your repairs – <street address>`.
- Open with the news that the estimate is agreed and that picking finishes is next.
- One short paragraph per pick, plain sentences: where it goes, the like-kind product or grade, the budget per SF / LF /
  EA, and the area to shop for. Say Forefront orders the waste.
- **Make it easy**: a few real product links near the budget, a store or two, and matching parts. Check that parts fit
  each other (door to base, drain side, grout to tile) and that sizes come from the job.
- Say what needs no picking. Paint: ask for color name and brand, or offer to match.
- Over budget: we price the difference first, it is the owner's cost, and nothing is ordered until they approve. Under
  budget: nothing changes; don't bring it up.
- How to answer: brand, product, color and a link or photo, or ask to see samples. Then: the Agreement with their picks,
  then deposit and scheduling.
- Don't attach the Agreement, ask for a signature or deposit, or mention supplements or markup.
- If Hunter wants a **text**, keep it to a few lines with one simple choice.

## When the picks come back

1. Copy the product, color and link from the owner's own newest message. A transcript is not a source for a product
   name. If two messages differ, ask.
2. **Match each pick to its room and wall**, and to what is there now. When a message and the estimate disagree about
   where it goes, ask; never put it in both. When a wall gets a new finish, ask whether what hung on it goes back.
3. **Under the budget: leave the estimate alone (Hunter)** and tell him the difference. **Over it: an upgrade** for the
   difference only.
4. **Owner upgrades are one lump sum each (Hunter)**: quantity x (picked material price less the material already in the
   base line), one LS line in an option section, no line items. A second coat for a color change is an upgrade. An
   unquoted price is a placeholder: mark it and list it for Hunter. On an owner-only upgrade version offer to skip the
   Xactimate file.
5. Put the exact product on the estimate line too, then re-render the Agreement.

## Sign-off sheet

When the owner has to approve finishes before ordering: fill `selections` and run
`python scripts/render.py estimate.json --out <dir> --only selections`. It writes
`<Last Name> - Material Selection Approval.pdf` with an initials line per selection and the customer's signature only. It
is separate from the four documents and isn't sent unless asked.
