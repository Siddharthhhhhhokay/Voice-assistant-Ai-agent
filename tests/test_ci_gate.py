"""The CI eval gate (evals/ci_gate.py) with fake result files: it must go red on anything that is not at least as good as the baseline."""
import copy
import json

import pytest

from evals import ci_gate


def overall(n=102, ok=102, tools=183, wrong=0, dup=0, bad_cancel=0, tools_ok=None):
    return {"conversations": n, "task_success": {"k": ok, "n": n}, "tool_call_accuracy": {"k": tools if tools_ok is None else tools_ok, "n": tools},
            "wrong_booking_rate": {"k": wrong, "n": n}, "duplicate_bookings": dup, "wrong_cancellations": bad_cancel}


def result(**kw):
    return {"agent_under_test": {"extractor": "rules (deterministic RuleExtractor, no LLM)"}, "overall": overall(**kw),
            "failures": [], "not_run_ids": [], "stopped_early": None}


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    base = tmp_path / "baseline.json"
    base.write_text(json.dumps({"overall": overall()}))

    def put(doc, name="agent_eval_rules_2026-12-18.json"):
        p = tmp_path / name
        p.write_text(json.dumps(doc))
        return str(p)
    return str(base), put


def run(paths, doc):
    base, put = paths
    return ci_gate.main([put(doc), "--baseline", base])


def test_same_as_baseline_passes(paths, capsys):
    assert run(paths, result()) == 0
    assert "EVAL GATE: PASS" in capsys.readouterr().out


def test_better_than_baseline_passes(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    base = tmp_path / "b.json"
    base.write_text(json.dumps({"overall": overall(ok=100, tools_ok=180)}))
    res = tmp_path / "agent_eval_rules_x.json"
    res.write_text(json.dumps(result()))
    assert ci_gate.main([str(res), "--baseline", str(base)]) == 0


@pytest.mark.parametrize("kw", [{"wrong": 1, "ok": 101}, {"wrong": 1}, {"dup": 1}, {"bad_cancel": 1}])
def test_wrong_booking_duplicate_or_wrong_cancel_fails_even_if_success_is_unchanged(paths, kw, capsys):
    assert run(paths, result(**kw)) == 1
    assert "EVAL GATE: FAIL" in capsys.readouterr().out


def test_lower_task_success_fails(paths, capsys):
    assert run(paths, result(ok=101)) == 1
    out = capsys.readouterr().out
    assert "task success is below the baseline" in out and "101/102" in out


def test_lower_tool_call_accuracy_fails(paths):
    assert run(paths, result(tools_ok=182)) == 1


def test_different_number_of_conversations_fails(paths):
    assert run(paths, result(n=101, ok=101, tools=180)) == 1


def test_unfinished_run_fails(paths):
    doc = result()
    doc["not_run_ids"] = ["en-001"]
    assert run(paths, doc) == 1
    doc = result()
    doc["stopped_early"] = {"reason": "limit"}
    assert run(paths, doc) == 1


def test_model_extractor_fails(paths):
    doc = result()
    doc["agent_under_test"]["extractor"] = "groq llama + rule merge"
    assert run(paths, doc) == 1


def test_missing_file_is_an_error_not_green(paths, tmp_path, capsys):
    base, _ = paths
    assert ci_gate.main([str(tmp_path / "nope.json"), "--baseline", base]) == 2
    assert "not found" in capsys.readouterr().err


def test_empty_folder_and_two_files_are_errors(paths, tmp_path):
    base, put = paths
    folder = tmp_path / "out"
    folder.mkdir()
    assert ci_gate.main([str(folder), "--baseline", base]) == 2
    (folder / "agent_eval_rules_a.json").write_text(json.dumps(result()))
    (folder / "agent_eval_rules_a.transcripts.jsonl").write_text("{}\n")  # the transcripts file is ignored
    assert ci_gate.main([str(folder), "--baseline", base]) == 0
    (folder / "agent_eval_rules_b.json").write_text(json.dumps(result()))
    assert ci_gate.main([str(folder), "--baseline", base]) == 2


def test_broken_json_and_missing_fields_are_errors(paths, tmp_path):
    base, put = paths
    bad = tmp_path / "agent_eval_rules_bad.json"
    bad.write_text("{not json")
    assert ci_gate.main([str(bad), "--baseline", base]) == 2
    doc = result()
    del doc["overall"]["duplicate_bookings"]
    assert run(paths, doc) == 2


def test_missing_baseline_is_an_error(paths, tmp_path):
    _, put = paths
    assert ci_gate.main([put(result()), "--baseline", str(tmp_path / "none.json")]) == 2


def test_summary_goes_to_github_step_summary(paths, tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert run(paths, result(wrong=1)) == 1
    text = summary.read_text()
    assert "| Wrong bookings | 0 (always) | 1 |" in text and "FAIL" in text


def test_write_baseline_copies_the_numbers_and_refuses_a_bad_run(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    good = tmp_path / "good.json"
    doc = result(ok=101, tools_ok=181)
    doc.update({"git_sha": "abc", "date": "2026-12-19"})
    good.write_text(json.dumps(doc))
    out = tmp_path / "new_baseline.json"
    assert ci_gate.main(["--write-baseline", str(good), "--baseline", str(out)]) == 0
    written = json.loads(out.read_text())
    assert written["overall"]["task_success"]["k"] == 101 and written["source_git_sha"] == "abc"
    assert written["source_result"] == "good.json"  # outside the repo: the name only, never a machine path
    assert ci_gate.main([str(good), "--baseline", str(out)]) == 0  # a result equal to the new baseline passes

    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(result(wrong=1)))
    out2 = tmp_path / "other.json"
    assert ci_gate.main(["--write-baseline", str(bad), "--baseline", str(out2)]) == 2
    assert not out2.exists()


def test_committed_baseline_is_complete_and_clean():
    base = ci_gate.read_numbers(copy.deepcopy(ci_gate.load_json(ci_gate.BASELINE)), "baseline")
    assert base["wrong"] == 0 and base["duplicates"] == 0 and base["bad_cancels"] == 0
    assert base["success"][1] == base["n"] == 68  # English and Hindi only, since 2026-12-21
