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


def test_read_scan_levels_closets_cabinets_and_hand_fixes(tmp_path):
    def room(i, name, level, w, d, **more):
        walls = [{"lengthFt": x, "heightFt": 8, "start": [0, 0], "end": [x, 0]} for x in (w, d, w, d)]
        return {"id": i, "name": name, "level": level, "ceilingHeightFt": 8, "floorAreaSF": w * d, "ceilingAreaSF": w * d, "perimeterLF": 2 * (w + d),
                "walls": walls, "doors": [], "windows": [], "openings": [], "objects": [], **more}
    vault = room("d", "Loft", "Upper level", 12, 10)
    for i in (0, 2):
        vault["walls"][i].update(heightFt=12, areaSF=120)
    vault["ceilingHeightFt"] = 12
    f = tmp_path / "room-scan-9001-1.json"
    f.write_text(json.dumps({"app": "Keystone Scan", "jobNumber": 9001, "jobName": "Test", "rooms": [
        vault,
        room("a", "Bedroom", "Main level", 12, 10, fixed=["Wall 1 length 11' 6\" to 12' 0\""]),
        room("k", "Kitchen", "Main level", 14, 12, cabinets={"baseLF": 13.5, "upperLF": 9, "tallLF": 0, "counterSF": 27}),
        room("c", "Bedroom closet", "Main level", 5, 2, partOf="a"),
        room("b", "Rec Room", "Basement", 20, 15, cabinets={"baseLF": 6, "upperLF": 0, "tallLF": 0, "counterSF": 12, "typed": True}),
    ]}))
    out = run("read_scan.py", f, "--json", tmp_path / "rooms.json", "--height", "Loft=13")
    rooms = json.loads((tmp_path / "rooms.json").read_text())
    assert [r["name"] for r in rooms] == ["Rec Room", "Bedroom", "Bedroom closet", "Kitchen", "Loft"]
    assert rooms[2]["part_of"] == "Bedroom" and rooms[1]["part_of"] == ""
    assert rooms[3]["cabinets"] == {"base_lf": 13.5, "upper_lf": 9.0, "full_height_lf": 0.0, "countertop_sf": 27.0}
    # A height given for a vaulted room keeps its slope: 400 SF of wall, a foot more all the way round.
    assert rooms[4]["wall_sf"] == 240 + 160 + 44
    assert "-- Main level: 298.00 SF floor" in out
    assert "Bedroom closet: closet of Bedroom" in out
    assert "Rec Room: cabinets Hunter typed in the app: base 6 LF" in out and rooms[0]["cabinets_typed"] is True
    assert "Kitchen: cabinets the scanner saw: base 13.5 LF, uppers 9 LF, countertop 27 SF" in out
    assert "put right by hand (already in the numbers above): Wall 1 length" in out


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
    """Recent prices win over the all-time median, and every price is brought up to today by the yearly trend."""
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
        est(date(2024, 3, 1), [("Drywall - hung", "SF", 2.00), ("Old trim", "LF", 5.00)]),
        est(date(2025, 3, 1), [("Drywall - hung", "SF", 2.10)]),
        est(date(2026, 3, 1), [("Drywall - hung", "SF", 2.20)]),
        est(date(2026, 9, 1), [("Drywall - hung", "SF", 2.30)]),
    ]
    rows, info = skill_build.price_book_rows(Lib(ests), today=date(2026, 12, 1))
    by = {r["description"]: r for r in rows}
    assert info == {"as_of": "2026-09-01", "trend_pct_per_year": 2.4}       # too little to measure: the usual pace
    assert by["Drywall - hung"]["recent_price"] == 2.25                     # Mar + Sep 2026
    assert by["Drywall - hung"]["now_price"] == 2.28                        # the same two, each brought up to December
    assert by["Old trim"]["recent_price"] == "" and by["Old trim"]["last_used"] == "2024-03-01"
    assert by["Old trim"]["now_price"] == 5.34                              # 2.75 years at 2.4%


