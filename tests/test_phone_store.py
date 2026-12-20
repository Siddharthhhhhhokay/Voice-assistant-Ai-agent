"""Phone bookings in the store, the tools and the web API: the schema change, and the web side staying as it was."""
import hashlib
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from backend.booking.idempotency import idempotency_key, proposal_hash
from backend.booking.store import BookingStore
from tests.conftest import TOMORROW, today

PHONE = "+15550100123"


def phone_args(gate, *, phone=PHONE, name="Asha Rao", key=None, register=True):
    h = proposal_hash("r001", TOMORROW, "19:00", 2, name, "", phone)
    cid = "conf_unregistered"
    if register:
        gate.register(h)
        cid = gate.confirm(h)
    return {"restaurant_id": "r001", "date": TOMORROW, "time": "19:00", "party_size": 2, "customer_name": name,
            "phone": phone, "idempotency_key": key or idempotency_key("call:test", h), "confirmation_id": cid}


def test_a_phone_booking_keeps_the_number_and_an_empty_email(tools, store, gate):
    res = tools.call("book_by_phone", phone_args(gate))
    assert res.ok
    row = store.get_booking(res.data["booking_id"])
    assert row["phone"] == PHONE and row["email"] == ""


def test_a_phone_booking_is_idempotent(tools, store, gate):
    args = phone_args(gate)
    a, b = tools.call("book_by_phone", args), tools.call("book_by_phone", args)
    assert a.data["booking_id"] == b.data["booking_id"] and b.data["replayed"] and store.count_confirmed() == 1


def test_the_yes_covers_the_number_a_different_number_is_not_confirmed(tools, store, gate):
    args = phone_args(gate)
    res = tools.call("book_by_phone", {**args, "phone": "+15550100999"})  # confirmed for another number
    assert not res.ok and res.error.code == "not_confirmed" and store.count_confirmed() == 0
    as_web = tools.call("book", {k: v for k, v in args.items() if k != "phone"} | {"email": "a@b.co"})
    assert not as_web.ok and store.count_confirmed() == 0  # nor does it confirm a web booking


def test_the_phone_is_in_the_idempotency_key_and_the_hash_but_web_hashes_are_unchanged():
    web = proposal_hash("r001", TOMORROW, "19:00", 2, "Rahul", "rahul@example.com")
    assert web == proposal_hash("r001", TOMORROW, "19:00", 2, "Rahul", "rahul@example.com", None)
    old = hashlib.sha256(json.dumps({"r": "r001", "d": TOMORROW, "t": "19:00", "p": 2, "n": "rahul", "e": "rahul@example.com"},
                                    sort_keys=True).encode()).hexdigest()[:32]
    assert web == old  # the same digest as before the phone feature
    a = proposal_hash("r001", TOMORROW, "19:00", 2, "Asha", "", PHONE)
    b = proposal_hash("r001", TOMORROW, "19:00", 2, "Asha", "", "+15550100999")
    assert len({a, b, proposal_hash("r001", TOMORROW, "19:00", 2, "Asha", "")}) == 3
    assert idempotency_key("s", a) != idempotency_key("s", b)


@pytest.mark.parametrize("phone", ["", "5550100123", "+0123456789", "anonymous", "+1555 010 0123", "+155501001231234567"])
def test_a_phone_booking_needs_an_e164_number(tools, gate, store, phone):
    res = tools.call("book_by_phone", phone_args(gate, phone=phone) if phone else {**phone_args(gate), "phone": phone})
    assert not res.ok and res.error.code in ("invalid_arguments", "not_confirmed") and store.count_confirmed() == 0


def test_a_phone_booking_cannot_carry_an_email(tools, gate, store):
    res = tools.call("book_by_phone", {**phone_args(gate), "email": "a@b.co"})
    assert not res.ok and res.error.code == "invalid_arguments"


def test_lookup_and_cancel_by_phone_need_that_exact_number(tools, store, gate):
    bid = tools.call("book_by_phone", phone_args(gate)).data["booking_id"]
    assert tools.call("lookup_by_phone", {"booking_id": bid, "phone": PHONE}).ok
    assert tools.call("lookup_by_phone", {"booking_id": bid, "phone": "+15550100999"}).error.code == "booking_not_found"
    assert tools.call("cancel_by_phone", {"booking_id": bid, "phone": "+15550100999"}).error.code == "booking_not_found"
    assert store.get_booking(bid)["status"] == "confirmed"
    assert tools.call("cancel_by_phone", {"booking_id": bid, "phone": PHONE}).data["status"] == "cancelled"
    assert tools.call("cancel_by_phone", {"booking_id": bid, "phone": PHONE}).data["status"] == "already_cancelled"


def test_a_web_booking_cannot_be_cancelled_by_phone(tools, store, confirmed_args):
    bid = tools.call("book", confirmed_args()).data["booking_id"]
    assert tools.call("cancel_by_phone", {"booking_id": bid, "phone": PHONE}).error.code == "booking_not_found"
    assert store.get_booking(bid)["status"] == "confirmed"


