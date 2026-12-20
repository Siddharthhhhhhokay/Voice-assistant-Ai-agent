import json
from datetime import date

import pytest

from backend.llm import lora_extractor
from backend.llm.lora_extractor import HybridExtractor


@pytest.fixture
def no_shortcut(monkeypatch):
    """These tests are about the grounding check, so the model must be asked even where the shortcut would skip it.
    The shortcut itself is tested in tests/test_model_shortcut.py (same answers, no call)."""
    import backend.llm.lora_extractor as lx
    monkeypatch.setattr(lx, "model_cannot_add", lambda *a, **k: False)



def make(model_json):
    class Fake:
        def generate(self, today, asking, text):
            return json.dumps(model_json)
    lora_extractor._MODEL = Fake()
    return HybridExtractor(lambda: date(2026, 12, 14))


def test_rules_win_date_time_party_and_disagreement_logged():
    ex = make({"intent": "book", "slots": {"date": "2026-12-19", "party_size": 15, "time": "21:00", "city": "pune"}})
    s = ex.extract("table for 6 in pune on 20 december at 7 pm", None)
    assert (s.date, s.party_size, s.time) == ("2026-12-20", 6, "19:00")
    fields = {d["field"]: d for d in ex.stats["disagreements"]}
    # changed 2026-12-21: the model's value is under "model" (was "lora"), and a time disagreement is logged too (every slot is)
    assert fields["date"]["model"] == "2026-12-19" and fields["date"]["rules"] == "2026-12-20"
    assert fields["party_size"]["model"] == 15 and fields["time"] == {"field": "time", "rules": "19:00", "model": "21:00", "text": "table for 6 in pune on 20 december at 7 pm"}


def test_lora_fills_when_rules_find_nothing_and_the_text_supports_it():
    ex = make({"intent": "answer_slot", "slots": {"date": "2026-12-25", "time": "20:00", "party_size": 4}})
    s = ex.extract("the friday after next, eight-ish, a group of four", None)  # the rules read only the 4
    # the time is used (the text supports it); the date is never used (changed 2026-12-21: a model-only date is dropped, the agent asks)
    assert (s.date, s.time, s.party_size) == (None, "20:00", 4) and s.unverified == []
    assert ex.stats["model_only_dates_dropped"][0]["model"] == "2026-12-25"
    assert ex.stats["disagreements"] == [] and "ungrounded" not in ex.stats


def test_model_supplies_name_city_cuisine_booking_and_cancel_email_from_rules():
    ex = make({"intent": "cancel", "slots": {"customer_name": "Neha Gupta", "city": "pune", "cuisine": "thai",
                                              "booking_id": "bk_aaaaaaaaaaaa", "email": "wrong@x.com"}})
    # the city and the cuisine are only used when the user's text says them (they used to be taken from the model alone;
    # fix of 2026-12-18, see tests/test_postfix_2026_12_18.py): so this message names both
    s = ex.extract("cancel bk_aaaaaaaaaaaa for Neha Gupta, neha@example.com, the thai place in pune", None)
    assert s.cancel is True and s.customer_name == "Neha Gupta" and s.city == "pune"
    assert s.cuisine == "thai" and s.booking_id == "bk_aaaaaaaaaaaa" and s.email == "neha@example.com"


def test_model_failure_falls_back_to_rules_and_is_counted():
    class Bad:
        def generate(self, *a):
            return "not json"
    lora_extractor._MODEL = Bad()
    ex = HybridExtractor(lambda: date(2026, 12, 14))
    s = ex.extract("table for 3 in delhi", None)
    assert s.party_size == 3 and ex.stats["fallback"] == {"ValueError": 1}


def test_no_date_fill_drops_model_only_date_but_keeps_other_fallbacks():
    ex = make({"intent": "book", "slots": {"date": "2026-12-17", "time": "19:30", "party_size": 2}})
    ex.fill_date = False
    s = ex.extract("two people, seven thirty pm, sometime next week", None)
    assert s.date is None and s.time == "19:30" and s.party_size == 2
    assert ex.stats["model_only_dates_dropped"][0]["model"] == "2026-12-17"


def test_no_date_fill_still_lets_rules_date_win():
    ex = make({"intent": "book", "slots": {"date": "2026-12-19"}})
    ex.fill_date = False
    assert ex.extract("book for 20 december", None).date == "2026-12-20"


# ---- the same guard on the hybrid merge ---------------------------------------------------------------------------------


