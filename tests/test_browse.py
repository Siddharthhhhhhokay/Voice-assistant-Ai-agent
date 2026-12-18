"""The restaurant data and the two read routes the web screens use. Indore has 3 restaurants, Mumbai and Delhi 2, five cities 1."""
import pytest

from backend.booking.seed import DETAILS, RESTAURANTS, SLOT_GRID
from tests.conftest import TOMORROW


def fill(store, rid, time, n=5, date=TOMORROW):
    for i in range(n):
        store.book(idempotency_key=f"b-{rid}-{time}-{date}-{i}", restaurant_id=rid, customer_name="A", email="a@b.co",
                   party_size=2, date=date, time=time)


def test_there_are_exactly_the_twelve_restaurants_and_each_has_details():
    assert [r[0] for r in RESTAURANTS] == [f"r{i:03d}" for i in range(1, 13)]
    assert set(DETAILS) == {r[0] for r in RESTAURANTS}
    for d in DETAILS.values():
        assert d["area"] and d["description"] and 1 <= d["price"] <= 3 and 2 <= len(d["facts"]) <= 4
        assert "12:00" <= d["hours"][0] < d["hours"][1] <= "23:00"  # inside the booking grid


def test_list_for_a_city_has_the_contract_fields_in_seed_order(client):
    rows = client.get("/api/restaurants?city=indore").json()
    assert [r["id"] for r in rows] == ["r001", "r002", "r003"]
    first = rows[0]
    assert set(first) == {"id", "name", "city", "cuisine", "slug", "area", "price", "hours", "description"}
    assert first["slug"] == "saffron-courtyard" and first["hours"] == {"open": "12:00", "close": "23:00"}
    assert "next_times" not in first and "available" not in first  # only with a date


def test_slugs_are_unique(client):
    slugs = [r["slug"] for r in client.get("/api/restaurants").json()]
    assert len(slugs) == 12 == len(set(slugs))


def test_cuisine_filter(client):
    rows = client.get("/api/restaurants?city=delhi&cuisine=continental").json()
    assert [r["id"] for r in rows] == ["r007"]
    assert client.get("/api/restaurants?city=atlantis").json() == []


def test_a_date_adds_up_to_three_next_times(client):
    rows = client.get(f"/api/restaurants?city=mumbai&date={TOMORROW}").json()
    assert [r["next_times"] for r in rows] == [["12:00", "12:30", "13:00"]] * 2 and "available" not in rows[0]


def test_next_times_are_the_nearest_free_ones_to_the_time_asked(client, store):
    fill(store, "r004", "20:00")
    rows = client.get(f"/api/restaurants?city=mumbai&date={TOMORROW}&time=20:00").json()
    by = {r["id"]: r for r in rows}
    assert by["r004"]["available"] is False and by["r004"]["next_times"] == ["19:00", "19:30", "20:30"]
    assert by["r005"]["available"] is True and by["r005"]["next_times"] == ["19:30", "20:00", "20:30"]


def test_full_restaurants_come_last_and_the_rest_keep_seed_order(client, store):
    fill(store, "r001", "20:00")
    rows = client.get(f"/api/restaurants?city=indore&date={TOMORROW}&time=20:00").json()
    assert [(r["id"], r["available"]) for r in rows] == [("r002", True), ("r003", True), ("r001", False)]


def test_list_rejects_bad_queries(client):
    for q in ("date=tomorrow", "date=2026-13-45", f"date={TOMORROW}&time=7pm", "guests=0", "guests=abc", "guests=21"):
        r = client.get(f"/api/restaurants?{q}")
        assert r.status_code == 400 and "error" in r.json()
    assert client.get(f"/api/restaurants?city=pune&date={TOMORROW}&time=19:00&guests=4").status_code == 200


def test_detail_has_facts_and_slots_only_with_a_date(client):
    j = client.get("/api/restaurants/pink-city-thali").json()
    assert j["name"] == "Pink City Thali" and 2 <= len(j["facts"]) <= 4 and "slots" not in j and j["description"]
    j = client.get(f"/api/restaurants/pink-city-thali?date={TOMORROW}&guests=2").json()
    times = [s["time"] for s in j["slots"]]
    assert times == [t for t in SLOT_GRID if t < j["hours"]["close"]] and all(s["available"] for s in j["slots"])


def test_detail_slots_show_taken_times_as_unavailable(client, store):
    fill(store, "r009", "19:30")
    slots = {s["time"]: s["available"] for s in client.get(f"/api/restaurants/koregaon-kitchen?date={TOMORROW}").json()["slots"]}
    assert slots["19:30"] is False and slots["19:00"] is True and slots["20:00"] is True


def test_a_full_day_has_no_free_slot(client, store):
    for t in ["12:00", "12:30", "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30"]:
        fill(store, "r009", t, n=1)
    slots = client.get(f"/api/restaurants/koregaon-kitchen?date={TOMORROW}").json()["slots"]
    assert not any(s["available"] for s in slots)
    assert client.get(f"/api/restaurants?city=pune&date={TOMORROW}&time=20:00").json()[0]["available"] is False


def test_closing_time_limits_the_slots(client):
    last = client.get(f"/api/restaurants/marina-filter-coffee?date={TOMORROW}").json()["slots"][-1]["time"]
    assert last == "21:30"  # closes at 22:00


def test_detail_errors(client):
    assert client.get("/api/restaurants/nowhere").status_code == 404
    assert client.get("/api/restaurants/nowhere").json() == {"error": "No such restaurant"}
    assert client.get("/api/restaurants/pink-city-thali?date=soon").status_code == 400


@pytest.mark.parametrize("rid,time", [("r012", "22:00"), ("r008", "22:30"), ("r001", "11:30")])
def test_a_time_outside_the_restaurants_own_hours_is_refused(tools, rid, time):
    res = tools.call("check_availability", {"restaurant_id": rid, "date": TOMORROW, "time": time, "party_size": 2})
    assert not res.ok and res.error.code == "outside_hours"
