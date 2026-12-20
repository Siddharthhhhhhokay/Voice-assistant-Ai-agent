"""The eval side of the two modes: --mode mapping, unverified reporting, --max-conversations, the --yes guard and the messy-input run.
Everything uses fake extractors; no network, no model, no key."""
import json
import os
from datetime import date

import pytest

from backend.agent.nlu import RuleExtractor
from evals import modes_eval, run_agent_eval, run_messy_input
from evals.run_agent_eval import run_conversation

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(HERE, "messy_sample_cases.jsonl")
TODAY = lambda: date(2026, 12, 14)  # noqa: E731


@pytest.fixture(autouse=True)
def no_network_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("VAIU_MODEL_RUNTIME", raising=False)


@pytest.fixture(autouse=True)
def restore_restaurant_hours():
    """run_agent_eval.main() sets uniform 12:00-23:00 hours on the shared seed data (eval mode); put them back for the other tests."""
    import copy

    from backend.booking import seed
    saved = copy.deepcopy(seed.DETAILS)
    yield
    seed.DETAILS.clear()
    seed.DETAILS.update(saved)


def en_conv(i=0):
    with open(os.path.join(os.path.dirname(HERE), "evals", "conversations", "en.json"), encoding="utf-8") as f:
        return json.load(f)[i]


# ---------------------------------------------------------------- mode mapping

def test_mode_to_extractor_names():
    assert modes_eval.MODE_TO_EXTRACTOR == {"rules": "rules", "cloud": "groq", "local": "hybrid"}  # local = as the app builds it
    assert modes_eval.mode_of("groq") == "cloud" and modes_eval.mode_of("hybrid_nodatefill") is None


def test_mode_builds_the_extractor_the_app_uses(monkeypatch):
    made = {}

    class FakeGroq:
        def __init__(self, today, strict=False):
            made["cloud"] = {"strict": strict}

    class FakeHybrid:
        def __init__(self, today, strict=False, fill_date=True):
            made["local"] = {"strict": strict, "fill_date": fill_date}

    monkeypatch.setattr("backend.llm.groq_extractor.GroqExtractor", FakeGroq)
    monkeypatch.setattr("backend.llm.lora_extractor.HybridExtractor", FakeHybrid)
    f, label = run_agent_eval.make_factory("rules")
    assert isinstance(f(TODAY), RuleExtractor) and label.startswith("rules")
    f, label = run_agent_eval.make_factory(modes_eval.MODE_TO_EXTRACTOR["cloud"])
    f(TODAY)
    assert made["cloud"] == {"strict": True} and label.startswith("groq")
    f, label = run_agent_eval.make_factory(modes_eval.MODE_TO_EXTRACTOR["local"])
    f(TODAY)
    assert made["local"] == {"strict": True, "fill_date": True} and "runtime=torch" in label


def test_local_mode_honours_model_runtime(monkeypatch):
    monkeypatch.setenv("VAIU_MODEL_RUNTIME", "mlx")
    assert "runtime=mlx" in modes_eval.extractor_factory("local")[1]
    monkeypatch.setenv("VAIU_MODEL_RUNTIME", "bogus")
    with pytest.raises(ValueError):
        modes_eval.extractor_factory("local")


def test_mode_and_extractor_must_agree(tmp_path):
    with pytest.raises(SystemExit):
        run_agent_eval.main(["--mode", "cloud", "--extractor", "rules", "--out", str(tmp_path)])
    # the same thing said twice is fine
    assert run_agent_eval.main(["--mode", "rules", "--extractor", "rules", "--max-conversations", "1", "--out", str(tmp_path)]) is None


def doc_in(path):
    names = [n for n in os.listdir(path) if n.endswith(".json")]
    assert len(names) == 1, names
    with open(os.path.join(path, names[0]), encoding="utf-8") as f:
        return names[0], json.load(f)


def test_extractor_flag_still_works_and_records_the_mode(tmp_path):
    run_agent_eval.main(["--extractor", "rules", "--max-conversations", "2", "--out", str(tmp_path)])
    name, doc = doc_in(tmp_path)
    assert name.startswith("agent_eval_rules_") and doc["mode"] == "rules" and doc["mode_chosen_by"] == "--extractor"


