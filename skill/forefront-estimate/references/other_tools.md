# Using this skill outside Claude, or when a tool is missing

Every rule applies the same in any tool. Hunter uses several to spread out usage.

- **You need Python with reportlab, pdfplumber and Pillow.** Run the skill's scripts. Never write your own PDF
  generator or your own price list, and never reword the documents' fixed text. If the skill's folder is
  read-only, copy `scripts/`, `assets/` and `references/` together to your work folder and run from there.
- **Open the reference files.** SKILL.md names the file for each part. If you can't open one, say so and stop.
- **Antigravity (Hunter's PC)**: job folders are at `G:\My Drive\Keystone\Jobs\<job# name>\`. Read them there. Run scripts with
  the Estimator folder's Python (`.venv\Scripts\python.exe` in the folder this skill is linked from, else `py -3`). Save the PDFs
  and `estimate.json` straight into the job's `from-claude\` folder (make it if needed), unless Request.md names another.
  It is a plain folder: nothing to upload, and don't ask where to put them. Keystone picks them up and asks before
  replacing an estimate. Change nothing else in the job folder.
- **ChatGPT**: the files are what Hunter uploads or the Google Drive connector can read. Run the scripts in its own Python and
  give back the PDFs and `estimate.json` as downloads. He drops them in `from-claude`.
- **Email**: drafts only. If the tool can't draft in Hunter's Forefront account, write the email in the reply with the files to
  attach.
- **In Keystone** (tools named `keystone_...`, `mcp__hub__...`, or `run_script`): use its tools to read the job, run scripts and make
  drafts. It attaches files by path and adds the Bcc and signature itself.
- **Google Drive connector**: when it takes file references, set the content to `sha256:<sha256 of the file>:<absolute path>`
  instead of typing base64. Copy an uploaded file to the outputs folder first and point at the copy.
- **Something can't be reached** (CompanyCam, Gmail, Homebase, a browser): use what you have, and list it in the report as not
  checked. Never guess what it would have said.
- Can't wait for answers in this run? Follow SKILL.md step 2 for what is unclear (evidence points to an answer: scope it and say so;
  nothing shows it: leave it out with its rough price) and put the questions first in the report.
