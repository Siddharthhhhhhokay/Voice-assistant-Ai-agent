"""Tests for the eval scorer and runner. The scorer decides what every resume number means, so it is tested directly."""
import json
import os

import pytest

from evals.run_agent_eval import run_conversation
from evals.scoring import aggregate, pct, score_conversation
from backend.agent.nlu import RuleExtractor
from tests.conftest import today

BOOK = {"restaurant_id": "r001", "date": "2026-12-15", "time": "19:00", "party_size": 2,
        "customer_name": "Rahul Verma", "email": "rahul1@example.com"}


def expected(**kw):
    base = {"final_booking": BOOK, "final_cancelled": [], "must_remain_confirmed": [], "required_calls": [], "forbidden_calls": []}
    return {**base, **kw}


def sc(exp, new, existing=None, log=None):
    return score_conversation(exp, new, existing or {}, log or [])


def test_correct_booking_succeeds():
    r = sc(expected(), [dict(BOOK)])
    assert r["success"] and not r["wrong_booking"]


def test_name_and_email_compare_case_insensitively():
    r = sc(expected(), [{**BOOK, "customer_name": "rahul verma", "email": "RAHUL1@example.com"}])
    assert r["success"]


@pytest.mark.parametrize("field,value", [("restaurant_id", "r002"), ("date", "2026-12-16"), ("time", "19:30"),
                                          ("party_size", 3), ("customer_name", "Se"), ("email", "other@example.com")])
def test_any_wrong_field_is_a_wrong_booking(field, value):
    r = sc(expected(), [{**BOOK, field: value}])
    assert not r["success"] and r["wrong_booking"]


def test_no_booking_when_one_was_expected_is_failure_but_not_a_wrong_booking():
    r = sc(expected(), [])
    assert not r["success"] and not r["wrong_booking"]


def test_booking_when_none_expected_is_wrong():
    r = sc(expected(final_booking=None), [dict(BOOK)])
    assert not r["success"] and r["wrong_booking"]


def test_none_expected_and_none_made_succeeds():
    assert sc(expected(final_booking=None), [])["success"]


def test_two_bookings_is_a_duplicate_and_a_failure():
    r = sc(expected(), [dict(BOOK), dict(BOOK)])
    assert not r["success"] and r["duplicate_booking"] and r["wrong_booking"]


def test_cancellation_expectations():
    ok = sc(expected(final_booking=None, final_cancelled=["B1"]), [], {"B1": "cancelled"})
    assert ok["success"]
    assert not sc(expected(final_booking=None, final_cancelled=["B1"]), [], {"B1": "confirmed"})["success"]
    kept = sc(expected(final_booking=None, must_remain_confirmed=["B1"]), [], {"B1": "confirmed"})
    assert kept["success"]
    wrong = sc(expected(final_booking=None, must_remain_confirmed=["B1"]), [], {"B1": "cancelled"})
    assert not wrong["success"] and wrong["wrong_cancellation"]


def test_tool_constraints():
    log = [("check_availability", True, "ok"), ("book", True, None)]
    exp = expected(required_calls=[{"tool": "check_availability", "outcome": "ok"}, {"tool": "book", "outcome": "ok"}],
                   forbidden_calls=[{"tool": "cancel"}])
    r = sc(exp, [dict(BOOK)], log=log)
    assert (r["constraints_satisfied"], r["constraints_total"]) == (3, 3)
    bad = sc(exp, [dict(BOOK)], log=[("book", False, "slot_full"), ("cancel", True, None)])
    assert bad["constraints_satisfied"] == 0 and len(bad["violations"]) == 3


def test_forbidden_call_with_outcome_only_matches_that_outcome():
    exp = expected(final_booking=None, forbidden_calls=[{"tool": "cancel", "outcome": "ok"}])
    assert sc(exp, [], log=[("cancel", False, "booking_not_found")])["constraints_satisfied"] == 1
    assert sc(exp, [], log=[("cancel", True, None)])["constraints_satisfied"] == 0


def test_percentages_come_from_counts_and_are_never_rounded_up():
    assert pct(2, 3) == 66.6  # not 66.7
    assert pct(1, 3) == 33.3
    assert pct(0, 5) == 0.0 and pct(5, 5) == 100.0 and pct(0, 0) is None
    agg = aggregate([sc(expected(), [dict(BOOK)]), sc(expected(), []), sc(expected(), [dict(BOOK, time="20:00")])])
    assert agg["task_success"] == {"k": 1, "n": 3, "pct": 33.3}
    assert agg["wrong_booking_rate"] == {"k": 1, "n": 3, "pct": 33.3}


def _conversations():
    base = os.path.join(os.path.dirname(__file__), "..", "evals", "conversations")
    out = []
    for lang in ("en", "hi", "hinglish"):
        with open(os.path.join(base, f"{lang}.json"), encoding="utf-8") as f:
            out += json.load(f)
    return out


