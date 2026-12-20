"""The five errors the blind test found (2026-12-18), fixed after it. Today is Monday 2026-12-14.

  1. "two people, me and my sister" counted 4          2. "we're going to be five now" at the summary was ignored
  3. "no, make it five" at the summary was a decline  4. Devanagari "स्ट्रीट फ़ूड" was not a cuisine
  5. in the hybrid extractor the model's city beat the rules ("Bombay" became Bangalore)

Each fix is tested in English, Hindi and Hindi in Roman letters (answered in English), with negatives, and through whole conversations with BookingAgent. These
are post-fix tests written after reading the four failing transcripts, not a blind score.
"""
import json
from datetime import date

import pytest

from backend.agent.nlu import RuleExtractor
from backend.agent.nlu_when import extract_party, extract_time, number_kind, number_reading
from backend.agent.nlu_who import city_in_text, cuisine_in_text, extract_cuisine
from backend.agent.prompts.templates import T, ack_change
from backend.booking.seed import CUISINES, SLOT_GRID
from backend.llm import lora_extractor
from backend.llm.grounding import grounded
from backend.llm.lora_extractor import HybridExtractor
from tests.conftest import today

@pytest.fixture
def no_shortcut(monkeypatch):
    """These tests are about the grounding check, so the model must be asked even where the shortcut would skip it.
    The shortcut itself is tested in tests/test_model_shortcut.py (same answers, no call)."""
    import backend.llm.lora_extractor as lx
    monkeypatch.setattr(lx, "model_cannot_add", lambda *a, **k: False)



def talk(agent, *turns, sid="p1"):
    return [agent.chat(sid, t) for t in turns]


def confirmed(store):
    return [b for b in store.list_bookings() if b["status"] == "confirmed"]


def party_booked(store):
    rows = confirmed(store)
    assert len(rows) == 1, rows
    return rows[0]["party_size"]


# the opening turns that bring each language to a summary for 4 at Saffron Courtyard (Indore), 7 pm tomorrow
EN = ["book a table for 4 tomorrow at 7 pm in Indore", "Rahul Mehta", "rahul@example.com"]
HI = ["कल शाम 7 बजे इंदौर में 4 लोगों के लिए टेबल बुक करनी है", "राहुल मेहता", "rahul@example.com"]
ROMAN = ["kal shaam 7 baje Indore mein 4 log ke liye table book karni hai", "Rahul Mehta", "rahul@example.com"]
# "roman" is Hindi written in Roman letters: the rules still understand it, and the agent answers in English (Hinglish replies were removed 2026-12-21)
LANGS = [("en", EN), ("hi", HI), ("roman", ROMAN)]
SPOKEN = {"en": "en", "hi": "hi", "roman": "en"}  # the language of the reply


