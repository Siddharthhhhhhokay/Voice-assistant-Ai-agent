"""What the web UI relies on from POST /api/agent/chat."""
import pytest

SLOTS = {"city", "cuisine", "date", "time", "party_size", "customer_name", "email"}


def post(client, text="", sid="ui1", **kw):
    return client.post("/api/agent/chat", json={"session_id": sid, "text": text, **kw})


def to_confirm(client):
    post(client, "table for 2 in Pune tomorrow at 8 pm")
    post(client, "Sam Roy")
    return post(client, "sam@example.com").json()


def test_slots_fill_in_as_the_chat_goes(client):
    j = post(client, "table for 2 in Pune tomorrow at 8 pm").json()
    assert set(j["slots"]) == SLOTS and "tool_log" not in j
    assert (j["slots"]["city"], j["slots"]["time"], j["slots"]["party_size"]) == ("pune", "20:00", 2)
    assert j["asking"] == "customer_name" and j["proposal"] is None and j["booking"] is None


def test_proposal_then_booking(client):
    j = to_confirm(client)
    assert j["stage"] == "awaiting_confirm" and j["proposal"]["restaurant"] == "Koregaon Kitchen" and "hash" not in j["proposal"]
    j = post(client, "yes").json()
    assert j["stage"] == "done" and j["booking"]["booking_id"].startswith("bk_")


def test_an_edit_at_confirmation_needs_a_new_confirmation(client):
    to_confirm(client)
    j = post(client, set={"time": "21:00"}).json()
    assert j["stage"] == "awaiting_confirm" and j["proposal"]["time"] == "21:00" and j["booking"] is None
    assert client.app.state.store.count_confirmed() == 0


def test_an_edit_sent_with_yes_does_not_book(client):
    to_confirm(client)
    j = post(client, "yes", set={"party_size": 4}).json()
    assert j["booking"] is None and client.app.state.store.count_confirmed() == 0


def test_an_empty_turn_never_books(client):
    to_confirm(client)
    assert post(client, "").json()["booking"] is None


@pytest.mark.parametrize("bad", [{"time": "25:00"}, {"date": "tomorrow"}, {"party_size": 0}, {"email": "nope"}, {"hash": "x"}])
def test_bad_edits_are_rejected(client, bad):
    r = post(client, set=bad)
    assert r.status_code == 400 and "nope" not in r.text


def test_ambiguous_day_returns_both_dates(client):
    j = post(client, "table for 2 in Pune next Friday at 8 pm").json()
    assert j["asking"] == "date" and len(j["date_options"]) == 2


def test_a_full_slot_returns_alternatives(client):
    store = client.app.state.store
    day = to_confirm(client)["proposal"]["date"]
    for i in range(5):
        store.book(idempotency_key=f"fill{i}xxxx", restaurant_id="r009", customer_name="A", email="a@example.com", party_size=2, date=day, time="20:00")
    j = post(client, "yes").json()
    assert j["booking"] is None and j["asking"] == "time" and len(j["alternatives"]) == 3
    j = post(client, set={"time": j["alternatives"][0]}).json()
    assert j["stage"] == "awaiting_confirm" and j["alternatives"] == []


def test_a_retried_yes_returns_the_same_booking(client):
    to_confirm(client)
    first = post(client, "yes", request_id="req-00000001").json()
    again = post(client, "yes", request_id="req-00000001").json()
    assert first["booking"] and again == first and client.app.state.store.count_confirmed() == 1


def test_the_same_request_id_in_another_session_is_not_replayed(client):
    to_confirm(client)
    post(client, "yes", request_id="req-00000001")
    other = post(client, "yes", sid="someone-else", request_id="req-00000001").json()
    assert other["booking"] is None


def test_cancelling_by_chat_reports_which_booking(client):
    to_confirm(client)
    bid = post(client, "yes").json()["booking"]["booking_id"]
    j = post(client, f"cancel {bid}").json()
    if j["asking"] == "email":
        assert j["cancelled_booking_id"] is None
        j = post(client, "sam@example.com").json()
    assert not any(j["slots"].values()) and j["asking"] is None  # the ticket stays on screen
    assert j["cancelled_booking_id"] == bid and client.app.state.store.count_confirmed() == 0
    assert post(client, "thanks").json()["cancelled_booking_id"] is None


def test_cuisine_can_be_cleared_but_other_details_cannot(client):
    post(client, "south indian in Bangalore tomorrow at 8 pm for 2")
    j = post(client, set={"cuisine": None, "city": None}).json()
    assert j["slots"]["cuisine"] is None and j["slots"]["city"] == "bangalore"


def test_clearing_cuisine_at_confirmation_needs_a_new_confirmation(client):
    post(client, "italian in Mumbai tomorrow at 8 pm for 2")
    post(client, "Sam Roy")
    assert post(client, "sam@example.com").json()["proposal"]["restaurant"] == "Bandra Pasta House"
    j = post(client, "yes", set={"cuisine": None}).json()
    assert j["booking"] is None and j["proposal"]["restaurant"] == "Marine Drive Grill"
