"""The HTTP layer the React client talks to, plus the hygiene fixes (no open proxy, no traces, no logged emails)."""
import logging

import pytest
from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from tests.conftest import NoWeather, TOMORROW, today

PAYLOAD = {"customerName": "Rahul", "email": "rahul.private@example.com", "numberOfGuests": 2,
           "bookingDate": TOMORROW, "bookingTime": "19:00", "location": {"city": "indore", "lat": 22.7, "lon": 75.8}}


@pytest.fixture
def staff(monkeypatch):
    monkeypatch.setenv("VAIU_STAFF_TOKEN", "staff-secret-1")
    return {"X-Staff-Token": "staff-secret-1"}


def fill_slot(store, rid, time="19:00", n=5, date=TOMORROW):
    for i in range(n):
        store.book(idempotency_key=f"fill-{rid}-{time}-{i}-xx", restaurant_id=rid, customer_name="A", email="a@b.co",
                   party_size=2, date=date, time=time)


def test_no_open_ai_proxy(client):
    assert client.post("/api/ai", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 404


def test_parse_returns_the_shape_the_client_expects(client):
    r = client.post("/api/parse", json={"text": "kal shaam 7 baje 2 log indore", "currentSlot": None, "language": "hi-IN"})
    assert r.status_code == 200
    assert r.json()["parsed"] == {"numberOfGuests": 2, "bookingDate": TOMORROW, "bookingTime": "19:00", "city": "indore"}


def test_parse_failure_leaks_no_trace_or_message(store):
    class Boom:
        def extract(self, *a, **k):
            raise RuntimeError("secret-internal-detail /Users/someone/file.py gsk_FAKEKEY")

    c = TestClient(create_app(store=store, extractor=Boom(), weather=NoWeather(), today=today))
    r = c.post("/api/parse", json={"text": "hello"})
    assert r.status_code == 500
    body = r.text
    for leaked in ("secret-internal-detail", "Traceback", "gsk_", "/Users/", "stack"):
        assert leaked not in body
    assert r.json() == {"parsed": None, "error": "Failed to parse input"}


def test_unhandled_error_is_generic(store, staff):
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), weather=NoWeather(), today=today),
                   raise_server_exceptions=False)
    c.app.state.store.list_bookings = lambda: (_ for _ in ()).throw(RuntimeError("db password is hunter2"))
    r = c.get("/api/bookings", headers=staff)
    assert r.status_code == 500 and r.json() == {"error": "Internal error"} and "hunter2" not in r.text


def test_validation_errors_do_not_echo_input(client):
    r = client.post("/api/parse", json={"text": ["rahul.private@example.com"]})
    assert r.status_code == 400 and "rahul.private@example.com" not in r.text


def test_request_bodies_and_emails_are_not_logged(client, caplog):
    with caplog.at_level(logging.DEBUG):
        client.post("/api/bookings", json=PAYLOAD)
        client.post("/api/parse", json={"text": "my email is rahul.private@example.com"})
        client.post("/api/agent/chat", json={"session_id": "x", "text": "rahul.private@example.com"})
    assert "rahul.private" not in caplog.text and "Rahul" not in caplog.text


def test_create_booking_matches_client_contract(client):
    r = client.post("/api/bookings", json=PAYLOAD)
    assert r.status_code == 200
    j = r.json()
    assert j["message"] == "Booking confirmed" and j["seating"] in ("indoor", "outdoor")
    assert j["booking"]["bookingId"].startswith("bk_") and j["booking"]["bookingDate"] == TOMORROW


def test_create_booking_validation(client):
    assert client.post("/api/bookings", json={**PAYLOAD, "email": "nope"}).status_code == 400
    assert client.post("/api/bookings", json={**PAYLOAD, "bookingDate": "2020-01-01"}).status_code == 400
    assert client.post("/api/bookings", json={"customerName": "x"}).status_code == 400


def test_full_slot_returns_409_with_alternatives_and_sends_no_email(client, store):
    fill_slot(store, "r001")
    r = client.post("/api/bookings", json=PAYLOAD)
    assert r.status_code == 409 and r.json()["available"] is False and r.json()["alternativeTimes"]
    assert store.count_confirmed() == 5


