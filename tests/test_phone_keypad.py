"""The keypad on phone calls: a recogniser that writes "four" as "for", and key presses at the questions that offer the keypad.
Whole calls go through the signed Twilio webhook, as in test_phone_calls.py. No network, no real calls, no real numbers."""
import logging

import pytest
from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from backend.phone.speech import bare_number, keypad_answer, spoken_answer
from tests.conftest import today
from tests.phone_util import CALLER, SETTINGS, SID, Caller
from tests.test_phone_calls import ID_SPOKEN, spoken_id  # noqa: F401  (the same booking-id reader as the other call tests)

SID2 = "CA00000000000000000000000000000002"


@pytest.fixture
def app(store):
    return create_app(store=store, extractor=RuleExtractor(today), today=today, phone=SETTINGS)


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def service(app):
    return app.state.phone


# ---------------------------------------------------------------- helpers: walk a call up to a question
def to_party(call, lang="en"):
    """Start a call and answer up to "how many people?". Returns that question's answer from the webhook."""
    call.start()
    steps = ["English", "Indore", "the second one", "tomorrow", "7 pm"] if lang == "en" else [None, "इंदौर", "दूसरा वाला", "कल", "शाम सात बजे"]
    out = None
    for i, t in enumerate(steps):
        out = call.say(digits="2") if (lang == "hi" and i == 0) else call.say(t)
    return out


def to_summary(call, lang="en", party=None):
    to_party(call, lang)
    call.say(party or ("four people" if lang == "en" else "चार लोग"))
    return call.say("Asha Rao" if lang == "en" else "आशा राव")


# ---------------------------------------------------------------- the readers: bare_number, spoken_answer, keypad_answer
@pytest.mark.parametrize("text, n", [
    ("for", 4), ("For.", 4), ("for people", 4), ("table for for", 4), ("a party of for", 4), ("we are for", 4),
    ("to", 2), ("too", 2), ("tree", 3), ("free", 3), ("ate", 8), ("won", 1),
    ("दो", 2), ("चार लोग", 4), ("नंबर दो", 2),
    ("for 6 people", 6),  # a real number wins over "for"
])
def test_bare_number_reads_the_number_in_an_answer_that_is_only_a_number(text, n):
    assert bare_number(text) == n


@pytest.mark.parametrize("text", [
    "change the date to tomorrow", "I want to", "the second one", "दूसरा वाला", "fine", "then", "sex", "yes", "two four", "",
])
def test_bare_number_leaves_every_other_answer_alone(text):
    assert bare_number(text) is None


def test_spoken_answer_makes_a_number_plain_at_party_size_and_restaurant_in_both_languages():
    assert spoken_answer("party_size", "for", "en") == "4 people"
    assert spoken_answer("party_size", "table for for", "en") == "4 people"
    assert spoken_answer("party_size", "चार लोग", "hi") == "4 लोग"
    assert spoken_answer("restaurant", "to", "en") == "number 2"
    assert spoken_answer("restaurant", "दो", "hi") == "नंबर 2"
    assert spoken_answer("party_size", "Asha Rao", "en") == "Asha Rao"  # not a number: unchanged
    assert spoken_answer("restaurant", "Bamboo Garden", "en") == "Bamboo Garden"


@pytest.mark.parametrize("question, text", [("confirm", "for"), ("date", "to"), ("time", "for"), ("name", "to"), ("cancel_confirm", "to"),
                                            ("start", "for"), (None, "for")])
def test_spoken_answer_changes_nothing_at_any_other_question(question, text):
    assert spoken_answer(question, text, "en") == text
    assert spoken_answer(question, text, "hi") == text


@pytest.mark.parametrize("question, digits, lang, want", [
    ("party_size", "4", "en", "4 people"), ("party_size", "4", "hi", "4 लोग"), ("party_size", "12", "en", "12 people"),
    ("party_size", "0", "en", None), ("party_size", "123", "en", None), ("party_size", "", "en", None),
    ("party_size", "4#", "en", "4 people"),
    ("restaurant", "2", "en", "number 2"), ("restaurant", "2", "hi", "नंबर 2"), ("restaurant", "0", "en", None),
    ("restaurant", "12", "en", None),
    ("confirm", "1", "en", "yes"), ("confirm", "1", "hi", "हाँ"), ("confirm", "2", "en", "no"), ("confirm", "2", "hi", "नहीं"),
    ("confirm", "3", "en", None), ("cancel_confirm", "1", "en", "yes"), ("cancel_confirm", "1", "hi", "हाँ"),
    ("cancel_confirm", "2", "en", "no"), ("cancel_confirm", "2", "hi", "नहीं"), ("cancel_confirm", "3", "en", None),
    ("date", "1", "en", None), ("time", "2", "en", None), ("start", "1", "en", None), (None, "1", "en", None),
])
def test_keypad_answer_turns_a_key_press_into_the_words_the_agent_understands(question, digits, lang, want):
    assert keypad_answer(question, digits, lang) == want


