"""The four PDFs: they agree on tax, options and totals, and the words match the numbers."""
import csv
import importlib
import json
import re
import subprocess
import sys

import pdfplumber
import pytest

from estimator.config import DEFAULTS_PATH
from tests.test_skill import SCRIPTS, run

sys.path.insert(0, str(SCRIPTS))
REFS = SCRIPTS.parent / "references"
KINDS = ("Reconstruction Estimate", "Reconstruction Agreement", "Xactimate Estimate", "Itemized Estimate")
TOTAL = {"Reconstruction Estimate": r"Total Job Price(?: \(Base Scope\))?: \$([\d,.]+\d)",
         "Reconstruction Agreement": r"Total Agreement Amount \$([\d,.]+\d)",
         "Xactimate Estimate": r"Total Estimate: ([\d,.]+\d)", "Itemized Estimate": r"Total Estimate \$\S+ \$\S+ \$([\d,.]+\d)"}


def item(desc, qty, price, trade, unit="SF", **kw):
    return {"description": desc, "quantity": qty, "unit": unit, "unit_price": price, "trade": trade, **kw}


def job(**kw) -> dict:
    d = {"customer": "Jane Doe", "address": "1 Main St, Denver, CO 80211", "estimate_number": "DOE_1_REC", "date": "2026-12-01",
         "sections": [
             {"name": "Kitchen", "option": "", "items": [
                 item('1/2" drywall - hung, taped, ready for texture', 103.33, 2.72, "Drywall"),
                 item("Baseboard - 3 1/4\"", 46.29, 5.13, "Finish Carpentry / Trim", "LF"),
                 item("Dishwasher - Detach & reset", 1, 250.55, "Appliances", "EA", owner_can_do="Dishwasher")]},
             {"name": "Pantry", "option": "Pantry Repairs", "items": [item("Texture drywall - machine", 313, 0.89, "Drywall")]},
             {"name": "Den", "option": "New Den Floor", "items": [item("Vinyl plank flooring", 211.7, 7.37, "Flooring")]}],
         "trades": [{"trade": "Drywall", "bullets": ["Replace drywall"]}, {"trade": "Appliances", "bullets": ["Reset dishwasher"]},
                    {"trade": "Finish Carpentry / Trim", "bullets": ["Replace baseboard"]},
                    {"trade": "Drywall", "option": "Pantry Repairs", "bullets": ["Texture the pantry"]},
                    {"trade": "Flooring", "option": "New Den Floor", "bullets": ["New vinyl plank"]}]}
    return {**d, **kw}


