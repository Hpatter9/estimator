"""check_estimate.py, labor_minimums.py, compare_versions.py and the fields they lean on. Everything here is made up."""
import copy
import csv
import json
import os
import re
import subprocess
import sys

import pdfplumber
import pytest
from PIL import Image

from tests.test_skill import SCRIPTS, run

sys.path.insert(0, str(SCRIPTS))
import check_estimate as ce  # noqa: E402
import compare_versions as cv  # noqa: E402
import labor_minimums as lm  # noqa: E402
import price_lookup as pl  # noqa: E402
import xactimate_pdf as xp  # noqa: E402

LIST = "CODE8X_TEST"
PRICES = [("Outlet or switch - Detach & reset", "EA", 25), ("Electrical - Labor Minimum", "EA", 300), ("Drywall - Labor Minimum", "EA", 500),
          ("Vinyl Floor Covering - Labor Minimum", "EA", 280), ("Wood Floor Covering - Labor Minimum", "EA", 330), ("Plumbing - Labor Minimum", "EA", 400),
          ("1/2\" - drywall per LF - up to 2' tall", "LF", 12), ("Vinyl plank flooring", "SF", 6), ("Angle stop valve", "EA", 60),
          ("Carpet - per specs from independent carpet analysis", "SF", 1), ("Carpet - Labor Minimum", "EA", 250), ("Tackless strip - per LF", "LF", .9)]


