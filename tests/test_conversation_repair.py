"""Whole conversations that used to get stuck or save a wrong name. Today is Monday 2026-12-14."""
import json

import pytest

from backend.agent.nlu import RuleExtractor
from backend.llm.groq_extractor import GroqExtractor
from tests.conftest import today


def talk(agent, *turns, sid="r1"):
    return [agent.chat(sid, t) for t in turns]


def booked(store):
    rows = [b for b in store.list_bookings() if b["status"] == "confirmed"]
    assert len(rows) == 1, rows
    return {k: rows[0][k] for k in ("date", "time", "party_size", "customer_name", "email")}


@pytest.mark.parametrize("turns,expected", [
    (["Hey, could you get us a table in Pune this Saturday around half past seven? There'll be five of us", "Priya Nair",
      "priya.nair at gmail dot com", "yes, sounds good"], ("2026-12-19", "19:30", 5, "Priya Nair", "priya.nair@gmail.com")),
    (["book a table in Mumbai for 2 tomorrow at 8 pm", "it's Rahul Mehta", "rahul@example.com", "actually make it 9 pm and 3 people", "yes"],
     ("2026-12-15", "21:00", 3, "Rahul Mehta", "rahul@example.com")),
    (["bhai Mumbai mein parso raat 9 baje 6 log ke liye table book kar do", "Karan Singh naam hai", "karan at the rate gmail dot com", "haan kar do"],
     ("2026-12-16", "21:00", 6, "Karan Singh", "karan@gmail.com")),
    (["dinner for two in Pune on New Year's Eve at 8", "Sam Roy", "sam@example.com", "yes please"],
     ("2026-12-31", "20:00", 2, "Sam Roy", "sam@example.com")),
])
def test_chats_that_used_to_get_stuck(agent, store, turns, expected):
    out = talk(agent, *turns)[-1]
    assert out["stage"] == "done", out
    assert tuple(booked(store).values()) == expected


@pytest.mark.parametrize("not_a_name", ["yes", "haan kar do", "ok", "what?", "actually make it 9 pm and 3 people"])
def test_a_reply_that_is_not_a_name_is_never_saved_as_one(agent, not_a_name):
    out = talk(agent, "table for 2 in Pune tomorrow at 8 pm", not_a_name)[-1]
    assert out["asking"] == "customer_name" and out["stage"] == "collecting"


def test_next_friday_asks_which_one(agent, store):
    out = talk(agent, "table for 3 in Delhi next Friday at 7:30 pm")[-1]
    assert out["asking"] == "date" and "Friday 18 December" in out["reply"] and "Friday 25 December" in out["reply"]
    out = talk(agent, "the second one", "Meera Rao", "meera@example.com")[-1]
    assert out["stage"] == "awaiting_confirm" and "Friday 25 December" in out["reply"]
    assert store.count_confirmed() == 0


def test_changing_to_next_friday_at_confirmation_asks_and_does_not_book(agent, store):
    talk(agent, "table for 3 in Delhi tomorrow at 7:30 pm", "Meera Rao", "meera@example.com")
    out = talk(agent, "yes but next Friday")[-1]
    assert out["asking"] == "date" and store.count_confirmed() == 0
    out = talk(agent, "the 18th")[-1]
    assert out["stage"] == "awaiting_confirm" and "Friday 18 December" in out["reply"]


@pytest.mark.parametrize("opening", ["table for 2 in Pune tomorrow", "Pune mein kal 2 log ke liye table chahiye", "पुणे में कल 2 लोगों के लिए टेबल"])
def test_a_question_is_rephrased_not_repeated(agent, opening):
    outs = talk(agent, opening, "hmm", "hmm", "hmm")
    assert [o["asking"] for o in outs] == ["time"] * 4
    first, again, _, typing = [o["reply"] for o in outs]
    assert len({first, again, typing}) == 3


def test_an_unserved_city_lists_the_cities(agent):
    out = talk(agent, "book a table", "Surat")[-1]
    assert out["asking"] == "city" and "Pune" in out["reply"] and "Indore" in out["reply"]


def test_summary_shows_the_weekday_and_the_email(agent):
    out = talk(agent, "table for 2 in Pune tomorrow at 8 pm", "Sam Roy", "sam@example.com")[-1]
    assert "Tuesday 15 December" in out["reply"] and "sam@example.com" in out["reply"]


class FakeLLM(GroqExtractor):
    def __init__(self, answer):
        super().__init__(today, client=object())
        self.answer = answer

    def _complete(self, system, user):
        return json.dumps(self.answer)


def test_llm_extractor_cannot_save_a_yes_as_a_name_or_guess_an_ambiguous_date():
    s = FakeLLM({"customer_name": "Haan Kar Do", "date": "2026-12-18"}).extract("next Friday", "date")
    assert s.customer_name is None and s.date is None and s.date_options == ["2026-12-18", "2026-12-25"]


def test_digits_in_an_email_are_not_booking_details():
    s = RuleExtractor(today).extract("priya7@example.com", "time")
    assert s.email == "priya7@example.com" and s.time is None and s.party_size is None
