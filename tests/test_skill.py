"""The Claude skill's scripts: generated readers stay in sync, and the standalone scripts work."""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

from estimator import skill_build
from tests.test_formats import make_esx, make_xactimate_pdf

SCRIPTS = skill_build.SKILL / "scripts"


SAMPLE_PRICES = Path(__file__).parent / "fixtures" / "prices"   # made-up Xactimate prices (the real ones stay off GitHub)


def run(script, *args, cwd=None):
    env = {**os.environ, "FOREFRONT_PRICE_DIR": str(SAMPLE_PRICES)}
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True,
                          cwd=cwd, check=True, env=env).stdout


def test_generated_readers_are_up_to_date():
    """If this fails: run `py -m estimator build-skill` (or skill_build.regenerate_scripts()) and commit."""
    assert (SCRIPTS / "read_xactimate.py").read_text(encoding="utf-8") == skill_build.generated_read_xactimate()
    assert (SCRIPTS / "read_esx.py").read_text(encoding="utf-8") == skill_build.generated_read_esx()


def test_read_esx_script_matches_package(tmp_path):
    from estimator.ingest.esx import read_esx
    esx = make_esx(tmp_path / "job.esx")
    out = run("read_esx.py", esx, "--json", tmp_path / "rooms.json", "--height", "Kitchen=10")
    (room,) = json.loads((tmp_path / "rooms.json").read_text())
    (pkg,) = read_esx(esx)
    assert room["floor_sf"] == pkg.floor_sf and room["floor_perimeter_lf"] == pkg.floor_perimeter_lf
    assert room["height_ft"] == 10 and room["wall_sf"] == round(pkg.ceiling_perimeter_lf * 10 - pkg.openings_sf, 2)
    assert "Kitchen" in out


def test_read_xactimate_script(tmp_path):
    pdf = make_xactimate_pdf(tmp_path / "x.pdf")
    out = run("read_xactimate.py", pdf, "--json", tmp_path / "x.json")
    data = json.loads((tmp_path / "x.json").read_text())
    assert "all room totals match" in out and data["estimate_number"] == "DOE_1_REC"
    assert [i["unit_price"] for i in data["sections"][0]["items"]] == [2.72, 68.02]


def sample_job() -> dict:
    return {"customer": "Jane Doe", "address": "1 Main St, Denver, CO 80211", "estimate_number": "DOE_1_REC",
            "markup_pct": 5, "intro": "How this estimate is organized.",
            "sections": [
                {"name": "Kitchen", "option": "", "items": [
                    {"description": "1/2\" drywall - hung, taped", "quantity": 100, "unit": "SF", "unit_price": 2.72,
                     "trade": "Drywall"},
                    {"description": "Mystery item", "quantity": 1, "unit": "EA", "unit_price": 50, "trade": "Plumbing",
                     "price_source": "estimated"}]},
                {"name": "Pantry", "option": "Pantry Repairs", "items": [
                    {"description": "Texture drywall - machine", "quantity": 50, "unit": "SF", "unit_price": 0.89,
                     "trade": "Drywall"}]}],
            "trades": [{"trade": "Drywall", "option": "", "bullets": ["Replace damaged drywall"], "note": ""}],
            "selections": [{"title": "Vinyl Plank — Bath", "fields": [["Brand", "DuraLux"]]}]}


def test_estimate_owner_items_supplies_timeline_and_classic(tmp_path):
    job = sample_job()
    job["sections"][0]["items"][1]["diy"] = "Mystery item"
    job.update(owner_supplies=["Vanity and faucet"], timeline=["Start: About 2 weeks after approval"])
    (tmp_path / "estimate.json").write_text(json.dumps(job))
    run("render.py", tmp_path / "estimate.json", "--out", tmp_path / "out", "--only", "estimate")
    import pdfplumber
    read = lambda: "\n".join(p.extract_text() for p in pdfplumber.open(tmp_path / "out" / "Doe - Reconstruction Estimate.pdf").pages)
    text = read()
    # 50 + 20% O&P = 60, +5% markup = 63.00
    for want in ("Items you can handle yourself", "Mystery item", "$63.00", "YOU SUPPLY", "Vanity and faucet", "TIMELINE"):
        assert want in text, want
    job["estimate_layout"] = "classic"
    (tmp_path / "estimate.json").write_text(json.dumps(job))
    run("render.py", tmp_path / "estimate.json", "--out", tmp_path / "out", "--only", "estimate")
    assert "Cost Summary" in read()


