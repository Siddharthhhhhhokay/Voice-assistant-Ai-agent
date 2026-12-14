"""Build a small restaurant seed file from the big Zomato Bangalore CSV (never loaded whole, never committed).

    python seed_data/build_zomato_seed.py --csv ~/Downloads/zomato.csv

The CSV is read as a stream, one row at a time (the file has multi-line review fields, so rows are parsed with
the csv module, not split on newlines), and only small things are kept in memory: one key per distinct
restaurant and a fixed-size reservoir sample per area.

Kept: name, city, area, cuisines, price_range, approx_cost_for_two, rating.
Dropped on purpose: url, address, phone, reviews, menu, dish list (contact details and review text are not needed).

The file covers ONE city (Bangalore). "Cities" in the request therefore become AREAS of Bangalore: the sample
is spread evenly over the areas given with --areas.

price_range is derived, the dataset has no such column. From "approx_cost(for two people)" in rupees:
    1: up to 300    2: 301-600    3: 601-1000    4: above 1000
"""
import argparse
import csv
import hashlib
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_AREAS = ["Indiranagar", "Koramangala 5th Block", "Whitefield", "Jayanagar"]
TIERS = [(300, 1), (600, 2), (1000, 3)]  # upper bounds; above the last is 4
RATING = re.compile(r"^\s*(\d(?:\.\d)?)\s*/\s*5\s*$")


def price_range(cost):
    for bound, tier in TIERS:
        if cost <= bound:
            return tier
    return 4


def parse_row(row):
    """Return a cleaned record, or None if the row has no usable name, rating or cost."""
    name = (row.get("name") or "").strip()
    m = RATING.match(row.get("rate") or "")  # "4.1/5" or "4.1 /5"; NEW, "-" and blanks are skipped
    cost = (row.get("approx_cost(for two people)") or "").replace(",", "").strip()  # "1,200" is a string in the file
    if not name or not m or not cost.isdigit():
        return None
    cuisines = [c.strip().lower() for c in (row.get("cuisines") or "").split(",") if c.strip()]
    if not cuisines:
        return None
    area = (row.get("location") or "").strip()
    return {"name": name, "city": "bangalore", "area": area, "cuisines": cuisines,
            "price_range": price_range(int(cost)), "approx_cost_for_two": int(cost), "rating": float(m.group(1))}


def stream_rows(path):
    csv.field_size_limit(sys.maxsize)  # review fields are huge
    with open(path, newline="", encoding="utf-8") as f:  # buffered, read incrementally
        yield from csv.DictReader(f)


def sha256(path, block=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(block):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--areas", nargs="+", default=DEFAULT_AREAS)
    ap.add_argument("--per-area", type=int, default=75)
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--out", default=os.path.join(HERE, "zomato_seed_bangalore.json"))
    a = ap.parse_args()

    rngs = {area: random.Random(f"{a.seed}:{area}") for area in a.areas}
    reservoirs = {area: [] for area in a.areas}
    seen_per_area = {area: 0 for area in a.areas}  # distinct usable restaurants offered to each reservoir
    seen_keys, rows_read, usable = set(), 0, 0
    for row in stream_rows(a.csv):
        rows_read += 1
        rec = parse_row(row)
        if not rec:
            continue
        usable += 1
        if rec["area"] not in reservoirs:
            continue
        key = (rec["name"].lower(), rec["area"])
        if key in seen_keys:  # the same restaurant is listed once per listing type
            continue
        seen_keys.add(key)
        area = rec["area"]
        seen_per_area[area] += 1
        n, res = seen_per_area[area], reservoirs[area]
        if len(res) < a.per_area:
            res.append(rec)
        else:
            j = rngs[area].randrange(n)  # reservoir sampling: every distinct restaurant equally likely
            if j < a.per_area:
                res[j] = rec
    short = {ar: len(r) for ar, r in reservoirs.items() if len(r) < a.per_area}
    if short:
        sys.exit(f"not enough distinct usable restaurants in {short}; pick other --areas")
    restaurants = []
    for area in a.areas:
        for rec in sorted(reservoirs[area], key=lambda r: r["name"].lower()):
            restaurants.append({"id": f"z{len(restaurants) + 1:03d}", **rec})
    doc = {"meta": {
        "source": "Zomato Bangalore restaurants CSV (Kaggle-style export, 51,717 rows, 17 columns); file name zomato.csv",
        "source_sha256": sha256(a.csv), "source_rows_read": rows_read, "rows_with_usable_name_rating_cost_cuisine": usable,
        "licence": "UNVERIFIED: not stated in the file; see context/decisions.md",
        "synthetic": False, "note": "A real-world restaurant sample, scraped listings from 2019-era Zomato data; ratings and prices are not current. Real names, no contact details.",
        "sampling": {"method": "streamed, de-duplicated on (name, area), per-area reservoir sample", "seed": a.seed, "areas": a.areas,
                     "per_area": a.per_area, "distinct_usable_restaurants_per_area": seen_per_area, "total": len(restaurants)},
        "price_range_rule": "cost for two in rupees: <=300 ->1, 301-600 ->2, 601-1000 ->3, >1000 ->4 (derived, not in the source)"},
        "restaurants": restaurants}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"wrote {len(restaurants)} restaurants to {a.out}; read {rows_read} rows; distinct usable per area {seen_per_area}")


if __name__ == "__main__":
    main()
