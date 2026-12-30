"""Carrier estimates: reading them, comparing ours with theirs, and the supplement PDF. Every name and number here is made up."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pdfplumber
import pytest
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

SCRIPTS = Path(__file__).resolve().parent.parent / "skill" / "forefront-estimate" / "scripts"


def load(name):
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def run(script, *args):
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def pdf(path, *pages):
    """Pages of text lines. A line is a string, or [(x, text), ...] to set columns."""
    c = canvas.Canvas(str(path), pagesize=letter)
    for lines in pages:
        y = 750
        for line in lines:
            bold = isinstance(line, str) and line.startswith("#")
            c.setFont("Helvetica-Bold" if bold else "Helvetica", 8.5)
            for x, text in ([(40, line.lstrip("#"))] if isinstance(line, str) else line):
                c.drawString(x, y, text)
            y -= 13
        c.showPage()
    c.save()
    return path


COVER = ["Example State Insurance", "SAMPLE, JORDAN 00-TEST-100", "Insured: SAMPLE, JORDAN Estimate: 00-TEST-100",
         "Property: 100 Example St Claim Number: 00TEST100", "Denver, CO 80000-0000 Policy Number: 00-TT-0000-0",
         "Type of Loss: Water Price List: CODE28_OCT26", "Restoration/Service/Remodel", "Date of Loss: 10/2/2026"]
HEAD = "QUANTITY UNIT PRICE TAX GCO&P RCV AGE/LIFE DEPREC. ACV"
GUIDE = ["State Farm Fire and Casualty Company", "Building Estimate Summary Guide", "This summary guide is based on a sample estimate and is provided for reference only.",
         "Insured: Smith, Joe & Jane Estimate: 00-0000-000", "Other Price List: ILBL8F_MAR 13", "Line Item Total 5,953.10", "Total 6,105.10"]


def two_line(path, total="1,836.00", kitchen="1,260.00"):
    """The two-line form: the words on one line, the numbers under them."""
    return pdf(path, COVER, GUIDE, [
        "#Kitchen", "Height: 8'", HEAD,
        "1. Drywall patch / small repair", "2.00 EA 100.00 0.00 40.00 240.00 0/150 yrs (0.00) 240.00",
        "2. R&R Toilet", "1.00EA 350.00 0.00 70.00 420.00 420.00", "Price checked with the supplier in January", "2026. *",
        "* 3. Countertop deck", "1.00EA 500.00 0.00 100.00 600.00 (100.00) 500.00",
        f"Totals: Kitchen 0.00 210.00 {kitchen} 100.00 1,160.00"],
        ["#Hall", "Height: 8'", HEAD,
         "4. Carpet", "200.00 SF 2.40 0.00 96.00 576.00 576.00", "5. Water Heater", "1.00EA PER ESTIMATE",
         "Totals: Hall 0.00 96.00 576.00 0.00 576.00",
         f"Line Item Totals: 00-TEST-100 0.00 306.00 {total} 100.00 1,736.00"])


# ---------------------------------------------------------------- the reader

def test_two_line_form(tmp_path):
    out = tmp_path / "o.json"
    code, said = run("read_xactimate.py", two_line(tmp_path / "a.pdf"), "--json", out)
    assert code == 0, said
    d = json.loads(out.read_text())
    items = [i for s in d["sections"] for i in s["items"]]
    assert [i["line_no"] for i in items] == [1, 2, 3, 4, 5] and [s["name"] for s in d["sections"]] == ["Kitchen", "Hall"]
    assert (items[2]["rcv"], items[2]["depreciation"], items[2]["acv"], items[2]["op"]) == (600, 100, 500, 100)
    assert "PER ESTIMATE" in items[4]["note"]
    assert d["price_list"] == "CODE28_OCT26" and "TEST" in d["claim_number"]        # from the cover, not the guide's sample
    assert not any("ILBL" in str(v) for v in d.values())


@pytest.mark.parametrize("kw", [{"kitchen": "1,300.00"}, {"total": "1,900.00"}])
def test_totals_that_dont_tie_stop_it(tmp_path, kw):
    code, said = run("read_xactimate.py", two_line(tmp_path / "a.pdf", **kw))
    assert code == 1 and "DOES NOT TIE" in said


def test_one_line_form_and_no_op_column(tmp_path):
    p = pdf(tmp_path / "a.pdf", COVER, ["#Bath", "DESCRIPTION QUANTITY UNIT PRICE TAX GCO&P RCV",
            "1. R&R Vinyl plank 100.00 SF 6.00 0.00 120.00 720.00", "2. Baseboard 20.00 LF 5.00 0.00 20.00 120.00", "Totals: Bath 0.00 140.00 840.00",
            "Line Item Totals: 00-TEST-100 0.00 140.00 840.00"])
    r = load("read_xactimate").parse_xactimate(p)
    assert not r.problem() and [i.rcv for s in r.estimate.sections for i in s.items] == [720, 120]
    p = pdf(tmp_path / "b.pdf", COVER, ["#Bath", "QUANTITY UNIT PRICE TAX RCV AGE/LIFE DEPREC. ACV", "1. Baseboard", "20.00LF 5.00 1.00 101.00 101.00",
            "Totals: Bath 1.00 101.00 0.00 101.00", "Line Item Totals: 00-TEST-100 1.00 101.00 0.00 101.00"])
    r = load("read_xactimate").parse_xactimate(p)
    assert not r.problem() and r.estimate.sections[0].items[0].rcv == 101


def test_columns_with_condition_and_dep_percent(tmp_path):
    p = pdf(tmp_path / "a.pdf", COVER, ["#Bath", "QUANTITY UNIT TAX O&P RCV AGE/LIFE COND. DEP % DEPREC. ACV",
            "1. Paint the walls - two coats", "100.00 SF 1.00 2.00 20.40 122.40 5/15 yrs Avg. 33.33% (40.00) 82.40",
            "Totals: Bath 2.00 20.40 122.40 40.00 82.40", "Line Item Totals: 00-TEST-100 2.00 20.40 122.40 40.00 82.40"])
    r = load("read_xactimate").parse_xactimate(p)
    i = r.estimate.sections[0].items[0]
    assert not r.problem() and (i.tax, i.rcv, i.depreciation, i.acv) == (2, 122.4, 40, 82.4)


def test_a_size_in_the_words_and_a_page_foot(tmp_path):
    p = pdf(tmp_path / "a.pdf", COVER, ["#Bath", "DESCRIPTION QUANTITY UNIT PRICE TAX RCV DEPREC. ACV", "1. Window blind - up to 7.10 SF 2.00 EA 50.00 0.00 100.00 (0.00) 100.00",
            "Date: 1/5/2026 9:00 AM Page: 5"], ["CONTINUED - Bath", "DESCRIPTION QUANTITY UNIT PRICE TAX RCV DEPREC. ACV", "3. Baseboard 20.00 LF 5.00 0.00 100.00 (0.00) 100.00",
            "Totals: Bath 0.00 200.00 0.00 200.00", "Line Item Totals: 00-TEST-100 0.00 200.00 0.00 200.00"])
    r = load("read_xactimate").parse_xactimate(p)
    blind, base = r.estimate.sections[0].items
    assert not r.problem() and (blind.quantity, blind.unit_price, blind.description, blind.note) == (2, 50, "Window blind - up to 7.10 SF", "")
    assert any("Line number 2 isn't on it" in n for n in r.notes)


def test_what_isnt_a_line_item_estimate(tmp_path):
    code, said = run("read_xactimate.py", pdf(tmp_path / "s.pdf", ["Summary of Loss", "Line Item Total 5,000.00", "Net Claim 4,000.00"]))
    assert code == 1 and "COULD NOT READ" in said
    c = canvas.Canvas(str(tmp_path / "scan.pdf"))
    c.rect(100, 100, 200, 200, fill=1)
    c.save()
    code, said = run("read_xactimate.py", tmp_path / "scan.pdf")
    assert code == 1 and "COULD NOT READ" in said


def test_our_own_pdf_keeps_its_options_out_of_the_base(tmp_path):
    est = {"customer": "Jordan Sample", "address": "100 Example St", "estimate_number": "SAMPLE", "date": "2026-01-05", "tax_pct": 0,
           "rooms": [{"name": "Kitchen", "floor_sf": 100, "wall_sf": 320, "floor_perimeter_lf": 40}],
           "sections": [{"name": "Kitchen", "items": [{"description": "Baseboard - 3 1/4\"", "quantity": 40, "unit": "LF", "unit_price": 4, "trade": "Trim"}]},
                        {"name": "Kitchen", "option": "Full Repaint", "items": [{"description": "Paint the walls - two coats", "quantity": 320, "unit": "SF",
                                                                                 "unit_price": 1, "trade": "Painting"}]}]}
    f = tmp_path / "estimate.json"
    f.write_text(json.dumps(est))
    code, said = run("render.py", f, "--out", tmp_path)
    ours = [p for p in tmp_path.glob("*.pdf") if "Xactimate Estimate" in p.name]
    if not ours:
        pytest.skip(f"render.py made no Xactimate PDF: {said[-300:]}")
    code, said = run("read_xactimate.py", ours[0], "--json", tmp_path / "back.json")
    assert code == 0, said
    back = json.loads((tmp_path / "back.json").read_text())
    assert [(s["name"], s.get("option") or "") for s in back["sections"]] == [("Kitchen", ""), ("Kitchen", "Full Repaint")]
    assert back["printed_total"] == 192.0       # 40 x $4 + 20%: the base alone


# ---------------------------------------------------------------- the comparison

def line(n, description, q, unit, price, **kw):
    ext = round(q * price, 2)
    op = kw.pop("op", round(ext * 0.2, 2))
    return {"line_no": n, "description": description, "quantity": q, "unit": unit, "unit_price": price, "tax": 0, "op": op, "rcv": round(ext + op, 2), "note": "", **kw}


def mine(description, q, unit, price, **kw):
    return {"description": description, "quantity": q, "unit": unit, "unit_price": price, "tax": 0, **kw}


OURS = {"estimate_number": "SAMPLE", "price_list": "CODE8X_NOV26", "overhead_pct": 10, "profit_pct": 10,
        "rooms": [{"name": "Kitchen", "floor_sf": 100}, {"name": "Primary Bath", "floor_sf": 50}, {"name": "Office", "floor_sf": 120}],
        "sections": [
            {"name": "General Conditions", "items": [mine("Supervision - per hour", 10, "HR", 70)]},
            {"name": "Kitchen", "items": [mine("Cabinetry - lower (base) units", 12, "LF", 250), mine("Sink - double - Detach & reset", 1, "EA", 160),
                                          mine("1/2\" - drywall per LF - up to 2' tall", 30, "LF", 13.0), mine("Seal/prime (1 coat) then paint (2 coats) the walls", 200, "SF", 1.6)]},
            {"name": "Primary Bath", "items": [mine("Tile floor covering", 50, "SF", 15), mine("Remove Tile floor covering", 50, "SF", 3.3), mine("Toilet - Reset", 1, "EA", 200)]},
            {"name": "Office", "items": [mine("Carpet", 120, "SF", 2.7)]},
            {"name": "Attic", "items": [mine("Batt insulation - 6\" - R19", 60, "SF", 1.5)]},
            {"name": "Kitchen", "option": "Upgrade", "items": [mine("Tile backsplash", 30, "SF", 30)]}]}
THEIRS = {"estimate_number": "00-TEST-100", "claim_number": "00-TEST-100", "carrier": "Example", "price_list": "CODE28_OCT26", "overhead_pct": 10, "profit_pct": 10,
          "sections": [
              {"name": "Mitigation", "items": [line(1, "Water extraction from floor", 300, "SF", 1.0)]},
              {"name": "Kitchen", "items": [line(2, "Detach & Reset Sink - double", 1, "EA", 160), line(3, "1/2\" - drywall per LF - up to 2' tall", 20, "LF", 12.8),
                                            line(4, "Seal/prime (1 coat) then paint (1 coat) the walls", 260, "SF", 1.2), line(5, "Carpet", 40, "SF", 2.7)]},
              {"name": "Master Bathroom", "items": [line(6, "Remove Tile floor covering", 50, "SF", 3.3), line(7, "Install Toilet", 1, "EA", 250),
                                                    line(8, "1/2\" - drywall per LF - up to 2' tall", 5, "LF", 12.8), line(9, "Light fixture", 1, "EA", 80, op=0)]},
              {"name": "Office", "items": [line(10, "Carpet", 120, "SF", 0.95)]}]}


@pytest.fixture(scope="module")
def compared():
    return load("compare_estimates").compare(OURS, THEIRS, {"Primary Bath": "Master Bathroom"})


def test_the_gaps_in_their_own_logic(compared):
    gaps = {(x["room"], x["what"]) for x in compared["removed_not_put_back"]}
    assert gaps == {("Kitchen", "base cabinets"), ("Primary Bath", "tile")}
    assert all(x["ask"] for x in compared["removed_not_put_back"])


def test_missing_short_coats_and_price(compared):
    missing = [(x["room"], x["description"]) for x in compared["missing_from_theirs"]]
    assert ("Kitchen", "Cabinetry - lower (base) units") in missing and ("Whole job", "Supervision - per hour") in missing
    assert not any("backsplash" in d or "Toilet" in d or "Sink" in d for _, d in missing)       # the option, and two that match by other words
    short = compared["short"][0]
    assert (short["description"], short["ask_quantity"], short["their_lines"]) == ("1/2\" - drywall per LF - up to 2' tall", 10, [3])
    coats = [x for x in compared["covered_differently"] if x["fewer_coats"]]
    assert len(coats) == 1 and coats[0]["their_quantity"] == 260        # they have more area: it has to show
    assert [x["description"] for x in compared["priced_low"]] == ["Carpet"]
    assert compared["price_month"]["items"] == 1        # 13.00 against 12.80 is the month, not an ask


def test_the_same_list_forgives_only_the_months_since(monkeypatch):
    cmp = load("compare_estimates")
    ours = json.loads(json.dumps(OURS))
    theirs = json.loads(json.dumps(THEIRS))
    ours["price_list"] = theirs["price_list"] = "CODE8X_OCT26"
    counted = lambda: cmp.compare(ours, theirs, {"Primary Bath": "Master Bathroom"})["price_month"]["items"]
    monkeypatch.setenv("FOREFRONT_TODAY", "2026-10-15")
    assert counted() == 0                               # nothing was raised, so 13.00 against 12.80 is an ask
    monkeypatch.setenv("FOREFRONT_TODAY", "2027-10-15")
    assert counted() >= 1


def test_their_estimate_against_itself_and_what_isnt_ours(compared):
    own = {x["what"]: x for x in compared["own_prices"]}
    assert "line 10" in own["Carpet"]["why"] and "line 5" in own["Carpet"]["why"]
    assert "Primary Bath" in own["paint"]["why"]        # new drywall there, no paint
    assert [x["line"] for x in compared["not_reconstruction"]] == [1]
    assert compared["theirs"]["total"] - compared["theirs"]["reconstruction"] == pytest.approx(360)
    assert compared["op"]["lines_without"] == [9] and compared["op"]["worth"] == 16
    assert "Light fixture" in [x["their_description"] for x in compared["theirs_higher"]]


def test_a_room_nobody_measured_is_flagged(compared):
    assert [x["room"] for x in compared["ours_to_check"]] == ["Attic"] and "guessed size" in compared["ours_to_check"][0]["why"]


def test_rooms_that_dont_match_are_said(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(OURS))
    b.write_text(json.dumps({**THEIRS, "price_list": "COCS28_OCT26"}))
    code, said = run("compare_estimates.py", a, b, "--out", tmp_path / "c.json")
    assert code == 0 and "Rooms not matched - ours: " in said and "different cities" in said
    assert json.loads((tmp_path / "c.json").read_text())["rooms"]["theirs_only"] == [] or "Master Bathroom" in said


def test_cotality_prices_arent_compared():
    c = load("compare_estimates").compare(OURS, {**THEIRS, "kind": "Cotality"}, {"Primary Bath": "Master Bathroom"})
    assert not c["priced_low"] and not c["price_month"]["items"] and any("Cotality" in w for w in c["warnings"])


def pair(ours, theirs, **kw):
    """{room: lines} on each side, compared."""
    side = lambda rooms, price_list: {"price_list": price_list, "overhead_pct": 10, "profit_pct": 10, "sections": [{"name": r, "items": i} for r, i in rooms.items()]}
    return load("compare_estimates").compare(side(ours, "CODE8X_NOV26"), side(theirs, "CODE28_NOV26"), kw.get("aliases"))


def test_one_line_for_the_whole_house_answers_every_room():
    c = pair({r: [mine("Final cleaning", q, "SF", .3)] for r, q in (("Kitchen", 100), ("Bath", 50), ("Den", 60))}, {"Main Level": [line(1, "Final cleaning", 160, "SF", .3)]})
    assert [x["room"] for x in c["covered_differently"]] == ["Kitchen", "Bath"] and [x["room"] for x in c["missing_from_theirs"]] == ["Den"]     # 160 SF runs out
    assert [x["their_quantity"] for x in c["covered_differently"]] == [100, 50]


def test_remove_and_replace_against_two_lines():
    ours = {"Kitchen": [mine("R&R Baseboard", 100, "LF", 5), mine("R&R Smoke detector", 1, "EA", 80)]}
    c = pair(ours, {"Kitchen": [line(1, "Remove Baseboard", 100, "LF", .6), line(2, "Baseboard", 40, "LF", 4.4), line(3, "Remove Smoke detector", 1, "EA", 10)]})
    assert (c["short"][0]["ask_quantity"], c["short"][0]["ask_total"]) == (60, 316.8)      # 600 less the 283.20 they pay
    assert [x["why"] for x in c["covered_differently"]] == ["theirs doesn't have the install part"]
    c = pair(ours, {"Kitchen": [line(1, "Remove Baseboard", 100, "LF", .6)]})
    assert c["removed_not_put_back"][0]["ask"][0]["description"] == "R&R Baseboard"
    c = pair(ours, {"Kitchen": [line(1, "Remove Baseboard", 100, "LF", .6), line(2, "Baseboard", 100, "LF", 3)]})
    assert not c["short"] and (c["priced_low"][0]["their_price"], c["priced_low"][0]["ask_total"]) == (3.6, 140)


def test_an_estimate_against_itself_has_nothing_to_ask():
    both = [mine("R&R Vinyl plank", 100, "SF", 6), mine("Vinyl plank", 15, "SF", 5), mine("Remove Carpet", 80, "SF", .4), mine("Carpet", -5, "SF", 3), mine("Carpet", 80, "SF", 3)]
    c = pair({"Kitchen": both}, {"Kitchen": [line(n, i["description"], i["quantity"], "SF", i["unit_price"]) for n, i in enumerate(both, 1)]})
    assert not any(c[k] for k in ("missing_from_theirs", "short", "priced_low", "covered_differently", "theirs_higher"))


def test_a_line_with_no_money_isnt_paid():
    c = pair({"Kitchen": [mine("Carpet", 100, "SF", 3)]}, {"Kitchen": [line(1, "Carpet", 100, "SF", 0, note="OPEN ITEM")]})
    assert "no money on it (OPEN ITEM)" in c["covered_differently"][0]["why"]


def test_rooms_of_different_kinds_never_match():
    match = load("compare_estimates").match_rooms
    assert match(["Hallway", "Bedroom"], ["Hall Bathroom", "Bedroom Closet"], {})[0] == {}
    assert match(["Laundry", "Main Bath"], ["Laundry room", "Bathroom"], {})[0] == {"Laundry room": "Laundry", "Bathroom": "Main Bath"}
    assert match(["Primary Bath"], ["Master"], {"primary bath": "Master"})[0] == {"Master": "Primary Bath"}
    c = pair({"Hallway": [mine("Carpet", 1, "SF", 3)]}, {"Hall 1": [line(1, "Carpet", 1, "SF", 3)]}, aliases={"Halway": "Hall 1"})
    assert any("Halway" in w and "isn't a room on our estimate" in w for w in c["warnings"])


def test_building_materials_arent_mitigation():
    c = pair({"Bath": [mine("1/2\" moisture resistant drywall", 50, "SF", 3)]}, {"Bath": [line(1, "1/2\" moisture resistant drywall", 50, "SF", 3), line(2, "Moisture meter check", 1, "EA", 50)]})
    assert [x["line"] for x in c["not_reconstruction"]] == [2] and not c["missing_from_theirs"]


def test_a_read_that_didnt_tie_isnt_compared(tmp_path):
    ours = tmp_path / "ours.json"
    ours.write_text(json.dumps(OURS))
    run("read_xactimate.py", two_line(tmp_path / "a.pdf", total="1,900.00"), "--json", tmp_path / "bad.json")
    code, said = run("compare_estimates.py", ours, tmp_path / "bad.json")
    assert code == 1 and "can't be compared" in said


# ---------------------------------------------------------------- the supplement

YES = dict.fromkeys(("existed", "photo", "caused", "unpaid", "like_for_like", "confirmed"), "yes")


def supplement(**kw):
    return {"number": 2, "customer": "Jordan Sample", "address": "100 Example St", "date": "2026-01-15", "photo_report": "Sample - Photo Report.pdf",
            "carrier": {"name": "Example", "claim_number": "00-TEST-100", "estimate_date": "1/5/2026", "total": 5000},
            "conceding": [{"text": "Supervision can come off.", "hunter_ok": True}],
            "items": [{"room": "Kitchen", "description": "Cabinetry - lower (base) units", "quantity": 12, "unit": "LF", "unit_price": 250, "reason": "No cabinets under the sink you reset",
                       "photos": [3], "carrier_lines": [{"line": 21, "description": "Sink - Detach & reset", "quantity": 1, "unit": "EA", "rcv": 192}], "checks": dict(YES)},
                      {"room": "Office", "action": "change", "description": "Carpet", "quantity": 100, "unit": "SF", "unit_price": 2.7, "their_own_mismatch": True,
                       "reason": "Every other room is $2.70", "carrier_lines": [{"line": 40, "description": "Carpet", "quantity": 100, "unit": "SF", "rcv": 114}], "checks": dict(YES)},
                      {"room": "Office", "description": "Final cleaning", "status": "refused", "answer": "not owed"}], **kw}


def write(tmp_path, d, *flags):
    f = tmp_path / "supplement.json"
    f.write_text(json.dumps(d))
    return run("supplement_pdf.py", f, "--out", tmp_path, *flags)


def test_the_supplement_pdf(tmp_path):
    code, said = write(tmp_path, supplement(op_request={"base": 1000, "trades": ["drywall", "painting", "flooring"]}))
    assert code == 0, said
    with pdfplumber.open(tmp_path / "Sample - Supplement Request 2.pdf") as p:
        text = "\n".join(page.extract_text() for page in p.pages)
        fonts = {}
        for page in p.pages:
            for row in page.extract_text_lines():
                fonts[row["text"]] = row["chars"][0]["fontname"]
    bold = lambda start: "Bold" in next(f for t, f in fonts.items() if t.startswith(start))
    assert bold("1. ") and bold("2. Change to") and not bold("Your estimate, line 21") and not bold("Your estimate, line 40")
    # 12 x 250 + 20% = 3,600; 270 + 20% - 114 = 210; O&P 20% of 1,000. Their $192 sink is never added.
    assert re.search(r"Total Supplement Requested \$4,010\.00", text) and "$3,600.00" in text and "$210.00" in text
    assert "cleaning" not in text and "Photo 3" in text and "Supplement Request 2" in text


def test_no_prices(tmp_path):
    code, _ = write(tmp_path, supplement(), "--no-prices")
    with pdfplumber.open(tmp_path / "Sample - Supplement Request 2.pdf") as p:
        text = "\n".join(page.extract_text() for page in p.pages)
    assert code == 0 and "12 LF" in text and "UNIT PRICE" not in text and "3,600" not in text


def test_nothing_unproven_goes_out(tmp_path):
    d = supplement()
    d["items"][0]["checks"].update(existed="unknown", like_for_like="no")
    code, said = write(tmp_path, d)
    assert code == 1 and "ASK HUNTER" in said and "before the loss" in said and "upgrade" in said and not list(tmp_path.glob("*.pdf"))
    d["items"][0]["hunter_ok"] = True
    assert write(tmp_path, d)[0] == 0


@pytest.mark.parametrize("change,why", [
    (lambda d: d["items"][0].update(quantity=0), "don't guess a size"),
    (lambda d: d.pop("photo_report"), "photo_report"),
    (lambda d: d["items"][0].update(photos=[]), "photos is empty"),
    (lambda d: d["items"][0].update(asked_before=True), "already refused"),
    (lambda d: d["items"][0].update(description="Dehumidifier"), "isn't reconstruction"),
    (lambda d: d.update(conceding=[{"text": "Paint"}]), "does Hunter agree"),
    (lambda d: d.update(op_request={"base": 1000, "trades": ["painting"]}), "don't ask for O&P"),
    (lambda d: d.update(op_request={"base": 1000, "trades": ["painting", "drywall", "tile"], "lines": [40]}), "carries its own O&P"),
    (lambda d: d["items"][1]["carrier_lines"][0].pop("rcv"), "has no rcv"),
    (lambda d: d["items"][0].update(replaces=[{"line": "40", "rcv": 114}]), "come off twice"),
    (lambda d: d["items"].append(dict(d["items"][0])), "already asks for this"),
    (lambda d: d["items"][0].update(quantity=-2), "below zero"),
    (lambda d: d["items"][0].update(unit_price=0, price_from="carrier"), "no unit price"),
    (lambda d: d.update(date="1/15/2026"), "must look like"),
])
def test_what_stops_it(tmp_path, change, why):
    d = supplement()
    change(d)
    code, said = write(tmp_path, d)
    assert code == 1 and why in said


def test_a_bid_takes_the_place_of_their_lines(tmp_path):
    m = load("supplement_pdf")
    bid = {"quantity": 1, "unit": "EA", "unit_price": 1000, "replaces": [{"line": 50, "rcv": 300}], "carrier_lines": [{"line": 49, "rcv": 80}]}
    assert m.Money({}).line(bid)["ask"] == 900
    d = supplement()
    for i in d["items"][:2]:
        i["replaces"] = [{"line": 50, "rcv": 300}]
    d["items"][1]["action"] = "add"
    assert any("come off twice" in s for s in m.review(d)[0])


# ---------------------------------------------------------------- faults found by writing whole jobs with the skill

def test_filling_drying_holes_is_the_repair():
    c = pair({"Den": [mine("Fill holes created by wall cavity drying", 12, "EA", 3), mine("Air mover", 1, "EA", 30)]}, {"Den": [line(1, "Dry wall cavities - drying", 1, "EA", 50)]})
    assert [x["description"] for x in c["missing_from_theirs"]] == ["Fill holes created by wall cavity drying"]
    assert [x["description"] for x in c["not_reconstruction_ours"]] == ["Air mover"] and c["ours"]["reconstruction"] == 43.2


def test_two_names_for_masking_are_one_job():
    c = pair({"Den": [mine("Mask wall - plastic, paper, tape (per LF)", 14, "LF", 2)]}, {"Den": [line(1, "Mask and prep for paint - plastic, paper, tape (per LF)", 14, "LF", 2)]})
    assert not c["missing_from_theirs"] and len(c["covered_differently"]) == 1


def test_more_floor_back_than_came_out_is_pointed_at():
    c = pair({"Bath": [mine("Tile floor covering", 60, "SF", 18)]}, {"Bath": [line(1, "Remove Tile floor covering", 40, "SF", 4)]})
    assert "we put back 60 SF and they took out 40 SF (line 1)" in c["ours_to_check"][0]["why"]
    c = pair({"Bath": [mine("Tile floor covering", 41, "SF", 18)]}, {"Bath": [line(1, "Remove Tile floor covering", 40, "SF", 4)]})
    assert not c["ours_to_check"]


def test_a_draft_shows_hunter_what_is_open(tmp_path):
    d = supplement(conceding=["Supervision can come off."])
    d["items"][0]["checks"].update(existed="unknown")
    code, said = write(tmp_path, d, "--draft")
    assert code == 0 and "for Hunter only" in said and [f.name for f in tmp_path.glob("*.pdf")] == ["Sample - DRAFT Supplement Request 2.pdf"]
    with pdfplumber.open(tmp_path / "Sample - DRAFT Supplement Request 2.pdf") as p:
        text = " ".join(" ".join(page.extract_text() for page in p.pages).split())
    assert "Not for the carrier" in text and "Hunter to confirm: Was it there before the loss?" in text
    d["items"][0]["quantity"] = 0
    assert write(tmp_path, d, "--draft")[0] == 1
