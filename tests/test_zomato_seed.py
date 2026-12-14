import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "seed_data"))
from build_zomato_seed import parse_row, price_range  # noqa: E402

BASE = {"name": "Jalsa", "rate": "4.1/5", "approx_cost(for two people)": "800", "cuisines": "North Indian, Mughlai", "location": "Banashankari"}


def test_price_tiers_at_the_edges():
    assert [price_range(c) for c in (0, 300, 301, 600, 601, 1000, 1001)] == [1, 1, 2, 2, 3, 3, 4]


def test_parse_row_cleans_values():
    r = parse_row({**BASE, "rate": "4.1 /5", "approx_cost(for two people)": "1,200"})
    assert r["rating"] == 4.1 and r["approx_cost_for_two"] == 1200 and r["price_range"] == 4
    assert r["cuisines"] == ["north indian", "mughlai"] and r["city"] == "bangalore"


def test_unusable_rows_are_skipped():
    for bad in ({"rate": "NEW"}, {"rate": "-"}, {"rate": ""}, {"approx_cost(for two people)": ""}, {"name": " "}, {"cuisines": ""}):
        assert parse_row({**BASE, **bad}) is None


def test_no_contact_details_are_kept():
    keys = set(parse_row(BASE))
    assert keys == {"name", "city", "area", "cuisines", "price_range", "approx_cost_for_two", "rating"}


def test_committed_seed_is_well_formed():
    path = os.path.join(os.path.dirname(__file__), "..", "seed_data", "zomato_seed_bangalore.json")
    d = json.load(open(path, encoding="utf-8"))
    assert len(d["restaurants"]) == 300 and d["meta"]["licence"].startswith("UNVERIFIED")
    assert len({(r["name"].lower(), r["area"]) for r in d["restaurants"]}) == 300
