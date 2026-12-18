"""Limits: guesses at booking ids per client, times already past today, and the clock the web app runs on."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from backend.booking.limits import RateLimiter
from tests.conftest import NoWeather, TODAY, TOMORROW, today

EMAIL = "sam@example.com"
WRONG = {"booking_id": "bk_000000000000", "email": EMAIL}


class Clock:
    def __init__(self, start=0.0):
        self.t = start

    def __call__(self):
        return self.t


def test_the_limiter_allows_so_many_attempts_per_window_and_then_again():
    clock = Clock()
    lim = RateLimiter(max_attempts=3, window_s=60, clock=clock)
    assert [lim.allow("a") for _ in range(4)] == [True, True, True, False]
    assert lim.allow("b") is True  # another client is not affected
    clock.t = 61
    assert lim.allow("a") is True


def test_the_limiter_forgets_old_clients_so_it_stays_small():
    lim = RateLimiter(max_attempts=1, window_s=60, max_clients=50)
    for i in range(500):
        lim.allow(f"c{i}")
    assert len(lim._hits) == 50


@pytest.fixture
def limited(store):
    return TestClient(create_app(store=store, extractor=RuleExtractor(today), weather=NoWeather(), today=today,
                                 limiter=RateLimiter(max_attempts=3, window_s=600)))


def test_lookup_attempts_are_limited_per_client(limited):
    codes = [limited.post("/api/bookings/lookup", json=WRONG).status_code for _ in range(5)]
    assert codes == [404, 404, 404, 429, 429]
    assert limited.get("/api/cities").status_code == 200  # only attempts at bookings are limited


def test_cancel_attempts_are_limited_per_client(limited):
    codes = [limited.patch("/api/bookings/bk_000000000000/cancel", json={"email": EMAIL}).status_code for _ in range(5)]
    assert codes == [404, 404, 404, 429, 429]


def test_lookup_and_cancel_share_one_allowance(limited):
    limited.post("/api/bookings/lookup", json=WRONG)
    limited.post("/api/bookings/lookup", json=WRONG)
    limited.patch("/api/bookings/bk_000000000000/cancel", json={"email": EMAIL})
    assert limited.post("/api/bookings/lookup", json=WRONG).status_code == 429


def test_cancelling_through_the_chat_cannot_get_round_the_limit(limited):
    codes = []
    for i in range(5):
        codes.append(limited.post("/api/agent/chat", json={"session_id": f"s{i}", "text": f"cancel bk_000000000000 {EMAIL}"}).json())
    assert [c["asking"] for c in codes] == ["email", "email", "email", None, None]  # 3 lookups, then it is refused
    assert "too many tries" in codes[3]["reply"]
    assert limited.post("/api/bookings/lookup", json=WRONG).status_code == 429


def test_a_booking_by_chat_or_form_is_not_counted(limited):
    payload = {"customerName": "Sam Roy", "email": EMAIL, "numberOfGuests": 2, "bookingDate": TOMORROW, "bookingTime": "19:00",
               "restaurantId": "r001"}
    for i in range(5):
        assert limited.post("/api/bookings", json={**payload, "bookingTime": f"{12 + i}:00"}).status_code == 200


# ---- times already past today ----
def at(hour, minute=0):
    return lambda: datetime(TODAY.year, TODAY.month, TODAY.day, hour, minute)


@pytest.fixture
def evening(store):
    """It is 19:10 on the pinned day."""
    return TestClient(create_app(store=store, extractor=RuleExtractor(today), weather=NoWeather(), today=today, now=at(19, 10)))


def book(c, time, date=TODAY.isoformat()):
    return c.post("/api/bookings", json={"customerName": "Sam Roy", "email": EMAIL, "numberOfGuests": 2, "bookingDate": date,
                                         "bookingTime": time, "restaurantId": "r001"})


def test_a_time_already_past_today_cannot_be_booked(evening, store):
    r = book(evening, "19:00")
    assert r.status_code == 400 and "passed" in r.json()["error"] and store.count_confirmed() == 0
    assert book(evening, "19:30").status_code == 200
    assert book(evening, "19:00", TOMORROW).status_code == 200  # the same time tomorrow is fine


def test_past_times_are_not_offered_or_free(evening):
    slots = evening.get(f"/api/restaurants/saffron-courtyard?date={TODAY.isoformat()}").json()["slots"]
    assert [s["time"] for s in slots if not s["available"]] == [t for t in (s["time"] for s in slots) if t <= "19:10"]
    assert slots[[s["time"] for s in slots].index("19:30")]["available"] is True
    rows = evening.get(f"/api/restaurants?city=indore&date={TODAY.isoformat()}&time=18:00").json()
    assert all(r["available"] is False and r["next_times"] == ["19:30", "20:00", "20:30"] for r in rows)
    assert evening.get(f"/api/restaurants?city=indore&date={TOMORROW}").json()[0]["next_times"] == ["12:00", "12:30", "13:00"]


def test_the_chat_asks_again_for_a_time_that_has_passed(evening):
    def say(text, **kw):
        return evening.post("/api/agent/chat", json={"session_id": "late", "text": text, **kw}).json()

    say("table for 2 in Pune today at 6 pm")
    say("Koregaon Kitchen")
    say("Sam Roy")
    j = say(EMAIL)
    assert j["asking"] == "time" and "already passed" in j["reply"] and j["slots"]["time"] is None and j["booking"] is None
    assert say("8 pm")["stage"] == "awaiting_confirm"


def test_alternatives_for_today_leave_out_past_times(evening, store):
    for i in range(5):
        store.book(idempotency_key=f"late-{i}-xxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TODAY.isoformat(), time="20:00")
    r = evening.post("/api/bookings", json={"customerName": "Sam Roy", "email": EMAIL, "numberOfGuests": 2,
                                            "bookingDate": TODAY.isoformat(), "bookingTime": "20:00", "restaurantId": "r001"})
    assert r.status_code == 409 and r.json()["alternativeTimes"] == ["19:30", "20:30", "21:00"]


def test_the_clock_is_off_in_the_tools_by_default(tools, confirmed_args):
    assert tools.clock is None and tools.call("book", confirmed_args(date_s=TODAY.isoformat(), time_s="12:00")).ok


def test_the_web_app_runs_on_kolkata_time_by_default(store):
    c = create_app(store=store, extractor=RuleExtractor(today), weather=NoWeather())
    now = c.state.tools.clock()
    assert now.utcoffset().total_seconds() == 5.5 * 3600
    assert c.state.tools.today() == now.date()