# ---------------------------------------------------------------- whole calls: what the recogniser writes for a number
@pytest.mark.parametrize("said, n", [("for", 4), ("to", 2), ("tree", 3)])
def test_a_number_the_recogniser_wrote_as_another_word_still_answers_how_many_people(client, said, n):
    call = Caller(client)
    ask = to_party(call)
    assert "For how many people?" in ask["text"]
    out = call.say(said)
    assert "What name should I save the booking under?" in out["text"] and not out["hangup"]
    summary = call.say("Asha Rao")
    assert f"for {n} people" in summary["text"]


def test_the_party_size_question_takes_digits_and_speech_and_expects_numbers(client):
    ask = to_party(Caller(client))
    g = ask["gather"]
    assert g["input"] == "dtmf speech" and g["finishOnKey"] == "#" and "numDigits" not in g
    assert "type the number on your keypad" in ask["text"]
    assert g["hints"].startswith("one, two, three")


def test_typing_the_party_size_on_the_keypad_in_english_and_hindi(client, store):
    call = Caller(client)
    to_party(call)
    out = call.say(digits="6")
    assert "What name" in out["text"]
    assert "for 6 people" in call.say("Asha Rao")["text"] and store.count_confirmed() == 0
    hi = Caller(client, sid=SID2)
    to_party(hi, "hi")
    hi.say(digits="6")
    out = hi.say("आशा राव")
    assert "6 लोगों" in out["text"] and out["gather"]["numDigits"] == "1" and store.count_confirmed() == 0


def test_the_party_size_can_be_typed_with_two_digits_and_the_hash(client):
    call = Caller(client)
    to_party(call)
    call.say(digits="12")
    assert "for 12 people" in call.say("Asha Rao")["text"]


# ---------------------------------------------------------------- the restaurant question
def test_the_restaurant_question_takes_one_key_press_and_the_number_picks_it(client):
    call = Caller(client)
    call.start()
    call.say("English")
    ask = call.say("Indore")
    g = ask["gather"]
    assert g["input"] == "dtmf speech" and g["numDigits"] == "1" and "finishOnKey" not in g
    assert "Or press its number on your keypad" in ask["text"]
    out = call.say(digits="2")
    assert "date" in out["text"].lower() and not out["hangup"]
    call.say("tomorrow")
    call.say("7 pm")
    call.say("four people")
    assert "Sarafa Nights in Indore" in call.say("Asha Rao")["text"]


@pytest.mark.parametrize("lang, said", [("en", "two"), ("hi", "दो")])
def test_saying_two_at_the_restaurant_question_picks_the_second_restaurant(client, lang, said):
    call = Caller(client)
    call.start()
    if lang == "en":
        call.say("English")
        call.say("Indore")
    else:
        call.say(digits="2")
        call.say("इंदौर")
    call.say(said)
    for t in (["tomorrow", "7 pm", "four people", "Asha Rao"] if lang == "en" else ["कल", "शाम सात बजे", "चार लोग", "आशा राव"]):
        out = call.say(t)
    assert "Sarafa Nights" in out["text"]


# ---------------------------------------------------------------- the summary: press 1 or 2
def test_the_summary_offers_the_keypad_and_1_books_exactly_one_booking_and_reads_the_id(client, store):
    call = Caller(client)
    out = to_summary(call)
    g = out["gather"]
    assert g["input"] == "dtmf speech" and g["numDigits"] == "1" and "press 1 for yes" in out["text"]
    assert store.count_confirmed() == 0
    done = call.say(digits="1")
    assert store.count_confirmed() == 1
    b = store.list_bookings()[0]
    assert (b["phone"], b["customer_name"], b["party_size"]) == (CALLER, "Asha Rao", 4)
    assert spoken_id(done["text"]) == b["booking_id"] and not done["hangup"]
    call.say("goodbye")
    assert store.count_confirmed() == 1


def test_2_at_the_summary_books_nothing_and_the_agent_asks_what_to_change(client, store):
    call = Caller(client)
    to_summary(call)
    out = call.say(digits="2")
    assert store.count_confirmed() == 0 and not out["hangup"]
    assert "won't book" in out["text"] and "What would you like to change?" in out["text"]
    assert out["gather"]["input"] == "speech"


def test_1_at_the_hindi_summary_books_one_booking(client, store):
    call = Caller(client)
    out = to_summary(call, "hi")
    assert out["gather"]["numDigits"] == "1" and "हाँ के लिए 1" in out["text"] and store.count_confirmed() == 0
    done = call.say(digits="1")
    assert store.count_confirmed() == 1 and "आपकी बुकिंग ID है" in done["text"]
    assert spoken_id(done["text"]) == store.list_bookings()[0]["booking_id"]