def test_render_all_documents(tmp_path):
    (tmp_path / "estimate.json").write_text(json.dumps(sample_job()))
    out = run("render.py", tmp_path / "estimate.json", "--out", tmp_path / "out")
    pdfs = sorted(p.name for p in (tmp_path / "out").glob("*.pdf"))
    assert pdfs == ["Doe - Itemized Estimate.pdf", "Doe - Reconstruction Agreement.pdf",
                    "Doe - Reconstruction Estimate.pdf", "Doe - Xactimate Estimate.pdf"]
    # 272.00 + 20% O&P = 326.40; +5% markup = 342.72.  50 + O&P = 60; +5% = 63.00
    assert "$342.72" in out and "$405.72" in out and "1 items priced without price-book history" in out
    import pdfplumber
    with pdfplumber.open(tmp_path / "out" / "Doe - Reconstruction Estimate.pdf") as pdf:
        text = "\n".join(p.extract_text() for p in pdf.pages)
    # The customer estimate as on Palmer: packages, what's in each, price by trade, the work by trade.
    for want in ("Pick your package", "Base + Pantry Repairs", "What's in each package", "Price by trade",
                 "The work — Option: Pantry Repairs", "Total Job Price (Base Scope): $405.72", "DOE_1_REC"):
        assert want in text, want
    with pdfplumber.open(tmp_path / "out" / "Doe - Xactimate Estimate.pdf") as pdf:
        xtext = " ".join(" ".join(p.extract_text() or "" for p in pdf.pages).split())
    # Forefront's Xactimate layout: letterhead + cover wording, grouped line items, recaps; no dwelling summary
    for want in ("Forefront Building & Restoration", "IICRC:", "Total Estimate:", "50% deposit", "Please consider",
                 "Totals: Kitchen", "Line Item Totals: DOE_1_REC", "Grand Total Areas", "Recap by Room",
                 "Recap by Category", "DRYWALL"):
        assert want in xtext, want
    assert "Summary for Dwelling" not in xtext and "Recap of Taxes" not in xtext


def test_itemized_estimate_our_wording_plan_and_shaded_room(tmp_path):
    # a plan: one room with walls, a label inside it
    from PIL import ImageDraw
    plan = Image.new("RGB", (400, 300), "white")
    d = ImageDraw.Draw(plan)
    d.rectangle([40, 40, 360, 260], outline=(60, 70, 60), width=5)
    d.line([200, 40, 200, 260], fill=(60, 70, 60), width=5)
    d.text((80, 120), "Kitchen", fill="black")
    plan.save(tmp_path / "plan.png")
    sys.path.insert(0, str(SCRIPTS))
    from highlight_room import room_mask
    from our_wording import ours
    big = plan.resize((800, 600))
    m = room_mask(big, {"at": [0.3, 0.6]})
    assert m is not None and m.getpixel((240, 400)) == 255 and m.getpixel((560, 400)) == 0   # left room only
    assert room_mask(big, {"at": [0.02, 0.02]}) is None                                      # outside: leaked
    assert ours("Baseboard - Detach & reset") == "Take off and reinstall baseboard"
    assert ours({"description": "x", "our_description": "Ours"}) == "Ours" and ours("Never seen") == "Never seen"

    job = sample_job()
    job["level"] = "Main Floor"
    job["rooms"] = [{"name": "Kitchen", "height_ft": 8, "floor_sf": 150, "wall_sf": 360, "floor_perimeter_lf": 46}]
    job["sketches"] = [{"title": "Main Floor", "image": str(tmp_path / "plan.png"), "rooms": {"Kitchen": {"at": [0.3, 0.6]}}}]
    job["sections"][0]["items"].append({"description": "Baseboard - Detach & reset", "quantity": 46, "unit": "LF",
                                        "unit_price": 2, "trade": "Finish Carpentry / Trim", "note": "Off for the flood cut"})
    (tmp_path / "estimate.json").write_text(json.dumps(job))
    run("render.py", tmp_path / "estimate.json", "--out", tmp_path / "out", "--only", "itemized")
    import pdfplumber
    with pdfplumber.open(tmp_path / "out" / "Doe - Itemized Estimate.pdf") as pdf:
        text = " ".join(" ".join(p.extract_text() or "" for p in pdf.pages).split())
        pictures = sum(len(p.images) for p in pdf.pages)
    for want in ("Itemized Estimate", "Take off and reinstall baseboard", "Off for the flood cut", "FLOOR PLAN", "150 SF",
                 "Totals by trade", "Optional: Pantry Repairs", "Total Estimate"):
        assert want in text, want
    assert "Detach & reset" not in text and "Xactimate" not in text
    # 272 + 50 + 92 = 414 of work, 20% O&P: the optional pantry is not in the total
    assert "$496.80" in text
    assert pictures >= 3          # cover plan, the level's plan, the room's shaded plan


