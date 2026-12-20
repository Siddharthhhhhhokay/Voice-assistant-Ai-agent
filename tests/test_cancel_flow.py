"""Cancelling by chat: the booking is read back, nothing is cancelled without the user's own yes, and the flow can always be left."""
import pytest

from tests.conftest import TOMORROW

EMAIL = "sam@example.com"


def say(client, text, sid="cf", **kw):
    return client.post("/api/agent/chat", json={"session_id": sid, "text": text, **kw}).json()


@pytest.fixture
def booked(client):
    """A confirmed booking made through the tap path, then the conversation starts fresh."""
    store = client.app.state.store
    b, _ = store.book(idempotency_key="cancel-flow-1", restaurant_id="r009", customer_name="Sam Roy", email=EMAIL,
                      party_size=2, date=TOMORROW, time="20:00")
    return b["booking_id"]


def cancelled(client):
    return client.app.state.store.count_confirmed() == 0


def test_cancel_needs_its_own_yes(client, booked):
    j = say(client, f"cancel {booked} {EMAIL}")
    assert j["stage"] == "cancelling" and j["asking"] == "cancel_confirm" and not cancelled(client)
    assert booked in j["reply"] and "Koregaon Kitchen" in j["reply"] and "8:00 pm" in j["reply"] and "Wednesday" not in j["reply"]
    assert "Tuesday 15 December" in j["reply"] and "for 2" in j["reply"]
    j = say(client, "yes")
    assert j["cancelled_booking_id"] == booked and j["stage"] == "done" and cancelled(client)


def test_asking_for_the_id_then_the_email_then_the_yes(client, booked):
    assert say(client, "I want to cancel my booking")["asking"] == "booking_id"
    assert say(client, booked)["asking"] == "email"
    assert say(client, EMAIL)["asking"] == "cancel_confirm" and not cancelled(client)
    assert say(client, "yes please")["cancelled_booking_id"] == booked


@pytest.mark.parametrize("answer", ["no", "nahi", "don't cancel", "do not cancel it", "never mind", "cancel mat karo"])
def test_anything_but_yes_keeps_the_booking(client, booked, answer):
    say(client, f"cancel {booked} {EMAIL}")
    j = say(client, answer)
    assert cancelled(client) is False and j["cancelled_booking_id"] is None and j["stage"] != "cancelling"


@pytest.mark.parametrize("answer", ["hmm", "maybe", "what time was it", "cancel it", "keep it", "yes but wait"])
def test_an_unclear_answer_asks_again_and_does_not_cancel(client, booked, answer):
    say(client, f"cancel {booked} {EMAIL}")
    j = say(client, answer)
    assert not cancelled(client) and j["asking"] == "cancel_confirm" and j["stage"] == "cancelling"
    assert say(client, "yes")["cancelled_booking_id"] == booked


@pytest.mark.parametrize("text", [
    "I don't want to cancel {id} {em}", "please do not cancel {id}, my email is {em}", "should I cancel {id}? {em}",
    "can I cancel later if plans change", "don't cancel", "do not cancel {id} {em}",
])
def test_a_negated_or_hypothetical_cancel_cancels_nothing(client, booked, text):
    j = say(client, text.format(id=booked, em=EMAIL))
    assert not cancelled(client) and j["stage"] != "cancelling" and j["cancelled_booking_id"] is None


def test_the_yes_is_for_the_booking_that_was_read_back(client, booked):
    other, _ = client.app.state.store.book(idempotency_key="cancel-flow-2", restaurant_id="r009", customer_name="Sam Roy",
                                           email=EMAIL, party_size=4, date=TOMORROW, time="21:00")
    say(client, f"cancel {booked} {EMAIL}")
    j = say(client, f"yes, cancel {other['booking_id']}")  # a different booking: read it back first
    assert j["asking"] == "cancel_confirm" and other["booking_id"] in j["reply"] and client.app.state.store.count_confirmed() == 2
    assert say(client, "yes")["cancelled_booking_id"] == other["booking_id"]
    assert client.app.state.store.get_booking(booked)["status"] == "confirmed"


