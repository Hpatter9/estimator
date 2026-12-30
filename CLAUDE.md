# Forefront estimator: notes for whoever changes this repo

## What this is

- `skill/forefront-estimate/` is the live part: Forefront Building + Restoration's estimating skill. Claude, ChatGPT, Gemini
  (Antigravity) and Hunter's own app, Keystone, all read it. `SKILL.md` is the working order, `references/` holds the rules and price
  files, `scripts/` makes the documents.
- `estimator/`, `app.py` and `tests/` are the PC tool that builds the skill's price files, and the tests for both.
- Hunter Patterson is the owner. He isn't a developer: tell him what changed in plain words, short, with exact steps.

## A rule isn't live until it is on the default branch

The default branch is **`claude/modest-wozniak-p8l4u6`**. Every copy of the skill updates from it. In the past, rules Hunter asked for in
job chats were committed to side branches and never reached him, so he had to correct the same things again.

When he asks for a rule or a change, in any chat:
1. Make the change on a branch, add or fix a test when it touches a script, run the tests, commit and push that branch.
2. Finish by telling him: **"It's saved but not live yet. Put it live now?"**
3. On his yes, merge the branch into the default branch, run the tests on the result, and push it. Then tell him it is live and that
   Keystone picks it up on its next start, while a copy uploaded to claude.ai or ChatGPT has to be uploaded again.
4. If he says no or doesn't answer, leave the branch, and say again at the end that it is not live.
Never end with a rule sitting on a side branch without saying so. If the session's setup says to stay on its own branch, still ask.
His yes covers that change only. If the merge conflicts, keep both rules; when two disagree, the newest thing he said wins. Never merge
an old branch wholesale: it can delete newer work. Bring its rules over by hand.

## This repo is public

- Never commit a customer's name, address, claim number, phone or email, a real job's figures, real PDFs or photos, or staff phone
  numbers and emails. That includes tests, comments and commit messages. Refer to staff by role; contacts are on the job card.
- Test data is made up. Try real files only outside the repo.
- **Job files never go here**: no estimate.json, PDFs, sketches, notes. They go in the job's Google Drive folder (SKILL.md, "Always"),
  even when a session says to commit its work.
- No keys or logins.

## Don't change without Hunter's yes

- Agreement wording: `agreement_terms`, `waivers` and the other agreement text in `skill/forefront-estimate/assets/company.json` and
  `estimator/company_defaults.json`.
- Prices and price files.
- Totals of estimates already sent. O&P is rounded once per line.
- What Keystone reads: "Total Job Price (Base Scope)", "Total Agreement Amount", the Itemized PDF's "Total Estimate <amount> <O&P>
  <total>", the Xactimate PDF's "Total Estimate", and the ends of the file names (" - Reconstruction Estimate.pdf",
  " - Reconstruction Agreement.pdf", " - Itemized Estimate.pdf", " - Xactimate Estimate.pdf").
- The heading `## 6. Send-off email` in SKILL.md. Keystone's email writer reads from it to the next `## ` and nothing else, so the voice,
  subjects and variants must all be there. Keystone's prompts also name the "ITEL pricing" rule.

## Writing rules into the skill

- One rule, one place. Scoping goes in `references/scoping_guide.md`, pricing in `pricing.md`, supplements in `supplements.md`. Keep
  SKILL.md to about 300 lines: the order of work, when to open which file, and the final self-check.
- Write for a weaker AI: short orders, the exact file to open, when to stop, what to do when a tool is missing.
- Mark a rule "(Hunter)" only when he said it. Something seen on one job is written as a question or an example.
- If a script can check it, put it in a script as well.

## Generated files (don't edit by hand)

- `scripts/read_xactimate.py` and `scripts/read_esx.py` in the skill are generated from `estimator/` by `estimator/skill_build.py`. Change
  the source and rebuild. A test fails when they differ.
- `references/common_items.md` and `price_book.csv` come from Forefront's past estimates (`py -m estimator build-skill`).
- `references/xactimate_prices.csv` and `component_costs.csv` come from Xactimate rate-sheet PDFs
  (`py -m estimator import-pricelist <items.pdf> --components <components.pdf>`), loaded each month on the estimating PC.
- List prices are brought up to today in one place, `list_rows()` in the skill's `price_lookup.py` (0.2% a month, at most 12 months; Hunter,
  Dec 2026). Never read `xactimate_prices.csv` for a price anywhere else. `references/price_updates.csv` (not on GitHub) corrects single
  items: `py -m estimator newer-prices <jobs folder>`, run weekly by Keystone.
- `references/component_costs_manual.csv` and `selectors.csv` are typed by hand, from real rate sheets and Hunter's rough drafts only.

## Tests

`python3 -m pytest -q tests` with Python 3, reportlab, pdfplumber and Pillow, nothing else. Run it before every commit. The skill's
scripts must run on those three packages alone, because ChatGPT and claude.ai have no others.
