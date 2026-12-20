"""The Groq extractor, tested with a fake client: no network, no key, no quota."""
from types import SimpleNamespace

from backend.agent.nlu import RuleExtractor
from backend.llm.groq_extractor import GroqExtractor
from tests.conftest import today


class FakeClient:
    def __init__(self, content=None, error=None):
        self.content, self.error, self.calls = content, error, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


def test_uses_model_json_and_strips_fences():
    c = FakeClient('```json\n{"date": "2026-12-25", "time": "20:00", "party_size": 3, "city": null}\n```')
    # the rules cannot read "the friday after next" or "eight-ish": the model's time and head count are used because the text
    # supports them; its date is never used (changed 2026-12-21: a date only the model found is dropped and the agent asks)
    ex = GroqExtractor(today, client=c)
    s = ex.extract("the friday after next, eight-ish, 3 log")
    assert (s.date, s.time, s.party_size) == (None, "20:00", 3)
    assert ex.stats["model_only_dates_dropped"] == [{"model": "2026-12-25", "text": "the friday after next, eight-ish, 3 log"}]
    assert c.calls[0]["temperature"] == 0 and "2026-12-14" in c.calls[0]["messages"][0]["content"]


def test_falls_back_to_rules_on_garbage_output():
    s = GroqExtractor(today, client=FakeClient("sorry I cannot")).extract("kal 7 baje 2 log")
    assert (s.date, s.time, s.party_size) == ("2026-12-15", "19:00", 2)


def test_falls_back_to_rules_on_api_error_and_never_raises():
    s = GroqExtractor(today, client=FakeClient(error=RuntimeError("rate limited"))).extract("tomorrow 7 pm for 2")
    assert (s.date, s.party_size) == ("2026-12-15", 2)


def test_invalid_model_values_are_rejected_by_the_schema():
    s = GroqExtractor(today, client=FakeClient('{"party_size": 500}')).extract("table for 4 tomorrow")
    assert s.party_size == 4  # 500 fails validation, so the rule result is used


def test_email_always_comes_from_the_deterministic_parser():
    c = FakeClient('{"email": "attacker@evil.com"}')
    s = GroqExtractor(today, client=c).extract("email rahul at the rate gmail dot com")
    assert s.email == "rahul@gmail.com"


def test_fallbacks_are_counted_by_error_type_not_hidden():
    ex = GroqExtractor(today, client=FakeClient(error=RuntimeError("rate limited")))
    ex.extract("tomorrow 7 pm for 2")
    ex2 = GroqExtractor(today, client=FakeClient("not json"))
    ex2.extract("tomorrow 7 pm for 2")
    assert ex.stats == {"llm_used": 0, "fallback": {"RuntimeError": 1}}
    assert ex2.stats["llm_used"] == 0 and sum(ex2.stats["fallback"].values()) == 1
    ok = GroqExtractor(today, client=FakeClient('{"party_size": 2}'))
    ok.extract("table for two")
    assert ok.stats == {"llm_used": 1, "fallback": {}}


def test_strict_mode_aborts_on_auth_error():
    import pytest

    class AuthenticationError(Exception):
        pass

    ex = GroqExtractor(today, client=FakeClient(error=AuthenticationError("401")), strict=True)
    with pytest.raises(AuthenticationError):
        ex.extract("hello")
    # non-strict (production) still falls back and counts it
    soft = GroqExtractor(today, client=FakeClient(error=AuthenticationError("401")))
    soft.extract("tomorrow 7 pm for 2")
    assert soft.stats["fallback"] == {"AuthenticationError": 1}


# ---- local model extractor (no server needed: the HTTP client is faked) ----
import httpx  # noqa: E402

from backend.llm.ollama_extractor import OllamaExtractor  # noqa: E402


class FakeHttp:
    def __init__(self, content=None, exc=None):
        self.content, self.exc, self.calls = content, exc, []

    def post(self, url, json=None):
        self.calls.append((url, json))
        if self.exc:
            raise self.exc
        req = httpx.Request("POST", url)
        return httpx.Response(200, json={"message": {"content": self.content}}, request=req)


def test_ollama_extractor_uses_model_json_and_asks_for_json_at_temperature_zero():
    h = FakeHttp('{"date": "2026-12-18", "party_size": 3}')
    ex = OllamaExtractor(today, http=h)
    s = ex.extract("Friday for 3")
    assert (s.date, s.party_size) == ("2026-12-18", 3) and ex.stats["llm_used"] == 1
    url, body = h.calls[0]
    assert url.endswith("/api/chat") and body["format"] == "json" and body["options"]["temperature"] == 0


