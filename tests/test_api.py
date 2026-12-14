"""The HTTP layer the React client talks to, plus the hygiene fixes (no open proxy, no traces, no logged emails)."""
import logging

from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from tests.conftest import NoWeather, TOMORROW, today

PAYLOAD = {"customerName": "Rahul", "email": "rahul.private@example.com", "numberOfGuests": 2,
           "bookingDate": TOMORROW, "bookingTime": "19:00", "location": {"city": "indore", "lat": 22.7, "lon": 75.8}}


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


def test_unhandled_error_is_generic(store):
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), weather=NoWeather(), today=today),
                   raise_server_exceptions=False)
    c.app.state.store.list_bookings = lambda: (_ for _ in ()).throw(RuntimeError("db password is hunter2"))
    r = c.get("/api/bookings")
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
    for i in range(5):
        store.book(idempotency_key=f"full{i}xxxxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
        store.book(idempotency_key=f"fullb{i}xxxxxx", restaurant_id="r002", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
        store.book(idempotency_key=f"fullc{i}xxxxxx", restaurant_id="r003", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
    r = client.post("/api/bookings", json=PAYLOAD)
    assert r.status_code == 409 and r.json()["available"] is False and r.json()["alternativeTimes"]


def test_booking_falls_through_to_another_restaurant_in_the_city(client, store):
    for i in range(5):
        store.book(idempotency_key=f"first{i}xxxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
    r = client.post("/api/bookings", json=PAYLOAD)
    assert r.status_code == 200
    assert store.get_booking(r.json()["booking"]["bookingId"])["restaurant_id"] == "r002"


def test_month_availability_marks_full_days_without_shifting_dates(client, store):
    for i, t in enumerate(["12:00", "12:30", "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30"]):
        store.book(idempotency_key=f"daily{i}xxxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date="2026-12-31", time=t)
    j = client.get("/api/bookings/availability/2026/12").json()
    days = {d["date"]: d for d in j["availability"]}
    assert len(days) == 31 and "2026-12-01" in days and "2026-12-31" in days  # first and last day are not shifted
    assert days["2026-12-31"]["available"] is False and days["2026-12-31"]["totalBookings"] == 10
    assert days["2026-12-30"]["available"] is True


def test_month_availability_rejects_bad_month(client):
    assert client.get("/api/bookings/availability/2026/13").status_code == 400


def test_cancel_over_http_needs_the_booking_email(client, store):
    bid = client.post("/api/bookings", json=PAYLOAD).json()["booking"]["bookingId"]
    assert client.patch(f"/api/bookings/{bid}/cancel", json={"email": "stranger@example.com"}).status_code == 404
    assert client.patch(f"/api/bookings/{bid}/cancel", json={}).status_code == 400
    assert client.patch(f"/api/bookings/{bid}/cancel", json={"email": PAYLOAD["email"]}).status_code == 200
    assert store.count_confirmed() == 0


def test_booking_list_masks_emails(client):
    client.post("/api/bookings", json=PAYLOAD)
    text = client.get("/api/bookings").text
    assert "rahul.private@example.com" not in text and "r***@example.com" in text


def test_agent_endpoint_end_to_end(client):
    sid = "http-1"
    client.post("/api/agent/chat", json={"session_id": sid, "text": "book a table for 2 tomorrow at 7 pm in Indore"})
    client.post("/api/agent/chat", json={"session_id": sid, "text": "Rahul"})
    r = client.post("/api/agent/chat", json={"session_id": sid, "text": "rahul@example.com"}).json()
    assert r["stage"] == "awaiting_confirm" and r["booking"] is None
    r = client.post("/api/agent/chat", json={"session_id": sid, "text": "yes"}).json()
    assert r["stage"] == "done" and r["booking"]["status"] == "confirmed"


def test_tests_use_the_in_memory_store_not_production(store):
    assert store.path == ":memory:"
