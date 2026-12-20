"""The confirm gate: no booking without an explicit confirm turn from the user."""
import pytest

from backend.agent.confirm import ConfirmationGate, classify
from tests.conftest import run_to_proposal


@pytest.mark.parametrize("text", [
    "yes", "Yes please", "yeah", "ok", "okay sure", "confirm", "yes, confirm it", "yes please book it",
    "haan", "Haan, confirm kar do.", "haan theek hai", "ji haan", "bilkul", "हाँ", "हां कर दो", "जी हाँ", "ठीक है",
])
def test_classify_yes(text):
    assert classify(text) == "yes"


@pytest.mark.parametrize("text", ["no", "nope", "nahi", "नहीं", "cancel", "no thanks", "nahi nahi", "mat karo"])
def test_classify_no(text):
    assert classify(text) == "no"


@pytest.mark.parametrize("text", [
    "", "maybe", "hmm", "what time was that", "kya", "tell me about the weather",
    "Haan haan, theek hai... par ek minute, time badal do.",  # looks like a yes but asks for a change
    "yes but make it 8", "yes no", "okay wait", "haan lekin 4 log", "sure, actually change the date",
    "yes I want to book for friends too",  # extra content: not a clean confirm
])
def test_classify_unclear_never_yes(text):
    assert classify(text) in ("unclear", "no")
    assert classify(text) != "yes"


def test_gate_confirm_requires_a_shown_proposal():
    g = ConfirmationGate()
    with pytest.raises(ValueError):
        g.confirm("never_shown")


def test_gate_verifies_exact_proposal():
    g = ConfirmationGate()
    g.register("p1")
    cid = g.confirm("p1")
    assert g.verify(cid, "p1") and not g.verify(cid, "p2") and not g.verify("conf_fake", "p1")


def test_agent_shows_summary_and_does_not_book_yet(agent, store):
    out = run_to_proposal(agent)
    assert out["stage"] == "awaiting_confirm" and "confirm" in out["reply"].lower()
    assert store.count_confirmed() == 0


def test_agent_books_only_after_a_clear_yes(agent, store):
    run_to_proposal(agent)
    out = agent.chat("s1", "yes")
    assert out["stage"] == "done" and out["booking"]["status"] == "confirmed" and store.count_confirmed() == 1
    assert ("book", True, None) in out["tool_log"]


@pytest.mark.parametrize("reply", ["maybe", "hmm", "what about the weather", "Haan haan, theek hai par ek minute, time badal do"])
def test_ambiguous_reply_never_books(agent, store, reply):
    run_to_proposal(agent)
    out = agent.chat("s1", reply)
    assert store.count_confirmed() == 0 and out["stage"] in ("awaiting_confirm", "collecting")
    assert not any(t[0] == "book" for t in out["tool_log"])


def test_no_declines(agent, store):
    run_to_proposal(agent)
    out = agent.chat("s1", "no")
    assert store.count_confirmed() == 0 and out["stage"] == "collecting"


def test_yes_before_any_proposal_books_nothing(agent, store):
    out = agent.chat("s2", "yes")
    assert store.count_confirmed() == 0 and out["booking"] is None


def test_all_slots_in_one_message_still_waits_for_confirm(agent, store):
    out = agent.chat("s3", "Book Indore tomorrow 7 pm for 2, my name is Rahul, rahul@example.com")
    assert out["stage"] == "awaiting_confirm" and store.count_confirmed() == 0


def test_changing_a_detail_voids_the_old_confirmation(agent, store):
    run_to_proposal(agent)
    out = agent.chat("s1", "make it 8 pm")  # change, not yes
    assert out["stage"] == "awaiting_confirm" and out["slots"]["time"] == "20:00" and store.count_confirmed() == 0
    out = agent.chat("s1", "yes")
    assert out["booking"]["time"] == "20:00" and store.count_confirmed() == 1


def test_party_size_change_in_roman_hindi_is_understood_and_answered_in_english(agent, store):
    agent.chat("h1", "kal shaam 7 baje 6 log ke liye table Indore mein")
    agent.chat("h1", "mera naam Rahul")
    out = agent.chat("h1", "rahul@example.com")
    assert "6" in out["reply"] and out["lang"] == "en"
    out = agent.chat("h1", "arre nahi, 6 nahi 8 log")
    assert out["stage"] == "awaiting_confirm" and "8" in out["reply"] and store.count_confirmed() == 0
    out = agent.chat("h1", "haan, confirm kar do")
    assert out["booking"]["party_size"] == 8


def test_hindi_flow_in_devanagari(agent, store):
    agent.chat("d1", "कल शाम 7 बजे इंदौर में 2 लोगों के लिए")
    agent.chat("d1", "राहुल")
    out = agent.chat("d1", "rahul@example.com")
    assert out["stage"] == "awaiting_confirm"
    assert agent.chat("d1", "हाँ")["booking"] is not None


def test_confirm_word_with_no_proposal_books_nothing(agent, store):
    out = agent.chat("s9", "confirm")
    assert out["booking"] is None and store.count_confirmed() == 0
