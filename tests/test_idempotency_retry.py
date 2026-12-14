"""A retry must never create a second booking."""
import threading
from datetime import date

from backend.agent.graph import BookingAgent
from backend.agent.nlu import RuleExtractor
from backend.agent.tools import BookingTools
from backend.booking.store import BookingStore
from tests.conftest import TOMORROW, run_to_proposal, today


def test_same_key_twice_gives_one_booking(tools, store, confirmed_args):
    args = confirmed_args()
    first, second = tools.call("book", args), tools.call("book", args)
    assert first.ok and second.ok
    assert first.data["booking_id"] == second.data["booking_id"]
    assert first.data["replayed"] is False and second.data["replayed"] is True
    assert store.count_confirmed() == 1


def test_replay_still_works_when_the_slot_is_now_full(tools, store, confirmed_args):
    args = confirmed_args()
    first = tools.call("book", args)
    for i in range(4):  # the slot fills up after the first booking
        store.book(idempotency_key=f"other{i}xxxxx", restaurant_id="r001", customer_name="B", email="b@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
    again = tools.call("book", args)  # the lost-response retry
    assert again.ok and again.data["booking_id"] == first.data["booking_id"] and store.count_confirmed() == 5


def test_different_keys_make_different_bookings(tools, store, confirmed_args):
    a = tools.call("book", confirmed_args(key="key_number_one"))
    b = tools.call("book", confirmed_args(key="key_number_two"))
    assert a.data["booking_id"] != b.data["booking_id"] and store.count_confirmed() == 2


class LostResponseTools(BookingTools):
    """Runs the real booking, then drops the response once, like a network failure after commit."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.book_calls = 0

    def call(self, name, args):
        res = super().call(name, args)
        if name == "book":
            self.book_calls += 1
            if self.book_calls == 1:
                raise ConnectionError("response lost")
        return res


def test_agent_retries_a_lost_response_without_double_booking(store, gate):
    flaky = LostResponseTools(store, gate, today)
    agent = BookingAgent(flaky, RuleExtractor(today), gate, today)
    run_to_proposal(agent)
    out = agent.chat("s1", "yes")
    assert flaky.book_calls == 2  # it did retry
    assert store.count_confirmed() == 1  # and booked once
    assert out["booking"]["replayed"] is True and out["stage"] == "done"


def test_agent_gives_up_after_max_attempts_and_books_at_most_once(store, gate):
    class AlwaysLost(LostResponseTools):
        def call(self, name, args):
            res = BookingTools.call(self, name, args)
            if name == "book":
                self.book_calls += 1
                raise TimeoutError("down")
            return res

    flaky = AlwaysLost(store, gate, today)
    agent = BookingAgent(flaky, RuleExtractor(today), gate, today)
    run_to_proposal(agent)
    out = agent.chat("s1", "yes")
    assert store.count_confirmed() == 1 and flaky.book_calls == 3
    assert out["booking"] is None and out["stage"] == "collecting"
    assert ("book", False, "transient_error") in out["tool_log"]


def test_user_repeating_yes_after_booking_does_not_book_again(agent, store):
    run_to_proposal(agent)
    agent.chat("s1", "yes")
    agent.chat("s1", "yes")
    assert store.count_confirmed() == 1


def test_http_double_click_books_once(client, store):
    payload = {"customerName": "Rahul", "email": "rahul@example.com", "numberOfGuests": 2, "bookingDate": TOMORROW,
               "bookingTime": "19:00", "location": {"city": "indore", "lat": 22.7, "lon": 75.8}}
    a, b = client.post("/api/bookings", json=payload), client.post("/api/bookings", json=payload)
    assert a.status_code == b.status_code == 200
    assert a.json()["booking"]["bookingId"] == b.json()["booking"]["bookingId"]
    assert a.json()["replayed"] is False and b.json()["replayed"] is True
    assert store.count_confirmed() == 1


def test_concurrent_retries_with_one_key_make_one_booking(store):
    results = []

    def go():
        results.append(store.book(idempotency_key="same_key_12345", restaurant_id="r001", customer_name="A",
                                  email="a@b.co", party_size=2, date=TOMORROW, time="19:00"))

    threads = [threading.Thread(target=go) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len({r[0]["booking_id"] for r in results}) == 1 and store.count_confirmed() == 1


def test_concurrent_requests_cannot_exceed_slot_capacity(store):
    outcomes = []

    def go(i):
        try:
            store.book(idempotency_key=f"distinct_key_{i}", restaurant_id="r001", customer_name="A", email="a@b.co",
                       party_size=2, date=TOMORROW, time="19:00")
            outcomes.append("ok")
        except Exception as e:
            outcomes.append(type(e).__name__)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(15)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert outcomes.count("ok") == 5 and outcomes.count("SlotFull") == 10 and store.count_confirmed() == 5


def test_two_connections_to_one_database_file_cannot_oversell(tmp_path):
    path = str(tmp_path / "test.sqlite3")
    stores = [BookingStore(path), BookingStore(path)]
    outcomes = []

    def go(i):
        try:
            stores[i % 2].book(idempotency_key=f"file_key_{i}", restaurant_id="r001", customer_name="A",
                               email="a@b.co", party_size=2, date=TOMORROW, time="19:00")
            outcomes.append("ok")
        except Exception as e:
            outcomes.append(type(e).__name__)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(14)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert outcomes.count("ok") == 5 and stores[0].count_confirmed() == 5


def test_slot_taken_mid_conversation_does_not_book(agent, store):
    run_to_proposal(agent)  # proposal for 19:00 is on screen
    for i in range(5):  # someone else takes every place before the user says yes
        store.book(idempotency_key=f"rival{i}xxxxxx", restaurant_id="r001", customer_name="B", email="b@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
    out = agent.chat("s1", "yes")
    assert out["booking"] is None and out["stage"] == "collecting" and store.count_confirmed() == 5
    assert "full" in out["reply"].lower() and ("book", False, "slot_full") in out["tool_log"]