def test_price_lookup(tmp_path):
    out = run("price_lookup.py", "drywall")
    assert "drywall" in out.lower()


def test_photo_sheets(tmp_path):
    with zipfile.ZipFile(tmp_path / "photos.zip", "w") as z:
        for n in range(14):
            img = tmp_path / f"p{n}.jpg"
            Image.new("RGB", (800, 600), (n * 15, 80, 120)).save(img)
            z.write(img, f"job/p{n}.jpg")
    out = run("photo_sheets.py", tmp_path / "photos.zip", "--out", tmp_path / "sheets")
    assert "14 photos -> 2 contact sheets" in out
    assert (tmp_path / "sheets" / "sheet_02.jpg").exists() and (tmp_path / "sheets" / "photo_014.jpg").exists()


def test_photo_report(tmp_path):
    photos = tmp_path / "photos"
    photos.mkdir()
    for n in range(5):
        Image.new("RGB", (1200, 900) if n % 2 else (900, 1200), (n * 40, 90, 140)).save(photos / f"p{n}.jpg")
    (tmp_path / "picks.json").write_text(json.dumps({"date_of_loss": "2026-09-28", "photos": [
        {"file": f"p{n}.jpg", "caption": f"Damage {n}", "room": "Bathroom"} for n in range(5)]}))
    (tmp_path / "estimate.json").write_text(json.dumps({"customer": "Jane Doe", "address": "123 Main St",
                                                        "claim_number": "CLM-1", "estimate_number": "DOE_123_REC"}))
    out = run("photo_report.py", tmp_path / "picks.json", "--photos", photos, "--estimate",
              tmp_path / "estimate.json", "--out", tmp_path / "out")
    pdf = tmp_path / "out" / "Doe - Photo Report.pdf"
    assert f"-> {pdf}" in out and pdf.exists()
    import pdfplumber
    with pdfplumber.open(pdf) as doc:
        text = "\n".join(p.extract_text() or "" for p in doc.pages)
        assert len(doc.pages) == 3
    assert "CLM-1" in text and "Photo 5." in text and "Bathroom: Damage 4" in text


def test_package_contains_skill_files(tmp_path):
    out = skill_build.package(tmp_path / "s.skill")
    names = zipfile.ZipFile(out).namelist()
    assert "forefront-estimate/SKILL.md" in names and "forefront-estimate/scripts/render.py" in names
    assert not any(n.endswith(".txt") or "__pycache__" in n for n in names)


def test_build_leaves_tracked_files_alone(tmp_path):
    from estimator.config import Company
    from estimator.library import Library
    before = {p: p.read_bytes() for p in skill_build.SKILL.rglob("*") if p.is_file()}
    lib = Library(tmp_path / "lib.db")
    from estimator.ingest import import_into_library
    from tests.test_formats import make_xactimate_pdf as mk
    mk(tmp_path / "a.pdf")
    import_into_library(lib, [tmp_path / "a.pdf"], use_ai=False, progress=lambda m: None)
    info = skill_build.build(lib, Company(markup_pct=4), tmp_path / "dist" / "forefront-estimate.skill")
    assert {p: p.read_bytes() for p in skill_build.SKILL.rglob("*") if p.is_file()} == before
    z = zipfile.ZipFile(info["file"])
    book = z.read("forefront-estimate/references/price_book.csv").decode()
    assert "R&R Angle stop valve" in book and info["markup"] == 4
    assert json.loads(z.read("forefront-estimate/assets/company.json"))["markup_pct"] == 4


