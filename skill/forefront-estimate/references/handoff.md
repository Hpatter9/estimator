# Handing the job to production

Two different things. Don't mix them up:
- **Production Handoff**: a document for the project manager (PM) and her AI, who build work orders and purchase orders from
  it. This file.
- **"Project Handoff" email** to the customer after signing and deposit: Keystone drafts it in Hunter's own words. Write one
  only when he asks; check Sent first, copy the PM, attach the signed agreement.

## When (Hunter: always)

Every time an Agreement goes to Homebase for signature, and again every time it is changed and resent. Homebase should never
hold a hand-off older than its Agreement. Offer it if you made the Agreement and Hunter sends it himself. Refresh it once more when
the customer has signed and paid, so the project manager can catch up from one document.

## What to write

`<Last Name> - Production Handoff.txt`: plain text with short headings, readable cold by a person or an AI. Take quantities and
totals from estimate.json, and check every other fact against the emails, notes and documents. Homebase stores .txt, not .md.

1. **Contract**: which document and version is the contract, its total and deposit, and that earlier ones are superseded.
2. **Who**: payer, claim number, contacts and roles, access, who made the selections, and what shapes decisions (selling, a
   deadline, a tight budget).
3. **How the price was reached**: walk, estimates sent, each revision and why. If the carrier's estimate differs from what the
   owner signed: both totals, what is only in one, and "invoice only the work actually done".
4. **Scope by room or trade**, with the unusual called out: re-used materials and where they are, items reset rather than
   replaced, door swing changes, owner-only items, rooms left alone.
5. **Materials to order**: item, spec or SKU, quantity with unit, vendor, color. Allowances likely to run over.
6. **Check before ordering**: what still has to be measured, with what to order for each answer. Name any mismatch in the signed
   papers and which one wins.
7. **Sequence**, sub quotes and what was decided, what was promised, open items.
8. **Version and what changed** since the last one.

Leave out our margin and how an allowance was worked out.

## Where it goes

**Everything for whoever picks the job up next lives in the job on Homebase**, not in CompanyCam, a local file or only in the
chat.

- **Ask first**: show Hunter the hand-off and what you are about to post. Post on his yes.
- With Homebase access: its API reference is at `GET /api/v1/docs`; find the job with `GET /projects?q=<job#>`. Send an
  `Idempotency-Key` on every write. Upload with `POST /projects/<id>/documents` (`kind=scope`, a `version`). A short note with
  `POST /projects/<id>/notes` that names the document and what is unusual, mentioning the PM.
- Finished documents belong in its Documents too: `contract` for the Agreement, `estimate` for estimates, `report` for a
  photo report. Attachments on a draft aren't filed until the draft is sent.
- Without access: save the file with the PDFs and tell Hunter to add it to the job's Documents.
- On a job someone else worked, read its notes, documents, orders and budget before you change anything.

## Work orders and purchase orders (only when asked)

Read the job's orders and budget first. Revise existing drafts; don't make doubles. One draft per sub: a work order for labor
and what the sub buys, a purchase order for what Forefront buys. Leave the contractor unassigned and name any sub who quoted in
the notes. Each line has quantity, rate, measurement, finish, sequence and what not to do, on the budget line for its trade.
**Never send an order**, and never use Homebase's acceptance / send step: it emails the customer and raises an invoice.
