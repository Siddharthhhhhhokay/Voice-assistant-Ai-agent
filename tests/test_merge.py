"""backend/llm/merge.py: the one merge of the rules and a language model (rule written at the top of that file)."""
import json
from datetime import date
from types import SimpleNamespace

import pytest

from backend.agent.nlu import RuleExtractor
from backend.llm import lora_extractor
from backend.llm.groq_extractor import GroqExtractor
from backend.llm.lora_extractor import HybridExtractor, LoraExtractor
from backend.llm.merge import merge
from tests.conftest import today

TODAY = today()
R = RuleExtractor(today)


def run(text, model, asking=None, **kw):
    stats = {}
    return merge(R.extract(text, asking), model, text, TODAY, asking, stats, **kw), stats


def test_the_rules_win_and_a_different_model_value_is_logged_for_every_slot():
    s, stats = run("table for 6 in pune on 20 december at 7 pm, name Asha Rao",
                   {"city": "delhi", "cuisine": "thai", "date": "2026-12-19", "time": "21:00", "party_size": 2, "customer_name": "Neha Gupta"})
    assert (s.city, s.date, s.time, s.party_size, s.customer_name) == ("pune", "2026-12-20", "19:00", 6, "Asha Rao")
    assert s.cuisine == "thai" and s.unverified == ["cuisine"]  # the rules found no cuisine: the model's, unsupported by the text
    assert {d["field"] for d in stats["disagreements"]} == {"city", "date", "time", "party_size", "customer_name"}
    assert all(d["model"] != d["rules"] for d in stats["disagreements"])
    assert s.unverified == ["cuisine"]


def test_an_agreeing_model_is_not_a_disagreement():
    s, stats = run("table in Bombay", {"city": "mumbai"})
    assert s.city == "mumbai" and s.unverified == [] and "disagreements" not in stats


def test_a_model_value_the_text_supports_is_verified():
    # (changed 2026-12-21: a date only the model found is never used, even when the text supports it; time and party size still are)
    s, stats = run("the friday after next, eight-ish, a group of four", {"date": "2026-12-25", "time": "20:00", "party_size": 4})
    assert (s.date, s.time, s.party_size) == (None, "20:00", 4) and s.unverified == []
    assert list(stats) == ["model_only_dates_dropped"] and stats["model_only_dates_dropped"][0]["model"] == "2026-12-25"
    s, stats = run("hello", {"city": "indore", "date": "2026-12-20", "time": "20:00"})
    assert (s.city, s.date, s.time) == ("indore", None, "20:00") and s.unverified == ["city", "time"]
    assert stats["unverified"] == {"city": 1, "time": 1} and stats["model_only_dates_dropped"][0]["model"] == "2026-12-20"


def test_a_value_that_is_not_valid_for_the_slot_is_dropped_not_marked():
    s, stats = run("hello", {"date": "next friday", "time": "8pm", "party_size": 500, "customer_name": "Yes", "booking_id": "bk_12",
                             "city": "", "cuisine": None})
    assert s == RuleExtractor(today).extract("hello") and "unverified" not in stats
    s, _ = run("hello", {"party_size": True, "date": "2026-02-30", "time": "24:00", "booking_id": "Rohan Mehta"})
    assert (s.party_size, s.date, s.time, s.booking_id, s.unverified) == (None, None, None, None, [])


def test_email_and_cancel_always_come_from_the_rules():
    s, _ = run("my email is asha at example dot com", {"email": "x@evil.com", "cancel": True})
    assert s.email == "asha@example.com" and s.cancel is False
    s, _ = run("hello", {"email": "x@evil.com", "cancel": True})
    assert s.email is None and s.cancel is False
    s, _ = run("cancel my booking", {"cancel": False})
    assert s.cancel is True


def test_an_ambiguous_date_is_not_settled_by_the_model():
    text = "table for 2 in pune next friday at 8 pm"
    base = R.extract(text)
    assert base.date is None and base.date_options
    s, stats = run(text, {"date": "2026-12-18"})
    assert s.date is None and s.date_options == base.date_options and stats["model_only_dates_dropped"][0]["model"] == "2026-12-18"


def test_fill_date_false_never_takes_a_date_from_the_model():
    s, stats = run("two people at 7:30 pm", {"date": "2026-12-17"}, fill_date=False)
    assert s.date is None and s.unverified == [] and len(stats["model_only_dates_dropped"]) == 1


def test_the_merge_does_not_touch_the_rules_slots_object():
    base = R.extract("hello")
    merge(base, {"city": "pune"}, "hello", TODAY, None)
    assert base.city is None and base.unverified == []


# ---- cloud mode changed on purpose: Groq no longer overrides the rules for city, cuisine or name ------------------------
def groq(**model):
    create = lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(model)))])  # noqa: E731
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return GroqExtractor(today, client=client)


def test_groq_no_longer_overrides_the_rules_for_city_cuisine_or_name():
    ex = groq(city="delhi", cuisine="chinese", customer_name="John Smith")
    s = ex.extract("book Bombay, street food, my name is Rahul Sharma")
    assert (s.city, s.cuisine, s.customer_name) == ("mumbai", "street food", "Rahul Sharma") and s.unverified == []
    assert {d["field"] for d in ex.stats["disagreements"]} == {"city", "cuisine", "customer_name"}


def test_groq_and_the_local_model_use_the_same_merge(monkeypatch):
    model = {"city": "pune", "date": "2026-12-20", "time": "20:00", "party_size": 4, "customer_name": "Rahul Sharma"}
    text = "Book Delhi, rahul sharma"
    a = groq(**model).extract(text)

    class Fake:
        def generate(self, today_, asking, t):
            return json.dumps({"intent": "book", "slots": model})
    monkeypatch.setattr(lora_extractor, "_MODEL", Fake())
    monkeypatch.setattr(lora_extractor, "model_cannot_add", lambda *a, **k: False)
    b = HybridExtractor(today).extract(text)
    c = LoraExtractor(today).extract(text)
    assert a == b == c and a.unverified == ["time", "party_size"] and a.date is None  # (a model-only date is never used: 2026-12-21)


def test_a_model_failure_still_falls_back_to_the_rules():
    ex = GroqExtractor(today, client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: 1 / 0))))
    s = ex.extract("table for 3 in delhi")
    assert s.party_size == 3 and s.unverified == [] and ex.stats["fallback"] == {"ZeroDivisionError": 1}
    ex2 = groq()
    ex2._complete = lambda system, user: "[1, 2]"  # JSON, but not an object
    assert ex2.extract("table for 3 in delhi").party_size == 3 and ex2.stats["fallback"] == {"ValueError": 1}


@pytest.mark.parametrize("text", ["can i cancel later if plans change", "I don't want to cancel it", "8pm"])
def test_a_model_cancel_flag_alone_never_cancels(text):
    assert groq(cancel=True).extract(text).cancel is False


@pytest.mark.parametrize("name", ["John Doe", "Jane Doe", "N/A", "Not provided", "Customer name", "Your name", "Unknown", "Guest"])
def test_a_placeholder_name_from_a_model_is_never_used(name):
    s, stats = run("yes", {"customer_name": name})
    assert s.customer_name is None and s.unverified == [] and "unverified" not in stats
