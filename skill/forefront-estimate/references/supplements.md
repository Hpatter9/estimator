# Supplements and replies to the carrier

Use this when the carrier has written its own estimate, an adjuster asks for changes, or Hunter wants to ask for more. The
goal is a short list of asks the adjuster can say yes to.

**Rules that never bend**
- Drafts only. **Show Hunter every ask and every concession before anything goes out.** He decides both.
- Ask only for work this loss needs and the evidence shows. A weak supplement can lower the approval.
- Never state as done something nobody confirmed. Never hide a fact that cuts against an ask.
- Reconstruction only. Leave mitigation questions to the mitigation team.
- Never mention our markup or margin. Don't send invoices or the signed contract without Hunter's yes.

## 1. Read

1. **The whole thread, to the newest message.** Look for the carrier's estimate, the claim number, the adjuster's own list,
   and any answer already given. Hunter may have sent the last draft.
2. **What kind of paper is it?** A line-item estimate; a summary of loss with no lines (ask for the full estimate); an image
   with no text (read it by eye); our own total accepted as one line (nothing to compare).
3. `python scripts/read_xactimate.py theirs.pdf --json theirs.json`. It reads the common carrier layouts and names the
   carrier. **If it exits with an error, stop using its output**: no items or totals that don't tie means it misread. Read
   the pages by eye, type the lines you need, and say in the report that you did.
4. Take the claim number, date of loss, price list and room names from their real cover page, not from the sample page in a
   State Farm guide.
5. Read our estimate.json, the photos, mitigation's invoice and the walk again for the items that will be in question.
6. A Liberty / Safeco estimate isn't Xactimate: compare scope and quantity, not its unit prices.

## 2. Compare

`python scripts/compare_estimates.py ours.json theirs.json --rooms aliases.json --out compare.json`

`aliases.json` matches the room names, ours first: `{"Primary Bath": "Master Bathroom", "Hall": ["Hallway", "Hall Closet"]}`.
Run it once without, look at both plans for the rooms it couldn't match, fill the file and run it again. Then go through each list it prints and look at
the lines yourself. Most of the scope is usually there under another item (laminate for vinyl plank, a fiberglass unit for a
tile surround, a reset for a new one).

| List | What to do |
|---|---|
| Removed but not put back, or a reset with nothing to sit on | **Ask first.** It is a gap in their own logic: "Your estimate removes the tile but has no line to put it back." |
| Inconsistent with their own prices | Ask: "Line 40 prices the office carpet at $0.95/SF. Every other room uses $2.70/SF." |
| Missing from theirs | Run the test below |
| Covered differently | Decide from the photos which item is right. Ask only if ours is, and the difference is real money |
| Short quantity | Check the measurement first, then ask with the math |
| Priced low | Ask only if the item or grade is wrong. A different price-list month is one total for Hunter, not an ask |
| Theirs higher, or ours missing it | Add it to ours. Labor minimums, sales tax, light and fixture installs, texture and trim are the usual ones |
| O&P | See below |
| Not reconstruction (mitigation, pack-out, abatement) | Take it out of both before comparing totals |

- Check texture, paint and cleaning in every drywall room: they may have it in some rooms and not in others.
- Check whether a bid and line items cover the same work.
- **Never hand Hunter a version below the carrier's number without saying so.**
- Give Hunter: already covered; covered differently (which is right, and why, from the photos); missing; what they pay that we
  lack; and both reconstruction totals on the same basis.

## 3. Test each ask

Answer yes, no or unknown, with the photo or the document, for each:
1. Was it there before the loss?
2. Does a clear photo show it? (A blurry one was refused.)
3. Did this loss cause it? Know the cause of loss. A dry reading or a sample cut in our own photo works against us.
4. Is it still unpaid? Not in mitigation's bill, and not part of another line they pay.
5. Is it like for like, not an upgrade?
6. Did the owner, a dated photo or mitigation confirm it (done, planned, or not needed)?

**A "no" doesn't go out without Hunter's OK. An "unknown" is a question to him first.** If something was thrown away, say so in
the first request, by whom, with the photo or the invoice line.

## 4. What carriers push back on

These are different adjusters' opinions, not proof the line is wrong, and carriers differ. Keep our scoping rules. Have the reason
ready, or tell Hunter the line is likely to be cut.

| Line | What they say | What supports it |
|---|---|---|
| Tape joint with "per LF up to 2'" drywall | Included | Concede. Fair only with drywall by the SF |
| P-trap with a sink, supply line with a toilet or faucet | Included in the install | Some pay it. Say the old one was disturbed or removed |
| R&R stop or supply line mitigation took | Install only | Concede the removal |
| Undamaged stops, supplies, P-trap | D&R, not R&R | Hunter has let it go |
| Faucet D&R with sink D&R; the same appliance twice | Included, duplicate | Concede |
| Door slabs off for carpet | Not needed | Concede |
| Casing with a prehung door, bifold hardware, tackless with carpet | Included | Concede |
| Furnace service | Maintenance | Hunter has let it go |
| Supervision | Not owed | Concede on residential |
| Final cleaning | Not owed, or twice with floor cleaning | Construction dust in that room. Never both |
| Floor protection | Put the floor in last | New floor goes in before other trades finish |
| Two coats | One is enough | New drywall and new trim need primer and two coats. Not for touched-up surfaces |
| Whole-wall paint | Paint the patch | The surface is continuous, no break to stop at |
| Heavy floor prep | Slab is flat | Photo of the high spot, else normal prep |
| Baseboard length | Counted behind cabinets or a shared wall twice | Fix our math first |
| Insulation, greenboard, waterproofing, metal trim | No proof, or an upgrade | Before photo, mitigation's tear-out line, or the code |
| Carpet through a door or up the stairs | Stops at the opening | No seam or break, photo from both sides |
| Finish coats, baseboard off, dust containment on hardwood | Extra | `nwfa_guidelines.md`. Hold these |
| Carpet waste | Over F x 1.15 | Concede down to F x 1.15 |