def at_summary(agent, opening, sid="p1"):
    out = talk(agent, *opening, sid=sid)[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 4, out
    return out


# ---------------------------------------------------------------- 1. a total and a list of the same people
@pytest.mark.parametrize("text,n", [
    ("बस दो लोग, मैं और मेरी बहन", 2), ("Do log, main aur mere husband", 2), ("two people, me and my sister", 2),
    ("2 people, me and my wife", 2), ("me and my sister, two people", 2), ("दो लोग हैं, मैं और मेरी पत्नी", 2),
    ("do log hain, main aur meri behen", 2), ("2 people - me and my husband", 2), ("2 people: me and my friend", 2),
    ("3 log hain, main aur meri behen aur ek dost", 3), ("तीन लोग हैं, मैं, मेरी पत्नी और एक दोस्त", 3),
    ("4 people, 2 adults and 2 kids", 4), ("for 2 tomorrow at 8 pm, me and my husband", 2), ("2 of us, me and my sister", 2),
])
def test_a_stated_total_that_the_list_explains_is_the_party(text, n):
    assert extract_party(text) == n and extract_party(text, True) == n


@pytest.mark.parametrize("text,n", [
    ("me and 3 friends", 4), ("4 adults and 2 kids", 6), ("4 adults 2 kids", 6), ("me and my wife and two kids", 4),
    ("me, my wife and 2 kids", 4), ("2 people and 2 kids", 4), ("me and 2 people", 3), ("me and my wife", 2), ("main aur meri behen", 2),
    ("मैं और मेरी बहन", 2), ("main aur 3 dost", 4), ("मैं और 3 दोस्त", 4), ("4 बड़े और 2 बच्चे", 6), ("4 bade aur 2 bacche", 6),
])
def test_lists_without_a_total_still_add_up(text, n):
    assert extract_party(text) == n


@pytest.mark.parametrize("text", [
    "3 people, me and my wife", "for 4, me and my wife", "3 log hain, main aur meri wife", "3 लोग हैं, मैं और मेरी पत्नी",
    "तीन लोग, मैं और मेरी बहन", "teen log, main aur meri behen",
])
def test_a_total_and_a_list_that_disagree_give_nothing_so_the_agent_asks(text):
    assert extract_party(text) is None and extract_party(text, True) is None


@pytest.mark.parametrize("turns,party", [
    (["अच्छा, सुनिए, पुणे में खाने के लिए एक जगह चाहिए थी।", "कल, और शाम सात बजे", "बस दो लोग, मैं और मेरी बहन", "प्रिया देशमुख",
      "priya.deshmukh@example.com", "yes"], 2),
    (["Hello, Mumbai mein Italian khane ke liye table book karni hai, Thursday 17 December ko.", "Raat ke 10 baje",
      "Do log, main aur mere husband", "Pooja Shetty", "pooja.shetty@example.com", "yes"], 2),
    (["table in Delhi tomorrow at 8 pm", "two people, me and my sister", "Asha Rao", "asha@example.com", "yes"], 2),
    (["table in Delhi tomorrow at 8 pm", "me and 3 friends", "Asha Rao", "asha@example.com", "yes"], 4),
    (["table in Delhi tomorrow at 8 pm", "4 adults and 2 kids", "Asha Rao", "asha@example.com", "yes"], 6),
])
def test_conversation_two_people_me_and_a_relative_books_two(agent, store, turns, party):
    out = talk(agent, *turns)[-1]
    assert out["stage"] == "done", out
    assert party_booked(store) == party


@pytest.mark.parametrize("text", ["two people, me and my wife and a friend", "3 people, me and my wife"])
def test_a_party_that_does_not_add_up_is_asked_not_guessed(agent, store, text):
    talk(agent, "table in Delhi tomorrow at 8 pm")
    out = talk(agent, text)[-1]
    assert out["asking"] == "party_size" and not confirmed(store)


# ---------------------------------------------------------------- 2. "we're going to be five now" at the summary
@pytest.mark.parametrize("text,n", [
    ("Oh wait, we're going to be five now, can you change that?", 5), ("we're going to be 5", 5), ("we are going to be five", 5),
    ("we're gonna be six", 6), ("we gonna be 6", 6), ("we'll be 5", 5), ("we will be five", 5), ("we'd be 3", 3), ("5 of us now", 5),
    ("hum 5 log honge", 5), ("हम पांच लोग होंगे", 5), ("अब हम पांच लोग होंगे", 5), ("हम अब पांच होंगे", 5), ("ab hum 5 honge", 5),
    ("hum ab paanch log honge", 5), ("ab hum paanch honge", 5), ("there will be six of us", 6),
])
def test_we_will_be_n_sets_the_party(text, n):
    assert extract_party(text) == n


@pytest.mark.parametrize("text", [
    "we'll be there at 8", "we're going to be late", "we'll be 5 minutes late", "we're going to be there by 8 pm",
    "we will be there tomorrow", "hum 8 baje aayenge", "हम 8 बजे आएंगे", "hum kal aayenge",
])
def test_we_will_be_without_a_head_count_is_not_a_party(text):
    assert extract_party(text) is None


CORRECTIONS_TO_FIVE = [
    ("en", EN, "Oh wait, we're going to be five now, can you change that?", "Okay, 5 guests."),
    ("en", EN, "we'll be 5", "Okay, 5 guests."),
    ("en", EN, "5 of us now", "Okay, 5 guests."),
    ("hi", HI, "अब हम पांच लोग होंगे", "ठीक है, 5 लोग।"),
    ("hi", HI, "हम पांच लोग होंगे", "ठीक है, 5 लोग।"),
    ("roman", ROMAN, "hum 5 log honge", "Okay, 5 guests."),
    ("roman", ROMAN, "ab hum paanch log honge", "Okay, 5 guests."),
    ("en", EN, "no, make it five people", "Okay, 5 guests."),
    ("hi", HI, "नहीं, पांच लोग कर दो", "ठीक है, 5 लोग।"),
    ("roman", ROMAN, "nahi, paanch log kar do", "Okay, 5 guests."),
]


@pytest.mark.parametrize("lang,opening,text,note", CORRECTIONS_TO_FIVE)
def test_a_party_correction_at_the_summary_says_what_changed_then_shows_a_new_summary(agent, store, lang, opening, text, note):
    at_summary(agent, opening)
    out = talk(agent, text)[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 5, out
    assert out["reply"].startswith(note + " "), out["reply"]  # said in the user's language, before the summary
    assert out["lang"] == SPOKEN[lang] and out["asking"] is None
    assert not confirmed(store)  # nothing is booked until the new summary gets a yes
    done = talk(agent, "yes")[-1]
    assert done["stage"] == "done" and party_booked(store) == 5


def test_a_yes_to_the_old_summary_before_the_correction_is_never_a_yes_to_the_new_one(agent, store):
    at_summary(agent, EN)
    out = talk(agent, "we're going to be five now, can you change that?")[-1]
    assert out["proposal"]["party_size"] == 5 and not confirmed(store)
    talk(agent, "yes, that's perfect")
    assert party_booked(store) == 5


def test_the_blind_test_conversation_en_010(agent, store):
    out = talk(agent, "Hi! Table for four at an Italian restaurant in Mumbai on Thursday the 24th at eight in the evening please. "
                      "Rhea Fernandes, rhea.fernandes@example.com.", "Rhea Fernandes",
               "Oh wait, we're going to be five now, can you change that?")[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 5 and out["reply"].startswith("Okay, 5 guests.")
    talk(agent, "Yes, that's perfect")
    assert party_booked(store) == 5


# ---------------------------------------------------------------- the change is said in the user's language
@pytest.mark.parametrize("lang,opening,text,note", [
    ("en", EN, "actually make it 8:30 pm", "Okay, 8:30 pm."), ("hi", HI, "नहीं, रात 8:30 बजे कर दो", "ठीक है, रात 8:30 बजे।"),
    ("roman", ROMAN, "nahi, raat 8:30 baje kar do", "Okay, 8:30 pm."),
    ("en", EN, "no, make it Friday", "Okay, Friday 18 December."), ("hi", HI, "नहीं, शुक्रवार को कर दो", "ठीक है, शुक्रवार 18 दिसंबर।"),
    ("en", EN, "change it to 6 people at 8 pm", "Okay, 8:00 pm, 6 guests."),
])
def test_what_changed_is_said_before_the_new_summary(agent, store, lang, opening, text, note):
    at_summary(agent, opening)
    out = talk(agent, text)[-1]
    assert out["stage"] == "awaiting_confirm" and out["reply"].startswith(note + " "), out["reply"]
    assert not confirmed(store)


def test_the_note_does_not_leak_into_later_turns(agent, store):
    at_summary(agent, EN)
    talk(agent, "we'll be 5")
    again = talk(agent, "hmm, what about the weather")[-1]  # not a yes, not a change: the agent asks again
    assert not again["reply"].startswith("Okay, 5 guests") and "Okay, 5 guests" not in again["reply"]
    assert not confirmed(store)


def test_a_plain_summary_has_no_note(agent):
    out = at_summary(agent, EN)
    assert out["reply"].startswith("Please confirm:")


def test_every_language_has_the_note_and_question_words():
    for lang in ("en", "hi"):
        assert {"ack", "n_guests", "n_guest", "chg_name", "chg_email", "ask_number_kind"} <= set(T[lang])
        assert ack_change(lang, {"party_size": 5}) and ack_change(lang, {}) == ""


# ---------------------------------------------------------------- 3. "no, make it five"
def grid(t):
    return t in SLOT_GRID


@pytest.mark.parametrize("text,reading", [
    ("no, make it five", ("ask", 5, "17:00")), ("make it six", ("ask", 6, "18:00")), ("no, make it 5", ("ask", 5, "17:00")),
    ("5", ("ask", 5, "17:00")), ("change it to 7", ("ask", 7, "19:00")), ("no 8", ("ask", 8, "20:00")),
    ("नहीं, पांच कर दो", ("ask", 5, "17:00")), ("पांच कर दो", ("ask", 5, "17:00")), ("nahi, paanch kar do", ("ask", 5, "17:00")),
    ("nahi, chhe kar do", ("ask", 6, "18:00")), ("no, make it twenty", ("ask", 20, "20:00")),
    ("no, make it 11", ("party", 11)), ("make it 3 pm please", ("time", "15:00")), ("no, make it 22", ("time", "22:00")),
    ("make it 21", ("time", "21:00")), ("no, make it 25", ("range", 25)), ("नहीं, ग्यारह कर दो", ("party", 11)),
    ("no, make it five people", ("party", 5)), ("nahi, paanch log kar do", ("party", 5)), ("नहीं, पांच लोग", ("party", 5)),
    ("no, make it 5 pm", ("time", "17:00")), ("nahi, 5 baje", ("time", "17:00")),
])
def test_what_a_bare_number_can_mean(text, reading):
    assert number_reading(text, grid) == reading


@pytest.mark.parametrize("text", ["yes", "no", "hello", "yes 5", "ok sounds good", "no thanks", "6 or 7", "haan kar do", "ek minute",
                                  "ek dum sahi", "नहीं", "हाँ"])
def test_other_replies_are_not_a_bare_number(text):
    assert number_reading(text, grid) is None


def test_a_number_that_the_restaurant_does_not_take_as_a_time_is_guests():
    closes_at_22 = lambda t: t in SLOT_GRID and t < "22:00"  # noqa: E731  (Marina Filter Coffee closes at 22:00)
    assert number_reading("no, make it ten", grid) == ("ask", 10, "22:00")
    assert number_reading("no, make it ten", closes_at_22) == ("party", 10)


@pytest.mark.parametrize("text,kind", [
    ("guests", "party"), ("the guests please", "party"), ("people", "party"), ("the first one", "party"), ("first", "party"),
    ("लोग", "party"), ("पहला", "party"), ("pehla wala", "party"), ("log", "party"),
    ("the time", "time"), ("time please", "time"), ("pm", "time"), ("the second", "time"), ("समय", "time"), ("doosra", "time"),
    ("baje", "time"), ("yes", None), ("both", None), ("hello", None), ("guests and time", None),
])
def test_the_answer_to_guests_or_time(text, kind):
    assert number_kind(text) == kind


ASK = {"en": "Do you mean 5 guests or 5:00 pm?", "hi": "आपका मतलब 5 लोग या शाम 5:00 बजे?", "roman": "Do you mean 5 guests or 5:00 pm?"}
SAID = {"en": "no, make it five", "hi": "नहीं, पांच कर दो", "roman": "nahi, paanch kar do"}
GUESTS = {"en": "guests", "hi": "लोग", "roman": "log"}
TIME = {"en": "the time", "hi": "समय", "roman": "time"}


@pytest.mark.parametrize("lang,opening", LANGS)
def test_no_make_it_five_asks_one_short_question_naming_both_readings(agent, store, lang, opening):
    at_summary(agent, opening)
    out = talk(agent, SAID[lang])[-1]
    assert out["reply"] == ASK[lang] and out["lang"] == SPOKEN[lang]
    assert out["stage"] == "collecting" and out["proposal"] is None  # the old summary is withdrawn
    assert not confirmed(store)


@pytest.mark.parametrize("lang,opening", LANGS)
def test_the_answer_guests_makes_five_guests_and_shows_a_new_summary(agent, store, lang, opening):
    at_summary(agent, opening)
    talk(agent, SAID[lang])
    out = talk(agent, GUESTS[lang])[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 5 and out["proposal"]["time"] == "19:00"
    assert not confirmed(store)
    talk(agent, "yes" if lang == "en" else "हाँ" if lang == "hi" else "haan")
    assert party_booked(store) == 5


@pytest.mark.parametrize("lang,opening", LANGS)
def test_the_answer_time_makes_five_oclock_and_keeps_four_guests(agent, store, lang, opening):
    at_summary(agent, opening)
    talk(agent, SAID[lang])
    out = talk(agent, TIME[lang])[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 4 and out["proposal"]["time"] == "17:00"
    assert not confirmed(store)
    talk(agent, "yes" if lang == "en" else "हाँ" if lang == "hi" else "haan")
    rows = confirmed(store)
    assert len(rows) == 1 and (rows[0]["party_size"], rows[0]["time"]) == (4, "17:00")


@pytest.mark.parametrize("answer,party,clock", [("5 guests", 5, "19:00"), ("5 pm", 4, "17:00"), ("5:00 pm", 4, "17:00"), ("5 people", 5, "19:00"),
                                                ("हम 5 लोग", 5, "19:00"), ("5 baje", 4, "17:00"), ("6 guests", 6, "19:00"), ("8 pm", 4, "20:00")])
def test_a_full_answer_to_the_question_is_read_as_usual(agent, store, answer, party, clock):
    at_summary(agent, EN)
    talk(agent, "no, make it five")
    out = talk(agent, answer)[-1]
    assert out["stage"] == "awaiting_confirm" and (out["proposal"]["party_size"], out["proposal"]["time"]) == (party, clock), out
    assert not confirmed(store)


@pytest.mark.parametrize("lang,opening,yes", [("en", EN, "yes"), ("en", EN, "Yes, that's perfect"), ("en", EN, "yes please book it"),
                                              ("hi", HI, "हाँ"), ("hi", HI, "हाँ, कर दो"), ("roman", ROMAN, "haan"),
                                              ("roman", ROMAN, "haan kar do"), ("roman", ROMAN, "ek dum sahi"), ("en", EN, "ok"),
                                              ("en", EN, "👍")])
def test_a_yes_while_the_question_is_open_books_nothing(agent, store, lang, opening, yes):
    at_summary(agent, opening)
    talk(agent, SAID[lang])
    out = talk(agent, yes)[-1]
    assert out["reply"] == ASK[lang] and out["stage"] == "collecting" and not out["booking"]
    assert not confirmed(store)  # the one safety rule: a yes to a question about something else is not a yes to a booking
    out = talk(agent, GUESTS[lang])[-1]  # and the question can still be answered afterwards
    assert out["proposal"]["party_size"] == 5 and not confirmed(store)


@pytest.mark.parametrize("lang,opening,no", [("en", EN, "no"), ("hi", HI, "नहीं"), ("roman", ROMAN, "nahi")])
def test_a_no_to_the_question_drops_the_proposal_and_books_nothing(agent, store, lang, opening, no):
    at_summary(agent, opening)
    talk(agent, SAID[lang])
    out = talk(agent, no)[-1]
    assert out["reply"] == T[SPOKEN[lang]]["declined"] and out["stage"] == "collecting" and out["proposal"] is None
    assert not confirmed(store)


def test_changing_the_number_again_while_the_question_is_open_asks_again(agent, store):
    at_summary(agent, EN)
    talk(agent, "no, make it five")
    out = talk(agent, "no, make it six")[-1]
    assert out["reply"] == "Do you mean 6 guests or 6:00 pm?"
    out = talk(agent, "guests")[-1]
    assert out["proposal"]["party_size"] == 6 and not confirmed(store)


def test_leaving_while_the_question_is_open_ends_it(agent, store):
    at_summary(agent, EN)
    talk(agent, "no, make it five")
    out = talk(agent, "never mind, start over")[-1]
    assert "Do you mean" not in out["reply"] and not confirmed(store)
    again = talk(agent, "what")[-1]  # the question is gone: it does not come back
    assert "Do you mean" not in again["reply"]


@pytest.mark.parametrize("text", ["no, make it 11", "make it eleven", "no, make it five people", "nahi, 11 kar do", "नहीं, ग्यारह कर दो"])
def test_a_number_that_is_only_guests_changes_the_guests_at_once(agent, store, text):
    at_summary(agent, EN)
    out = talk(agent, text)[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] in (5, 11) and out["reply"].startswith(("Okay, 5", "Okay, 11", "ठीक"))
    assert not confirmed(store)


def test_a_number_that_is_only_a_time_changes_the_time_at_once(agent, store):
    at_summary(agent, EN)
    out = talk(agent, "no, make it 21")[-1]
    assert out["proposal"]["time"] == "21:00" and out["proposal"]["party_size"] == 4 and out["reply"].startswith("Okay, 9:00 pm.")
    assert not confirmed(store)


def test_a_number_the_restaurant_cannot_take_as_a_time_is_guests(agent, store):
    talk(agent, "book a table for 4 tomorrow at 7 pm in Chennai", "Rahul Mehta", "rahul@example.com")  # Marina Filter Coffee closes at 22:00
    out = talk(agent, "no, make it ten")[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 10 and out["proposal"]["time"] == "19:00"
    assert not confirmed(store)


@pytest.mark.parametrize("text", ["no, make it 25", "make it thirty"])
def test_too_many_guests_is_said_and_nothing_is_booked(agent, store, text):
    at_summary(agent, EN)
    out = talk(agent, text)[-1]
    assert out["reply"] == T["en"]["again_party_size"] and out["asking"] == "party_size" and not confirmed(store)
    assert talk(agent, "yes")[-1]["stage"] != "done" and not confirmed(store)


@pytest.mark.parametrize("lang,opening,no", [("en", EN, "no"), ("en", EN, "no thanks"), ("en", EN, "nope"), ("hi", HI, "नहीं"),
                                             ("hi", HI, "नहीं चाहिए"), ("roman", ROMAN, "nahi"), ("roman", ROMAN, "nahi rehne do")])
def test_a_plain_no_is_still_a_decline(agent, store, lang, opening, no):
    at_summary(agent, opening)
    out = talk(agent, no)[-1]
    assert out["reply"] == T[SPOKEN[lang]]["declined"] and out["proposal"] is None and not confirmed(store)


@pytest.mark.parametrize("text", ["no, 8 pm instead", "no, make it tomorrow at 8 pm", "nahi, 8 baje kar do", "नहीं, रात 8 बजे"])
def test_a_leading_no_with_a_change_is_a_change_not_a_decline(agent, store, text):
    at_summary(agent, EN)
    out = talk(agent, text)[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["time"] == "20:00" and not confirmed(store)


def test_the_same_number_is_not_a_change(agent, store):
    at_summary(agent, EN)
    out = talk(agent, "no, make it 4 people")[-1]  # already 4: say so, show nothing new, book nothing
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 4 and "yes to confirm" in out["reply"]
    assert not confirmed(store)


def test_a_bare_number_in_a_web_edit_is_not_read_at_all(agent):
    at_summary(agent, EN)
    out = agent.chat("p1", "", updates={"party_size": 6})  # an edit made in the form is taken as it is, with no note and no question
    assert out["proposal"]["party_size"] == 6 and out["reply"].startswith("Please confirm:")


def test_the_five_blind_summary_corrections_never_book_before_the_new_summary_is_confirmed(agent, store):
    out = talk(agent, "Table for four at an Italian restaurant in Mumbai on Thursday the 24th at eight in the evening please. "
                      "Rhea Fernandes, rhea.fernandes@example.com.", "Rhea Fernandes", "no, make it five")[-1]
    assert out["reply"] == "Do you mean 5 guests or 5:00 pm?" and not confirmed(store)
    out = talk(agent, "guests")[-1]
    assert out["proposal"]["party_size"] == 5 and out["reply"].startswith("Okay, 5 guests. Please confirm:") and not confirmed(store)
    talk(agent, "yes")
    assert party_booked(store) == 5


@pytest.mark.parametrize("lang,opening,text", [
    ("en", EN, "give me a couple minutes"), ("en", EN, "a couple more things"), ("en", EN, "just a couple of minutes please"),
    ("en", EN, "make it a couple"), ("hi", HI, "थोड़ा रुकिए, दो मिनट"), ("hi", HI, "एक मिनट रुको"), ("hi", HI, "दोनों"),
    ("roman", ROMAN, "do minute ruko"), ("roman", ROMAN, "ek minute"), ("roman", ROMAN, "hmm, dono"),
])
def test_words_that_only_look_like_a_number_are_not_a_correction(agent, store, lang, opening, text):
    at_summary(agent, opening)
    out = talk(agent, text)[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 4 and out["proposal"]["time"] == "19:00", out
    assert not out["reply"].startswith(("Okay", "ठीक है")) and "Do you mean" not in out["reply"]  # not a guess
    assert not confirmed(store)


# the web app runs the agent in this mode: the user chooses the restaurant, and the offered list is gone by the summary
@pytest.fixture
def choosing_agent(tools, gate):
    from backend.agent.graph import BookingAgent
    return BookingAgent(tools, RuleExtractor(today), gate, today, choose_restaurant=True)


CHOOSE_OPENING = ["book a table for 4 tomorrow at 7 pm in Indore", "the second one", "Rahul Mehta", "rahul@example.com"]


@pytest.mark.parametrize("answer,party,clock", [("the first one", 5, "19:00"), ("guests", 5, "19:00"), ("the second one", 4, "17:00"),
                                                ("the time", 4, "17:00"), ("pehla wala", 5, "19:00"), ("5 pm", 4, "17:00")])
def test_no_make_it_five_when_the_user_chooses_the_restaurant(choosing_agent, store, answer, party, clock):
    out = talk(choosing_agent, *CHOOSE_OPENING)[-1]
    assert out["proposal"]["restaurant"] == "Sarafa Nights" and out["proposal"]["party_size"] == 4
    out = talk(choosing_agent, "no, make it five")[-1]
    assert out["reply"] == "Do you mean 5 guests or 5:00 pm?" and not confirmed(store)
    assert talk(choosing_agent, "yes")[-1]["reply"] == "Do you mean 5 guests or 5:00 pm?" and not confirmed(store)
    out = talk(choosing_agent, answer)[-1]
    p = out["proposal"]
    assert (p["restaurant"], p["party_size"], p["time"]) == ("Sarafa Nights", party, clock)  # the answer never changes the restaurant
    assert out["stage"] == "awaiting_confirm" and not confirmed(store)
    talk(choosing_agent, "yes")
    rows = confirmed(store)
    assert [(b["restaurant_id"], b["party_size"], b["time"]) for b in rows] == [("r002", party, clock)]


@pytest.mark.parametrize("text", ["we'll be 5", "Oh wait, we're going to be five now, can you change that?", "no, make it five people"])
def test_a_party_correction_when_the_user_chooses_the_restaurant(choosing_agent, store, text):
    talk(choosing_agent, *CHOOSE_OPENING)
    out = talk(choosing_agent, text)[-1]
    assert out["proposal"]["restaurant"] == "Sarafa Nights" and out["proposal"]["party_size"] == 5
    assert out["reply"].startswith("Okay, 5 guests. Please confirm:") and not confirmed(store)
    talk(choosing_agent, "yes")
    assert party_booked(store) == 5


# ---------------------------------------------------------------- 4. cuisines in Devanagari
STREET_FOOD = ["स्ट्रीट फ़ूड", "स्ट्रीट फूड", "स्ट्रीट फुड", "स्ट्रीट फ़ुड", "स्ट्रीट-फूड", "स्ट्रीटफूड", "स्ट्रीट फूड्स", "स्ट्रीट फ़ूड वाली जगह",
               "स्ट्रीट\u200d फ़ूड", "street food wala", "Street Food", "street-food", "स्ट्रीट फ़ूड"]


@pytest.mark.parametrize("text", STREET_FOOD)
def test_street_food_in_every_spelling(text):
    assert extract_cuisine(text) == "street food"
    assert RuleExtractor(today).extract(f"इंदौर में {text} चाहिए").cuisine == "street food"


@pytest.mark.parametrize("text,cuisine", [
    ("नॉर्थ इंडियन", "north indian"), ("नार्थ इंडियन", "north indian"), ("नॉर्थ इण्डियन", "north indian"), ("नॉर्थ इन्डियन", "north indian"),
    ("उत्तर भारतीय खाना", "north indian"), ("साउथ इंडियन", "south indian"), ("साउथ इन्डियन", "south indian"), ("दक्षिण भारतीय", "south indian"),
    ("चाइनीज़", "chinese"), ("चाइनीज", "chinese"), ("चायनीज़ खाना", "chinese"), ("चाईनीज़", "chinese"), ("चाइनीज़ों वाली जगह", "chinese"),
    ("इटैलियन", "italian"), ("इटालियन", "italian"), ("इटेलियन खाना", "italian"), ("कॉन्टिनेंटल", "continental"), ("कॉन्टिनेन्टल", "continental"),
    ("कांटिनेंटल", "continental"), ("सीफ़ूड", "seafood"), ("सीफूड", "seafood"), ("सी फूड", "seafood"), ("सी-फ़ूड", "seafood"),
    ("राजस्थानी", "rajasthani"), ("हैदराबादी", "hyderabadi"), ("हैदराबादी बिरयानी", "hyderabadi"), ("मल्टी क्यूज़ीन", "multi-cuisine"),
    ("मल्टी-कुज़ीन", "multi-cuisine"), ("मल्टी कुजीन", "multi-cuisine"), ("पिज़्ज़ा", "pizza"), ("सुशी", "sushi"), ("थाई खाना", "thai"),
])
def test_every_seed_cuisine_written_in_devanagari(text, cuisine):
    assert extract_cuisine(text) == cuisine


def test_the_table_covers_every_cuisine_of_the_seed():
    spoken = {"north indian": "नॉर्थ इंडियन", "south indian": "साउथ इंडियन", "street food": "स्ट्रीट फ़ूड", "chinese": "चाइनीज़",
              "seafood": "सीफ़ूड", "italian": "इटैलियन", "continental": "कॉन्टिनेंटल", "multi-cuisine": "मल्टी क्यूज़ीन",
              "rajasthani": "राजस्थानी", "hyderabadi": "हैदराबादी"}
    assert set(spoken) == set(CUISINES)
    assert all(extract_cuisine(v) == k for k, v in spoken.items())


@pytest.mark.parametrize("text", ["सुशीला", "सुशीला शर्मा", "नमस्ते", "स्ट्रीट", "फूड", "फ़ूड", "खाना", "बुक करो", "जी हाँ", "थाईलैंड", "राहुल", "स्ट्रीट लाइट",
                                  "street", "food", "wala", "sushila@example.com"])
def test_words_that_are_not_a_cuisine_are_not_one(text):
    assert extract_cuisine(text) is None


@pytest.mark.parametrize("opening,restaurant", [
    ("हेलो, इंदौर में स्ट्रीट फ़ूड वाली कोई जगह है? शनिवार छब्बीस तारीख को शाम सात बजे के लिए तीन लोगों की टेबल चाहिए। नाम राहुल तिवारी, ईमेल rahul.tiwari@example.com।",
     "Sarafa Nights"),
    ("Indore mein street food wala table chahiye, shanivar 26 tarikh shaam 7 baje 3 log. Naam Rahul Tiwari, email rahul.tiwari@example.com", "Sarafa Nights"),
    ("a table for 3 at a street food place in Indore on 26 december at 7 pm, my name is Rahul Tiwari, rahul.tiwari@example.com", "Sarafa Nights"),
    ("मुंबई में सीफ़ूड के लिए 2 लोगों की टेबल कल रात 8 बजे, नाम राहुल तिवारी, ईमेल rahul.tiwari@example.com", "Marine Drive Grill"),
])
def test_the_cuisine_decides_the_restaurant(agent, store, opening, restaurant):
    out = talk(agent, opening)[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["restaurant"] == restaurant, out
    talk(agent, "yes")
    assert len(confirmed(store)) == 1


def test_the_blind_test_conversation_hi_011(agent, store):
    out = talk(agent, "हेलो, इंदौर में स्ट्रीट फ़ूड वाली कोई जगह है? शनिवार छब्बीस तारीख को शाम सात बजे के लिए तीन लोगों की टेबल चाहिए। "
                      "नाम राहुल तिवारी, ईमेल rahul.tiwari@example.com।",
               "एक मिनट, हम तीन नहीं, चार लोग हैं")[-1]
    assert out["proposal"]["restaurant"] == "Sarafa Nights" and out["proposal"]["party_size"] == 4
    assert out["reply"].startswith("ठीक है, 4 लोग।")
    talk(agent, "हाँ, अब सही है")
    row = confirmed(store)[0]
    assert (row["restaurant_id"], row["party_size"]) == ("r002", 4)


# ---------------------------------------------------------------- 5. the hybrid extractor: the rules' city wins
def hybrid(model_json, fill_date=True):
    class Fake:
        def generate(self, today_, asking, text):
            return json.dumps(model_json)
    lora_extractor._MODEL = Fake()
    return HybridExtractor(lambda: date(2026, 12, 14), fill_date=fill_date)


@pytest.mark.parametrize("text,city", [
    ("Hi there, I'd like to book a table in Bombay for five", "mumbai"), ("table in bombay tomorrow", "mumbai"),
    ("मुझे बॉम्बे में टेबल चाहिए", "mumbai"), ("Bombay mein table chahiye", "mumbai"), ("Mumbai mein table chahiye", "mumbai"),
    ("table in Bengaluru please", "bangalore"), ("दिल्ली में टेबल", "delhi"), ("Poona mein dinner", "pune"),
])
def test_the_rules_city_beats_the_models_city(text, city):
    ex = hybrid({"intent": "book", "slots": {"city": "bangalore" if city != "bangalore" else "chennai"}})
    assert ex.extract(text, None).city == city
    assert ex.stats["disagreements"][0]["field"] == "city" and ex.stats["disagreements"][0]["rules"] == city


def test_an_agreeing_model_is_not_a_disagreement():
    ex = hybrid({"intent": "book", "slots": {"city": "mumbai"}})
    assert ex.extract("table in Bombay", None).city == "mumbai" and ex.stats["disagreements"] == []


@pytest.mark.usefixtures("no_shortcut")
@pytest.mark.parametrize("text", ["yes", "haan", "नहीं", "tomorrow at 8 pm for 4", "Rahul Sharma", "table in sahil.bombay@example.com", "bombay@example.com"])
def test_a_model_city_that_is_not_in_the_text_is_used_but_marked_unverified_and_counted(text):
    # changed 2026-12-21 (modes): it used to be dropped; now the agent reads it back before booking (backend/llm/merge.py)
    ex = hybrid({"intent": "answer_slot", "slots": {"city": "bangalore"}})
    s = ex.extract(text, None)
    assert s.city == "bangalore" and s.unverified == ["city"]
    assert ex.stats["unverified"]["city"] == 1


@pytest.mark.usefixtures("no_shortcut")  # "not in Mumbai" is a short no: the shortcut would skip the model, and this is about the merge
@pytest.mark.parametrize("text,model", [
    ("Delhi or Mumbai", "delhi"), ("Delhi ya Mumbai", "mumbai"), ("दिल्ली या मुंबई", "delhi"), ("not in Mumbai", "mumbai"),
    ("Mumbai nahi, Delhi", "mumbai"), ("मुंबई नहीं", "mumbai"), ("Bombay or Pune", "pune"),
])
def test_when_the_rules_found_no_city_on_purpose_the_model_city_is_only_a_marked_guess(text, model):
    # changed 2026-12-21: the model used to be barred from picking one; now a pick is used but marked unverified, so the agent
    # reads it back ("in Delhi") and the user can say no. Where the rules did find a city ("Mumbai nahi, Delhi") they still win.
    base = RuleExtractor(today).extract(text)
    ex = hybrid({"intent": "answer_slot", "slots": {"city": model}})
    s = ex.extract(text, None)
    if base.city is not None:
        assert s.city == base.city and s.unverified == []
    else:
        assert s.city == model and s.unverified == ["city"]


@pytest.mark.parametrize("text,city,ok", [
    ("Bombay", "mumbai", True), ("mumbai", "mumbai", True), ("बॉम्बे", "mumbai", True), ("Bengaluru", "bangalore", True), ("बेंगलुरु", "bangalore", True),
    ("Poona", "pune", True), ("Bombay", "bangalore", False), ("Delhi or Mumbai", "delhi", False), ("not Mumbai", "mumbai", False),
    ("Mumbai nahi", "mumbai", False), ("yes", "mumbai", False), ("bombay@example.com", "mumbai", False), ("Delhi and Mumbai", "mumbai", False),
])
def test_city_in_text(text, city, ok):
    assert city_in_text(text, city) is ok and grounded("city", city, text) is ok


@pytest.mark.parametrize("text,cuisine,model,ok", [
    ("स्ट्रीट फ़ूड", "street food", "street food", True), ("north indian", "north indian", "north indian", True),
    ("साउथ इंडियन", "south indian", "south indian", True), ("स्ट्रीट फ़ूड", "street food", "chinese", False), ("hello", None, "chinese", False),
])
def test_cuisine_in_text(text, cuisine, model, ok):
    assert cuisine_in_text(text, model) is ok and grounded("cuisine", model, text) is ok


def test_the_rules_cuisine_beats_the_models_cuisine_and_an_unsupported_one_is_unverified():
    ex = hybrid({"intent": "book", "slots": {"cuisine": "north indian"}})
    assert ex.extract("स्ट्रीट फ़ूड वाली जगह", None).cuisine == "street food"
    assert ex.stats["disagreements"][0] == {"field": "cuisine", "rules": "street food", "model": "north indian", "text": "स्ट्रीट फ़ूड वाली जगह"}
    later = ex.extract("kal 8 baje", None)  # changed 2026-12-21: an unsupported cuisine is used, marked unverified (was: dropped)
    assert later.cuisine == "north indian" and later.unverified == ["cuisine"] and ex.stats["unverified"] == {"cuisine": 1}


def test_a_model_name_that_is_not_in_the_text_is_used_but_marked_unverified():
    ex = hybrid({"intent": "answer_slot", "slots": {"customer_name": "John Smith"}})
    s = ex.extract("Bombay", None)  # changed 2026-12-21 (was: dropped); the agent reads the name back before booking
    assert s.customer_name == "John Smith" and s.unverified == ["customer_name"] and ex.stats["unverified"] == {"customer_name": 1}


def test_a_bombay_booking_through_the_agent_with_a_model_that_says_bangalore(tools, gate, store):
    from backend.agent.graph import BookingAgent
    ex = hybrid({"intent": "book", "slots": {"city": "bangalore"}})
    agent = BookingAgent(tools, ex, gate, today)
    out = talk(agent, "Hi there, I'd like to book a table in Bombay for five, this Friday at half past eight in the evening. "
                      "The name's Meghna Kulkarni, and for the email it's meghna dot kulkarni at example dot com.")[-1]
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["city"] == "mumbai"
    talk(agent, "yes")
    assert [b["restaurant_id"] for b in confirmed(store)] == ["r004"]


# ---------------------------------------------------------------- the eval's own check: the same things through the rules
def test_extract_time_is_unchanged_by_the_new_party_patterns():
    assert extract_time("we're going to be five at 8 pm") == "20:00" and extract_party("we're going to be five at 8 pm") == 5
