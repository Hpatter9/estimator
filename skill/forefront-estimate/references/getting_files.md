# Getting and reading the job's files

Get what you can yourself before asking Hunter to download anything. Say in one line what came back ("CompanyCam: 23
photos. DocuSketch: 1 floor."). If a source can't be reached after a real try, list it as not checked.

## Photos: how to look

- A zip or a folder: `python scripts/photo_sheets.py photos.zip --out photos/`, view the contact sheets, then open the
  single `photo_###.jpg` for anything that decides scope.
- Contact sheets and thumbnails are for sorting. Judge condition from the full picture, and framing, labels, data plates
  and torn paper from the original size.
- Write down materials, extent of damage, texture, trim profile, cabinets, flooring type, height of tile.
- **Before-loss photos** settle the original finishes: flooring type and color, closet door style, wall and ceiling
  texture, mirrors, tub or shower walls and base, edge trim, insulation. Prefer them over a guess from after demo.
- **Open walls**: look at the framing in every one ("Framing" in scoping_guide.md). An AI photo summary mentions a loose
  piece of track only in passing.
- DocuSketch 360 photos: one panorama per position and six cube faces (`d` is the floor, `f/b/l/r` the walls). When
  Hunter hasn't walked the job they are the best view of the whole space.
- The claim number is sometimes on a whiteboard or notebook in a photo.

## CompanyCam

1. **Connector first** (`search_projects`, `list_project_photos`, `view_photos`). Search by the **house number and
   street**, not the last name or our job number.
2. **Projects carry the mitigation job number.** It won't match the Homebase job number and that is expected: never use
   it for the `office+<job#>` address. Match by address and loss: the suffix (like `WTR 12-26`) is the loss type and
   month. An address can have an older project from an earlier loss; use the one whose dates fit this loss, and say so.
   Look for a sibling mitigation project (`WTR`, `MIT`, `Mold`): it has the before-demo finishes.
3. `view_photos` at `thumbnail` to sort, `web` (10 a call) for scope and condition, `original` for framing, labels and
   report photos (each original is saved to a local file). A photo count of 0 right after a job is created is often
   wrong; check again.
4. No connector: a gallery link (`app.companycam.com/galleries/...`) opens without a login, but only in a real browser. Open
   it, click a thumbnail and step through every photo. A project link needs a signed-in user. Never report that a link
   couldn't be opened without trying the browser. Fetching the photo addresses directly doesn't work in a cloud session.

## Mitigation's papers

Look in the job folder, Homebase's documents and the email for mitigation's invoice, drying log, moisture map and
photos. Mitigation and reconstruction have separate job numbers at the same address, so look at both. If another company did
it, ask for the before photos, moisture map and demo list. Then use "When mitigation's invoice is on the job" in
scoping_guide.md. Going over an estimate written before demolition: compare every quantity with the after-demo photos.

## DocuSketch downloads

Keystone puts the plans in the job's `sketch/` folder; look there first. A share link (`app.docusketch.com/player/...`) is only
the 360 viewer. If the plans aren't there and a browser linked to Hunter's computer is available: open
`https://app.docusketch.com`, let him sign in himself (never type his password), find the project card, and use
"Download sketch" for the plans and "Download" > Images > "Download all" for the 360 photos. They land in his Downloads
folder; ask for that folder once, and unzip each into its own empty folder. Otherwise ask him for the two zips.

## Emails and texts

Search by address, job number, street and `office+<job#>`. Read to the newest message before you say what someone
said, and give its date and time. Product names, colors and links come from the owner's own latest written message, not
from a transcript (transcripts get names wrong).