def test_yearly_trend_ignores_prices_changed_by_hand():
    """Only a price two jobs agree on counts, matched by the list's month, so marked-up jobs can't make or hide an increase."""
    uses = {}
    for n in range(25):
        base = 10.0 + n
        uses[f"item {n}"] = [(base, "CODE8X_OCT25", "a"), (base, "CODE8X_OCT25", "b"), (base * 1.4, "CODE8X_OCT25", "marked up"),
                             (round(base * 1.03, 2), "CODE8X_OCT26", "c"), (round(base * 1.03, 2), "CODE8X_OCT26", "d"), (base * 0.5, "CODE8X_OCT26", "cut"),
                             (base * 2, "COCS8X_OCT26", "e"), (base * 2, "COCS8X_OCT26", "f")]      # another city is another list
    assert 0.029 < skill_build.price_trend(uses) < 0.031
    assert skill_build.price_trend(dict(list(uses.items())[:5])) == skill_build.USUAL_TREND


def _lookup():
    return skill_build._price_lookup()


def test_list_prices_are_brought_up_to_today(tmp_path, monkeypatch):
    import shutil
    pl = _lookup()
    assert pl.list_month("CODE8X_02MAY26") == pl.list_month("CODE8X_MAY26") == 2026 * 12 + 5
    shutil.copy(SAMPLE_PRICES / "xactimate_prices.csv", tmp_path)
    monkeypatch.setattr(pl, "LIST", tmp_path / "xactimate_prices.csv")
    monkeypatch.setattr(pl, "UPDATES", tmp_path / "price_updates.csv")
    price = lambda: next(r for r in pl.list_rows("CODE8X_OCT26") if r["description"].startswith("Laminate"))
    for day, want in [("2026-10-20", 5.10), ("2026-09-01", 5.10), ("2027-01-15", 5.13), ("2027-10-01", 5.22), ("2029-10-01", 5.22)]:
        monkeypatch.setenv("FOREFRONT_TODAY", day)
        assert price()["price"] == want and price()["printed"] == 5.10, day
    # A newer month seen on real estimates wins; one from the list's own month or before doesn't.
    monkeypatch.setenv("FOREFRONT_TODAY", "2026-12-15")
    head = "description,unit,price,price_list,jobs\n"
    (tmp_path / "price_updates.csv").write_text(head + "Laminate - simulated wood flooring - snaplock,SF,6.00,CODE8X_NOV26,2\n")
    assert price()["price"] == 6.01 and price()["newer"] == "CODE8X_NOV26"
    (tmp_path / "price_updates.csv").write_text(head + "Laminate - simulated wood flooring - snaplock,SF,6.00,CODE8X_SEP26,2\n")
    assert price()["price"] == 5.12 and price()["newer"] == ""


def test_price_lookup_warns_about_an_old_price_list():
    from datetime import date
    pl = _lookup()
    assert pl.stale_lists(["CODE8X_OCT26"], today=date(2027, 1, 5)) == "Oct 2026 (CODE8X_OCT26)"
    assert pl.stale_lists(["CODE8X_DEC26"], today=date(2027, 3, 5)) == "Dec 2026 (CODE8X_DEC26)"
    assert pl.stale_lists(["CODE8X_OCT26"], today=date(2026, 12, 5)) == ""


def test_lookup_says_its_prices_are_already_raised(monkeypatch):
    monkeypatch.setenv("FOREFRONT_TODAY", "2027-04-10")
    out = run("price_lookup.py", "snaplock", "--list", "CODE8X_OCT26")
    assert "5.16" in out and "CODE8X_OCT26 by 1.2%" in out and "never raise them again" in out and "load this month's list" in out
    (found,) = json.loads(run("price_lookup.py", "snaplock", "--list", "CODE8X_OCT26", "--json"))
    assert found["items"][0]["list"] == {"CODE8X_OCT26": 5.16}


def _newer(job, items, name="CODE8X_NOV26"):
    return {"job": job, "list": name, "items": [[*i, len(job) + n] for n, i in enumerate(items)] + [[f"Only on {job}", "EA", 5.0, 1]]}


