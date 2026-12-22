---
name: "forefront-estimate"
description: "Forefront Building + Restoration's estimating workflow. Scopes, prices and writes reconstruction estimates from room scans, DocuSketch floor plans, walk transcripts, job notes and photos, and produces the Reconstruction Estimate, Reconstruction Agreement, Itemized Estimate, Xactimate-format PDF, photo report and Gmail drafts. Also compares ours with an insurance carrier's estimate and writes supplements, replies to adjusters, converts Xactimate PDFs, and handles selections, change requests and production hand-off notes. Use this whenever someone wants to write, price, scope, convert, revise, compare, supplement, re-send or email a reconstruction / repair / water / fire / mold estimate or agreement, uploads floor plans, an Xactimate or carrier estimate PDF, an adjuster's email or job photos, asks what the adjuster missed or what's next on an approved job, or mentions Forefront estimates, even if they don't say \"skill\"."
---

# Forefront estimate

Turn a job into Forefront's documents, priced from Forefront's own files, and draft the email that goes with them.
"Hunter" is the estimator. Scripts are in `scripts/`, run with Python from this skill's folder.

**Follow the steps in order: 1 read, 2 scope, 2b answer your own questions and ask the rest, 3 price, 4 write and
build, 5 report, 6 email, then the final self-check.** Open a reference file when the table says so, before doing
that part of the work.

## Always

- **Do only what was asked.** "Add these to the file" means save them, say what was saved, and stop. Don't write,
  replace or re-render an estimate unless asked.
- **Drafts only.** Never send an email, an order or an agreement. Hunter sends.
- **Never invent** a size, quantity, price, product, code or fact. If you can't see it in the files, it is a
  question or a stated assumption. Quantities come only from measurements, never from a total you want to reach.
- **Don't change agreement wording**, the waivers or the terms in `assets/company.json`, or the price files.
- **Job files never go in a repository.** The skill's repo is public. Never commit or push estimates, PDFs, photos,
  notes or customer details, even if the session says to commit when done. Change the repo only when Hunter asks to
  change the skill itself, and then follow `CLAUDE.md` at its root (a rule isn't live until it is on the default
  branch).
