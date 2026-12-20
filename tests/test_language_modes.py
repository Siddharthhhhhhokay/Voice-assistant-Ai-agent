"""The agent answers in English or Hindi only (decision 2026-12-21: Hinglish removed as a mode).

Roman letters are English, Devanagari is Hindi, and a short reply keeps the conversation's language. The rules still
understand Hindi words in Roman letters ("kal", "baje", "log"); only the reply language changed.
"""
import re

import pytest

from backend.agent.nlu import detect_language, keep_language
from backend.agent.prompts import templates
from tests.conftest import today  # noqa: F401  (fixtures come from conftest)

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
ROMAN_HINDI_REPLY_WORDS = re.compile(r"\b(baje|aapka|kya|kijiye|theek hai|mein|karni|bataiye|samajh nahi)\b", re.I)


def test_the_reply_templates_are_english_and_hindi_only():
    assert set(templates.T) == {"en", "hi"}
    assert set(templates._DAYS) == {"en", "hi"} and set(templates._MONTHS) == {"en", "hi"}
    assert set(templates.T["en"]) == set(templates.T["hi"])  # every sentence exists in both


@pytest.mark.parametrize("lang", ["hinglish", "fr", "", "hi-Latn"])
def test_an_unknown_language_is_said_in_english(lang):
    assert templates.say(lang, "again_party_size") == templates.say("en", "again_party_size")
    assert templates.spoken_time(lang, "20:00") == "8:00 pm"


@pytest.mark.parametrize("text", [
    "kal raat 8 baje 4 log ke liye table chahiye", "mera naam Rahul hai", "haan", "nahi, paanch log kar do", "kal shaam 7 baje Indore mein 4 log",
])
def test_a_roman_hindi_message_gets_an_english_reply(agent, text):
    out = agent.chat("r1", text)
    assert out["lang"] == "en"
    assert not DEVANAGARI.search(out["reply"]) and not ROMAN_HINDI_REPLY_WORDS.search(out["reply"]), out["reply"]


def test_a_roman_hindi_booking_is_understood_and_confirmed_in_english(agent, store):
    out = agent.chat("r2", "kal shaam 7 baje Indore mein 4 log ke liye table book karni hai")
    assert out["lang"] == "en" and out["slots"]["party_size"] == 4 and out["slots"]["time"] == "19:00" and out["slots"]["city"] == "indore"
    agent.chat("r2", "Rahul Mehta")
    out = agent.chat("r2", "rahul@example.com")
    assert out["stage"] == "awaiting_confirm" and out["reply"].startswith("Please confirm:") and out["lang"] == "en"
    out = agent.chat("r2", "haan")
    assert out["booking"] and out["lang"] == "en" and not DEVANAGARI.search(out["reply"])


@pytest.mark.parametrize("text", ["कल शाम 7 बजे इंदौर में 4 लोग", "टेबल बुक करनी है", "नमस्ते", "हाँ"])
def test_a_devanagari_message_gets_a_hindi_reply(agent, text):
    out = agent.chat("d1", text)
    assert out["lang"] == "hi" and DEVANAGARI.search(out["reply"]), out["reply"]


def test_a_hindi_booking_stays_hindi_through_short_replies(agent, store):
    out = agent.chat("d2", "कल शाम 7 बजे इंदौर में 4 लोगों के लिए टेबल बुक करनी है")
    assert out["lang"] == "hi"
    for short in ("Rahul Mehta", "rahul@example.com"):  # Roman letters: nothing here says "switch"
        out = agent.chat("d2", short)
        assert out["lang"] == "hi", (short, out["reply"])
    assert out["stage"] == "awaiting_confirm" and DEVANAGARI.search(out["reply"])
    out = agent.chat("d2", "yes")
    assert out["lang"] == "hi" and out["booking"] and DEVANAGARI.search(out["reply"])


def test_an_english_booking_stays_english_through_short_replies(agent):
    out = agent.chat("e1", "book a table for 4 tomorrow at 7 pm in Indore")
    for short in ("Rahul Mehta", "rahul@example.com", "yes"):
        out = agent.chat("e1", short)
        assert out["lang"] == "en" and not DEVANAGARI.search(out["reply"])


def test_a_chat_can_switch_to_hindi_and_back_when_the_user_clearly_does():
    assert keep_language("book a table for two please", None) == "en"
    assert keep_language("टेबल बुक करनी है", "en") == "hi"
    assert keep_language("I would like to book a table please", "hi") == "en"
    assert keep_language("yes", "hi") == "hi" and keep_language("yes", "en") == "en"


@pytest.mark.parametrize("text", ["kal", "baje", "haan", "kal raat 8 baje 4 logon ke liye", "mera naam Rahul hai", "", "hello"])
def test_roman_letters_are_never_detected_as_anything_but_english(text):
    assert detect_language(text) == "en"


def test_phone_mode_still_fixes_the_language_per_call(tools, gate):
    from backend.agent.graph import BookingAgent
    from backend.agent.nlu import RuleExtractor

    calls = BookingAgent(tools, RuleExtractor(today), gate, today, choose_restaurant=True, phone=True)
    out = calls.chat("c1", "book a table for 4 tomorrow at 7 pm in Indore", phone="+919800000001", lang="hi")
    assert out["lang"] == "hi" and DEVANAGARI.search(out["reply"])  # English words, but the caller chose Hindi
    out = calls.chat("c2", "कल शाम 7 बजे इंदौर में 4 लोग", phone="+919800000002", lang="en")
    assert out["lang"] == "en" and not DEVANAGARI.search(out["reply"])  # Devanagari words, but the caller chose English