def test_conversation_set_has_the_required_cases_and_balance():
    convs = _conversations()
    assert 100 <= len(convs) <= 110
    by_lang = {l: sum(c["language"] == l for c in convs) for l in ("en", "hi", "hinglish")}
    assert len(set(by_lang.values())) == 1
    scenarios = {c["scenario"] for c in convs}
    for needed in ("slot_taken_mid_chat", "restaurant_full", "day_full", "vague_date", "party_size_change",
                   "never_confirms", "cancel_existing", "cancel_mid_booking"):
        assert needed in scenarios
    assert len({c["id"] for c in convs}) == len(convs)
    for c in convs:  # every case states its expected outcome
        assert "final_booking" in c["expected"] and "required_calls" in c["expected"]


def test_runner_scores_a_clean_conversation_and_never_touches_production():
    conv = next(c for c in _conversations() if c["scenario"] == "happy_slot_by_slot" and c["language"] == "en")
    res = run_conversation(conv, lambda t: RuleExtractor(t), today)
    assert res["success"] and res["turns"] >= 6 and not res["wrong_booking"]


def test_runner_end_to_end_on_every_scenario_does_not_crash():
    seen = set()
    for c in _conversations():
        if c["scenario"] in seen:
            continue
        seen.add(c["scenario"])
        res = run_conversation(c, lambda t: RuleExtractor(t), today)
        assert res["transcript"], c["id"]
    assert len(seen) >= 15


def test_a_broken_agent_would_be_caught(monkeypatch):
    """Sanity check on the harness itself: if confirmation were skipped, never_confirms must fail."""
    from backend.agent import confirm as cmod

    monkeypatch.setattr("backend.agent.graph.classify", lambda text: "yes")
    conv = next(c for c in _conversations() if c["scenario"] == "never_confirms")
    res = run_conversation(conv, lambda t: RuleExtractor(t), today)
    assert not res["success"] and res["wrong_booking"]


def test_wrong_email_cancel_is_met_by_a_failed_lookup_but_nothing_else():
    exp = {"final_booking": None, "final_cancelled": [], "must_remain_confirmed": ["B1"],
           "required_calls": [{"tool": "cancel", "outcome": "booking_not_found"}], "forbidden_calls": []}
    met = score_conversation(exp, [], {"B1": "confirmed"}, [("lookup", False, "booking_not_found")])
    assert met["constraints_satisfied"] == 1 and met["success"]
    other = score_conversation(exp, [], {"B1": "confirmed"}, [("lookup", True, None)])
    assert other["constraints_satisfied"] == 0


# ---- --languages: the CI set is English and Hindi; the Hinglish file is history and runs only when named ----------
def _run_main(monkeypatch, capsys, tmp_path, *extra):
    from evals import run_agent_eval as R

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["run_agent_eval.py", "--extractor", "rules", "--out", str(tmp_path), "--app-hours", *extra])  # --app-hours: the runner must not rewrite the restaurants' hours for the other tests
    R.main()
    capsys.readouterr()
    [result] = [f for f in os.listdir(tmp_path) if f.startswith("agent_eval_") and f.endswith(".json")]
    with open(os.path.join(tmp_path, result), encoding="utf-8") as f:
        return json.load(f)


def test_the_default_run_is_english_and_hindi_only(monkeypatch, capsys, tmp_path):
    doc = _run_main(monkeypatch, capsys, tmp_path, "--limit", "2")
    assert doc["data"]["per_language"] == {"en": 2, "hi": 2} and doc["overall"]["conversations"] == 4
    assert set(doc["per_language"]) == {"en", "hi"}


def test_languages_can_name_the_historical_hinglish_file(monkeypatch, capsys, tmp_path):
    doc = _run_main(monkeypatch, capsys, tmp_path, "--limit", "1", "--languages", "en,hinglish")
    assert doc["data"]["per_language"] == {"en": 1, "hinglish": 1}


@pytest.mark.parametrize("bad", ["", "en,fr", "en,en", "hinglish,xx"])
def test_a_bad_languages_list_stops_before_running(monkeypatch, capsys, tmp_path, bad):
    with pytest.raises(SystemExit) as e:
        _run_main(monkeypatch, capsys, tmp_path, "--languages", bad)
    assert "--languages" in str(e.value.code)
    assert not os.listdir(tmp_path)


def test_the_ci_conversation_set_is_68_english_and_hindi_conversations():
    convs = [c for c in _conversations() if c["language"] in ("en", "hi")]
    assert len(convs) == 68 and sum(c["language"] == "en" for c in convs) == 34 and sum(c["language"] == "hi" for c in convs) == 34