def render(tmp_path, data, name="Doe"):
    (tmp_path / "estimate.json").write_text(json.dumps(data))
    out = tmp_path / "out"
    p = subprocess.run([sys.executable, str(SCRIPTS / "render.py"), str(tmp_path / "estimate.json"), "--out", str(out)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    pages = {}
    for k in KINDS:
        with pdfplumber.open(out / f"{name} - {k}.pdf") as pdf:
            pages[k] = [pg.extract_text() or "" for pg in pdf.pages]
    return pages, p


def totals(pages) -> set:
    return {re.search(TOTAL[k], " ".join(" ".join(pages[k]).split()))[1] for k in KINDS}


def test_untaxed_base_total(tmp_path):
    pages, _ = render(tmp_path, job())
    # 281.06 + 56.21, 237.47 + 47.49, 250.55 + 50.11
    assert totals(pages) == {"922.89"}          # the options are in none of them
    x = " ".join(" ".join(pages["Xactimate Estimate"]).split())
    assert "Optional: Pantry Repairs" in x and "Not included in the total estimate" in x and "Line Item Totals: DOE_1_REC 0.00 153.81 922.89" in x


def test_sales_tax_is_in_every_document(tmp_path):
    pages, p = render(tmp_path, job(tax_pct=9.15))
    # 25.72 + 21.73 + 22.93 of tax
    assert totals(pages) == {"993.27"}
    assert "$993.27  (Xactimate-style, no markup: $993.27)" in p.stdout
    data = job(tax_pct=9.15)
    data["sections"][0]["items"][0]["tax"] = 5      # a line's own tax wins over the rate
    assert totals(render(tmp_path, data)[0]) == {"972.55"}


def test_units_all_count(tmp_path):
    data = job(units=True)
    data["sections"] = data["sections"][1:]
    pages, _ = render(tmp_path, data)
    assert totals(pages) == {"2,206.56"} and "Optional" not in " ".join(pages["Xactimate Estimate"])


@pytest.mark.parametrize("markup", [0, 5.5, 7.3])
def test_picked_package_is_the_agreement(tmp_path, markup):
    before = " ".join(render(tmp_path, job(markup_pct=markup))[0]["Reconstruction Estimate"])
    m = lambda s: float(s.replace(",", ""))
    base, pantry = map(m, re.findall(r"\$([\d,.]+)", before.split("Pick your package")[1])[:2])
    credit = m(re.search(r"Dishwasher \$([\d,.]+)", before)[1])
    pages, p = render(tmp_path, job(markup_pct=markup, accepted_options=["pantry repairs"], owner_doing=["Dishwasher"],
                                    owner_supplied=["Den flooring"], timeline={"duration": "About 3 weeks"}, intro="Options are listed below."))
    agreement = " ".join(pages["Reconstruction Agreement"])
    assert m(re.search(TOTAL["Reconstruction Agreement"], agreement)[1]) == round(pantry - credit, 2)
    assert m(re.search(TOTAL["Reconstruction Estimate"], " ".join(pages["Reconstruction Estimate"]))[1]) == round(pantry - credit, 2)
    assert "Texture the pantry" in agreement and "New Den Floor" not in agreement and "Optional" not in agreement
    assert "Reset dishwasher" not in agreement and "YOU ARE DOING" in agreement and "Options are listed" not in agreement
    assert "Den flooring" in agreement and "About 3 weeks" in agreement
    assert "handle yourself" not in " ".join(pages["Reconstruction Estimate"])
    if not markup:
        assert len(totals(pages)) == 1
    # picking nothing extra signs the base as quoted
    assert m(re.search(TOTAL["Reconstruction Agreement"], " ".join(
        render(tmp_path, job(markup_pct=markup, accepted_options=[]))[0]["Reconstruction Agreement"]))[1]) == base


def test_a_misspelled_pick_stops_instead_of_dropping_it(tmp_path):
    for bad in ({"accepted_options": ["Pantry"]}, {"owner_doing": ["Sink"]}):
        (tmp_path / "e.json").write_text(json.dumps(job(**bad)))
        p = subprocess.run([sys.executable, str(SCRIPTS / "render.py"), str(tmp_path / "e.json"), "--out", str(tmp_path)], capture_output=True, text=True)
        assert p.returncode and next(iter(bad)) in p.stderr and not list(tmp_path.glob("*.pdf"))


@pytest.mark.parametrize("path", [SCRIPTS.parent / "assets" / "company.json", DEFAULTS_PATH])
def test_agreement_terms_match_the_payment_table(path):
    c = json.loads(path.read_text(encoding="utf-8"))
    text = json.dumps(c)
    pay = next(t for t in c["agreement_terms"] if t["text"].startswith("Payments"))["sub"]
    for words, b in zip(pay, c["billing"]):
        assert f"{b['pct']:g}%" in words
    assert "40% of the Work Price" in text and "of the remainder of" not in text
    assert text.count("except appliances listed in the scope of work") == 2
    assert "scope of work is reduced after this Agreement is signed" in text


def test_our_wording_says_what_the_item_says():
    with open(REFS / "our_wording.csv", newline="", encoding="utf-8") as f:
        rows = [(r["description"], r["ours"].lower()) for r in csv.DictReader(f)]
    wrong = [d for d, o in rows if
             (d.startswith("R&R ") and not o.startswith("remove"))
             or (re.search(r"- Reset$", d) and re.search("take off|remove", o))
             or (d.startswith("Remove ") and "&" not in d and re.match("install|replace", o))
             or (o.startswith(("remove and replace", "take off and reinstall"))
                 and not re.search(r"r&r|remove|detach|d&r|replacement|tear", d, re.I))]
    assert not wrong


def test_dropped_customer_wording_is_reported(tmp_path):
    data = job(areas=[{"name": "Kitchen", "bullets": ["Lost"]}])
    data["trades"][2]["trade"] = "Finish Carpentry"
    err = render(tmp_path, data)[1].stderr
    assert "'Finish Carpentry' matches no line items" in err and "'Finish Carpentry / Trim' has no customer bullets" in err and "areas:" in err
    assert render(tmp_path, job())[1].stderr == ""


@pytest.mark.parametrize("customer, stem", [
    ("Jane Doe", "Doe"), ("Doe, Jane", "Doe"), ("Doe,", "Doe"), ("John Smith Jr.", "Smith"), ("John Smith, Jr.", "Smith"), ("Ann Cole-Warner III", "Cole-Warner"),
    ("Unit Owners Association LLC", "Unit Owners Association LLC"), ("ABC Properties, LLC", "ABC Properties, LLC"),
    ("A/B Properties/West", "A_B Properties_West"), ("", "DOE_1_REC")])
def test_file_names(customer, stem):
    from file_names import file_stem
    assert file_stem({"customer": customer, "estimate_number": "DOE_1_REC"}) == stem
    assert file_stem({"customer": customer, "file_name": "Maple Court - Unit 12"}) == "Maple Court - Unit 12"


def test_entry_sheet_with_a_slash_in_the_name(tmp_path):
    (tmp_path / "e.json").write_text(json.dumps(job(customer="A/B Properties/West")))
    run("entry_sheet.py", tmp_path / "e.json", "--out", tmp_path)
    assert (tmp_path / "A_B Properties_West - Xactimate Entry Sheet.pdf").exists()


def test_no_note_to_self_on_the_xactimate_pdf(tmp_path):
    data = job()
    data["sections"][0]["items"][0]["price_source"] = "estimated"
    pages, p = render(tmp_path, data)
    assert "verify" not in " ".join(pages["Xactimate Estimate"]) and "1 items priced without price-book history" in p.stdout


def test_estimate_headings_and_total_never_stand_alone(tmp_path):
    from render import Job, render_estimate
    company = json.loads((SCRIPTS.parent / "assets" / "company.json").read_text(encoding="utf-8"))
    for lines in range(1, 60, 2):
        data = job()
        data["sections"] = data["sections"][:1]
        data["trades"][0]["bullets"] = [f"Line {n}" for n in range(min(lines, 30))]
        data["trades"][2]["bullets"] = [f"Line {n}" for n in range(max(1, lines - 30))]
        render_estimate(Job(data, company), company, tmp_path / "e.pdf")
        with pdfplumber.open(tmp_path / "e.pdf") as pdf:
            pages = [p.extract_text() for p in pdf.pages]
        (page,) = [p for p in pages if "What This Does Not Include" in p]
        assert "Damage we cannot see yet" in page and "Total Job Price: $" in page and "Licensed" in page, lines
        assert all("Drywall ·" in p for p in pages if "The work" in p), lines


def test_long_names_stay_clear_of_the_amounts(tmp_path):
    long = "Flooring — Luxury Vinyl Plank, Kitchen and Dining and Hall and Stairs and Entry and the Whole of the Upper Level and Landing"
    data = job(estimate_number="DOE_" + "LONGNUMBER_" * 12)
    data["sections"] += [{"name": f"Room {n}", "option": f"Option {n}", "items": [item("Vinyl plank flooring", 5684, 7.37, long)]} for n in range(3)]
    pages, _ = render(tmp_path, data)
    with pdfplumber.open(tmp_path / "out" / "Doe - Reconstruction Estimate.pdf") as pdf:
        words = [w["text"] for p in pdf.pages for w in p.extract_words()]
    assert words.count("$50,269.30") >= 3
    assert "$50,269.30" in " ".join(pages["Reconstruction Agreement"])
    for text in pages["Itemized Estimate"]:
        assert re.search(r"\.\.\. ?Forefront Building \+ Restoration \| Page \d+", text)


def test_items_land_in_their_own_category(monkeypatch):
    import xactimate_pdf as x
    # with no price list (as on GitHub) the keywords have to get these right by themselves
    monkeypatch.setattr(x, "_listed", {})
    for desc, group, category in [
            ("Countertop - flat laid plastic laminate", "Cabinets", "CABINETRY"),
            ("Drywall patch / small repair, ready for paint", "Drywall", "DRYWALL"),
            ("Washing machine - Remove & reset", "Appliances", "APPLIANCES"),
            ("Carpenter - General Framer - per hour", "Framing", "FRAMING & ROUGH CARPENTRY"),
            ("Vinyl floor covering (sheet goods)", "Vinyl Flooring", "FLOOR COVERING - VINYL"),
            ("Cove base molding - rubber or vinyl, 4\" high", "Baseboard", "FLOOR COVERING - VINYL"),
            ("Paint baseboard - one coat", "Baseboard", "PAINTING"),
            ("Snaplock Laminate - simulated wood flooring", "Snaplock Laminate", "FLOOR COVERING - LAMINATE - SIMULATED WOOD"),
            ("Vanity with countertop - Detach & reset", "Vanity", "CABINETRY")]:
        assert (x.group_of({"description": desc}), x.category_of({"description": desc})) == (group, category), desc
    # on the list: its category decides, also for the R&R and Remove wordings
    monkeypatch.setattr(x, "_listed", {"odd thing": "Plumbing", "snaplock laminate - simulated wood flooring": "Wood"})
    assert x.category_of({"description": "R&R Odd thing"}) == "PLUMBING"
    assert x.category_of({"description": "Remove Snaplock Laminate - simulated wood flooring"}) == "FLOOR COVERING - LAMINATE - SIMULATED WOOD"


def test_a_turned_down_option_leaves_nothing_behind(tmp_path):
    data = job(accepted_options=["Pantry Repairs"], owner_doing=["Dishwasher"], owner_supplied=["Den flooring"], rooms=[
        {"name": "Kitchen", "floor_sf": 100, "wall_sf": 300}, {"name": "Pantry", "floor_sf": 20, "wall_sf": 80},
        {"name": "Den", "floor_sf": 211, "wall_sf": 400}])
    pages, p = render(tmp_path, data)
    x = " ".join(" ".join(pages["Xactimate Estimate"]).split())
    assert "120.00 SF Floor" in x and "380.00 SF Walls" in x        # not the den's
    assert "Not taken: New Den Floor" in p.stdout
    run("entry_sheet.py", tmp_path / "estimate.json", "--out", tmp_path)
    with pdfplumber.open(tmp_path / "Doe - Xactimate Entry Sheet.pdf") as pdf:
        sheet = " ".join(pg.extract_text() for pg in pdf.pages)
    assert "Texture drywall" in sheet and "Vinyl plank" not in sheet and "Dishwasher" not in sheet and "optional" not in sheet


def test_joining_an_option_never_hides_base_work_without_bullets(tmp_path):
    data = job(accepted_options=["Pantry Repairs"])
    data["trades"] = [t for t in data["trades"] if t["trade"] != "Drywall" or t.get("option")]
    agreement = " ".join(render(tmp_path, data)[0]["Reconstruction Agreement"])
    assert "Texture the pantry" in agreement and "hung, taped, ready for texture" in agreement


def test_owner_doing_everything_still_renders(tmp_path):
    data = job(owner_doing=["Dishwasher"])
    data["sections"] = [{"name": "Kitchen", "items": data["sections"][0]["items"][2:]}]
    assert totals(render(tmp_path, data)[0]) == {"0.00"}