@pytest.fixture(autouse=True)
def price_files(tmp_path_factory, monkeypatch):
    """A small made-up price list, history and component file in place of the real ones."""
    d = tmp_path_factory.mktemp("prices")

    def write(name, head, rows):
        with open(d / name, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([head, *rows])
        return d / name
    monkeypatch.setattr(pl, "LIST", write("list.csv", ["description", "unit", "price", "price_list"], [(*r, LIST) for r in PRICES]))
    monkeypatch.setattr(pl, "BOOK", write("book.csv", ["description", "unit", "median_price", "latest_price", "min_price", "max_price", "times_used"], [
        ("Paint the walls - two coats", "SF", 1.2, 1.3, .9, 1.6, 50), ("Insulation labor minimum", "EA", 170, 170, 100, 200, 40)]))
    monkeypatch.setattr(pl, "COMPONENTS", write("parts.csv", ["code", "description", "unit", "unit_price", "price_list"], [("PLMSTOP", "Stop valve", "EA", 15, LIST)]))
    monkeypatch.setattr(pl, "MANUAL_COMPONENTS", d / "none.csv")
    monkeypatch.setattr(pl, "TRADE", d / "trade.csv")
    clear()
    yield write
    clear()


def clear():
    for f in (ce._lists, ce._book, lm._materials, lm._parts, lm._list_prices, lm._printed_prices):
        f.cache_clear()


def item(desc, qty, price, trade="Drywall", unit="SF", source="price_list", **kw):
    return {"description": desc, "quantity": qty, "unit": unit, "unit_price": price, "trade": trade, "price_source": source, **kw}


def outlet(n=2, **kw):
    return item("Outlet or switch - Detach & reset", n, 25, "Electrical", "EA", **kw)


def good(**kw) -> dict:
    d = {"customer": "Jane Doe", "address": "1 Main St, Denver, CO 80211", "date": "2026-12-01", "price_list": LIST, "claim_number": "TEST-1",
         "rooms": [{"name": "Kitchen", "floor_sf": 144, "wall_sf": 384, "floor_perimeter_lf": 48, "ceiling_perimeter_lf": 48}],
         "sections": [{"name": "Kitchen", "option": "", "items": [
             item("1/2\" - drywall per LF - up to 2' tall", 48, 12, unit="LF"), item("Paint the walls - two coats", 384, 1.2, "Painting", source="price_book"),
             item("Vinyl plank flooring", 151, 6, "Flooring", material=3), outlet(12)]}],
         "trades": [{"trade": t, "bullets": ["Do the work"]} for t in ("Drywall", "Painting", "Flooring", "Electrical")]}
    d.update(kw)
    return d


def with_items(*items, **kw):
    d = good(**kw)
    d["sections"][0]["items"] += items
    return d


def wrong(d, folder=None):
    return " | ".join(ce.check(d, folder)[0])


def look(d, folder=None):
    w, k = ce.check(d, folder)
    assert not w, w
    return " | ".join(k)


def text(f):
    with pdfplumber.open(f) as p:
        return " ".join(" ".join(pg.extract_text() or "" for pg in p.pages).split())


def build(tmp_path, d, *args):
    (tmp_path / "e.json").write_text(json.dumps(d))
    p = subprocess.run([sys.executable, str(SCRIPTS / "render.py"), str(tmp_path / "e.json"), "--out", str(tmp_path / "o"), *args], capture_output=True,
                       text=True, env={**os.environ, "FOREFRONT_PRICE_DIR": str(tmp_path / "noprices")})
    return p, {f.stem.split(" - ", 1)[1]: text(f) for f in (tmp_path / "o").glob("*.pdf")}


# ---------------------------------------------------------------- shape

def test_a_normal_estimate_has_nothing_wrong():
    w, k = ce.check(good())
    assert w == [] and not any("minimum lines" in x or "room" in x or "price" in x for x in k), k


@pytest.mark.parametrize("change,says", [
    (lambda d: d["sections"][0]["items"][0].update(qty=d["sections"][0]["items"][0].pop("quantity")), "found 'qty', use 'quantity'"),
    (lambda d: d["sections"][0]["items"][0].update(price=d["sections"][0]["items"][0].pop("unit_price")), "found 'price', use 'unit_price'"),
    (lambda d: d["sections"][0]["items"][0].update(quantity=None), "no quantity"),
    (lambda d: d["sections"][0]["items"][0].update(quantity="48 LF"), "quantity should be just a number"),
    (lambda d: d.update(customer={"name": "Jane Doe"}), "customer should be plain text"),
    (lambda d: d.update(client=d.pop("customer")), "found 'client', use 'customer'"),
    (lambda d: d.update(sections=[]), "there are no line items"),
    (lambda d: d.update(rooms=[{"name": "Kitchen", "items": [1]}], sections=None), "move them to sections[].items"),
    (lambda d: d.update(sections=[{"items": []}]), "needs a \"name\""),
    (lambda d: d.update(sections={"Kitchen": []}), "there are no line items"),
    (lambda d: d.update(date="December 1, 2026"), "date should look like"),
    (lambda d: d.update(trades=["Drywall"]), "trades should be a list"),
    (lambda d: d.update(trades=[{"name": "Drywall", "bullets": []}]), "use 'trade'"),
    (lambda d: d.update(accepted_options=["Nope"]), "no option named 'Nope'"),
])
def test_wrong_shapes_are_named(change, says):
    d = good()
    change(d)
    assert says in wrong(d)


@pytest.mark.parametrize("junk", [[], None, "x", 3, {}, {"sections": [None]}, {"sections": [{"name": "A", "items": "x"}]}, {"customer": 1, "address": [], "sections": [{"name": "A", "items": [None]}]}])
def test_any_junk_gets_a_message_not_a_crash(junk):
    assert ce.check(junk)[0]


def test_render_refuses_and_writes_nothing(tmp_path):
    d = good()
    d["sections"][0]["items"][0]["qty"] = d["sections"][0]["items"][0].pop("quantity")
    p, pdfs = build(tmp_path, d)
    assert p.returncode == 1 and "WRONG:" in p.stderr and "Nothing was rendered" in p.stderr and not pdfs
    p = subprocess.run([sys.executable, str(SCRIPTS / "check_estimate.py"), str(tmp_path / "e.json")], capture_output=True, text=True)
    assert p.returncode == 1 and p.stdout.startswith("WRONG:")


# ---------------------------------------------------------------- prices and quantities

def test_absurd_and_zero_prices_are_wrong_and_small_differences_are_not():
    assert "priced $99.00 per EA, the CODE8X_TEST list has $25.00" in wrong(with_items(outlet() | {"unit_price": 99}))
    assert "price is $0" in wrong(with_items(outlet() | {"unit_price": 0}))
    assert "never charged more than $1.60" in wrong(with_items(item("Paint the walls - two coats", 9, 12, "Painting", source="price_book")))
    assert "1 lines aren't at the CODE8X_TEST price" in look(with_items(outlet() | {"unit_price": 27}))
    assert "unknown price_source 'guess'" in look(with_items(outlet() | {"price_source": "guess"}))


def test_open_bids_lab_prices_and_a_checked_line_are_not_wrong():
    assert "add nothing to the total" in look(with_items(item("Furnace (OPEN BID)", 1, 0, "HVAC", "EA")))
    look(with_items(item("Carpet - per specs from independent carpet analysis", 100, 4.5, "Flooring", source="itel")))
    look(with_items(item("Carpet - per specs from independent carpet analysis", 100, 4.5, "Flooring")))
    look(with_items(outlet() | {"unit_price": 99, "checked": "floor boxes, sub's quote"}))
    look(with_items(outlet() | {"unit_price": 99, "price_source": "xactimate"}))


def test_a_list_that_is_not_loaded_is_one_line_and_minimums_are_left_alone():
    k = ce.check(with_items(item("Electrical - Labor Minimum", 1, 61.5, "Electrical", "EA"), price_list="COBO8X_NOPE"))[1]
    assert sum("isn't loaded here" in x for x in k) == 1 and not any("aren't at" in x or "not on the" in x for x in k)


def test_quantities_against_the_room():
    assert "2,400 LF, but the room is only 48 LF around" in wrong(with_items(item("Tape joint for new to existing drywall - per LF", 2400, 8, unit="LF", source="estimated")))
    assert "every surface in the room together is 672 SF" in wrong(with_items(item("Texture drywall - machine", 5000, 1, source="estimated")))
    assert "more than the room's size" in look(with_items(item("Vinyl plank flooring", 400, 6, "Flooring")))
    assert "more than the room's size" not in look(with_items(item("Vinyl plank flooring", 400, 6, "Flooring", note="Includes the hall")))
    look(with_items(item("2\" x 4\" lumber", 500, 3, "Framing", "LF", source="estimated")))      # studs run past the walls


def test_rooms_that_match_nothing_and_missing_pictures(tmp_path):
    d = good()
    d["sections"][0]["name"] = "Kitchen/Dining"
    assert "'Kitchen/Dining': the name matches no room. Measured rooms not used: 'Kitchen'" in look(d)
    d = good(sketches=[{"title": "1st Floor", "image": "nope.png"}], selections=[{"title": "Floor", "picture": "gone.jpg"}])
    k = look(d, tmp_path)
    assert "nope.png" in k and "gone.jpg" in k
    (tmp_path / "sketch").mkdir()
    Image.new("RGB", (9, 9)).save(tmp_path / "sketch" / "nope.png")         # another session's path, same file in the job folder
    assert "nope.png" not in look(good(sketches=[{"title": "1st Floor", "image": "/old/session/nope.png"}]), tmp_path)


# ---------------------------------------------------------------- wording and scope

def test_option_words_after_the_options_are_settled():
    d = with_items(accepted_options=["Pantry"])
    d["sections"].append({"name": "Pantry", "option": "Pantry", "items": [outlet()]})
    d["trades"][0]["bullets"] = ["Texture the pantry (optional)"]
    assert "still reads as optional" in wrong(d)
    del d["accepted_options"]
    look(d)
    d["accepted_options"], d["trades"][0]["bullets"] = ["Pantry"], ["Texture the pantry"]
    look(d)


@pytest.mark.parametrize("words", ["All amounts include overhead and profit", "price estimated - verify before sending", "Includes 10% markup"])
def test_words_that_never_print(words):
    assert wrong(with_items(outlet(note=words)))


def test_mold_only_matters_to_an_adjuster_and_molding_is_fine():
    assert '"mold" is left out' in look(with_items(outlet(note="Wall had mold")))
    assert "left out of documents" not in look(with_items(outlet(note="Behind the crown molding")))
    assert "left out of documents" not in look(with_items(outlet(note="Wall had mold"), type_of_estimate="Mold"))
    assert "left out of documents" not in look(with_items(outlet(note="Wall had mold"), claim_number=""))


def test_scope_slips_are_pointed_out():
    sup = item("Residential Supervision / Project Management - per hour", 4, 80, "General Conditions", "HR", source="estimated")
    assert "supervision hours" in look(with_items(sup))
    assert "supervision hours" not in look(with_items(sup, customer="Maple Court HOA"))
    toilet = item("Toilet - Reset", 1, 200, "Plumbing", "EA", source="estimated")
    assert "where the item is now" in look(with_items(toilet))
    assert "where the item is now" not in look(with_items(toilet | {"note": "In the garage"}))
    joint = item("Tape joint for new to existing drywall - per LF", 48, 8, unit="LF", source="estimated")
    assert "tape joint where" in look(with_items(joint))
    assert "tape joint where" not in look(with_items(joint | {"note": "At the ceiling patch"}))
    base = item("Seal & paint baseboard - two coats", 48, 2, "Painting", "LF", source="estimated")
    caulk = item("Caulking - acrylic", 48, 3, "Painting", "LF", source="estimated")
    assert "separate caulking" in look(with_items(base, caulk)) and "separate caulking" not in look(with_items(caulk))
    pad = item("Underlayment - rubber", 144, 1.5, "Flooring", source="estimated")
    d = with_items(pad)
    assert "second one can void" not in look(d)
    d["trades"][2]["bullets"] = ["Install vinyl plank with an attached pad"]
    assert "second one can void" in look(d)
    assert "tackless" in look(with_items(item("Carpet", 144, 3, "Flooring", source="estimated"), item("Tackless strip - per LF", 48, .9, "Flooring", "LF")))


def test_a_small_out_of_pocket_job_is_pointed_out():
    small = good(claim_number="")
    small["sections"][0]["items"] = [outlet()]
    assert "minimum for an out-of-pocket job" in look(small)
    small["claim_number"] = "TEST-1"
    assert "minimum for an out-of-pocket job" not in look(small)


# ---------------------------------------------------------------- labor minimums

def trades(d, **kw):
    return {(r["trade"], r["option"]): r for r in lm.work_out(d, **kw)}


def test_shortfall_and_the_line_to_paste():
    d = good()
    d["sections"].append({"name": "Hall", "items": [outlet(3)]})
    d["sections"][0]["items"][3]["quantity"] = 1
    r = trades(d)[("Electrical", "")]
    assert (r["labor"], r["minimum"], r["short"], r["status"], r["room"]) == (100, 300, 200, "add", "Hall")
    assert r["line"]["description"] == "Electrical - Labor Minimum" and r["line"]["unit_price"] == 200 and r["line"]["price_source"] == "price_list"
    assert r["line"]["note"].startswith("Labor minimum $300.00 less $100.00") and r["line"]["trade"] == "Electrical"
    assert "Electrical is short by $200.00" in look(d)
    d["sections"][1]["items"].append(r["line"])         # pasted in: settled, and nothing left to say
    r = trades(d)[("Electrical", "")]
    assert r["status"] == "has one" and r["short"] == r["line_total"] == 200 and "Electrical" not in look(d)
    d["sections"][1]["items"][-1]["unit_price"] = 90
    assert "Electrical is $90.00, the math gives $200.00" in look(d)


def test_it_says_what_it_cannot_work_out_and_material_settles_it():
    d = good()
    r = trades(d)
    assert r[("Drywall", "")]["status"] == "unknown" and r[("Drywall", "")]["need"] == ["1/2\" - drywall per LF - up to 2' tall"]
    assert "CAN'T BE WORKED OUT" in " ".join(lm.report(list(r.values())))
    assert r[("Vinyl Floor Covering", "")]["labor"] == 453      # 151 SF at $6 less $3 of material
    d["sections"][0]["items"][0]["material"] = 2
    assert trades(d)[("Drywall", "")]["short"] == 20
    d["sections"][0]["items"][0] |= {"quantity": 10}            # $120 in all can't hold $500 of labor, split or not
    del d["sections"][0]["items"][0]["material"]
    assert trades(d)[("Drywall", "")]["status"] == "short"


def test_split_comes_from_the_trade_summary_a_part_or_the_lab_matched_line(price_files):
    d = with_items(item("R&R Angle stop valve", 2, 60, "Plumbing", "EA"), item("Carpet - per specs from independent carpet analysis", 100, 4, "Flooring", source="itel"))
    r = trades(d)
    assert r[("Plumbing", "")]["labor"] == 90 and r[("Carpet", "")]["labor"] == 100
    price_files("trade.csv", ["code", "description", "unit", "hours_per_unit", "material_per_unit", "price_list"],
                [("DRY X", "1/2\" - drywall per LF - up to 2' tall", "LF", .1, 2, LIST)])
    clear()
    assert trades(d)[("Drywall", "")]["labor"] == 480


def test_material_goes_up_with_the_price_and_an_old_minimum_still_counts(price_files, monkeypatch):
    dated = "CODE8X_OCT26"
    monkeypatch.setattr(pl, "LIST", price_files("dated.csv", ["description", "unit", "price", "price_list"], [(*r, dated) for r in PRICES]))
    clear()
    r = next(x for x in lm.pl.list_rows(dated) if x["description"].startswith("1/2\" - drywall per LF"))
    price_files("trade.csv", ["code", "description", "unit", "hours_per_unit", "material_per_unit", "price_list"],
                [("DRY X", r["description"], r["unit"], .1, round(r["printed"] * .9, 2), dated)])
    line = lambda price: {"description": r["description"], "unit": r["unit"], "unit_price": price, "price_source": "price_list"}
    try:
        clear()
        then = lm.material(line(r["printed"]), dated)
        monkeypatch.setenv("FOREFRONT_TODAY", "2027-10-15")
        clear()
        now = lm.pl.raised(r["printed"], dated)
        assert abs(lm.material(line(now), dated) / now - then / r["printed"]) < 1e-6       # the same share, not all labor
        assert lm.material(line(r["printed"]), dated) == then                                # priced when the list was new
        low = lm.printed_minimum("Electrical", dated)
        assert lm.minimum_for("Electrical", dated)[0] > low
        d = good(price_list=dated, sections=[{"name": "Kitchen", "items": [outlet(low / 25)]}])
        assert trades(d)[("Electrical", "")]["status"] == "ok"
    finally:
        clear()


def test_options_count_only_what_the_base_lacks_and_units_together():
    d = good()
    d["sections"].append({"name": "Hall", "option": "Hall", "items": [outlet(1), item("Toilet - Detach & reset", 1, 300, "Plumbing", "EA", source="estimated")]})
    assert ("Electrical", "Hall") not in trades(d) and trades(d)[("Plumbing", "Hall")]["short"] == 100
    d["units"] = True
    assert trades(d)[("Plumbing", "")]["short"] == 100 and trades(d)[("Electrical", "")]["labor"] == 325


def test_other_market_insulation_and_floor_trim():
    batt = item("Batt insulation - 4\" - R13 - unfaced batt", 20, 1, "Drywall", source="estimated")
    trim = item("T- molding - for wood flooring", 6, 8, "Flooring", "LF", source="estimated")
    r = trades(with_items(batt, trim), plist="COBO8X_NOPE")
    assert r[("Electrical", "")]["minimum"] is None and r[("Insulation", "")]["minimum"] == 170 and r[("Insulation", "")]["source"] == "price_book"
    assert ("Wood Floor Covering", "") not in r         # one trim piece on a vinyl floor is the vinyl crew's
    assert not any(t == "Painting" for t, _ in r)


def test_a_converted_xactimate_gets_no_minimums():
    d = good()
    for i in d["sections"][0]["items"]:
        i["price_source"] = "xactimate"
    assert lm.converted(d) and "minimum" not in look(d)


# ---------------------------------------------------------------- versions, lookup

def test_compare_versions():
    a = good()
    b = copy.deepcopy(a)
    b["sections"][0]["items"][0]["quantity"] = 24
    gone = b["sections"][0]["items"].pop(1)
    b["sections"].append({"name": "Hall", "items": [gone, outlet(2)]})
    c = cv.compare(a, b)
    kitchen, hall = c["rooms"]
    assert kitchen["changed"][0]["what"] == ["quantity 48 -> 24 LF"] and kitchen["removed"][0]["moved_to"] == "Hall" and hall["whole_room"] == "added"
    # 288 + 57.60 less, two outlets more
    assert c["difference"] == round(c["after"] - c["before"], 2) == -345.6 + 60
    assert "The customer bullets are the same" in " ".join(cv.report(c))
    assert "No line was added, removed or changed." in cv.report(cv.compare(a, a))


def test_lookup_takes_several_searches_and_prints_whole_descriptions(capsys):
    assert pl.main(["vinyl plank", "tackless strip", "zebra"]) == 0
    out = capsys.readouterr().out
    assert "== vinyl plank" in out and "== tackless strip" in out and "No items match 'zebra'" in out
    assert pl.main(["specs carpet", "--json"]) == 0
    (one,) = json.loads(capsys.readouterr().out)
    assert one["items"][0]["description"] == "Carpet - per specs from independent carpet analysis" and one["items"][0]["list"] == {LIST: 1.0}
    pl.main(["vinyl", "plank"])                         # loose words are one search, and near misses stay out
    out = capsys.readouterr().out
    assert "Vinyl plank flooring" in out and "Labor Minimum" not in out


# ---------------------------------------------------------------- the documents

def test_payments_and_preliminary(tmp_path):
    p, plain = build(tmp_path, good())
    assert p.returncode == 0, p.stderr
    (tmp_path / "b").mkdir()
    _, other = build(tmp_path / "b", good(payment_schedule=False, preliminary=True))
    est, agr = "Reconstruction Estimate", "Reconstruction Agreement"
    assert "Payments are 50%" in plain[est] and "Preliminary" not in plain[est] + plain["Itemized Estimate"]
    assert "Payments are" not in other[est] and "Deposit" not in other[est] and "Deposit due at signing" in other[agr]
    assert "Preliminary, before demolition." in other[est] and "Preliminary, before demolition." in other["Itemized Estimate"]
    assert other[agr] == plain[agr]
    find = lambda t: re.search(r"Total Job Price[^$]*(\$[\d,.]+\d)", t)[1]
    assert find(plain[est]) == find(other[est])


def test_without_options_there_is_one_price_and_no_packages(tmp_path):
    est = build(tmp_path, good(), "--only", "estimate")[1]["Reconstruction Estimate"]
    assert "Total Job Price" in est
    assert not re.search(r"package|Price by trade|Option", est, re.I)


def test_material_and_labor_columns_only_when_every_line_has_a_split(tmp_path):
    d = good(material_labor=True)
    p, pdfs = build(tmp_path, d, "--only", "itemized")
    assert "no material and labor columns" in p.stdout and "drywall per LF" in p.stdout and "MATERIAL" not in pdfs["Itemized Estimate"]
    for i, m in zip(d["sections"][0]["items"], (2, .3, 3, 0)):
        i["material"] = m
    t = build(tmp_path, d, "--only", "itemized")[1]["Itemized Estimate"]
    work = 48 * 12 + 384 * 1.2 + 151 * 6 + 300
    mat = 96 + 115.2 + 453
    assert "MATERIAL LABOR O&P TOTAL" in t and f"${mat:,.2f} is material and ${work - mat:,.2f} is labor" in t
    assert f"Total Estimate ${work:,.2f} ${work * .2:,.2f} ${work * 1.2:,.2f}" in t


def test_itemized_uses_the_house_order_and_short_options_share_a_page(tmp_path):
    d = good()
    d["sections"][0]["items"].reverse()
    d["sections"] += [{"name": f"Bath {n}", "option": f"Add {n}", "items": [outlet()]} for n in (1, 2)]
    t = build(tmp_path, d, "--only", "itemized")[1]["Itemized Estimate"]
    totals = t[t.index("Totals by trade"):]
    order = [totals.index(x) for x in ("Drywall", "Electrical", "Flooring", "Painting")]
    assert order == sorted(order)
    with pdfplumber.open(tmp_path / "o" / "Doe - Itemized Estimate.pdf") as pdf:
        assert any("Kitchen total" in p.extract_text() and "Optional: Add 1" in p.extract_text() for p in pdf.pages)


def test_floor_protection_goes_with_the_floor_in_the_room():
    paper = item("Floor protection - heavy paper and tape", 100, 1)
    assert xp.groups_in([paper, item("Vinyl plank flooring", 100, 6)]) == ["Vinyl Plank", "Vinyl Plank"]
    assert xp.groups_in([paper]) == ["General"]
    assert xp.groups_in([paper | {"group": "Cleaning"}, item("Vinyl plank flooring", 100, 6)])[0] == "Cleaning"
    assert xp.category_of(paper).upper() == "GENERAL DEMOLITION"


def test_a_note_stays_on_its_lines_page(tmp_path):
    d = good()
    d["sections"][0]["items"] = [outlet(1, note=f"Note number {n:03d}") for n in range(90)]
    build(tmp_path, d, "--only", "xactimate")
    with pdfplumber.open(tmp_path / "o" / "Doe - Xactimate Estimate.pdf") as pdf:
        pages = [p.extract_text() for p in pdf.pages]
    for n in range(90):
        (pg,) = [p for p in pages if f"Note number {n:03d}" in p]
        assert re.search(rf"^{n + 1}\. +Outlet", pg, re.M), n


def test_claim_number_and_ampersands(tmp_path):
    d = with_items(item("R&R Angle stop valve", 1, 60, "Plumbing", "EA"))
    x = build(tmp_path, d, "--only", "xactimate")[1]["Xactimate Estimate"]
    assert "Claim Number: TEST-1" in x
    run("entry_sheet.py", tmp_path / "e.json", "--out", tmp_path / "sheet")
    (sheet,) = (tmp_path / "sheet").glob("*.pdf")
    t = text(sheet)
    assert "Claim TEST-1" in t and "R&R Angle" in t and "R&R;" not in t and "lines have no code on file" in t


def test_selection_picture_beside_the_estimate_file(tmp_path):
    Image.new("RGB", (300, 200), (150, 110, 70)).save(tmp_path / "plank.png")
    p, _ = build(tmp_path, good(selections=[{"title": "Floor", "picture": "plank.png", "fields": [["Product", "Sample plank"]]}]), "--only", "agreement")
    assert "picture not found" not in p.stdout
    with pdfplumber.open(tmp_path / "o" / "Doe - Reconstruction Agreement.pdf") as pdf:
        assert any(i["srcsize"] == (300, 200) for pg in pdf.pages for i in pg.images)


def test_a_company_contact_is_not_in_the_file_name():
    from file_names import file_stem
    assert file_stem({"customer": "Sample Tap Room LLC, Attn: Jane Doe"}) == file_stem({"customer": "Sample Tap Room LLC"})


# ---------------------------------------------------------------- second look

def test_option_null_is_the_base_scope(tmp_path):
    d = good()
    d["sections"][0]["option"] = None
    p, docs = build(tmp_path, d)
    q, same = build(tmp_path, good())
    assert p.returncode == 0 and "$0.00" not in p.stdout.split("Base Scope:")[1].split("\n")[0]
    assert docs == same


def test_a_web_page_saved_as_a_picture_is_left_out_and_said(tmp_path):
    (tmp_path / "p.jpg").write_text("<html>blocked</html>")
    d = good(selections=[{"title": "Vinyl plank", "fields": [["Brand", "Acme"]], "picture": "p.jpg"}], sketches=[{"title": "1st Floor", "image": "p.jpg"}])
    p, docs = build(tmp_path, d)
    assert p.returncode == 0, p.stderr
    assert len(docs) == 4 and "selection picture not found" in p.stdout and "floor plan picture not found" in p.stdout


@pytest.mark.parametrize("change,says", [
    ({"selections": [{"title": "x", "fields": {"Brand": "Acme"}}]}, "list of pairs"),
    ({"selections": [{"title": "x", "fields": [["Brand", "Acme", "extra"]]}]}, "list of pairs"),
    ({"sketches": [{"title": "1st Floor", "image": "x.png", "rooms": ["Kitchen"]}]}, "sketches: rooms should be"),
    ({"units": "false"}, "without quotes"),
    ({"trades": [{"trade": "Drywall", "bullets": [{"text": "x"}]}]}, "plain text"),
    ({"sections": [{"name": "Kitchen", "items": None}]}, "items should be a list"),
])
def test_more_shapes_that_would_crash_or_mislead(change, says):
    assert says in wrong(good(**change))


def test_a_file_that_cannot_be_read_gets_one_plain_line(tmp_path):
    (tmp_path / "e.json").write_text("{\"customer\": \"x\",}")
    for args in (["render.py", "e.json"], ["labor_minimums.py", "e.json"], ["compare_versions.py", "e.json", "e.json"], ["check_estimate.py", "gone.json"]):
        p = subprocess.run([sys.executable, str(SCRIPTS / args[0]), *(str(tmp_path / a) for a in args[1:])], capture_output=True, text=True)
        assert p.returncode == 1 and "can't be read" in p.stdout + p.stderr and "Traceback" not in p.stderr


def test_prices_with_no_or_unknown_source_are_still_compared():
    assert "priced $2,500.00" in wrong(with_items(outlet(2, **{}) | {"unit_price": 2500, "price_source": None}))
    assert "priced $2,500.00" in wrong(with_items(outlet(2) | {"unit_price": 2500, "price_source": "guess"}))
    assert "priced $2,500.00" in look(with_items(outlet(2) | {"unit_price": 2500, "price_source": "estimated"}))
    assert "not in Forefront's history" in look(with_items(item("Unicorn trim", 5, 4, unit="LF", source="price_book")))
    assert "price_list is blank" in look(good(price_list=""))


def test_a_big_job_with_few_measured_rooms_is_not_called_wrong():
    d = good()
    d["sections"].append({"name": "Exterior", "option": "", "items": [item("Paint the siding", 9000, 1.9, "Painting", source="estimated"),
                                                                      item("Fascia", 900, 6, "Painting", unit="LF", source="estimated")]})
    assert "9,000 SF" in look(d)


def test_other_peoples_separate_prices_do_not_stop_accepted_options():
    d = good(accepted_options=[])
    d["trades"][0]["note"] = "Glass is priced separately by your vendor."
    assert "left over" in look(d)


def test_labor_minimum_corners():
    seal = item("Seal stud wall for odor control (shellac)", 100, 1, "Painting", source="price_book")
    assert lm.trade_of(seal) == "" and xp.category_of(seal) == "PAINTING"
    m = item("Electrical - Labor Minimum", 1, 250, "Electrical", "EA")
    rows = lm.work_out(good(sections=[{"name": "Kitchen", "items": [outlet(2), m, m]}]))
    assert rows[0]["lines"] == 2
    assert "no electrical work" in "\n".join(lm.report(lm.work_out(good(sections=[{"name": "Kitchen", "items": [m]}]))))
    assert "CAN'T BE CHECKED" in "\n".join(lm.report(lm.work_out(good(price_list="", sections=[{"name": "Kitchen", "items": [outlet(2)]}]))))
    credit = lm.work_out(good(sections=[{"name": "Kitchen", "items": [outlet(-3)]}]))[0]
    assert credit["line"]["unit_price"] == 300
    assert "more than the unit price" in wrong(with_items(outlet(1, material=40)))


def test_a_list_that_is_not_loaded_is_said(capsys):
    assert pl.main(["outlet", "--list", LIST.lower()]) == 0
    got = capsys.readouterr()
    assert "25.00" in got.out and "isn't loaded" not in got.err
    pl.main(["insulation", "--list", "NOPE8X_OCT26"])
    assert "NOPE8X_OCT26 isn't loaded here" in capsys.readouterr().err


def test_versions_keep_the_line_that_did_not_change():
    a, b = good(), good()
    a["sections"][0]["items"] = [outlet(2), outlet(3)]
    b["sections"][0]["items"] = [outlet(3)]
    c = cv.compare(a, b)
    assert [x["line"] for x in c["rooms"][0]["removed"]] == ["Outlet or switch - Detach & reset, 2 EA"] and not c["rooms"][0]["changed"]


# ---------------------------------------------------------------- faults found by writing whole jobs with the skill

def test_the_flooring_crews_small_things_owe_no_minimum_of_their_own():
    small = [item("Vapor barrier - visqueen - 6mil", 144, .4, "Flooring"), item("Concrete grinding - Light", 30, 3, "Flooring", material=0)]
    r = trades(with_items(*small))
    assert not {t for t, _ in r} & {"Wood Floor Covering", "Miscellaneous Concrete"} and r[("Vinyl Floor Covering", "")]["labor_low"] >= 453 + 90
    alone = lm.work_out(good(sections=[{"name": "Garage", "items": [small[1]]}]))
    assert [x["trade"] for x in alone] == ["Miscellaneous Concrete"]        # with no floor going in it is the concrete crew


def test_tear_out_alone_and_a_minimum_left_off_on_purpose():
    r = trades(with_items(item("Remove Carpet", 100, .4, "Flooring")))
    assert r[("Carpet", "")]["status"] == "tear-out only" and "Carpet is short" not in look(with_items(item("Remove Carpet", 100, .4, "Flooring")))
    d = good(minimum_ok={"Electrical": "crew is there for the base job"})
    d["sections"][0]["items"][3]["quantity"] = 1
    r = trades(d)[("Electrical", "")]
    assert r["status"] == "left off" and r["line"] is None and "Electrical" not in look(d)
    assert "crew is there" in "\n".join(lm.report([r]))
    assert "minimum_ok should be" in wrong(good(minimum_ok=["Electrical"]))


def test_cement_board_under_floor_tile_is_one_crew():
    tile, board = item("Tile floor covering", 40, 15, "Flooring", material=5), item("1/2\" Cement board", 40, 6, "Flooring", material=2)
    r = trades(good(sections=[{"name": "Bath", "items": [tile, board]}]))
    assert list(r) == [("Tile Floor Covering", "")] and r[("Tile Floor Covering", "")]["labor"] == 560
    r = trades(good(sections=[{"name": "Bath", "items": [tile, board, item("Tile shower - 61 to 100 SF", 1, 900, "Tile", "EA", material=300)]}]))
    assert ("Tile / Marble", "") in r


def test_a_usual_cost_is_suggested_never_used():
    r = trades(good())[("Drywall", "")]
    said = "\n".join(lm.report([r]))
    assert r["status"] == "unknown" and r["line"] is None and r["about"] == 499.2       # 48 LF at $12 less $1.60
    assert "usually about 1.60" in said and "short by about $0.80" in said


def test_loose_words_with_nothing_in_common_are_searched_one_by_one(capsys):
    assert pl.main(["plank", "outlet"]) == 0
    out = capsys.readouterr().out
    assert "== plank" in out and "== outlet" in out and "Vinyl plank flooring" in out
    assert pl._match("add for lacing/weaving", ["lace"]) == 1


def test_no_payment_schedule_means_no_deposit_line_and_a_scan_says_so(tmp_path):
    p, plain = build(tmp_path, good())
    assert "deposit" in plain["Xactimate Estimate"].lower() and "DocuSketch" in plain["Xactimate Estimate"]
    scan = tmp_path / "room-scan-1.png"
    from PIL import Image
    Image.new("RGB", (40, 40), "white").save(scan)
    (tmp_path / "b").mkdir()
    d = good(payment_schedule=False, sketches=[{"title": "Main", "image": str(scan)}])
    p, plain = build(tmp_path / "b", d)
    assert "deposit" not in plain["Xactimate Estimate"].lower() and "Source - Room Scan" in plain["Xactimate Estimate"]
    d["trades"][0]["bullets"] = ["A 50% deposit is due before we start"]
    assert "still talks about a deposit" in look(d) and '"carrier"' in look(d) and '"carrier"' not in look(good(carrier="Example Mutual"))


def test_each_units_own_general_conditions_stay_in_its_total(tmp_path):
    d = good(units=True, sections=[{"name": n, "option": f"Unit {u}", "area": f"Unit {u}", "items": [outlet(q)]}
                                   for u, q in ((1, 10), (2, 20)) for n in ("General Conditions", "Kitchen")])
    p, plain = build(tmp_path, d)
    assert "Total: Unit 1 0.00 100.00 600.00" in plain["Xactimate Estimate"] and "Total: Unit 2 0.00 200.00 1,200.00" in plain["Xactimate Estimate"]
    assert "Whole job" not in plain["Itemized Estimate"] and "Unit 1 $600.00" in plain["Itemized Estimate"]


def test_part_of_a_measured_room_needs_no_size_of_its_own():
    d = good()
    d["sections"] += [{"name": "Kitchen - Two More Walls", "option": "Two more walls", "items": [outlet(12)]},
                      {"name": "Unit 1 Debris", "items": [item("Haul debris - per pickup truck load", 1, 200, "Cleaning", "EA", source="estimated")]}]
    assert "no measurements print" not in look(d)
    d["sections"].append({"name": "Den", "items": [outlet(12)]})
    assert "no measurements print for 'Den'" in look(d)