def test_web_lookup_and_cancel_cannot_touch_a_phone_booking(tools, store, gate):
    bid = tools.call("book_by_phone", phone_args(gate)).data["booking_id"]
    for email in ("", " ", "a@b.co", PHONE):
        assert tools.call("lookup", {"booking_id": bid, "email": email}).ok is False
        assert tools.call("cancel", {"booking_id": bid, "email": email}).ok is False
    for bad in ("", " "):  # the store itself never matches an empty email either
        with pytest.raises(Exception):
            store.lookup(bid, bad)
        with pytest.raises(Exception):
            store.cancel(bid, bad)
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today))
    assert c.post("/api/bookings/lookup", json={"booking_id": bid, "email": "a@b.co"}).status_code == 404
    assert c.patch(f"/api/bookings/{bid}/cancel", json={"email": ""}).status_code == 400
    assert c.patch(f"/api/bookings/{bid}/cancel", json={"email": "a@b.co"}).status_code == 404
    assert store.get_booking(bid)["status"] == "confirmed"


def test_a_web_booking_still_needs_an_email(tools, store, gate, confirmed_args):
    args = confirmed_args()
    assert tools.call("book", {k: v for k, v in args.items() if k != "email"}).error.code == "invalid_arguments"
    assert tools.call("book", {**args, "email": ""}).error.code == "invalid_arguments"
    assert tools.call("book", {**args, "phone": PHONE}).error.code == "invalid_arguments"  # a web booking takes no phone
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today))
    body = {"customerName": "Rahul", "numberOfGuests": 2, "bookingDate": TOMORROW, "bookingTime": "19:00", "restaurantId": "r001"}
    assert c.post("/api/bookings", json=body).status_code == 400
    assert c.post("/api/bookings", json={**body, "email": "rahul@example.com"}).status_code == 200
    assert store.list_bookings()[0]["phone"] is None


def test_a_database_file_made_before_phone_bookings_gets_the_phone_column(tmp_path):
    path = str(tmp_path / "old.sqlite3")
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE restaurants (id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
                                  slot_capacity INTEGER NOT NULL, day_capacity INTEGER NOT NULL);
        CREATE TABLE bookings (booking_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL, restaurant_id TEXT NOT NULL,
                               customer_name TEXT NOT NULL, email TEXT NOT NULL, party_size INTEGER NOT NULL, date TEXT NOT NULL,
                               time TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'confirmed', created_at TEXT NOT NULL);
        INSERT INTO bookings VALUES ('bk_aaaaaaaaaaaa','k1','r001','Old Guest','old@example.com',2,'2026-12-15','19:00','confirmed','2026-12-01');
    """)
    db.commit()
    db.close()
    s = BookingStore(path)
    assert "phone" in {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(bookings)")}
    assert s.get_booking("bk_aaaaaaaaaaaa")["phone"] is None
    assert s.lookup("bk_aaaaaaaaaaaa", "OLD@example.com")["customer_name"] == "Old Guest"  # the old booking still works by email
    with pytest.raises(Exception):
        s.lookup_by_phone("bk_aaaaaaaaaaaa", PHONE)
    b, replayed = s.book(idempotency_key="phone-key-1", restaurant_id="r001", customer_name="Asha", email="", party_size=2,
                         date="2026-12-16", time="19:00", phone=PHONE)
    assert not replayed and s.get_booking(b["booking_id"])["phone"] == PHONE
    s.close()
    again = BookingStore(path)  # opening it a second time does not try to add the column again
    assert again.get_booking(b["booking_id"])["phone"] == PHONE
    again.close()


def test_staff_see_only_the_last_two_digits_of_a_phone_and_web_rows_are_as_before(store, monkeypatch):
    monkeypatch.setenv("VAIU_STAFF_TOKEN", "staff-token-for-tests")
    app = create_app(store=store, extractor=RuleExtractor(today), today=today)
    gate = app.state.gate
    app.state.tools.call("book_by_phone", phone_args(gate))
    app.state.tools.call("book", {**{k: v for k, v in phone_args(gate, name="Rahul").items() if k != "phone"},
                                  "email": "rahul@example.com", "confirmation_id": _confirm(gate, "Rahul", "rahul@example.com"),
                                  "idempotency_key": "web-key-12345"})
    rows = TestClient(app).get("/api/bookings", headers={"X-Staff-Token": "staff-token-for-tests"}).json()
    by_name = {r["customerName"]: r for r in rows}
    assert by_name["Asha Rao"]["phone"] == "***23" and by_name["Asha Rao"]["email"] == "***"
    assert PHONE not in json.dumps(rows) and "5550100" not in json.dumps(rows)
    assert "phone" not in by_name["Rahul"] and by_name["Rahul"]["email"] == "r***@example.com"


def _confirm(gate, name, email):
    h = proposal_hash("r001", TOMORROW, "19:00", 2, name, email)
    gate.register(h)
    return gate.confirm(h)


def test_the_web_agent_is_unchanged_it_asks_for_an_email_and_has_no_phone(agent):
    out = agent.chat("web1", "book a table for 2 tomorrow at 7 pm in Indore")
    out = agent.chat("web1", "Rahul")
    assert out["asking"] == "email"
    out = agent.chat("web1", "rahul@example.com")
    assert out["proposal"] and "phone" not in out["proposal"] and "rahul@example.com" in out["reply"]
    other = agent.chat("web2", "hello", phone=PHONE)  # a phone number given to the web agent is ignored
    assert other["proposal"] is None and PHONE not in json.dumps(other)