def test_a_full_restaurant_is_never_swapped_for_another(client, store):
    fill_slot(store, "r001")
    r = client.post("/api/bookings", json=PAYLOAD)
    assert r.status_code == 409 and store.count_confirmed() == 5  # r002 is free, but the user did not choose it
    r = client.post("/api/bookings", json={**PAYLOAD, "restaurantId": "r002"})
    assert r.status_code == 200 and r.json()["booking"]["restaurantId"] == "r002" and r.json()["restaurant"] == "Sarafa Nights"


def test_a_city_only_booking_names_the_restaurant_it_made(client):
    j = client.post("/api/bookings", json=PAYLOAD).json()
    assert j["booking"]["restaurantId"] == "r001" and j["restaurant"] == "Saffron Courtyard"


@pytest.mark.parametrize("patch", [
    {"location": "delhi"}, {"location": {"city": 5}}, {"location": {"city": "atlantis"}}, {"location": None},
    {"location": {"city": "kolkata"}}, {"restaurantId": "r999"}, {"restaurantId": 7}, {"restaurantId": "r004"},
    {"numberOfGuests": 0}, {"numberOfGuests": True}, {"numberOfGuests": None}, {"numberOfGuests": "2"}, {"numberOfGuests": 99},
    {"customerName": "\u0000"}, {"customerName": ["x"]}, {"bookingDate": "99999999-01-01"}, {"bookingTime": "7pm"},
    {"bookingTime": "03:00"},
])
def test_direct_booking_with_a_bad_shape_is_a_400_never_a_500_or_a_guess(client, store, patch):
    r = client.post("/api/bookings", json={**PAYLOAD, **patch})
    assert r.status_code == 400 and "error" in r.json() and store.count_confirmed() == 0


def test_direct_booking_without_guests_is_refused_not_made_for_one(client, store):
    body = {k: v for k, v in PAYLOAD.items() if k != "numberOfGuests"}
    assert client.post("/api/bookings", json=body).status_code == 400 and store.count_confirmed() == 0


def test_check_availability_shapes(client):
    ok = {"bookingDate": TOMORROW, "bookingTime": "19:00", "restaurantId": "r001"}
    assert client.post("/api/bookings/check-availability", json=ok).json()["available"] is True
    assert client.post("/api/bookings/check-availability", json={**ok, "location": "x"}).status_code == 400
    assert client.post("/api/bookings/check-availability", json={**ok, "restaurantId": "nope"}).status_code == 400