# ---------------------------------------------------------------- safety: only a clear yes books
@pytest.mark.parametrize("speech, digits", [("for", None), ("to", None), ("S", None), (None, "3"), (None, "0"), (None, "9")])
def test_nothing_that_is_not_a_clear_yes_books_at_the_summary(client, store, speech, digits):
    call = Caller(client)
    to_summary(call)
    out = call.say(speech or "", digits=digits)
    assert store.count_confirmed() == 0 and not out["hangup"]
    assert "yes" in out["text"].lower()  # it is still asking for a clear yes
    call.say("goodbye")
    assert store.count_confirmed() == 0


def test_a_key_press_at_a_question_without_the_keypad_books_nothing_and_is_not_an_answer(client, store):
    call = Caller(client)
    call.start()
    call.say("English")
    call.say("Indore")
    asked = call.say("the second one")  # now the date question
    assert "date" in asked["text"].lower() and asked["gather"]["input"] == "speech" and "keypad" not in asked["text"]
    out = call.say(digits="1")
    assert store.count_confirmed() == 0 and not out["hangup"]
    assert "date" in out["text"].lower() and out["gather"]["input"] == "speech" and "numDigits" not in out["gather"]
    assert "Sarafa Nights" not in out["text"] and "time" not in out["text"].lower().replace("sometime", "")
    follow = call.say("tomorrow")  # and the call goes on normally
    assert "time" in follow["text"].lower() and store.count_confirmed() == 0


def test_three_bad_key_presses_at_how_many_people_end_the_call_politely_and_book_nothing(client, store, service):
    call = Caller(client)
    to_party(call)
    first = call.say(digits="0")
    second = call.say(digits="0")
    assert not first["hangup"] and not second["hangup"] and "For how many people?" in second["text"]
    third = call.say(digits="0")
    assert third["hangup"] and "Goodbye" in third["text"] and store.count_confirmed() == 0 and len(service.calls) == 0


def test_after_a_booking_the_repeat_or_goodbye_part_has_no_keypad(client, store):
    call = Caller(client)
    to_summary(call)
    done = call.say(digits="1")
    assert store.count_confirmed() == 1
    g = done["gather"]
    assert g["input"] == "speech" and "numDigits" not in g and "finishOnKey" not in g
    assert "keypad" not in done["text"]
    call.say(digits="1")  # a key press here is not an answer and books nothing more
    assert store.count_confirmed() == 1


# ---------------------------------------------------------------- cancelling by call
def book_by_keypad(client):
    call = Caller(client)
    to_summary(call)
    done = call.say(digits="1")
    call.say("goodbye")
    return spoken_id(done["text"])


def start_cancel(client, bid):
    call = Caller(client, sid=SID2)
    call.start()
    call.say("English")
    call.say("I want to cancel my booking")
    return call, call.say(f"b k {' '.join(bid[3:])}")


def test_the_cancel_question_takes_1_for_yes_and_2_for_no(client, store):
    bid = book_by_keypad(client)
    call, found = start_cancel(client, bid)
    g = found["gather"]
    assert "Do you want to cancel it?" in found["text"] and g["input"] == "dtmf speech" and g["numDigits"] == "1"
    assert "press 1 for yes" in found["text"]
    stays = call.say(digits="2")
    assert store.get_booking(bid)["status"] == "confirmed" and "stays as it is" in stays["text"]
    # a fresh call: 1 cancels
    other = Caller(client, sid="CA00000000000000000000000000000004")
    other.start()
    other.say("English")
    other.say("cancel my booking")
    other.say(f"b k {' '.join(bid[3:])}")
    done = other.say(digits="1")
    assert store.get_booking(bid)["status"] == "cancelled" and "is cancelled" in done["text"] and done["hangup"]


def test_another_key_at_the_cancel_question_cancels_nothing(client, store):
    bid = book_by_keypad(client)
    call, _ = start_cancel(client, bid)
    out = call.say(digits="3")
    assert store.get_booking(bid)["status"] == "confirmed" and not out["hangup"]


# ---------------------------------------------------------------- privacy
def test_no_digit_pressed_and_no_phone_number_is_logged_on_a_keypad_call(client, store, caplog):
    with caplog.at_level(logging.DEBUG):
        call = Caller(client)
        to_party(call)
        call.say(digits="12")
        call.say("Asha Rao")
        call.say(digits="3")
        call.say(digits="1")
        call.say("goodbye")
    assert store.count_confirmed() == 1 and caplog.records
    for rec in caplog.records:
        shown = " ".join([rec.getMessage(), str(rec.args), str(getattr(rec, "__dict__", {}).get("extra", ""))])
        for secret in ("12", "15550100123", "5550100", "0100123", "Digits", "12 people", CALLER, SID):
            assert secret not in shown, (secret, shown)
