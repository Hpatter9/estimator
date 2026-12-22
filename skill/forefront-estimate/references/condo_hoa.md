# Condos and HOA jobs

Condo work splits between the association (and its carrier) and the unit owner (and theirs), and every association's rules
differ. **Ask Hunter what the HOA covers on this job. Don't assume.**

- One association so far worked this way: inside a unit the HOA covers drywall and baseboard only. Texture, paint, flooring,
  tile, cabinets and plumbing are the owner's. Confirm it each time.
- When one unit gets both an HOA document and an owner document, **no line may be on both**. The owner's scope is
  everything in the full repair that the HOA's document doesn't carry. Check the HOA carrier's approved estimate line by
  line: what it already paid (it has included final cleaning and heat cover resets) comes off the owner's.
- Watch the small ones: a drywall patch or skim coat for tile counts as drywall to the owner's carrier.
- The customer is the management company or the association for HOA documents, and the unit owner for theirs. Use the
  association's full legal name from the emails.
- **How to build the two**: scope the whole repair room by room first and mark each line HOA or owner. Then make one
  estimate.json per payer, each in its own folder with its own `customer` and `file_name`. Price, check and render each
  one, and run the labor minimums on each. Last, put the two lists side by side: every line of the full repair is on
  exactly one of them.
- **One payer for two units** (one association, one claim) is one estimate: `"units": true`, each unit its own `option` and
  `area`, `"file_name": "<Property> - Units 204 and 104"`. Ask before splitting it.
- Don't write what the HOA or an owner covers, or that someone must move out, as a fact until Hunter or a document says so.
- Name the files by property and unit: `"file_name": "<Property> - Unit <number>"`.
- **More than one loss or payer**: keep the split in your working file by tagging each line, but ask what the adjuster wants
  before sending. One scope by room is the usual answer. No line note says which loss or who else pays.
- Ask how many drywall layers the ceilings have.