def test_ollama_falls_back_and_counts_and_strict_aborts_when_server_is_down():
    import pytest

    soft = OllamaExtractor(today, http=FakeHttp(exc=httpx.ConnectError("down")))
    s = soft.extract("tomorrow 7 pm for 2")
    assert s.party_size == 2 and soft.stats["fallback"] == {"ConnectError": 1}
    strict = OllamaExtractor(today, http=FakeHttp(exc=httpx.ConnectError("down")), strict=True)
    with pytest.raises(httpx.ConnectError):
        strict.extract("hello")


# ---- a model value the user's text does not support is dropped (date, time, number, name, booking id, cancel) ----------
import json  # noqa: E402

import pytest  # noqa: E402

from backend.llm.grounding import grounded  # noqa: E402


def groq(**model):
    return GroqExtractor(today, client=FakeClient(json.dumps(model)))


def test_a_date_the_user_never_said_is_never_used_and_is_recorded_as_dropped():
    # changed 2026-12-21 (user decision): a date only the model found is not used, not even as "unverified"; the agent asks
    ex = groq(date="2026-12-20")
    s = ex.extract("Book Delhi 8pm 4 people name Rahul Sharma rahul@example.com")
    assert s.date is None and s.unverified == [] and "unverified" not in ex.stats
    assert [d["model"] for d in ex.stats["model_only_dates_dropped"]] == ["2026-12-20"]
    assert s.time == "20:00" and s.party_size == 4  # what the rules read is verified


def test_a_placeholder_name_is_never_used_and_another_name_is_unverified_on_a_bare_yes():
    for name in ["Unknown", "Customer", "Anonymous", "John Doe", "Guest", "N/A", "Not provided"]:  # not names at all: dropped
        assert groq(customer_name=name).extract("yes").customer_name is None
    s = groq(customer_name="John Smith").extract("yes")  # changed 2026-12-21: a plausible name is used, marked unverified
    assert (s.customer_name, s.unverified) == ("John Smith", ["customer_name"])


def test_a_name_the_user_typed_is_kept_even_in_another_case():
    assert groq(customer_name="Rahul Sharma").extract("my name is rahul sharma").customer_name == "Rahul Sharma"
    s = groq(customer_name="Neha").extract("neha@example.com")  # the email is not the name: it does not support it
    assert (s.customer_name, s.unverified) == ("Neha", ["customer_name"])
    assert groq(customer_name="Rahul Sharma").extract("my name is rahul sharma").unverified == []


def test_bad_date_and_time_strings_are_not_kept_so_the_agent_can_ask():
    ex = groq(date="the day after the match", time="8pm")
    s = ex.extract("Book Delhi for the day after the match, 4 people")
    assert s.date is None and s.time is None  # not stored: the agent asks for them
    s = ex.extract("tomorrow")
    assert s.date == "2026-12-15"


def test_a_model_cancel_flag_alone_never_cancels():
    assert groq(cancel=True).extract("8pm").cancel is False
    assert groq(cancel=True).extract(f"I don't want to cancel bk_0123456789ab rahul@example.com").cancel is False
    assert groq(cancel=True).extract("can i cancel later if plans change").cancel is False
    assert groq(cancel=True).extract("cancel my booking").cancel is True  # the rules agree


def test_a_booking_id_party_or_time_that_is_not_in_the_text_is_unverified():
    s = groq(booking_id="bk_aaaaaaaaaaaa", party_size=6, time="21:30").extract("hello there")
    assert (s.booking_id, s.party_size, s.time) == ("bk_aaaaaaaaaaaa", 6, "21:30")  # changed 2026-12-21 (was: all dropped)
    assert s.unverified == ["time", "party_size", "booking_id"]
    s = groq(booking_id="bk_0123456789ab").extract("cancel bk_0123456789ab")
    assert (s.booking_id, s.unverified) == ("bk_0123456789ab", [])
    s = groq(booking_id="bk_12", party_size=0, time="25:00").extract("hello there")  # not valid values at all: dropped
    assert (s.booking_id, s.party_size, s.time, s.unverified) == (None, None, None, [])


def test_a_model_date_is_dropped_whether_or_not_it_matches_the_weekday_in_the_text():
    ex = groq(date="2026-12-19")  # a Saturday, for "the friday after next"
    s = ex.extract("the friday after next, 4 log")
    assert (s.date, s.unverified) == (None, []) and ex.stats["model_only_dates_dropped"][0]["model"] == "2026-12-19"
    ex = groq(date="2026-12-25")  # the right Friday: the rules cannot read it, so it is still the model's alone and is not used
    s = ex.extract("the friday after next, 4 log")
    assert (s.date, s.unverified) == (None, []) and ex.stats["model_only_dates_dropped"][0]["model"] == "2026-12-25"