def test_a_model_only_date_is_dropped_and_counted_while_time_and_party_size_are_unverified():
    # changed 2026-12-21: time and head count are used and marked (read back); a model-only date is never used (the agent asks)
    ex = make({"intent": "book", "slots": {"date": "2026-12-20", "time": "20:00", "party_size": 4}})
    s = ex.extract("Book Delhi, my name is Rahul Sharma", None)
    assert (s.date, s.time, s.party_size) == (None, "20:00", 4)
    assert s.unverified == ["time", "party_size"]
    assert ex.stats["unverified"] == {"time": 1, "party_size": 1}
    assert ex.stats["model_only_dates_dropped"] == [{"model": "2026-12-20", "text": "Book Delhi, my name is Rahul Sharma"}]


@pytest.mark.usefixtures("no_shortcut")
def test_a_model_name_that_is_not_in_the_text_is_used_but_unverified():
    ex = make({"intent": "answer_slot", "slots": {"customer_name": "John Smith"}})
    s = ex.extract("yes", None)  # changed 2026-12-21 (was: dropped); the agent ignores a model-only value on a plain yes
    assert (s.customer_name, s.unverified) == ("John Smith", ["customer_name"])
    assert ex.stats["unverified"] == {"customer_name": 1}
    ex = make({"intent": "answer_slot", "slots": {"customer_name": "Rahul Sharma"}})
    s = ex.extract("rahul sharma", None)
    assert (s.customer_name, s.unverified) == ("Rahul Sharma", [])  # the text supports it: verified


@pytest.mark.parametrize("text", ["8pm", "yes", "can i cancel later if plans change", "cancel mat karo", "I don't want to cancel it"])
def test_a_model_cancel_intent_alone_does_not_start_a_cancel(text):
    assert make({"intent": "cancel", "slots": {}}).extract(text, None).cancel is False


@pytest.mark.usefixtures("no_shortcut")
def test_a_model_booking_id_that_is_not_in_the_text_is_unverified():
    ex = make({"intent": "cancel", "slots": {"booking_id": "bk_aaaaaaaaaaaa"}})
    s = ex.extract("cancel my booking", None)  # changed 2026-12-21: a well-formed id is used, marked unverified (was: dropped)
    assert (s.booking_id, s.unverified) == ("bk_aaaaaaaaaaaa", ["booking_id"])
    s = ex.extract("cancel bk_aaaaaaaaaaaa", None)
    assert (s.booking_id, s.unverified) == ("bk_aaaaaaaaaaaa", [])


def test_the_model_only_sees_the_start_of_a_very_long_message():
    seen = []

    class Fake:
        def generate(self, today, asking, text):
            seen.append(len(text))
            return json.dumps({"intent": "book", "slots": {}})
    lora_extractor._MODEL = Fake()
    HybridExtractor(lambda: date(2026, 12, 14)).extract("table for 4 " + "x " * 20000, None)
    assert seen and seen[0] <= 800


def test_the_rules_city_beats_the_model_city_and_the_disagreement_is_logged():
    ex = make({"intent": "book", "slots": {"city": "bangalore"}})
    assert ex.extract("book a table in Bombay for five", None).city == "mumbai"
    assert ex.stats["disagreements"] == [{"field": "city", "rules": "mumbai", "model": "bangalore", "text": "book a table in Bombay for five"}]


@pytest.mark.usefixtures("no_shortcut")
@pytest.mark.parametrize("text", ["yes", "Delhi or Mumbai", "not in Mumbai"])
def test_a_model_city_the_text_does_not_support_is_used_but_unverified(text):
    ex = make({"intent": "answer_slot", "slots": {"city": "mumbai"}})  # changed 2026-12-21 (was: dropped)
    s = ex.extract(text, None)
    assert (s.city, s.unverified) == ("mumbai", ["city"]) and ex.stats["unverified"] == {"city": 1}


@pytest.mark.usefixtures("no_shortcut")
@pytest.mark.parametrize("model_id", ["Rohan Mehta", "bk_123", "booking 5", "bk_0123456789ab "])
def test_a_booking_id_from_the_model_must_be_a_real_id_the_user_typed(model_id):
    """Found on 2026-12-18: the 8-bit MLX model put the name 'Rohan Mehta' in the booking-id slot, and it was accepted
    because the name was in the text."""
    ex = make({"intent": "cancel", "slots": {"booking_id": model_id}})
    got = ex.extract("Rohan Mehta wali booking cancel karni hai bk_0123456789ab", None).booking_id
    assert got == "bk_0123456789ab"  # the rules' id, never the model's non-id
    ex2 = make({"intent": "cancel", "slots": {"booking_id": "Rohan Mehta"}})
    assert ex2.extract("Rohan Mehta wali booking cancel karni hai", None).booking_id is None
