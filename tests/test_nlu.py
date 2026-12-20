"""Rule extractor on the code-mixed examples in context/hinglish.md (kept as history). Today is Monday 2026-12-14."""
import pytest

from backend.agent.nlu import RuleExtractor, detect_language
from tests.conftest import today

E = RuleExtractor(today)


@pytest.mark.parametrize("text,expected", [
    ("kal raat 8 baje 4 logon ke liye table book karo", {"date": "2026-12-15", "time": "20:00", "party_size": 4}),
    ("Kal shaam ko saade saat baje 4 log ke liye table book karna hai Indore mein.",
     {"date": "2026-12-15", "time": "19:30", "party_size": 4, "city": "indore"}),
    ("Parso raat 8 baje do logon ka table chahiye.", {"date": "2026-12-16", "time": "20:00", "party_size": 2}),
    ("aaj raat 9 baje 3 log", {"date": "2026-12-14", "time": "21:00", "party_size": 3}),
    ("book a table for 2 tomorrow at 7 pm in Indore", {"date": "2026-12-15", "time": "19:00", "party_size": 2, "city": "indore"}),
    ("table for 5 at 8:30 pm", {"time": "20:30", "party_size": 5}),
    ("कल शाम 7 बजे इंदौर में 2 लोगों के लिए", {"date": "2026-12-15", "time": "19:00", "party_size": 2, "city": "indore"}),
    ("sawa aath baje raat", {"time": "20:15"}),
    ("paune aath baje shaam", {"time": "19:45"}),
    ("subah 9 baje", {"time": "09:00"}),
    ("arre nahi, 6 nahi 8 log", {"party_size": 8}),
    ("Friday ko dinner", {"date": "2026-12-18"}),
    ("2026-12-25 at 19:00", {"date": "2026-12-25", "time": "19:00"}),
])
def test_extracts_expected_slots(text, expected):
    got = {k: v for k, v in E.extract(text).model_dump().items() if v not in (None, False)}
    for k, v in expected.items():
        assert got.get(k) == v, (text, k, got)


def test_spoken_email():
    assert E.extract("email rahul at the rate gmail dot com").email == "rahul@gmail.com"
    assert E.extract("my mail is a.b@example.co.in").email == "a.b@example.co.in"


def test_names():
    assert E.extract("Mera naam Rahul hai").customer_name == "Rahul"
    assert E.extract("my name is Priya Sharma").customer_name == "Priya Sharma"
    assert E.extract("Siddharth", asking="customer_name").customer_name == "Siddharth"
    assert E.extract("Siddharth").customer_name is None  # a bare word is not a name unless asked


def test_bare_answers_depend_on_what_was_asked():
    assert E.extract("four", asking="party_size").party_size == 4
    assert E.extract("8", asking="time").time == "20:00"
    assert E.extract("4").party_size is None


def test_cancel_and_booking_id():
    s = E.extract("please cancel bk_0123456789ab")
    assert s.cancel and s.booking_id == "bk_0123456789ab"


def test_nothing_found_returns_empty_slots():
    s = E.extract("hello there")
    assert not any(v for k, v in s.model_dump().items())


def test_language_detection():
    assert detect_language("book a table") == "en"
    assert detect_language("कल शाम 7 बजे") == "hi"
    assert detect_language("kal raat 8 baje 4 logon ke liye") == "en"  # Roman letters are English; no Hinglish mode