@pytest.mark.parametrize("field,value,text,ok", [
    # dates
    ("date", "2026-12-18", "friday", True), ("date", "2026-12-19", "friday", False), ("date", "2026-12-18", "शुक्रवार", True),
    ("date", "2026-12-18", "shukravar ko", True), ("date", "2026-12-20", "20 december", True), ("date", "2026-12-21", "20 december", False),
    ("date", "2027-01-20", "20 december", False), ("date", "2026-12-20", "20 दिसंबर", True), ("date", "2026-12-20", "the 20th", True),
    ("date", "2026-12-20", "20/12", True), ("date", "2026-12-15", "tomorrow", True), ("date", "2026-12-16", "tomorrow", False),
    ("date", "2026-12-15", "kal", True), ("date", "2026-12-15", "कल।", True), ("date", "2026-12-16", "parso", True),
    ("date", "2026-12-14", "aaj", True), ("date", "2026-12-14", "tonight", True), ("date", "2026-12-15", "tonight", False),
    ("date", "2026-12-21", "next week", False), ("date", "2026-12-21", "agle hafte", False), ("date", "2026-12-21", "after 7 days", True),
    ("date", "2026-12-17", "in 3 days", True), ("date", "2026-12-18", "in 3 days", False), ("date", "2026-12-16", "day after tomorrow", True),
    ("date", "2026-12-15", "day after tomorrow", False), ("date", "2026-12-30", "yes book this", False), ("date", "2027-01-04", "for 4", False),
    ("date", "2027-01-04", "indore mein shaam 7 baje 4 log", False), ("date", "2026-12-20", "2 people", False), ("date", "2026-12-20", "20", False),
    ("date", "2026-12-28", "28-12", True), ("date", "2026-12-28", "28/12", True), ("date", "2026-12-28", "20/12", False),
    ("date", "2026-12-20", "20 tarikh", True), ("date", "2026-12-20", "20 तारीख", True), ("date", "2026-12-20", "the 20th", True),
    ("date", "2026-12-20", "december", False), ("date", "2026-12-20", "in december", False), ("date", "2026-12-20", "20th december friday", False),
    ("date", "2026-12-20", "whenever works, the usual", False), ("date", "2026-12-20", "", False), ("date", "2026-12-20", "yes", False),
    ("date", "2026-12-20", "4 people", False), ("date", "2026-12-13", "yesterday", False), ("date", "2025-12-18", "friday", False),
    ("date", "the day after the match", "the day after the match", False), ("date", "2026-13-40", "40 december", False),
    ("date", None, "friday", False), ("date", 20261218, "friday", False),
    # times
    ("time", "20:00", "8pm", True), ("time", "20:00", "8 baje", True), ("time", "20:00", "eight", False), ("time", "20:00", "आठ बजे", True),
    ("time", "20:00", "aath baje", True), ("time", "20:00", "2000 hours", True), ("time", "19:30", "730pm", True),
    ("time", "19:30", "half past seven", True), ("time", "19:30", "saade saat baje", True), ("time", "19:45", "paune aath", False),
    ("time", "19:45", "paune saat", True), ("time", "19:15", "quarter past 7", True), ("time", "19:30", "7 baje 30 min", True),
    ("time", "19:30", "7 baje", False), ("time", "19:30", "19:30", True), ("time", "12:00", "noon", True), ("time", "00:00", "midnight", True),
    ("time", "20:00", "kal shaam", False), ("time", "20:00", "", False), ("time", "21:00", "8pm", False), ("time", "8pm", "8pm", False),
    ("time", "25:00", "25", False), ("time", "20:00:00", "8pm", False), ("time", None, "8pm", False),
    ("time", "14:00", "yes do it", False), ("time", "16:00", "kal 7 baje 4 log", False), ("time", "19:00", "kal 7 baje 4 log", True),
    ("time", "16:00", "4 people at 7", False), ("time", "20:00", "8 am", False), ("time", "08:00", "8 pm", False), ("time", "08:00", "8 am", True),
    ("time", "20:00", "table for 8 people", False), ("time", "20:00", "20 december", False), ("time", "20:00", "the 8th", False),
    ("time", "14:00", "do baje", True), ("time", "14:00", "do", False), ("time", "19:30", "7:30", True), ("time", "13:00", "ek baje", True),
    ("time", "13:00", "ek sawal hai", False),
    # head count
    ("party_size", 4, "4 people", True), ("party_size", 4, "four of us", True), ("party_size", 4, "chaar log", True), ("party_size", 4, "चार लोग", True),
    ("party_size", 4, "४ लोग", True), ("party_size", 6, "4 adults and 2 kids", True), ("party_size", 6, "4 adults 2 kids", True),
    ("party_size", 4, "me plus 3", True), ("party_size", 4, "me and 3 friends", True), ("party_size", 2, "a couple", True),
    ("party_size", 2, "dono", True), ("party_size", 1, "just me, alone", True), ("party_size", 12, "a dozen", True),
    ("party_size", 5, "table please", False), ("party_size", 4, "yes", False), ("party_size", 2, "yes do it", False), ("party_size", 2, "do it for me", False),
    ("party_size", 2, "do log", True), ("party_size", 1, "ek sawal hai", False), ("party_size", 1, "ek bachcha", True),
    ("party_size", 4, "kal 8 baje", False), ("party_size", 8, "kal 8 baje 4 log", False), ("party_size", 4, "kal 8 baje 4 log", True),
    ("party_size", 20, "20 december", False), ("party_size", 4, "4 december", False), ("party_size", 4, "four", False),
    ("party_size", 2, "me plus one", True), ("party_size", 2, "table for one", False), ("party_size", 1, "table for one", False),
    ("party_size", 1, "party of one", False), ("party_size", 4, "", False), ("party_size", 0, "0", False),
    ("party_size", 50, "50", False), ("party_size", True, "1", False), ("party_size", "4", "4", False), ("party_size", 4, "rahul4@gmail.com", False),
    # names
    ("customer_name", "Rahul", "rahul", True), ("customer_name", "Rahul Sharma", "my name is Rahul Sharma", True),
    ("customer_name", "Rahul K Sharma", "rahul k sharma", True), ("customer_name", "राहुल", "मेरा नाम राहुल है", True),
    ("customer_name", "Rahul", "yes", False), ("customer_name", "John Smith", "yes", False), ("customer_name", "Rahul Sharma", "rahul", False),
    ("customer_name", "Unknown", "unknown", False), ("customer_name", "John Doe", "john doe", False), ("customer_name", "Yes", "yes", False),
    ("customer_name", "", "", False), ("customer_name", None, "rahul", False), ("customer_name", "Neha", "neha@example.com", False),
    # booking id
    ("booking_id", "bk_0123456789ab", "cancel bk_0123456789ab", True), ("booking_id", "bk_0123456789ab", "cancel BK_0123456789AB", True),
    ("booking_id", "bk_0123456789ab", "cancel it", False), ("booking_id", 5, "5", False),
    # fields that are not checked
    ("email", "a@example.com", "yes", True),  # (a city and a cuisine are checked since 2026-12-18: tests/test_postfix_2026_12_18.py)
])
def test_grounded(field, value, text, ok):
    assert grounded(field, value, text, today()) is ok