def test_mode_is_recorded_and_default_languages_are_en_hi(tmp_path):
    run_agent_eval.main(["--mode", "rules", "--limit", "2", "--out", str(tmp_path)])
    _, doc = doc_in(tmp_path)
    assert doc["mode"] == "rules" and doc["mode_chosen_by"] == "--mode"
    assert set(doc["per_language"]) == {"en", "hi"} and doc["data"]["conversations"] == 4
    assert doc["unverified"]["agent_reported_unverified"] is True  # the agent reports its unverified list (empty with the rules)
    assert doc["unverified"]["overall"]["unverified_values"] == 0


# ---------------------------------------------------------------- unverified counting

class FlagAgent(run_agent_eval.BookingAgent):
    """The real agent, with "unverified" added to the chat output the way the modes contract says."""
    FLAGGED = []

    def chat(self, *a, **k):
        out = super().chat(*a, **k)
        out["unverified"] = list(self.FLAGGED) if out["stage"] == "awaiting_confirm" else []
        return out


class WrongPartyRules(RuleExtractor):
    """Reads the party size one too high, as a model could."""

    def extract(self, text, asking=None):
        s = super().extract(text, asking)
        if s.party_size is not None and s.party_size < 20:
            s.party_size += 1
        return s


@pytest.fixture
def flagged_agent(monkeypatch):
    monkeypatch.setattr(run_agent_eval, "BookingAgent", FlagAgent)

    def set_flags(*fields):
        FlagAgent.FLAGGED = list(fields)
    yield set_flags
    FlagAgent.FLAGGED = []


def test_unverified_correct_values_are_counted_correct(flagged_agent):
    flagged_agent("city", "date", "time", "party_size")  # all four are what the booking expects (en-001: Mumbai, 5, 2026-12-18, 20:30)
    r = run_conversation(en_conv(), lambda t: RuleExtractor(t), TODAY)
    assert r["success"] and r["reports_unverified"]
    assert (r["unverified_values"], r["unverified_correct"], r["unverified_unchecked"]) == (4, 4, 0)
    assert r["wrong_booking_with_unverified_readback"] is False


def test_unverified_wrong_value_is_not_counted_correct(flagged_agent):
    flagged_agent("city", "party_size")
    r = run_conversation(en_conv(), lambda t: WrongPartyRules(t), TODAY)
    assert r["wrong_booking"] and not r["success"]
    assert (r["unverified_values"], r["unverified_correct"]) == (2, 1)  # the city is right, the party size is not
    assert r["wrong_booking_with_unverified_readback"] is True  # the wrong field was among the read-back values


def test_wrong_booking_whose_wrong_field_was_not_flagged_is_not_a_readback(flagged_agent):
    flagged_agent("city", "date")  # the party size is wrong, but it was not flagged: the user was not shown it as uncertain
    r = run_conversation(en_conv(), lambda t: WrongPartyRules(t), TODAY)
    assert r["wrong_booking"]
    assert (r["unverified_values"], r["unverified_correct"]) == (2, 2)
    assert r["wrong_booking_with_unverified_readback"] is False


def test_no_unverified_when_agent_reports_nothing():
    r = run_conversation(en_conv(), lambda t: RuleExtractor(t), TODAY)
    assert r["unverified_values"] == 0 and r["reports_unverified"] is True and r["success"]  # reported, and empty with the rules


def test_unverified_is_read_at_the_final_summary_only(flagged_agent):
    flagged_agent()  # nothing flagged at the summary
    r = run_conversation(en_conv(), lambda t: RuleExtractor(t), TODAY)
    assert r["unverified_values"] == 0 and r["reports_unverified"] is True