def test_month_availability_marks_full_days_without_shifting_dates(client, store):
    for i, t in enumerate(["12:00", "12:30", "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30"]):
        store.book(idempotency_key=f"daily{i}xxxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date="2026-12-31", time=t)
    j = client.get("/api/bookings/availability/2026/12").json()
    days = {d["date"]: d for d in j["availability"]}
    assert len(days) == 31 and "2026-12-01" in days and "2026-12-31" in days  # first and last day are not shifted
    assert days["2026-12-31"]["available"] is False and days["2026-12-31"]["totalBookings"] == 10
    assert days["2026-12-30"]["available"] is True


def test_month_availability_rejects_bad_month_year_and_restaurant(client):
    assert client.get("/api/bookings/availability/2026/13").status_code == 400
    assert client.get("/api/bookings/availability/99999999/1").status_code == 400
    assert client.get("/api/bookings/availability/2026/1?restaurant_id=nope").status_code == 404


def test_cancel_over_http_needs_the_booking_email(client, store):
    bid = client.post("/api/bookings", json=PAYLOAD).json()["booking"]["bookingId"]
    assert client.patch(f"/api/bookings/{bid}/cancel", json={"email": "stranger@example.com"}).status_code == 404
    assert client.patch(f"/api/bookings/{bid}/cancel", json={}).status_code == 400
    assert client.patch(f"/api/bookings/{bid}/cancel", json={"email": PAYLOAD["email"]}).status_code == 200
    assert store.count_confirmed() == 0


def test_booking_list_is_staff_only(client, monkeypatch):
    client.post("/api/bookings", json=PAYLOAD)
    monkeypatch.delenv("VAIU_STAFF_TOKEN", raising=False)
    assert client.get("/api/bookings").status_code == 403  # no token configured: closed to everyone
    assert client.get("/api/bookings", headers={"X-Staff-Token": ""}).status_code == 403
    monkeypatch.setenv("VAIU_STAFF_TOKEN", "staff-secret-1")
    assert client.get("/api/bookings").status_code == 403
    assert client.get("/api/bookings", headers={"X-Staff-Token": "wrong"}).status_code == 403


def test_booking_list_masks_emails(client, staff):
    client.post("/api/bookings", json=PAYLOAD)
    text = client.get("/api/bookings", headers=staff).text
    assert "rahul.private@example.com" not in text and "r***@example.com" in text


def test_agent_endpoint_end_to_end(client):
    sid = "http-1"
    client.post("/api/agent/chat", json={"session_id": sid, "text": "book a table for 2 tomorrow at 7 pm in Indore"})
    client.post("/api/agent/chat", json={"session_id": sid, "text": "Sarafa Nights"})
    client.post("/api/agent/chat", json={"session_id": sid, "text": "Rahul"})
    r = client.post("/api/agent/chat", json={"session_id": sid, "text": "rahul@example.com"}).json()
    assert r["stage"] == "awaiting_confirm" and r["booking"] is None
    r = client.post("/api/agent/chat", json={"session_id": sid, "text": "yes"}).json()
    assert r["stage"] == "done" and r["booking"]["status"] == "confirmed"
    assert client.app.state.store.get_booking(r["booking"]["booking_id"])["restaurant_id"] == "r002"


def test_tests_use_the_in_memory_store_not_production(store):
    assert store.path == ":memory:"


def chat(client, text="", sid="x1", **kw):
    return client.post("/api/agent/chat", json={"session_id": sid, "text": text, **kw})


def test_chat_text_over_500_characters_is_a_400_and_fast(client):
    assert chat(client, "a" * 500).status_code == 200
    r = chat(client, "a" * 501)
    assert r.status_code == 400 and "a" * 20 not in r.text
    assert client.post("/api/parse", json={"text": "x" * 40000}).status_code == 400
    assert client.post("/api/agent/chat", json={"session_id": "s" * 200, "text": "hi"}).status_code == 400


def test_set_restaurant_id_must_exist_and_sets_the_city(client):
    assert chat(client, set={"restaurant_id": "r999"}).status_code == 400
    j = chat(client, set={"restaurant_id": "r004"}).json()
    assert j["slots"]["restaurant_id"] == "r004" and j["slots"]["city"] == "mumbai" and j["restaurant"]["id"] == "r004"
    assert j["asking"] == "date"  # city and restaurant are known: the next thing missing
    j = chat(client, set={"city": "delhi"}).json()  # a different city drops the restaurant
    assert j["slots"]["restaurant_id"] is None and j["restaurant"] is None and j["asking"] == "restaurant"
    assert [r["id"] for r in j["restaurants"]] == ["r006", "r007"]


@pytest.mark.parametrize("name", ["Will Smith", "Lovely Singh", "May Lin", "Jo", "Mary-Jane O'Neil", "राहुल शर्मा",
                                  "Anna Maria Louise Smith Jones", "Dr. Asha Rao"])
def test_real_names_are_accepted_by_the_card_and_the_form(client, name):
    assert chat(client, set={"customer_name": name}, sid=f"n-{name}").status_code == 200
    r = client.post("/api/bookings", json={**PAYLOAD, "customerName": name})
    assert r.status_code == 200, name


@pytest.mark.parametrize("name", ["yes", "No", "<script>", "Unknown", "12345", "Rahul<b>", "a@b.co", "x" * 81, " ", "\u0000"])
def test_clearly_not_names_are_refused_by_the_card_and_the_form(client, name):
    assert chat(client, set={"customer_name": name}).status_code == 400
    assert client.post("/api/bookings", json={**PAYLOAD, "customerName": name}).status_code == 400


@pytest.mark.parametrize("bad", [{"customer_name": "yes"}, {"customer_name": "<script>"}, {"customer_name": "Unknown"},
                                 {"city": "atlantis"}, {"city": "kolkata"}, {"time": "20:07"}])
def test_edits_are_checked_like_typed_text(client, bad):
    r = chat(client, set=bad)
    assert r.status_code == 400 and "script" not in r.text and "atlantis" not in r.text


def test_a_name_set_in_the_card_still_needs_a_yes(client):
    chat(client, set={"restaurant_id": "r009", "date": TOMORROW, "time": "20:00", "party_size": 2})
    chat(client, set={"customer_name": "Sam Roy"})
    j = chat(client, set={"email": "sam@example.com"}).json()
    assert j["stage"] == "awaiting_confirm" and client.app.state.store.count_confirmed() == 0


def test_cities_lists_only_cities_with_restaurants(client):
    j = client.get("/api/cities").json()
    assert j[0] == {"id": "bangalore", "name": "Bangalore", "restaurants": 1}
    assert {c["id"]: c["restaurants"] for c in j} == {"bangalore": 1, "chennai": 1, "delhi": 2, "hyderabad": 1, "indore": 3,
                                                       "jaipur": 1, "mumbai": 2, "pune": 1}


def test_lookup_finds_a_booking_and_hides_which_part_was_wrong(client):
    bid = client.post("/api/bookings", json=PAYLOAD).json()["booking"]["bookingId"]
    ok = client.post("/api/bookings/lookup", json={"booking_id": bid, "email": "RAHUL.private@example.com"})
    j = ok.json()
    assert ok.status_code == 200 and j["booking_id"] == bid and j["status"] == "confirmed" and j["restaurant"]["slug"] == "saffron-courtyard"
    assert (j["date"], j["time"], j["party_size"], j["customer_name"]) == (TOMORROW, "19:00", 2, "Rahul")
    wrong_email = client.post("/api/bookings/lookup", json={"booking_id": bid, "email": "other@example.com"})
    wrong_id = client.post("/api/bookings/lookup", json={"booking_id": "bk_000000000000", "email": PAYLOAD["email"]})
    bad_id = client.post("/api/bookings/lookup", json={"booking_id": "nonsense", "email": PAYLOAD["email"]})
    assert wrong_email.status_code == wrong_id.status_code == bad_id.status_code == 404
    assert wrong_email.json() == wrong_id.json() == bad_id.json()
    assert client.post("/api/bookings/lookup", json={"email": "a@b.co"}).status_code == 400
    client.patch(f"/api/bookings/{bid}/cancel", json={"email": PAYLOAD["email"]})
    assert client.post("/api/bookings/lookup", json={"booking_id": bid, "email": PAYLOAD["email"]}).json()["status"] == "cancelled"


def test_a_database_file_made_before_restaurant_details_still_works(tmp_path):
    import sqlite3

    path = str(tmp_path / "old.sqlite3")
    db = sqlite3.connect(path)  # the first schema: no details anywhere in the database
    db.executescript("""
        CREATE TABLE restaurants (id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
                                  slot_capacity INTEGER NOT NULL, day_capacity INTEGER NOT NULL);
        INSERT INTO restaurants VALUES ('r001','Saffron Courtyard','indore','north indian',5,10);
        CREATE TABLE bookings (booking_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL, restaurant_id TEXT NOT NULL,
                               customer_name TEXT NOT NULL, email TEXT NOT NULL, party_size INTEGER NOT NULL, date TEXT NOT NULL,
                               time TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'confirmed', created_at TEXT NOT NULL);
        INSERT INTO bookings VALUES ('bk_aaaaaaaaaaaa','k1','r001','Old Guest','old@example.com',2,'2026-12-15','19:00','confirmed','2026-12-01');
    """)
    db.commit()
    db.close()
    from backend.booking.store import BookingStore

    c = TestClient(create_app(store=BookingStore(path), extractor=RuleExtractor(today), weather=NoWeather(), today=today))
    assert [r["id"] for r in c.get("/api/restaurants?city=indore").json()] == ["r001", "r002", "r003"]
    j = c.post("/api/bookings/lookup", json={"booking_id": "bk_aaaaaaaaaaaa", "email": "old@example.com"}).json()
    assert j["restaurant"]["area"] == "Vijay Nagar" and j["customer_name"] == "Old Guest"
    assert c.get("/api/restaurants/saffron-courtyard?date=2026-12-15").json()["slots"][14] == {"time": "19:00", "available": True}
    assert c.patch("/api/bookings/bk_aaaaaaaaaaaa/cancel", json={"email": "old@example.com"}).status_code == 200