def test_pricelist_parsing():
    from estimator import pricelist
    text = "\n".join([
        "                                             Drywall",
        "     DESCRIPTION                                   QTY   REMOVE    REPLACE       TAX       TOTAL",
        "     1,001. R&R Snaplock Laminate - simulated      1.00 SF      1.77       6.45      0.00         8.22",
        "     wood flooring",
        "     1,002. Texture drywall - machine            SF             0.00          0.83      0.00         0.00",
        "     Totals: Drywall                                                             0.00      9.05",
    ])
    items = pricelist.parse_items(text)
    assert [i["description"] for i in items] == ["R&R Snaplock Laminate - simulated wood flooring",
                                                 "Texture drywall - machine"]
    rows = {r["description"]: r for r in pricelist.price_rows(items, "CODE8X_OCT26")}
    assert rows["Snaplock Laminate - simulated wood flooring"]["price"] == 6.45
    assert rows["Remove Snaplock Laminate - simulated wood flooring"]["price"] == 1.77
    assert rows["R&R Snaplock Laminate - simulated wood flooring"]["price"] == 8.22
    assert {r["price_list"] for r in pricelist.price_rows(items, "COBO8X_OCT26")} == {"COBO8X_OCT26"}
    comps = pricelist.parse_components("\n".join([
        "                                                MATERIAL COMPONENTS",
        "     Code              Description                                            Quantity @     Unit Price   Total",
        "     CABCTFSPL4        Laminate backsplash - 4\"                                1.05 LF   @        5.400     5.69*",
    ]))
    assert comps == [{"code": "CABCTFSPL4", "description": "Laminate backsplash - 4\"", "unit": "LF",
                      "unit_price": 5.4, "section": "Material Components"}]


def test_price_lookup_shows_list_price():
    out = run("price_lookup.py", "snaplock", "laminate", "simulated")
    assert "CODE8X_OCT26" in out.splitlines()[0] and "median" in out.splitlines()[0]


def test_selection_approval_sheet(tmp_path):
    (tmp_path / "estimate.json").write_text(json.dumps(sample_job()))
    out = run("render.py", tmp_path / "estimate.json", "--out", tmp_path / "out", "--only", "selections")
    pdfs = list((tmp_path / "out").glob("*.pdf"))
    assert len(pdfs) == 1 and pdfs[0].name.endswith(" - Material Selection Approval.pdf") and f"-> {pdfs[0]}" in out
    assert "of 3 documents" not in out
    import pdfplumber
    with pdfplumber.open(pdfs[0]) as doc:
        text = "\n".join(p.extract_text() or "" for p in doc.pages)
    assert "Vinyl Plank" in text and "DuraLux" in text and "Owner initials" in text and "CUSTOMER SIGNATURE" in text


def test_read_scan_turns_an_iphone_scan_into_room_numbers(tmp_path):
    from pathlib import Path
    scan = Path(__file__).parent / "fixtures" / "room-scan-9001-20261125-1410.json"
    out = run("read_scan.py", scan, "--json", tmp_path / "rooms.json", "--height", "Bathroom=9")
    assert "Keystone Scan of #9001 Sample (2 rooms" in out
    rooms = {r["name"]: r for r in json.loads((tmp_path / "rooms.json").read_text())}
    bed, bath = rooms["Bedroom"], rooms["Bathroom"]
    # 12 x 10 bedroom, 8' walls: 352 SF of wall less a 3x6.7 door and a 4x4 window.
    assert bed["floor_sf"] == 120 and bed["ceiling_perimeter_lf"] == 44
    assert bed["wall_sf"] == round(352 - 3 * 6.7 - 16, 2)
    assert bed["floor_perimeter_lf"] == 41  # the doorway has no baseboard; the window doesn't count
    # A height given by hand replaces the scanned one for every wall.
    assert bath["height_ft"] == 9 and bath["wall_sf"] == round(26 * 9 - 2.5 * 6.7, 2)
    assert any("bathtub" in f for f in bath["fixtures"])
    # Notes typed on a room in the app come through.
    assert "Room notes:" in out and "Bedroom: Water damage on the north wall about two feet up." in out
    assert bed["notes"].startswith("Water damage") and bath["notes"] == ""