def test_unverified_report_pure():
    exp = {"restaurant_id": "r004", "date": "2026-12-18", "time": "20:30", "party_size": 5, "customer_name": "Priya Shah", "email": "p@x.com"}
    look = lambda rid: {"city": "Mumbai", "cuisine": "Italian"}  # noqa: E731
    snap = {"unverified": ["city", "cuisine", "party_size", "booking_id", "customer_name"],
            "slots": {"city": "mumbai", "cuisine": "Thai", "party_size": "5", "booking_id": "bk_x", "customer_name": "priya shah"}}
    rep = modes_eval.unverified_report(snap, exp, [], False, look)
    assert (rep["unverified_values"], rep["unverified_correct"], rep["unverified_unchecked"]) == (5, 3, 1)  # cuisine wrong, booking_id unchecked
    # no booking expected: nothing can be compared
    rep = modes_eval.unverified_report(snap, None, [{"party_size": 2}], True, look)
    assert rep["unverified_correct"] == 0 and rep["unverified_unchecked"] == 5 and rep["wrong_booking_with_unverified_readback"] is False
    # a wrong restaurant is read back when the city or the cuisine was unverified
    rep = modes_eval.unverified_report(snap, exp, [{**exp, "restaurant_id": "r999"}], True, look)
    assert rep["wrong_booking_with_unverified_readback"] is True
    assert modes_eval.unverified_report(None, exp, [{**exp, "date": "2026-12-19"}], True, look)["wrong_booking_with_unverified_readback"] is False


def test_aggregate_unverified_totals():
    rs = [{"unverified_values": 2, "unverified_correct": 1, "unverified_unchecked": 0, "wrong_booking": True, "wrong_booking_with_unverified_readback": True},
          {"unverified_values": 0, "unverified_correct": 0, "unverified_unchecked": 0, "wrong_booking": True, "wrong_booking_with_unverified_readback": False},
          {"unverified_values": 1, "unverified_correct": 1, "unverified_unchecked": 0, "wrong_booking": False}]
    a = modes_eval.aggregate_unverified(rs)
    assert a == {"unverified_values": 3, "unverified_correct": 2, "unverified_unchecked": 0, "conversations_with_unverified": 2,
                 "wrong_bookings": 2, "wrong_bookings_with_unverified_readback": 1}


# ---------------------------------------------------------------- the cloud guard, --max-conversations

@pytest.fixture
def fake_cloud(monkeypatch):
    """--mode cloud with a rules-backed fake in place of Groq. Records whether it was asked to build an extractor."""
    calls = {"built": 0}

    def fake_make_factory(name):
        calls["built"] += 1
        return (lambda t: RuleExtractor(t)), "fake groq"
    monkeypatch.setattr(run_agent_eval, "make_factory", fake_make_factory)
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    return calls


def test_cloud_needs_yes(tmp_path, fake_cloud, capsys):
    with pytest.raises(SystemExit) as e:
        run_agent_eval.main(["--mode", "cloud", "--max-conversations", "4", "--out", str(tmp_path)])
    assert "--yes" in str(e.value)
    assert fake_cloud["built"] == 0 and os.listdir(tmp_path) == []
    out = capsys.readouterr().out
    assert "4 conversations" in out and "24 calls" in out  # the plan is printed before anything runs
    assert "not-a-real-key" not in out


def test_cloud_over_the_free_quota_is_refused_even_with_yes(tmp_path, fake_cloud):
    with pytest.raises(SystemExit) as e:
        run_agent_eval.main(["--mode", "cloud", "--yes", "--out", str(tmp_path)])  # 68 conversations x 6 > 100
    assert "free quota" in str(e.value) and "16" in str(e.value)
    assert fake_cloud["built"] == 0


def test_cloud_with_yes_within_quota_runs_and_records_the_plan(tmp_path, fake_cloud):
    run_agent_eval.main(["--mode", "cloud", "--max-conversations", "4", "--yes", "--out", str(tmp_path)])
    _, doc = doc_in(tmp_path)
    assert doc["mode"] == "cloud" and doc["planned"] == {"conversations": 4, "max_conversations": 4, "finished": 4, "groq_calls_planned": 24}
    assert doc["stopped_early"] is None
    assert set(doc["per_language"]) == {"en", "hi"}
    assert all(doc["per_language"][l]["conversations"] == 2 for l in ("en", "hi"))  # cloud interleaves, so a cut still covers both


def test_extractor_groq_has_the_same_guard(tmp_path, fake_cloud):
    with pytest.raises(SystemExit):
        run_agent_eval.main(["--extractor", "groq", "--max-conversations", "2", "--out", str(tmp_path)])
    assert fake_cloud["built"] == 0