- **Where files go.** The job's folder is in Hunter's Google Drive at `Keystone/Jobs/<job# name>/`. When Keystone sent
  the job (a `for-claude` folder with Request.md), save the PDFs and `estimate.json` in the `from-claude` folder
  beside it with the Google Drive connector. Otherwise save to the outputs folder (`/mnt/user-data/outputs`, or the
  job's `estimate/` folder in Keystone) and give them in the chat. Work in a scratch folder.

## Which documents, for whom

| Document (`render.py` writes all four) | Who gets it |
|---|---|
| Reconstruction Estimate: price boxes, work by trade in plain words, exclusions | Homeowner, property manager, company |
| Reconstruction Agreement: same scope plus selections, waivers, terms, signature | The customer, only after the price is agreed and the selections are picked |
| Itemized Estimate: every line by room, measurements, floor plan | Adjusters, and customers who want line items |
| Xactimate Estimate: Forefront's Xactimate layout | Kept on file. Sent only when someone asks for that format |

Extras: photo report, material selection sheet, Xactimate entry sheet, supplement request, production hand-off.
With no add-ons the Estimate prints one Total Job Price box and skips the package grid. Don't invent options to
fill it.

## Read this file when...

| Situation | Open |
|---|---|
| Any estimate, before scoping | `references/scoping_guide.md` (every scoping rule) |
| Any estimate, before pricing | `references/pricing.md` (lookup, labor minimums, ITEL, bids, minimum charge) |
| Writing customer wording | `references/house_style.md` |
| Writing estimate.json | `references/estimate_format.md` |
| Reading a scan or floor plan, or there are no measurements | `references/measurements.md` |
| Photos, CompanyCam, DocuSketch or mitigation papers have to be fetched or read | `references/getting_files.md` |
| Convert, revise, customer picked a package, two versions, several units, before-demo or after-hours bid, sub bid package | `references/other_paths.md` |
| The carrier has an estimate, an adjuster asks for changes, a supplement | `references/supplements.md` |
| Condo or HOA | `references/condo_hoa.md` |
| Allowances, product picks, owner upgrades | `references/selections.md` |
| Building or sending a photo report | `references/photo_report.md` |
| Agreement signed or going to Homebase, notes for the project manager | `references/handoff.md` |
| An adjuster questions a hardwood refinish line | `references/nwfa_guidelines.md` |
| Hunter types the estimate into Xactimate himself, or wants an ESX | `references/other_paths.md`, "Entry sheet" |
| You are not Claude, or a tool named here is missing | `references/other_tools.md`, first |

## Pick the path

- **New job**: steps 1 to 6.
- **Convert** a Forefront Xactimate PDF into the customer documents: other_paths.md, then steps 2b, 4, 5 and 6.
  Skip step 3: its prices stay as they are.
- **Revise**: edit the saved `estimate.json` in place. Never rewrite the scope from scratch. Read the newest
  messages and walks (step 1), do 2b for what the change touches, then 3 to 6. See other_paths.md, "Revise".
- **Supplement or adjuster reply**: supplements.md.
- **Price approved, "what's next", "send the agreement"**: step 7.

## 1. Read everything first

Read all of it before you scope or price anything. Say in the chat what you read and what was missing.

1. **Newest messages.** Every email thread and text with the owner, adjuster and property manager, up to the newest
   one. Search by the person's address, the job number, the street and the `office+<job#>` log address, not one
   thread. Note the date of the newest message you found.
2. **Every walk transcript** (`notes/walks/<date> walk.md`), whole, not only the machine-written summary at the top.
   List every damaged item, every fix and every promise said out loud, including offhand ones ("the bottom plate is
   out", "I'll get you a price on that"). Something said more than once is scope, not small talk. **Compare the extent
   as well as the item**: "all these walls", "the whole room", "so it matches" against your quantity. When Hunter says
   "that's it" for a room, scope only that. If a walk happened and the transcript isn't there, say so, and
   redo the scope from it when it arrives.
3. **Hunter's notes.** They win over assumptions. A pasted Homebase job page gives the customer, address, email and job number.
4. **Measurements**: a Keystone Scan first, else DocuSketch's plans, else an earlier Forefront job on the same unit
   (measurements.md). A room missing from the plan is unmeasured: ask, never carry a guess forward.
5. **Photos**: every one. Contact sheets to sort, then the full-size photo for condition, framing, labels and
   finishes. Before-loss photos settle what was there (getting_files.md).
6. **Mitigation's invoice, drying log and before photos.** They are the record of what came out. If mitigation was
   done and they aren't on the job, ask for them. An estimate written before demolition is preliminary.
7. **The carrier's estimate**, any **ITEL report**, earlier Forefront estimates on the address, and sub bids.

Before leaving this step make three short lists in the chat:
- **Openings**: every place mitigation opened (room, surface, size, photo), including island backs and adjoining walls.
- **Room by room count**: every cabinet, shelf, door, knob, light, railing, fixture and appliance seen in the photos,
  each marked in place / stored on site / gone / not affected.
- **Promises and requests** from the walk and the messages.

## 2. Scope

Open `references/scoping_guide.md` and follow it. Write the plan room by room; don't run price lookups, write
estimate.json or render yet. Scope only affected rooms, one section per room plus "General Conditions". Scope what
the loss and the evidence support, nothing extra. **When something is unclear**: if a photo, note, plan or the walk points to
an answer, scope it, say it is an assumption and put it on the open-questions list. If nothing shows the item exists or
gives its size, leave the line out and put its rough price in the question.

Three slips cause most of the corrections, so check them now:
- **Reset needs proof.** Reset only what a photo, note or message shows is still on site and sound. Gone, thrown away
  or ruined means new.
- **Every opening gets its whole chain**: framing if damaged, insulation if it had any, drywall, tape, texture,
  primer, paint for the whole surface, baseboard.
- **Every item on the three lists from step 1** is a line, an option, a question, or "not in scope because ...".

## 2b. Answer your own questions, then ask the rest once

This step is not optional, in any tool, for new estimates, conversions and revisions alike.

1. **List the open questions**: materials, which walls or rooms, how far the damage goes, heights, counts, finishes,
   who pays, missing sizes. For each, note what evidence would settle it.
2. **Go back through everything with the list in hand**: full-size photos, the whole transcript (search the room, the
   material, and "wet", "replace", "match", "keep"), scan room notes, plans, texts, emails, ITEL, the job card, earlier
   estimates.
3. **Settle what the files answer**, and note where you found it ("Bath tile goes to 48 in.: photo_014"). Settle only
   what you can point to. A likely guess stays a question.
4. **Go again** until a whole pass settles nothing new. Each answer can change other lines.
5. **Ask once, before pricing.** Send Hunter one message: the room-by-room scope, where each room's size came from,
   the assumptions, and every remaining question that would change a line or a quantity, biggest effect on the price
   first, with a rough dollar effect. Usually about three. For each say what you already checked, and **show the photo**, cropped or marked, when
   it is about something visible. Things to check on every job: who pays (carrier, HOA, owner); rooms in and out;
   replace, reset or clean; what mitigation removed and whether it was kept; whether what is under the finish is
   sound; what a photo can't show (ceiling layers, insulation); finish, brand and whether it is still sold; rooms
   sized from photos.
6. **STOP and wait** for the answers, or for Hunter to say go ahead. Then build once. Small points become stated
   assumptions, not reasons to wait. If nobody can answer in this run, build by step 2's rule for unclear
   items and put the questions first in the report. (`"preliminary": true` is for an estimate written before demolition.)

If no question would change a line, say so and carry on.

## 3. Price

Open `references/pricing.md`. Write the lines into `estimate.json` as you price them (`references/estimate_format.md`).
In short:

1. Look items up together, copy the description and unit exactly, and take the price from the job's market list:
   `python scripts/price_lookup.py "tape joint" "texture machine" "seal prime paint" --list CODE8X_OCT26`
   (CODE8X = Denver metro, COBO8X = Boulder County). Forefront's history (`now`) is only for items the list lacks. An
   item in neither gets a realistic price and `price_source: "estimated"`.
2. **ITEL pricing**: a material an ITEL report covers is priced from the report, in the rooms it covers only. Its price
   is usually material only, so add the list's install labor. See pricing.md, "ITEL pricing".
3. **Labor minimums, on every job (Hunter's rule).** After the scope is settled run
   `python scripts/labor_minimums.py estimate.json --list <market>` and add the lines it gives, for each trade whose
   own labor falls short. Work out by hand any trade it says it can't. Insulation is checked every time.
4. **Company minimum (Hunter): $1,000** on an out-of-pocket job. If the total is less, bring it to $1,000 and say so
   in the email in one line. Don't do this to an insurance estimate without asking.
5. **Markup** only when Hunter gives one. Never change it between versions on your own.

## 4. Write, check and build

1. **Wording**: open `references/house_style.md`. Give every line a `trade`, then one `trades` entry per trade with
   plain bullets and the standard note where one applies.
2. **Finish estimate.json**: fill `level`, `type_of_estimate`, `price_list`,
   `claim_number`, `rooms` whose names match the section names exactly, `selections` for each finish the owner still has
   to pick (`references/selections.md`), and `sketches` with each room's place on the
   plan (check each shading with `scripts/highlight_room.py`).
3. **Check**: `python scripts/check_estimate.py estimate.json`. Fix every `WRONG:` line; render.py refuses to build
   until you do. Read every `LOOK:` line and fix it or explain it in the report. Never change a true quantity or
   price just to quiet a warning: put `"checked": "<why it is right>"` on that line.
4. **Build all four documents, on every job and every revision**:
   `python scripts/render.py estimate.json --out <outputs>`. Use `--only` when Hunter asks for just some, and for a copy
   for the carrier (`--only itemized,xactimate`) or extra work an owner asked for (`--only estimate`). Use the skill's
   scripts; never write your own PDFs. Confirm one `->` line per document and read any `!` line.
5. **Look at the PDFs** (`pdftoppm -r 60 -png`): total the same on every one (a markup is only on the Estimate
   and Agreement), no trade at $0, nothing under the wrong
   heading, each room shaded on the plan, nothing marked optional once it is accepted.

File names come from the customer's last name, or the whole name for a company or association. No "Attn:" and no
contact's name on a company job unless Hunter asks. Set `"file_name"` for a job with several parties.

## 5. Report back

Keep it short; Hunter reads this between jobs.
1. The documents, and the total plus each add-on. If anyone named a target (a budget, the carrier's number), give our
   total, the target and the difference. Never move a quantity to reach it.
2. **Your questions first if any are open**, each with what you checked and its photo.
3. What you settled yourself that moved the price: what, and where you found it. One line each.
4. **Measured / from photos / not priced**: which sizes are guesses, and what the biggest one is worth in dollars.
5. Items priced as `estimated` or from an undated history price, in one sentence; assumptions (8' ceilings, rooms left
   out); the price list if out of date or not the job's market.
6. Labor minimums added. When one costs more than the work that triggered it, say so: "item $X + minimum $Y = $Z".
7. Promises from the walk still owed. Markup used, if any. If a small out-of-pocket job looks thin, say so.
8. On an approved claim: approved amount, our total, the difference and the deductible, with two or three ways to
   close the gap if we are over.
9. On a revision: old total, new total, the changes that moved it with before and after quantities, and two or three
   sentences Hunter can text.

Always hand over `estimate.json` with the PDFs it made. Keep one current set of files; name any superseded ones and
offer to clear them, never delete without a yes.

## 6. Send-off email (Gmail draft)

Every estimate gets a send-off email **drafted, never sent**, in Hunter's Forefront Gmail (the address in
`assets/company.json`, never his personal account), unless the request says no emails: then put the text in the report. Let
him see the estimate first. Attach only what is listed here. State only facts the files show; the rest is a question to him.

**Addressing**
- **Thread**: search for an existing thread about the job first and reply in it. The person writing in it is the
  recipient, even if the job card names someone else. On a claim with a known adjuster, make two drafts, one to the
  adjuster and one to the homeowner. Check Sent before redrafting (a missing draft was usually sent) and
  whether Hunter already started one in the thread.
- **To**: the customer (homeowner version) or the adjuster (adjuster version).
- **Bcc**: the job's log address, `office+<job#>@forefrontteam.com` (job 1234 is `office+1234@...`). Use the Homebase
  job number (in the job page's mail link and at the front of the job folder's name), never the CompanyCam one. Ask if you
  don't have it.
- **Subject**: `Your Reconstruction Estimate – <street address>` for homeowners; `<Insured last name> – <address> –
  Repair Estimate` with the claim number for adjusters. In a reply keep the thread's subject.

**Voice** (match Hunter's real emails): "Hi <first name>," / "Hey <first name>,", plain and friendly, no bullet
points, no corporate phrasing, closes with "Thanks," and his signature. **Keep it short (Hunter's call): about
60-100 words for a homeowner, three short paragraphs at most.** Say each thing once. Don't walk through the scope
trade by trade (the estimate does that), don't repeat the total, don't add filler ("I hope this finds you well",
"please don't hesitate", "breaks the work down so you can see exactly...", "I'll move things forward on my end").
Standard homeowner body:

> Hi <First>,
>
> Attached is the reconstruction estimate for <address>. The total is $<total>.
>
> <insurance line: see variants>
>
> Let me know if you have any questions.
>
> Thanks,

**Variants** (recipient x insurance), each one or two sentences:
- *Homeowner, insurance status unknown* (the default when nothing says): "Are you running this through insurance? If
  so, send me the claim number and your adjuster's info and I'll get my estimate and photos to them."
- *Homeowner, insurance claim* (say "I've sent" only if the adjuster's email exists; otherwise "I'm sending"): "I've sent the itemized version to your adjuster; once they approve it we can get you
  scheduled. Your deductible is due at signing." When it applies: it is the version written to get
  everything covered, finishes can be changed after approval, and supplements can change the number.
- *Homeowner, out of pocket*: "If it looks good, the next step is picking your finishes, then signing the agreement
  gets you on the calendar." Drop the finishes part when there is nothing to pick.
- *Minimum charge*: one plain line that it comes to our $1,000 minimum charge.
- *Optional items*: one sentence naming them and their prices, "not in the total unless you want to add them".
- *Either/or choice*: say which one is priced and what the cheaper one saves.
- *The customer asked specific questions* (why, testing, risks, cheaper way): after the total, answer each one in a
  sentence or two. This one may run longer. Still no filler.
- *Sand, stain or finish in a lived-in home*: how long they must be out and that the kitchen may be unusable. Hunter
  confirms the days.
- *Property manager or company*: Reconstruction Estimate plus a photo report. If a coworker reviews it first, draft to
  that reviewer alone; after they say yes, draft to the customer in the existing thread with the reviewer copied.
- *Price changed after the customer agreed to one*: what was added, its cost including any labor minimum, old and new
  total. Hold the Agreement until they say yes.
- *Agreement or deposit*: check the thread and Homebase for money already paid, ask Hunter how to credit it, and state
  the deposit still due.
- *Adjuster*: brief and professional, about 60-90 words. Claim number and loss address in the subject; in the body one
  or two sentences on anything unusual in the scope (why the walls are included, texture to match) and a request to
  review or call. No restating line items, never mention markup, don't name the price list, don't use the word
  "mold" (Hunter); describe the material and the water damage. If the job really is mold work, tell Hunter you left
  the word out, and never deny it if the adjuster asks. Attach the Itemized Estimate **and a photo report**. The Reconstruction Estimate is never for
  adjusters. Homeowner cc only if Hunter says so; in the report, offer it.
- *Adjuster, supplement or reply to their list*: numbered items are allowed and it may run longer. Say what we accept
  first, then each ask with its room, quantity and one reason, then "Can you let me know if you can approve these, or
  which ones you can't and why?" The full pattern is in `references/supplements.md`.

**Selections come before the job moves forward.** The owner's picks (carpet, tile, cabinets, any finish with an
allowance) must be in before the Agreement and deposit request go out and before anything is scheduled. In any email
after approval the next step is the selections: give the material budget and the quantity to shop for, and say the
agreement and scheduling follow once they are in. When a customer asks whether they have to pick first, the answer is
yes; never offer to schedule part of the job ahead of them.

**Attachments**
- Homeowner: the Reconstruction Estimate only (not the Agreement unless asked). Adjuster: the Itemized Estimate and
  the photo report, every time an estimate or revision goes to them (Hunter's rule); with a supplement, the supplement
  PDF and the photo report. Stop if the photo
  report is missing or a room has no measurements.
- **Photos always go out as a photo report**, even two or three, to anyone. Never loose image files or a CompanyCam
  link; say "photo report" in the body. How to build one: `references/photo_report.md`.
- In Keystone, pass the PDFs as file paths; it attaches them, adds the Bcc and the signature itself. With the Gmail
  connector, use `includeSignature: true` and set each attachment's `content` to
  `sha256:<sha256 of the file>:<absolute path>`; never type base64. If a file won't attach, make the draft without it
  and tell Hunter which file to drag on.
- To change a body later, make a new draft and offer to delete the old one; updating strips the signature and the
  attachments.

**Report the draft**: the link to open it, the account it is in, To / Cc / Bcc, subject, what is attached, what still
needs attaching, and the text.

## 7. After the price is agreed

The order is fixed: price agreed, then selections, then the Agreement, then the deposit and scheduling.
1. **Compare** what was approved with what we wrote. Rebuild every document that still shows the old total.
2. **Selections email** with a budget per pick (`references/selections.md`). A job with nothing to pick skips this.
3. **Owner's version**, if they want something different from what the carrier approved (other_paths.md, "Two versions").
4. **Agreement** with the picks written in. Set `accepted_options`. Nothing may still say optional.
5. **Production hand-off** each time an Agreement goes to Homebase for signature, and again on every change
   (`references/handoff.md`).

## Final self-check

Answer each one yes before you hand anything over. A "no" sends you back to that step.
- [ ] I read the newest message, every walk transcript and every photo, and said what was missing.
- [ ] Every opening, every counted item and every promise is a line, an option, a question or "not in scope because".
- [ ] Every reset is backed by something showing the piece is on site and sound.
- [ ] Every drywall repair has paint for its whole continuous surface; every drying hole is filled.
- [ ] Floors: continuous run included, a transition or nosing at each edge, fixtures netted out, shared floor counted
      once, nothing mitigation already tore out.
- [ ] No supervision hours on a residential job, no electrician hours, no tackless strip with new carpet, no $0 lines.
- [ ] Prices from the job's market list; labor minimums checked trade by trade, after the last scope change.
- [ ] I asked the price-changing questions before building, or said why I couldn't.
- [ ] check_estimate.py shows no WRONG, and I dealt with each LOOK.
- [ ] The total is the same in every PDF I opened, apart from a markup Hunter gave, and matches estimate.json.
- [ ] On a revision, compare_versions.py shows nothing dropped that I can't explain.
- [ ] No customer document names an adjuster's price, a sub's bid, our margin or how an allowance was worked out.
- [ ] The email is a draft, in the Forefront account, with the right attachments, and the photo report if it goes to an
      adjuster.
- [ ] Nothing about the job went into a repository.