def test_read_scan_curved_walls_stairs_and_railings(tmp_path):
    """A curved wall, a vaulted wall's own area, stairs the scanner saw and a railing added by hand all come through."""
    scan = {"app": "Keystone Scan", "jobNumber": 9001, "jobName": "Sample", "rooms": [{
        "name": "Entry", "ceilingHeightFt": 8, "floorAreaSF": 100, "perimeterLF": 40,
        "walls": [{"lengthFt": 12, "heightFt": 8}, {"lengthFt": 10, "heightFt": 8, "curved": True, "radiusFt": 6.5},
                  {"lengthFt": 10, "heightFt": 8, "areaSF": 100}, {"lengthFt": 8, "heightFt": 8}],
        "objects": [{"kind": "stairs", "widthFt": 3, "depthFt": 10, "heightFt": 8.1, "steps": 13}],
        "extras": [{"id": "x", "kind": "railing", "lengthFt": 14.5, "count": 32, "heightFt": 3, "note": "oak, iron balusters"}],
    }]}
    f = tmp_path / "room-scan-9001.json"
    f.write_text(json.dumps(scan))
    out = run("read_scan.py", f, "--json", tmp_path / "rooms.json")
    room = json.loads((tmp_path / "rooms.json").read_text())[0]
    assert room["wall_sf"] == 12 * 8 + 10 * 8 + 100 + 8 * 8  # the vaulted wall counts its own 100 SF
    assert "about 13 steps" in out and "curved wall 10' 0\" along the curve (radius 6' 6\")" in out
    assert "railing: 14' 6\" long, 32 balusters, 3' 0\" tall (oak, iron balusters)" in out
    assert room["extras"] == [{"kind": "railing", "lengthFt": 14.5, "count": 32, "heightFt": 3, "note": "oak, iron balusters"}]


def test_price_book_tracks_rising_prices():
    """Recent prices win over the all-time median, and an item not charged in a year is raised by the yearly trend."""
    from datetime import date
    from estimator.models import Estimate, LineItem, Section

    class Lib:
        def __init__(self, ests): self.ests = ests
        def list(self): return [{"id": i} for i in range(len(self.ests))]
        def get(self, i): return self.ests[i]
        def count(self): return len(self.ests)

    def est(d, items):
        return Estimate(estimate_date=d, sections=[Section(name="Room", items=[LineItem(description=n, unit=u, unit_price=p, quantity=1) for n, u, p in items])])

    ests = [
        est(date(2024, 3, 1), [("Drywall - hung", "SF", 2.00), ("Paint walls", "SF", 1.00), ("Old trim", "LF", 5.00)]),
        est(date(2024, 6, 1), [("Drywall - hung", "SF", 2.00), ("Paint walls", "SF", 1.00)]),
        est(date(2025, 3, 1), [("Drywall - hung", "SF", 2.10), ("Paint walls", "SF", 1.05)]),
        est(date(2026, 3, 1), [("Drywall - hung", "SF", 2.20), ("Paint walls", "SF", 1.10)]),
        est(date(2026, 9, 1), [("Drywall - hung", "SF", 2.30), ("Paint walls", "SF", 1.10)]),
    ]
    rows, info = skill_build.price_book_rows(Lib(ests), today=date(2026, 12, 1))
    by = {r["description"]: r for r in rows}
    assert 4.0 < info["trend_pct_per_year"] < 6.0  # about 5% a year
    assert info["as_of"] == "2026-09-01"
    assert by["Drywall - hung"]["recent_price"] == 2.25  # Mar + Sep 2026
    assert by["Drywall - hung"]["now_price"] == 2.25
    assert by["Drywall - hung"]["median_price"] == 2.10
    # Not charged since March 2024: the latest price raised by the yearly increase for ~2.75 years.
    assert by["Old trim"]["recent_price"] == "" and by["Old trim"]["last_used"] == "2024-03-01"
    assert 5.5 < by["Old trim"]["now_price"] < 5.9