def test_newer_estimates_correct_the_loaded_list():
    from estimator.newer_prices import agreed_prices
    rows = [{"description": f"Item {c}", "unit": "SF", "printed": 10.0, "price_list": "CODE8X_OCT26", "remove": "0", "replace": "10"} for c in "abcdefghi"]
    rows += [{"description": "Backer", "unit": "SF", "printed": 8.0, "price_list": "CODE8X_OCT26", "remove": "0", "replace": "8"},
             {"description": "R&R Backer", "unit": "SF", "printed": 9.0, "price_list": "CODE8X_OCT26", "remove": "1", "replace": "8"},
             {"description": "Plumbing - Labor Minimum", "unit": "EA", "printed": 390.0, "price_list": "CODE8X_OCT26", "remove": "0", "replace": "390"}]
    plain = [(f"Item {c}", "SF", 10.02) for c in "abcdefghi"]
    odd = [("Backer", "SF", 9.5), ("Plumbing - Labor Minimum", "EA", 100.0)]
    by = lambda found: {r["description"]: r["price"] for r in agreed_prices(found, rows)}
    got = by([_newer("one", plain + odd), _newer("two", plain + odd)])
    assert got["Backer"] == 9.5 and got["R&R Backer"] == 10.5 and "Plumbing - Labor Minimum" not in got
    assert by([_newer("one", plain + odd), _newer("one", plain + odd)]) == {}                       # two files, one job
    a, b = _newer("one", plain + odd), _newer("two", plain + odd)
    assert by([a, {**a, "job": "one (old folder)"}]) == {} == by([{**a, "who": "x"}, {**b, "who": "x"}])     # one estimate, or one claim, filed twice
    # The newest month two jobs are in wins over an older one with more jobs; between two camps, the one at list price.
    fan = lambda price: [("Backer", "SF", price)]
    old = [_newer(j, plain + fan(8.02)) for j in ("p", "qq", "rrr")]
    assert by(old + [_newer(j, plain + fan(9.8), "CODE8X_DEC26") for j in ("ssss", "ttttt")])["Backer"] == 9.8
    for first in ("a", "z"):
        assert by([_newer(first, plain + fan(9.8)), _newer(first * 2, plain + fan(9.8)), _newer("mmm", plain + fan(8.02)), _newer("nnnn", plain + fan(8.02))])["Backer"] == 8.02
    # An R&R whose halves aren't the plain lines' prices moves only as far as they do.
    rows[-2].update(printed=6.0, remove="1", replace="5")
    assert by([a, b])["R&R Backer"] == round(5 * 9.5 / 8 + 1.002, 2)
    rows[-2].update(printed=9.0, replace="8")
    dear = [(d, u, p * 1.4) for d, u, p in plain + odd]
    assert by([_newer("one", dear), _newer("two", dear)]) == {}                                     # marked up as a whole
    assert by([_newer("one", plain + odd, "COCS8X_NOV26"), _newer("two", plain + odd, "COCS8X_NOV26")]) == {}   # a city that isn't loaded


def test_newer_prices_reads_the_job_folders_once(tmp_path, monkeypatch):
    from estimator import newer_prices
    pl, refs, jobs = _lookup(), tmp_path / "refs", tmp_path / "jobs"
    refs.mkdir()
    (refs / "xactimate_prices.csv").write_text("description,unit,price,remove,replace,category,price_list,source\n"
                                               + "".join(f"Item {c},SF,10.00,0,10.00,X,CODE8X_OCT26,list\n" for c in "abcdefghi"))
    opened = []

    def read(path, data, wanted):
        opened.append(path.name)
        assert wanted("CODE8X_NOV26") and not wanted("CODE8X_OCT26") and not wanted("COCS8X_NOV26")
        return None if path.name == "photos.pdf" else {"list": "CODE8X_NOV26", "items": [[f"Item {c}", "SF", 12.0 if c == "a" else 10.02, len(path.name) + ord(path.name[0])] for c in "abcdefghi"]}
    monkeypatch.setattr(newer_prices, "_read_pdf", read)
    for f in ("9001 Sample/estimate/x.pdf", "9002 Example/files/y.pdf", "9002 Example/photos.pdf"):
        (jobs / f).parent.mkdir(parents=True, exist_ok=True)
        (jobs / f).write_bytes(b"%PDF")
    info = newer_prices.refresh(jobs, refs, tmp_path / "cache.json")
    assert info["estimates"] == 2 and info["prices"] == 9 and info["moved"] == [("Item a", 10.0, 12.0)]
    text = (refs / "price_updates.csv").read_text()
    assert "Item a,SF,12.0,CODE8X_NOV26,2" in text and "Sample" not in text
    assert newer_prices.refresh(jobs, refs, tmp_path / "cache.json") == info and len(opened) == 3
    # Google Drive drops out: what was found stays, and the file is read again later rather than written off.
    (jobs / "9003 Third").mkdir()
    (jobs / "9003 Third" / "z.pdf").write_bytes(b"%PDF")
    real = Path.read_bytes
    def gone(self):
        if self.name == "z.pdf":
            raise OSError("offline")
        return real(self)
    monkeypatch.setattr(Path, "read_bytes", gone)
    (jobs / "9001 Sample/estimate/x.pdf").unlink()
    newer_prices.refresh(jobs, refs, tmp_path / "cache.json")
    assert (refs / "price_updates.csv").read_text() == text
    monkeypatch.setattr(Path, "read_bytes", real)
    newer_prices.refresh(jobs, refs, tmp_path / "cache.json")
    assert opened[-1] == "z.pdf"
    newer_prices.refresh(tmp_path / "not there", refs, tmp_path / "cache.json")
    assert "Item a,SF,12.0" in (refs / "price_updates.csv").read_text()