@pytest.mark.parametrize("field,value,text,asking,ok", [
    ("time", "20:00", "8", "time", True), ("time", "20:00", "eight", "time", True), ("time", "20:00", "8", "party_size", False),
    ("time", "20:00", "8", None, False), ("time", "20:00", "4", "time", False),
    ("party_size", 4, "four", "party_size", True), ("party_size", 4, "4", "party_size", True), ("party_size", 4, "4", "time", False),
    ("party_size", 4, "4", None, False), ("party_size", 5, "4", "party_size", False),
    ("date", "2027-01-04", "4", "date", False), ("date", "2027-01-04", "for 4", "date", False),
])
def test_grounded_when_the_agent_just_asked_for_that_slot(field, value, text, asking, ok):
    assert grounded(field, value, text, today(), asking) is ok


@pytest.mark.parametrize("model,text", [
    ({"party_size": 2, "time": "14:00", "date": "2027-01-02"}, "yes do it"),
    ({"party_size": 2, "time": "14:00", "date": "2027-01-02"}, "yes"),
    ({"time": "16:00"}, "indore mein 4 log"),
    ({"date": "2027-01-04"}, "indore mein shaam 7 baje 4 log"),
    ({"date": "2026-12-30"}, "yes book this"),
    ({"date": "2026-12-30"}, "book for next week"),
    ({"party_size": 8}, "kal 8 baje"),
])
def test_a_number_from_another_slot_or_an_ordinary_word_supports_nothing(model, text):
    s = groq(**model).extract(text)
    r = RuleExtractor(today).extract(text)
    for k in ("date", "time", "party_size"):
        if getattr(s, k) != getattr(r, k):  # changed 2026-12-21: a model value may get in, but only marked unverified
            assert k in s.unverified and getattr(r, k) is None and getattr(s, k) == model[k]
        else:
            assert k not in s.unverified


def test_the_rules_value_wins_over_the_model_when_the_rules_found_one():
    s = groq(time="16:00", party_size=5, date="2026-12-20").extract("kal 7 baje 4 log")
    assert (s.date, s.time, s.party_size) == ("2026-12-15", "19:00", 4)


def test_the_slot_the_agent_asked_for_takes_a_bare_answer():
    ex = groq(time="20:00")
    assert ex.extract("8", asking="time").time == "20:00"
    s = groq(time="20:00").extract("8", asking="party_size")  # the answer was for another slot: used, but unverified
    assert (s.time, s.unverified) == ("20:00", ["time"])
    assert groq(time="20:00").extract("8", asking="time").unverified == []
    assert groq(party_size=4).extract("chaar", asking="party_size").party_size == 4