def test_free_tier_stop_keeps_finished_conversations(tmp_path, monkeypatch):
    class DailyLimitReached(Exception):
        pass

    seen = []

    class Dying(RuleExtractor):
        def extract(self, text, asking=None):
            seen.append(1)
            if len(seen) > 8:
                raise DailyLimitReached("RateLimitError")
            return super().extract(text, asking)
    monkeypatch.setattr(run_agent_eval, "make_factory", lambda n: ((lambda t: Dying(t)), "fake"))
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    run_agent_eval.main(["--mode", "cloud", "--max-conversations", "10", "--yes", "--out", str(tmp_path)])
    _, doc = doc_in(tmp_path)
    s = doc["stopped_early"]
    assert 0 < s["finished_conversations"] < 10 and s["planned_conversations"] == 10
    assert doc["planned"]["finished"] == s["finished_conversations"] == len(doc["completed_ids"])
    assert len(doc["not_run_ids"]) >= 1  # the cut-off one is not scored and not counted as a failure


def test_max_conversations_caps_a_local_style_run(tmp_path):
    run_agent_eval.main(["--mode", "rules", "--max-conversations", "5", "--out", str(tmp_path)])
    _, doc = doc_in(tmp_path)
    assert len(doc["completed_ids"]) == 5 and doc["planned"]["max_conversations"] == 5


def test_cloud_plan_numbers():
    p = modes_eval.cloud_plan(16, 6)
    assert p["planned_calls"] == 96 and p["within_quota"] and p["max_units_in_quota"] == 16
    assert not modes_eval.cloud_plan(17, 6)["within_quota"]
    assert modes_eval.cloud_guard(10, 1, "rows", False, out=lambda *a: None) is not None


# ---------------------------------------------------------------- messy input

def test_loader_accepts_text_aliases_and_gold_aliases():
    rows, skipped = run_messy_input.load_cases(SAMPLE)
    assert skipped == [] and len(rows) == 5
    assert [r["text"] for r in rows][:3] == ["table for 4 in mumbai tomorrow 8pm", "book italian for five people friday half past eight",
                                              "hmm maybe something nice, not sure when"]
    assert rows[1]["expected"] == {"cuisine": "Italian", "party_size": 5, "time": "20:30"}  # "people" -> party_size
    assert rows[2]["expected"] == {"city": None, "date": None} and rows[2]["id"] == "row-3"
    assert rows[3]["expected"]["customer_name"] == "Priya Shah" and rows[3]["asking"] == "customer_name"
    assert rows[4]["expected"] is None


def test_loader_skips_bad_lines(tmp_path):
    p = tmp_path / "c.jsonl"
    p.write_text('{"text": "ok"}\nnot json\n[1]\n{"other": 1}\n\n"a bare string"\n', encoding="utf-8")
    rows, skipped = run_messy_input.load_cases(str(p))
    assert [r["text"] for r in rows] == ["ok", "a bare string"]
    assert [s["line"] for s in skipped] == [2, 3, 4]


class FakeSlots(dict):
    """What an extractor returns, with an unverified list; a dict works for the scorer."""


def test_score_row_correct_missed_wrong_and_unverified():
    exp = {"city": "Mumbai", "party_size": 4, "time": "20:00", "date": "2026-12-15", "cuisine": None, "customer_name": "Priya Shah"}
    got = FakeSlots(city="mumbai", party_size=5, time="8pm", date=None, cuisine="Thai", booking_id="bk_x", unverified=["party_size", "cuisine", "booking_id"])
    r = run_messy_input.score_row(exp, got)
    assert r["verdicts"] == {"city": "correct", "party_size": "wrong", "time": "correct", "date": "missed", "cuisine": "wrong", "customer_name": "missed"}
    assert r["extra"] == ["booking_id"]
    assert r["unverified_counts"] == {"values": 3, "correct": 0, "wrong": 2, "unchecked": 1}
    assert sorted(r["wrong_flagged_unverified"]) == ["cuisine", "party_size"] and r["wrong_silent"] == []
    silent = run_messy_input.score_row({"party_size": 4}, FakeSlots(party_size=5, unverified=[]))
    assert silent["wrong_silent"] == ["party_size"]