def test_every_way_out_of_the_cancel_flow(client, booked):
    for leave in ("never mind", "forget it", "stop"):
        say(client, "cancel")
        j = say(client, leave)
        assert j["stage"] == "collecting" and j["asking"] is None
        assert j["reply"].startswith("Okay, nothing is cancelled")
    say(client, "cancel")
    j = say(client, "table for 2 in Delhi tomorrow at 8 pm")  # a new booking request leaves it
    assert j["stage"] == "collecting" and j["asking"] == "restaurant" and j["slots"]["city"] == "delhi"
    assert cancelled(client) is False


def test_leaving_after_the_read_back_with_a_new_request(client, booked):
    say(client, f"cancel {booked} {EMAIL}")
    j = say(client, "never mind, table for 2 in Delhi tomorrow at 8 pm")
    assert j["asking"] == "restaurant" and j["slots"]["city"] == "delhi" and not cancelled(client)
    assert say(client, "yes")["cancelled_booking_id"] is None and not cancelled(client)  # a late yes cancels nothing


def test_cancel_that_mumbai_instead_is_a_new_request_not_a_cancel(client):
    j = say(client, "table in Delhi tomorrow 8pm for 2")
    j = say(client, "cancel that, Mumbai instead")
    assert j["stage"] != "cancelling" and j["slots"]["city"] == "mumbai"


def test_a_wrong_email_keeps_the_id_and_asks_again(client, booked):
    say(client, f"cancel {booked}")
    j = say(client, "someone@else.com")
    assert j["asking"] == "email" and "couldn't find" in j["reply"] and not cancelled(client)
    assert say(client, EMAIL)["asking"] == "cancel_confirm"


def test_two_misses_in_a_row_end_the_cancel_flow(client, booked):
    say(client, f"cancel {booked}")
    assert say(client, "someone@else.com")["asking"] == "email"
    j = say(client, "another@else.com")
    assert j["stage"] == "done" and j["asking"] is None and "couldn't find" in j["reply"] and not cancelled(client)
    say(client, f"cancel {booked}")  # a new attempt starts from zero
    assert say(client, "someone@else.com")["asking"] == "email"


def test_a_wrong_id_and_a_wrong_email_get_the_same_answer(client, booked):
    a = say(client, f"cancel {booked} wrong@example.com", sid="a")
    b = say(client, f"cancel bk_000000000000 {EMAIL}", sid="b")
    assert a["reply"] == b["reply"] and a["asking"] == b["asking"] == "email"


def test_a_capital_booking_id_works(client, booked):
    assert say(client, f"cancel {booked.upper()} {EMAIL}")["asking"] == "cancel_confirm"


def test_an_already_cancelled_booking_is_reported_without_a_second_yes(client, booked):
    client.patch(f"/api/bookings/{booked}/cancel", json={"email": EMAIL})
    j = say(client, f"cancel {booked} {EMAIL}")
    assert "already cancelled" in j["reply"] and j["stage"] == "done"


def test_a_repeated_yes_after_the_cancel_does_nothing_more(client, booked):
    say(client, f"cancel {booked} {EMAIL}")
    say(client, "yes", request_id="req-cancel-01")
    again = say(client, "yes", request_id="req-cancel-01")  # a retry: the same answer
    assert again["cancelled_booking_id"] == booked and cancelled(client)
    assert say(client, "yes")["cancelled_booking_id"] is None


def test_a_booking_in_progress_is_not_cancelled_by_the_word_cancel_at_the_summary(client):
    say(client, "table for 2 in Pune tomorrow at 8 pm")
    say(client, "Koregaon Kitchen")
    say(client, "Sam Roy")
    j = say(client, EMAIL)
    assert j["stage"] == "awaiting_confirm"
    j = say(client, "cancel")
    assert j["booking"] is None and client.app.state.store.count_confirmed() == 0


@pytest.mark.parametrize("text,word", [("कैंसल करना है", "कौन"), ("booking cancel karni hai", "Booking ID"), ("मेरी बुकिंग रद्द करो", "बुकिंग ID")])
def test_cancel_in_hindi_and_roman_hindi_starts_the_flow(client, text, word):
    j = say(client, text)
    assert j["stage"] == "cancelling" and j["asking"] == "booking_id"