def test_an_estimate_is_right_at_the_printed_price_and_at_todays(monkeypatch):
    pl = _lookup()
    import check_estimate, xactimate_pdf
    from datetime import date
    monkeypatch.setattr(pl, "LIST", SAMPLE_PRICES / "xactimate_prices.csv")
    monkeypatch.setenv("FOREFRONT_TODAY", "2027-06-10")
    check_estimate._lists.cache_clear()
    try:
        def look(price):
            i = {"description": "Laminate - simulated wood flooring - snaplock", "unit": "SF", "quantity": 100, "unit_price": price, "price_source": "price_list"}
            d = {"price_list": "CODE8X_OCT26", "sections": [{"name": "Den", "items": [i]}]}
            return " ".join(check_estimate.prices(d, [("Den", i)], "CODE8X_OCT26")[1]), xactimate_pdf.list_name(d, date(2027, 6, 10))
        assert "aren't at" not in look(5.10)[0] and look(5.10)[1] == "CODE8X_OCT26"
        assert "aren't at" not in look(5.18)[0] and look(5.18)[1] == "CODE8X_OCT26, prices brought up to June 2027"
        assert "aren't at" in look(5.60)[0]
    finally:
        check_estimate._lists.cache_clear()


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


def test_no_customer_names_in_the_price_files():
    """The repo is public: page footers from past estimates carry customers' names."""
    assert skill_build.FOOTER.sub("", "Final cleaning - Residential SMITH_123_REC 7/9/2026 Page: 94") == "Final cleaning - Residential"
    assert skill_build.FOOTER.sub("", 'Cove base, 4" high') == 'Cove base, 4" high'
    for f in (skill_build.SKILL / "references").glob("*.csv"):
        assert not [ln for ln in f.read_text(encoding="utf-8").splitlines() if "Page:" in ln], f.name