def test_score_row_reads_slots_objects_and_defaults_to_no_unverified():
    r = run_messy_input.score_row({"city": "Mumbai"}, RuleExtractor(TODAY).extract("a table in Mumbai for 4"))
    assert r["verdicts"] == {"city": "correct"} and r["extra"] == ["party_size"] and r["unverified"] == []


def test_norm_time():
    n = run_messy_input.norm_time
    assert n("8:30 pm") == n("20:30") == n("20:30:00") == "20:30" and n("8pm") == "20:00" and n("12am") == "00:00"


def test_messy_missing_file_prints_where_and_exits_zero(tmp_path, capsys):
    rc = run_messy_input.main(["--cases", str(tmp_path / "nope.jsonl"), "--out", str(tmp_path)])
    assert rc == 0 and "nope.jsonl" in capsys.readouterr().out and os.listdir(tmp_path) == []
    assert run_messy_input.DEFAULT_CASES.endswith(os.path.join("vaiu-plan", "messy-input-test", "sample_cases.jsonl"))


def test_messy_run_per_mode_writes_a_dated_file(tmp_path):
    class Flagging:
        """A pretend model: reads the party size one too high and flags it unverified."""

        def __init__(self, today):
            self.rules = RuleExtractor(today)

        def extract(self, text, asking=None):
            s = self.rules.extract(text, asking).model_dump()
            if s["party_size"]:
                s["party_size"] += 1
                s["unverified"] = ["party_size"]
            return FakeSlots(s)
    fakes = {"rules": ((lambda t: RuleExtractor(t)), "rules"), "local": ((lambda t: Flagging(t)), "fake local")}
    rc = run_messy_input.main(["--cases", SAMPLE, "--modes", "rules,local", "--out", str(tmp_path)], factories=fakes)
    assert rc == 0
    names = [n for n in os.listdir(tmp_path) if n.startswith("messy_input_rules-local_")]
    assert len(names) == 1 and names[0].endswith(".json") and names[0][-15:-5].count("-") == 2  # dated
    with open(tmp_path / names[0], encoding="utf-8") as f:
        doc = json.load(f)
    assert doc["rows"] == 5 and set(doc["per_mode"]) == {"rules", "local"}
    a, b = doc["per_mode"]["rules"], doc["per_mode"]["local"]
    assert a["correct"] + a["missed"] + a["wrong"] == b["correct"] + b["missed"] + b["wrong"]  # the same slots are scored in each mode
    assert a["unverified_values"] == 0
    assert b["unverified_values"] >= 1 and b["unverified_wrong"] == b["wrong_flagged_unverified"] >= 1 and b["wrong_silent"] <= a["wrong_silent"] + b["wrong"]
    # a second run on the same day does not overwrite it
    assert run_messy_input.main(["--cases", SAMPLE, "--modes", "rules,local", "--out", str(tmp_path)], factories=fakes) == 1


def test_messy_cloud_needs_yes_and_stays_in_quota(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    assert run_messy_input.main(["--cases", SAMPLE, "--modes", "cloud", "--out", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "5 rows" in out and "--yes" in out and os.listdir(tmp_path) == []
    assert run_messy_input.main(["--cases", SAMPLE, "--modes", "cloud", "--yes", "--free-quota", "3", "--out", str(tmp_path)]) == 1
    assert "over the free quota" in capsys.readouterr().out


def test_messy_unavailable_mode_is_recorded_not_fatal(tmp_path):
    def boom(t):
        raise FileNotFoundError("adapter missing")
    fakes = {"rules": ((lambda t: RuleExtractor(t)), "rules"), "local": (boom, "fake local")}
    assert run_messy_input.main(["--cases", SAMPLE, "--modes", "rules,local", "--out", str(tmp_path)], factories=fakes) == 0
    doc = json.load(open(os.path.join(tmp_path, os.listdir(tmp_path)[0]), encoding="utf-8"))
    assert doc["per_mode"]["local"]["unavailable"].startswith("FileNotFoundError") and doc["per_mode"]["rules"]["rows"] == 5