**Worth asking for when left out**: final construction cleaning, masking and prep, floor protection over new flooring, a thrown-away
vanity, drying-hole fills, transitions.

## 5. O&P

Ask when they paid none, or left it off lines, and the work left in their approved scope has several trades. Use facts:
- the trades actually left, by name, and any specialty sub;
- the order the crews have to work in, and whether people live there;
- that Forefront coordinates and warranties all of it as the general contractor;
- the carrier's own O&P wording, quoted from their papers;
- the amount.
Some carriers leave O&P off contents, cleaning, appliances and plumbing even when they pay it elsewhere. Don't argue O&P on a one-trade
job.

## 6. Write it

1. **First line our estimate up with theirs**: add what they caught and we missed, fix our own mistakes, and take out what Hunter
   concedes. Do it in a copy: `"file_name": "<Last> - Revised"`, today's date, its own folder, never over the approved or sent
   file. Tell Hunter what changed and the new total. Don't attach it to anything until he agrees.
2. Show Hunter a table: the ask, their line, quantity, amount, the evidence, the six answers; then the concessions; then the
   questions. **STOP until he answers.** If he isn't there to answer, write the supplement as a draft for him:
   `python scripts/supplement_pdf.py supplement.json --out <outputs> --draft` prints it marked DRAFT with every open check in red. It
   never goes to the carrier.
3. Write `supplement.json` (format in `references/supplements_format.md`) and run
   `python scripts/supplement_pdf.py supplement.json --out <outputs>`. It makes `<Last> - Supplement Request <n>.pdf`: our added and
   changed lines in **bold**, their related lines beside them with their line numbers, and a separate supplement total. A bid
   goes in with the lines it replaces.
4. Make the photo report with captions by item and line number (`photo_report.md`).
5. Draft the email in the adjuster's thread, keeping its subject (State Farm's shared mailbox wants only the claim number). Bcc the
   job's log address. Homeowner cc only if Hunter says so, and if they are copied, explain it to them first in two sentences.

The email, in Hunter's voice (SKILL.md, section 6):

> Hi <First>,
>
> Thanks for getting this over. I compared it to ours and I'm fine with <what we accept>. I'm asking you to add the items below
> back to your estimate:
>
> 1. Kitchen, base cabinets, 12 LF. Your estimate resets the sink and the dishwasher but has no cabinets for them to sit on.
> 2. Office, carpet, line 40. It's priced at $0.95/SF and every other room uses $2.70/SF.
>
> I also corrected <our own mistake>. The supplement and photo report are attached.
>
> Can you let me know if you can approve these, or which ones you can't and why?
>
> Thanks,

Keep it to about 100 words: the total asked for and the three largest items. The PDF lists the rest, so don't repeat it line by
line. Attach the supplement and the photo report only. One sentence of reason per ask: a gap in their own estimate, a measurement, a photo by number, or a guideline you have actually
read. Hunter can also offer to match their number once the scope is agreed. That offer is his to make.

## 7. When the adjuster answers, or sends their own list

- **Answer point by point, in their numbering.** "We can make this work" for what Hunter accepts. For what he holds: it stays, why,
  and the source. Don't argue or commit to a point he hasn't decided.
- **Small changes go as line items, not a new estimate**: "Remove: <description>, <qty> <unit>", "Add: ...", "Line 40 should be 160
  SF". No prices or O&P math unless he asks for it.
- **Mitigation questions**: "I'll let our mitigation team speak to the mitigation portion", with their contact from the job card.
- A request for an ESX: ask for theirs, so Hunter imports it and types only the changes (other_paths.md, "Entry sheet").
- Sort every item: **approved / refused, with their reason / open / conceded**, and keep that list with the job. Don't ask again for
  a refused item without new evidence.
- Rebuild ours from their newest version. List for Hunter the scope that was dropped and what the owner may now have to pay, and ask
  before giving up anything the owner expects.
- When the total is agreed, rebuild the customer's estimate and agreement: they still show the old number.

## 8. After it is agreed

Corrections go out as short changes against the agreed line numbers, and nothing else:

> Remove (lines 14-16 on the agreed estimate): ...
> Add: ...
> Nothing else on the agreed estimate changes.

Say plainly what the mistake was (listed as a reset, but the cabinets were thrown away during mitigation) with the photo.

## Sending limits seen so far

- USAA: at most 10 attachments, 25 MB each and 30 MB a message (7 MB a file in one case); PDF, image, Word or Excel only, no ESX.
- Several carriers ask for new items in bold. The supplement PDF does that.