def test_price_lookup_warns_about_an_old_price_list():
    import importlib.util
    from datetime import date
    spec = importlib.util.spec_from_file_location("pl", skill_build.SKILL / "scripts" / "price_lookup.py")
    pl = importlib.util.module_from_spec(spec); spec.loader.exec_module(pl)
    assert "Oct 2026" in pl.stale_lists(["CODE8X_OCT26"], today=date(2026, 12, 5))
    assert pl.stale_lists(["CODE8X_NOV26"], today=date(2026, 12, 5)) == ""


def test_trade_summary_and_one_list_per_market(tmp_path):
    """A Trade Summary turns into labor hours and material per unit; loading December drops October's list."""
    import csv
    from estimator import pricelist
    text = "APP APPLIANCES\nUNITS HOURS MATERIAL COST MATERIAL TAX MATERIAL TOTAL\nAPP CTRS Cooktop - Detach & reset\n100.000 EA 157.74 $0.00 $0.00 $0.00\nAppliances 100.000 EA\nCAB AG Cabinetry - appliance garage\n111.000 EA 91.86 $16,342.53 $0.00 $16,342.53\nCabinets 111.000 EA\n"
    rows = pricelist.parse_trade_summary(text)
    assert rows[0] == {"code": "APP CTRS", "description": "Cooktop - Detach & reset", "unit": "EA", "hours_per_unit": 1.5774, "material_per_unit": 0.0}
    assert rows[1]["material_per_unit"] == 147.23
    f = tmp_path / "xactimate_prices.csv"
    pricelist.write_csv([{"description": "A", "unit": "SF", "price_list": "CODE8X_OCT26"}, {"description": "A", "unit": "SF", "price_list": "COBO8X_OCT26"}, {"description": "A", "unit": "SF", "price_list": "CODE8X_DEC26"}], f)
    assert pricelist.drop_older_lists(f, "CODE8X_DEC26") == 1
    assert [r["price_list"] for r in csv.DictReader(open(f))] == ["COBO8X_OCT26", "CODE8X_DEC26"]


def test_entry_sheet(tmp_path):
    """Codes come from selectors.csv; an item that isn't there prints "?" and is never guessed."""
    sys.path.insert(0, str(SCRIPTS))
    import entry_sheet
    sel = entry_sheet.load_selectors()
    assert entry_sheet.code_for("R&R Plumbing fixture supply line", sel) == ("PLM", "SUP", "&")
    assert entry_sheet.code_for("Remove Vinyl plank flooring", sel) == ("FCV", "PLK", "-")
    assert entry_sheet.code_for("Paint the surface area - one coat", sel) == ("PNT", "P", "+")
    assert entry_sheet.code_for("Detach & Reset Bypass mirrored door set", sel) == ("DOR", "BPMIR", "R")
    assert entry_sheet.code_for("Gold-plated widget", sel) == ("?", "?", "+")
    room = {"name": "Bathroom", "floor_sf": 39.17, "wall_sf": 189.02, "floor_perimeter_lf": 23.34}
    assert entry_sheet.calc_for({"quantity": 39.17, "unit": "SF"}, room) == "F"
    assert entry_sheet.calc_for({"quantity": 228.19, "unit": "SF"}, room) == "WC"
    assert entry_sheet.calc_for({"quantity": 25.67, "unit": "SF", "calc": "F-13.5"}, room) == "F-13.5"
    assert entry_sheet.calc_for({"quantity": 30, "unit": "SF"}, room) == "30"
    (tmp_path / "estimate.json").write_text(json.dumps({"customer": "Jane Doe", "address": "123 Main St", "rooms": [room],
        "sections": [{"name": "Bathroom", "items": [
            {"description": "Grout sealer", "quantity": 39.17, "unit": "SF", "unit_price": 2.63},
            {"description": "Gold-plated widget", "quantity": 1, "unit": "EA", "unit_price": 5}]}]}))
    out = run("entry_sheet.py", tmp_path / "estimate.json", "--out", tmp_path / "out")
    assert (tmp_path / "out" / "Doe - Xactimate Entry Sheet.pdf").exists()
    assert "2 lines, 1 without a code on file" in out and "? Gold-plated widget" in out