def lookup(tmp_path, monkeypatch, capsys, args, book, prices):
    """price_lookup.py on a made-up price book and price list."""
    import csv
    import importlib.util
    spec = importlib.util.spec_from_file_location("pl", SCRIPTS / "price_lookup.py")
    pl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pl)
    for name, rows, attr in (("book.csv", book, "BOOK"), ("list.csv", prices, "LIST")):
        with open(tmp_path / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        monkeypatch.setattr(pl, attr, tmp_path / name)
    monkeypatch.setattr(pl, "TRADE", tmp_path / "none.csv")
    pl.main(args)
    return capsys.readouterr().out


def book_row(description, median, latest, used, **more):
    return {"description": description, "unit": "EA", "median_price": median, "latest_price": latest, "times_used": used, **more}


def list_row(description, price):
    return {"description": description, "unit": "EA", "price": price, "price_list": "CODE8X_OCT26"}


def test_price_lookup_says_when_there_is_no_current_price(tmp_path, monkeypatch, capsys):
    prices = [list_row("Sample lamp", 9)]
    out = lookup(tmp_path, monkeypatch, capsys, ["batt"], [book_row("Sample batt", 1.61, 1.70, 9)], prices)
    assert "1.61*" in out and "1.70" in out and "* is not today's price" in out
    fresh = [book_row("Sample batt", 1.61, 1.70, 9, now_price=1.75, last_used="2026-10-01")]
    out = lookup(tmp_path, monkeypatch, capsys, ["batt"], fresh, prices)
    assert "1.75" in out and "*" not in out and "2026-10-01" in out


def test_price_lookup_shows_the_lists_labor_minimums_first(tmp_path, monkeypatch, capsys):
    book = [book_row(f"Sample{n} labor minimum", 50, 50, 100 + n) for n in range(30)]
    book += [book_row("Electrical labor minimum", 163.13, 159.73, 63), book_row("Heat, vent, & air cond. labor minimum", 280, 280, 50)]
    prices = [list_row("Electrical - Labor Minimum", 322.48), list_row("Heat, Vent, & Air Conditioning - Labor Minimum", 389.66)]
    out = lookup(tmp_path, monkeypatch, capsys, ["labor", "minimum", "--list", "CODE8X_OCT26"], book, prices)
    first, second = out.splitlines()[1:3]
    assert first.endswith("  Electrical - Labor Minimum") and "322.48" in first and "163.13" in first  # its history on the same line
    assert "389.66" in second and "Electrical labor minimum" not in out


def test_converted_xactimate_keeps_perimeters_loss_type_and_printed_op(tmp_path):
    job = sample_job()
    job.update(type_of_estimate="Fire", markup_pct=0,
               rooms=[{"name": "Kitchen", "height_ft": 8, "floor_sf": 150, "wall_sf": 360, "floor_perimeter_lf": 46.29,
                       "ceiling_perimeter_lf": 49.29}])
    job["sections"] = [{"name": "Kitchen", "items": [{"description": "Sample board", "quantity": 187, "unit": "SF",
                                                      "unit_price": 2.72, "trade": "Drywall"}]}]
    (tmp_path / "a.json").write_text(json.dumps(job))
    run("render.py", tmp_path / "a.json", "--out", tmp_path / "a", "--only", "xactimate")
    (pdf,) = (tmp_path / "a").glob("*.pdf")
    run("read_xactimate.py", pdf, "--json", tmp_path / "b.json")
    data = json.loads((tmp_path / "b.json").read_text())
    (room,), (item,) = data["rooms"], data["sections"][0]["items"]
    assert data["type_of_estimate"] == "Fire"
    assert (room["floor_perimeter_lf"], room["ceiling_perimeter_lf"]) == (46.29, 49.29)
    assert item["printed"]["op"] == 101.73 and data["printed_total"] == 610.37
    # Xactimate itself rounds overhead and profit separately and prints 101.72 here: what's printed is kept.
    item["printed"]["op"], data["printed_total"] = 101.72, 610.36

    # Read back and rendered again, the adjuster's copy shows the same numbers.
    item["trade"] = "Drywall"
    (tmp_path / "b.json").write_text(json.dumps(data))
    run("render.py", tmp_path / "b.json", "--out", tmp_path / "b", "--only", "itemized")
    import pdfplumber
    (pdf,) = (tmp_path / "b").glob("*.pdf")
    with pdfplumber.open(pdf) as doc:
        text = " ".join(" ".join(p.extract_text() or "" for p in doc.pages).split())
    assert "46.3 LF" in text and "49.3 LF" in text and "Fire" in text and "$610.36" in text
    # A room without a perimeter leaves it out instead of printing 0.0 LF.
    for k in ("floor_perimeter_lf", "ceiling_perimeter_lf"):
        room.pop(k)
    (tmp_path / "b.json").write_text(json.dumps(data))
    run("render.py", tmp_path / "b.json", "--out", tmp_path / "b", "--only", "itemized")
    with pdfplumber.open(pdf) as doc:
        assert "0.0 LF" not in " ".join(p.extract_text() or "" for p in doc.pages)


def test_render_warns_when_a_converted_total_moved(tmp_path):
    def stderr(data):
        (tmp_path / "e.json").write_text(json.dumps(data))
        return subprocess.run([sys.executable, str(SCRIPTS / "render.py"), str(tmp_path / "e.json"), "--out", str(tmp_path),
                               "--only", "estimate"], capture_output=True, text=True, check=True).stderr
    item = {"description": "Sample cabinet", "quantity": 1, "unit": "EA", "unit_price": 500, "tax": 20, "trade": "Cabinetry",
            "price_source": "xactimate", "printed": {"op": 104, "quantity": 1, "unit_price": 500, "tax": 20, "op_pct": 20}}
    data = {"customer": "Jane Doe", "sections": [{"name": "Kitchen", "items": [item]}], "printed_total": 624}
    assert "printed" not in stderr(data)          # 500 + 20 tax + the 104 Xactimate printed
    item["quantity"] = 2                          # changed: the printed O&P no longer applies
    err = stderr(data)
    assert "$1,220.00" in err and "printed $624.00" in err


def test_shading_a_big_plan_is_quick_and_a_one_room_plan_works():
    import time
    from PIL import ImageDraw
    sys.path.insert(0, str(SCRIPTS))
    from highlight_room import TINT, highlight, room_mask
    # A 3000 px plan with 1-pixel walls: shrinking it must not open them up.
    big = Image.new("RGB", (3000, 2250), "white")
    d = ImageDraw.Draw(big)
    d.rectangle([300, 300, 2701, 1951], outline=(150, 150, 150))
    d.line([1501, 300, 1501, 1951], fill=(150, 150, 150))
    start = time.process_time()
    out = highlight(big, {"at": [0.3, 0.5]}, scale=3)
    assert time.process_time() - start < 10       # was minutes
    assert max(out.size) == 1000
    red = lambda x, y: out.getpixel((int(x * out.width), int(y * out.height)))[0]
    assert red(0.2, 0.3) < 200 and red(0.7, 0.5) > 240 and red(0.05, 0.5) > 240   # the left room only

    one = Image.new("RGB", (1000, 750), "white")
    ImageDraw.Draw(one).rectangle([30, 30, 970, 720], outline="black", width=5)
    mask = room_mask(one, {"at": [0.5, 0.5]})
    assert mask is not None and mask.getpixel((100, 100)) == 255
    # The same fill on a plan that has another room inside it is a leak.
    assert room_mask(one, {"at": [0.5, 0.5]}, others=[[0.2, 0.2]]) is None


def test_shading_most_of_the_plan_says_to_look(tmp_path, capsys):
    from PIL import ImageDraw
    sys.path.insert(0, str(SCRIPTS))
    from highlight_room import room_mask
    from itemized_pdf import _shaded
    # A house whose left room is open to the one below right: with no other room listed, only the message can tell.
    plan = Image.new("RGB", (900, 700), "white")
    d = ImageDraw.Draw(plan)
    d.rectangle([27, 21, 873, 679], outline="black", width=4)
    d.line([450, 21, 450, 490], fill="black", width=4)
    d.line([450, 350, 873, 350], fill="black", width=4)
    plan.save(tmp_path / "plan.png")
    left = {"at": [0.25, 0.5]}
    # An entry left empty for another room doesn't lose this one's shading.
    assert _shaded({"image": str(tmp_path / "plan.png"), "rooms": {"Living Room": left, "Den": None}}, "Living Room")
    assert "! Living Room: the shading covers 65% of the plan" in capsys.readouterr().err
    left["cuts"] = [[0.5, 0.7, 0.5, 0.97]]
    assert _shaded({"image": str(tmp_path / "plan.png"), "rooms": {"Living Room": left}}, "Living Room")
    assert capsys.readouterr().err == ""
    # Two sections that share one room (the same point) aren't a leak into each other.
    one = Image.new("RGB", (1000, 750), "white")
    ImageDraw.Draw(one).rectangle([30, 30, 970, 720], outline="black", width=5)
    assert room_mask(one, {"at": [0.5, 0.5]}, others=[[0.5, 0.5]]) is not None


def test_entry_sheet_takes_a_scans_rooms(tmp_path):
    sys.path.insert(0, str(SCRIPTS))
    from entry_sheet import calc_for
    f = Path(__file__).parent / "fixtures" / "room-scan-9001-20261125-1410.json"
    run("read_scan.py", f, "--json", tmp_path / "rooms.json")
    room = json.loads((tmp_path / "rooms.json").read_text())[0]
    assert room["ceiling_sf"] is None                     # the same as the floor
    assert calc_for({"unit": "SF", "quantity": room["wall_sf"] + room["floor_sf"]}, room) == "WC"


def test_claim_number_leaves_out_the_rest_of_its_line():
    from estimator.ingest.xactimate_pdf import _header
    from estimator.models import Estimate
    for text, claim, loss in (("Claim Number: AB-123 Policy Number: P9 Type of Loss: Water Damage", "AB-123", "Water Damage"),
                              ("Claim Number: Policy Number: Type of Loss: Fire", "", "Fire"),
                              ("Claim Number: AB-123\nType of Estimate: Mold", "AB-123", "Mold"),
                              ("Claim Number:\nType of Estimate:\nPrice List: X", "", "")):
        est = Estimate(title="Sample")
        _header(text, est)
        assert (est.claim_number, est.loss_type) == (claim, loss), text


def test_read_scan_shows_warnings_and_rooms_in_pieces(tmp_path):
    wall = [{"lengthFt": 10, "heightFt": 8}]
    room = lambda name, **k: {"name": name, "ceilingHeightFt": 8, "floorAreaSF": 100, "perimeterLF": 10, "walls": wall, **k}
    f = tmp_path / "room-scan-9001.json"
    f.write_text(json.dumps({"app": "Keystone Scan", "jobNumber": 9001, "jobName": "Sample", "rooms": [
        room("Hall", check=["It overlaps Den by about 20 SF, counted in both."]),
        room("Hall", parts=2, overlapSF=24.4), room("Den", check={"overlap": "Overlaps Hall by 20 SF"}),
        room("Loft", check=None, ceilingAreaSF=130, ceilingTyped=True)]}))
    out = run("read_scan.py", f, "--json", tmp_path / "rooms.json")
    rooms = json.loads((tmp_path / "rooms.json").read_text())
    assert "CHECK THESE SIZES" in out and "! Hall (1): It overlaps Den" in out and "! Den: Overlaps Hall by 20 SF" in out
    assert "Hall (2): scanned in 2 parts, already put together above; the 24 SF seen twice is counted once" in out
    assert [r["check"] for r in rooms][1:] == [[], ["Overlaps Hall by 20 SF"], []]
    assert rooms[3]["ceiling_sf"] == 130 and rooms[0]["ceiling_sf"] is None


def test_instructions_dont_contradict_each_other():
    refs = skill_build.SKILL / "references"
    text = {f.name: f.read_text(encoding="utf-8") for f in [skill_build.SKILL / "SKILL.md", refs / "scoping_guide.md", refs / "estimate_format.md"]}
    for name, t in text.items():
        for gone in ("read_esx", "otherwise at `median`", "Job Total & Billing block", "drop that line from the script"):
            assert gone not in t, (name, gone)
    assert "Summary for Dwelling" not in text["estimate_format.md"]
    for field in ("material", "material_labor", "checked", "minimum_ok", "carrier", "project"):
        assert f"**{field}**" in text["estimate_format.md"] or f"`{field}`" in text["estimate_format.md"], field


def test_every_switch_the_instructions_use_is_real():
    """A command in the text that the script doesn't take sends a weaker AI in circles."""
    import re
    for f in [skill_build.SKILL / "SKILL.md", *(skill_build.SKILL / "references").glob("*.md")]:
        for script, rest in re.findall(r"python scripts/(\w+\.py)([^`\n]*)", f.read_text(encoding="utf-8")):
            code = (skill_build.SKILL / "scripts" / script).read_text(encoding="utf-8")
            for flag in re.findall(r"(?<=[ \[])--[a-z-]+", rest):
                assert f'"{flag}"' in code, (f.name, script, flag)


def test_the_photo_report_carries_the_estimates_date(tmp_path):
    Image.new("RGB", (400, 300)).save(tmp_path / "a.jpg")
    (tmp_path / "picks.json").write_text(json.dumps({"photos": [{"file": "a.jpg", "caption": "Wall"}]}))
    (tmp_path / "e.json").write_text(json.dumps({"customer": "Jane Doe", "date": "2020-02-03"}))
    run("photo_report.py", tmp_path / "picks.json", "--photos", tmp_path, "--estimate", tmp_path / "e.json", "--out", tmp_path)
    import pdfplumber
    with pdfplumber.open(tmp_path / "Doe - Photo Report.pdf") as doc:
        assert "2/3/2020" in doc.pages[0].extract_text() or "February 3, 2020" in doc.pages[0].extract_text()
