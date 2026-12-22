# Estimator

Drafts new reconstruction estimates from **your past Xactimate estimates**, your **job notes**, and the project's
**room measurements** (a Keystone room scan, or DocuSketch's floor plans). Then it writes them up as your **Reconstruction Estimate** and
**Reconstruction Agreement**, an Xactimate-style PDF, or Excel.

```
Xactimate PDFs ─────────► library: line items + the prices you've charged
Reconstruction Estimates/Agreements ─► style examples: how you word things for customers
                                │
notes + room sizes + photos ─► Claude scopes line items & quantities ─► prices from your history
                                                                         │
                                         Claude groups into trades + writes customer bullets
                                                                         │
            Reconstruction Estimate · Reconstruction Agreement · Xactimate-style PDF · Excel · CSV
```

## Use it in Claude (no install): the forefront-estimate skill

`skill/forefront-estimate/` is a Claude skill: upload it once and anyone on your Claude account (or your
team, on Team/Enterprise plans) can write estimates from claude.ai or the Claude phone app. Drop in the
room scan (`room-scan-....json` and its picture) or DocuSketch's floor plan pictures or PDF, notes and a zip of
photos, or an Xactimate PDF, and Claude produces the Reconstruction Estimate, Agreement, Itemized Estimate and
Xactimate-style PDFs. It can also compare your estimate with a carrier's and write the supplement. It doesn't need an API key, and nothing needs to be installed.

DocuSketch's **.ESX files are encrypted and can't be read**, so nothing here asks for one.

The skill prices from **your price book**: every line item from your past Xactimates with the prices you
charged (no customer names or addresses). To refresh it after importing more estimates on this PC:

```powershell
py -m estimator build-skill        # -> dist\forefront-estimate.skill
```

then upload `dist\forefront-estimate.skill` in Claude (**Settings → Capabilities → Skills → Upload**),
replacing the old one. Your markup setting goes into the skill too.

## Easy setup (Windows)

1. Get the code onto your computer: either `git clone https://github.com/hpatter9/estimator.git`, or on
   GitHub click **Code → Download ZIP** and unzip it somewhere like `Documents\estimator`.
2. Double-click **Setup Estimator** in that folder. It installs Python if needed, installs the app, and
   puts an **Estimator** icon on your desktop. The first time takes a few minutes.
3. From then on, double-click the **Estimator** icon. The app opens in your browser at
   http://localhost:8501. It runs on your computer, so your files never leave it. Keep the small black window open
   while you use the app; close it to stop the app. If the folder came from `git clone`, the icon also
   picks up the latest version each time.
4. In the app: **Settings** → paste your Anthropic API key and set your markup; **Library** → type
   your estimates folder path → **Import folder**.

<details><summary>Command-line setup instead</summary>

```powershell
cd $HOME\Documents
git clone https://github.com/hpatter9/estimator.git
cd estimator
py -m pip install -r requirements.txt
```

The API key can also be set with `setx ANTHROPIC_API_KEY "sk-ant-..."` (open a new PowerShell window afterwards).
</details>

## 1. Load your history (command line)

Point it at your estimates folder. It searches all subfolders, skips files it has already imported,
and you can stop it and run it again at any time:

```bash
py -m estimator import "C:\Users\you\Documents\Estimates" --no-ai
py -m estimator list
py -m estimator markup
```

- **Xactimate PDFs** are read offline, so they cost nothing. Every room total is checked against the
  "Totals:" line in the PDF, and the log shows `all room totals match`.
- **Your Reconstruction Estimates / Agreements** are saved as style examples. Claude copies your
  wording from them.
- **Other PDFs** are read by Claude. With `--no-ai` they are skipped and nothing is spent; you can run the
  import again later without `--no-ai` to pick them up.

`markup` pairs each customer document with the Xactimate it names and shows how much you marked up
each job. New customer documents use the median of those jobs, unless you set `markup_pct` in
`data/company.json` or pass `--markup 5`.

## 2a. New job: notes + DocuSketch

```bash
py -m estimator new --notes notes.txt --sketch "floor plan.pdf" `
    --customer "Jane Doe" --address "123 Main St, Denver, CO 80211"
```

`--sketch` takes DocuSketch's floor plan PDF (read by Claude), a CSV or Excel sheet of rooms, or a JSON list of
rooms. Check the sizes in the room table before you price. DocuSketch draws every room with an 8' ceiling, so
correct the heights there, or with `--height "Kitchen=10"` (repeatable) or `--default-height 8.75`. Only old,
unencrypted `.ESX` files can still be read; today's can't. If your
notes say something is optional or priced separately (e.g. "pantry as optional add-on"), it goes into
its own optional section with its own total and billing row.

## 2b. Or convert an Xactimate estimate you already wrote

```bash
py -m estimator convert "Smith - Repair Estimate.pdf" --optional "Pantry=Pantry Repairs"
```

This reads the Xactimate PDF, groups the line items into your trades, writes the customer bullets, and
outputs your Reconstruction Estimate and Agreement.

## 3. Review and export: the web app

```bash
py -m streamlit run app.py
```

The tabs are Library, New estimate, Convert Xactimate, Review & edit, Export, and Settings. In Review you
can edit line items, which trade each one falls under, optional add-ons, the customer bullets, and
material selections (optional; only the Agreement shows them). The Export tab has the markup.
Items marked `ai` weren't in your price history, so check those prices.

## Output formats

| Format | What it is |
|---|---|
| `estimate` | Your **Reconstruction Estimate**: trades with O&P-inclusive totals, bullets, exclusions, a 50/40/10 billing table, and a cost summary when there are optional add-ons |
| `agreement` | Your **Reconstruction Agreement**: the same scope, plus material selections, waivers, work-authorization terms, and a signature block |
| `xactimate` | A PDF laid out like an Xactimate estimate (it cannot be imported into Xactimate) |
| `excel`, `csv`, `json` | Line items. The JSON can be edited and re-exported with `python -m estimator export job.json --format agreement` |

## Changing the wording

- **Exclusions, waivers, agreement terms, billing %, license line**: `estimator/company_defaults.json`
- **Standard trade notes and trade order**: `estimator/trades.py`
- **How bullets are written**: `STYLE_GUIDE` in `estimator/customer.py`. Importing more of your customer
  documents also teaches it.
- **Layout**: `estimator/templates/*.html.j2`

## Notes

- Your estimates and customer data stay on your computer, in `data/` (ignored by git). Only the text
  needed for each request is sent to Claude.
- Tests: `python -m pytest`. Model: `claude-opus-5-5`; set `ESTIMATOR_MODEL` to change it.
