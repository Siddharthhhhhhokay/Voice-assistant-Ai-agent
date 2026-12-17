import json
from datetime import date

from backend.llm import lora_extractor
from backend.llm.lora_extractor import HybridExtractor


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
    assert fields["date"]["lora"] == "2026-12-19" and fields["date"]["rules"] == "2026-12-20"
    assert fields["party_size"]["lora"] == 15 and "time" not in fields


def test_lora_fills_when_rules_find_nothing():
    ex = make({"intent": "answer_slot", "slots": {"date": "2026-12-18", "time": "20:00", "party_size": 4}})
    s = ex.extract("whenever works, the usual", None)
    assert (s.date, s.time, s.party_size) == ("2026-12-18", "20:00", 4)
    assert ex.stats["disagreements"] == []


def test_model_supplies_name_city_cuisine_booking_and_cancel_email_from_rules():
    ex = make({"intent": "cancel", "slots": {"customer_name": "Neha Gupta", "city": "pune", "cuisine": "thai",
                                              "booking_id": "bk_aaaaaaaaaaaa", "email": "wrong@x.com"}})
    s = ex.extract("cancel it, neha@example.com", None)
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
    assert ex.stats["model_only_dates_dropped"][0]["lora"] == "2026-12-17"


def test_no_date_fill_still_lets_rules_date_win():
    ex = make({"intent": "book", "slots": {"date": "2026-12-19"}})
    ex.fill_date = False
    assert ex.extract("book for 20 december", None).date == "2026-12-20"
