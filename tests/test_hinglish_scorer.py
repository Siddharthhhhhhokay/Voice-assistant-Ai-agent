"""The held-out scorer (evals/run_hinglish_heldout.py), tested with fake model answers and made-up sentences.

No Groq call, no LoRA model load, no key. The real held-out set is only read as a file here (never run through an extractor).
"""
import json
import os

import pytest

from evals import run_hinglish_heldout as H

# made-up sentences, none from the held-out set
ROWS = [
    {"id": "t1", "text": "kal 7 baje 2 log"},
    {"id": "t2", "text": "hello there"},
    {"id": "t3", "text": "next Friday ko table chahiye"},
    {"id": "t4", "text": "kuch bhi"},
]


def gold_item(gold=None, not_scored=None):
    g, ns = dict(gold or {}), dict(not_scored or {})
    for f in H.FIELDS:
        if f not in g and f not in ns:
            g[f] = None
    for f in ns:
        g.pop(f, None)
    return {"gold": g, "not_scored": ns, "judgement": []}


def out(**kw):
    return H.norm_output(kw)


# ---------------------------------------------------------------- one cell

def test_options_gold_correct_only_when_both_dates_come_back_as_options():
    gold = {"options": ["2026-12-18", "2026-12-25"]}
    assert H.score_cell("date", gold, out(date_options=["2026-12-25", "2026-12-18"])) == ("correct", "")


def test_options_gold_picking_one_date_is_wrong_even_if_it_is_one_of_the_two():
    gold = {"options": ["2026-12-18", "2026-12-25"]}
    assert H.score_cell("date", gold, out(date="2026-12-18")) == ("wrong", "picked_one_of_options")
    assert H.score_cell("date", gold, out(date="2026-12-19")) == ("wrong", "different")


def test_options_gold_other_options_wrong_and_nothing_missed():
    gold = {"options": ["2026-12-18", "2026-12-25"]}
    assert H.score_cell("date", gold, out(date_options=["2026-12-18", "2026-12-26"])) == ("wrong", "options_mismatch")
    assert H.score_cell("date", gold, out()) == ("missed", "")


def test_single_date_gold_options_only_is_missed_not_wrong():
    # the extractor asked instead of choosing: not a wrong value
    assert H.score_cell("date", "2026-12-25", out(date_options=["2026-12-18", "2026-12-25"])) == ("missed", "asked_with_options")


def test_missed_versus_wrong():
    assert H.score_cell("party_size", 4, out()) == ("missed", "")
    assert H.score_cell("party_size", 4, out(party_size=6)) == ("wrong", "different")
    assert H.score_cell("party_size", 4, out(party_size="4")) == ("correct", "")
    assert H.score_cell("time", "20:00", out(time="20:00")) == ("correct", "")
    assert H.score_cell("time", "20:00", out(time="8:00")) == ("wrong", "different")  # format must be HH:MM


def test_spurious_value_where_gold_has_none_is_wrong():
    assert H.score_cell("city", None, out(city="Pune")) == ("wrong", "spurious")
    assert H.score_cell("date", None, out(date="2026-12-15")) == ("wrong", "spurious")
    assert H.score_cell("date", None, out(date_options=["2026-12-18", "2026-12-25"])) == ("wrong", "spurious_options")
    assert H.score_cell("city", None, out()) == ("absent_ok", "")


def test_text_normalisation():
    assert H.score_cell("city", "delhi", out(city=" Delhi ")) == ("correct", "")
    assert H.score_cell("customer_name", "Rohan Mehta", out(customer_name="rohan  MEHTA")) == ("correct", "")
    assert H.score_cell("customer_name", "Anaya", out(customer_name="Ananya")) == ("wrong", "different")
    assert H.score_cell("email", "a@b.co", out(email="A@B.co")) == ("correct", "")
    assert H.score_cell("cuisine", "italian", out(cuisine="")) == ("missed", "")  # blank string is no value


def test_not_scored_cells_are_ignored_whatever_the_output():
    item = gold_item({"party_size": 2}, {"city": "implied city, not scored"})
    cells = H.score_sentence(item, {"party_size": 2, "city": "mumbai"})
    assert cells["city"]["category"] == "not_scored" and cells["party_size"]["category"] == "correct"


# ---------------------------------------------------------------- a stored answer on its own

def test_alone_parses_fences_and_drops_invalid_values():
    raw = '```json\n{"party_size": 40, "city": "Pune", "date": "2026-12-15", "time": null, "cancel": true}\n```'
    slots, info = H.alone_slots(raw)
    assert slots == {"city": "Pune", "date": "2026-12-15"}  # party_size 40 fails Slots (max 20); cancel is not scored
    assert info == {"status": "ok", "invalid_fields": ["party_size"]}


@pytest.mark.parametrize("raw,status", [("sorry, no", "invalid_json"), ("[1, 2]", "not_an_object"), (None, "call_error"), ("", "invalid_json")])
def test_alone_invalid_answers_give_nothing(raw, status):
    slots, info = H.alone_slots(raw)
    assert slots == {} and info["status"] == status


# ---------------------------------------------------------------- the versions, from stored answers

def fake_calls(groq, lora):
    def entry(d):
        return {"warmup": {"ok": True, "latency_s": 1.0},
                "per_id": {i: ({"raw": r, "error": None, "latency_s": 0.5} if r is not None else {"raw": None, "error": "RuntimeError", "latency_s": 0.1})
                           for i, r in d.items()}}
    return {"groq": entry(groq), "lora": entry(lora)}


GOLD = {"meta": {}, "items": {
    "t1": gold_item({"date": "2026-12-15", "time": "19:00", "party_size": 2}),
    "t2": gold_item(),
    "t3": gold_item({"date": {"options": ["2026-12-18", "2026-12-25"]}}),
    "t4": gold_item({}, {f: "not scored" for f in H.FIELDS}),
}}


def test_versions_from_stored_answers():
    calls = fake_calls(
        groq={"t1": '{"date": "2026-12-15", "time": "19:00", "party_size": 2}',
              "t2": '{"date": "2026-12-25", "city": "pune"}',  # invented: the text says nothing
              "t3": '{"date": "2026-12-18"}',  # picks one of two
              "t4": "not json"},
        lora={"t1": '{"party_size": 3}', "t2": "{}", "t3": '{"date": "2026-12-25"}', "t4": None})
    res = H.score_all(ROWS, GOLD, calls)
    v = res["versions"]
    # rules alone know the dates, times, sizes in these made-up sentences, and ask about "next Friday"
    assert v["rules"]["by_field"]["date"]["correct"] == 2  # t1 and t3 (options)
    assert v["rules"]["total"]["wrong"] == 0
    # the model alone: invented date and city on t2 are wrong; picking one date on t3 is wrong
    ga = v["groq_alone"]
    assert ga["wrong_by_kind"] == {"spurious": 2, "picked_one_of_options": 1}
    assert ga["by_field"]["date"]["correct"] == 1 and ga["sentences"]["with_at_least_one_wrong"] == 2
    # with the project's merge (backend/llm/merge.py, changed 2026-12-21) an invented date or city is no longer dropped: it is used
    # and marked unverified (the agent reads it back before booking), so both invented values on t2 count as wrong values here;
    # next Friday (t3) stays a question
    gr = v["groq_rules"]
    assert gr["wrong_cells"] == [{"id": "t2", "field": "date", "kind": "spurious", "gold": None, "output": "2026-12-25"},
                                 {"id": "t2", "field": "city", "kind": "spurious", "gold": None, "output": "pune"}]
    assert gr["by_field"]["date"]["wrong"] == 1 and gr["sentences"]["all_scored_fields_correct"] == 2
    # lora alone: t1 size 3 is wrong (gold 2), date/time missed; t3 picks 25th: wrong
    la = v["lora_alone"]
    assert la["by_field"]["party_size"]["wrong"] == 1
    assert la["by_field"]["date"]["missed"] == 1 and la["by_field"]["date"]["wrong"] == 1
    # a failed call (t4 for the LoRA model) leaves that sentence out of the LoRA versions and is warned about
    assert res["call_status"]["lora"]["failed_ids"] == ["t4"] and res["warnings"]
    assert v["lora_alone"]["n_sentences"] == 3 and v["lora_rules"]["n_sentences"] == 3 and v["rules"]["n_sentences"] == 4
    assert v["lora_rules"]["by_field"]["date"]["correct"] >= 1
    # t4 is all not scored, so it is not in the sentence denominator
    assert v["rules"]["sentences"]["scored"] == 3 and v["groq_rules"]["sentences"]["scored"] == 3
    assert set(v) == set(H.VERSIONS)


def test_hybrid_does_not_fill_a_date_only_the_model_found():
    rows = [{"id": "t5", "text": "table for two in pune"}]
    gold = {"items": {"t5": gold_item({"party_size": 2, "city": "pune"})}}
    calls = fake_calls({"t5": '{"date": "2026-12-20"}'}, {"t5": '{"date": "2026-12-20", "city": "pune"}'})
    v = H.score_all(rows, gold, calls)["versions"]
    assert v["hybrid_nodatefill"]["by_field"]["date"]["absent_ok"] == 1  # dropped: the agent would ask
    assert v["lora_alone"]["by_field"]["date"]["wrong"] == 1  # alone, the invented date is wrong


def test_only_versions_with_stored_answers_are_scored():
    calls = {"groq": fake_calls({"t1": "{}", "t2": "{}", "t3": "{}", "t4": "{}"}, {})["groq"]}
    res = H.score_all(ROWS, GOLD, calls)
    assert set(res["versions"]) == {"rules", "groq_rules", "groq_alone"}


def test_sentence_counts():
    cells = {
        "a": {f: {"category": "correct", "kind": "", "gold": 1, "output": 1} for f in H.FIELDS},
        "b": {**{f: {"category": "absent_ok", "kind": "", "gold": None, "output": None} for f in H.FIELDS},
              "city": {"category": "wrong", "kind": "spurious", "gold": None, "output": "x"}},
        "c": {**{f: {"category": "absent_ok", "kind": "", "gold": None, "output": None} for f in H.FIELDS},
              "time": {"category": "missed", "kind": "", "gold": "20:00", "output": None}},
        "d": {f: {"category": "not_scored", "kind": "", "gold": None, "output": None} for f in H.FIELDS},
    }
    s = H.summarise_version(cells)
    assert s["sentences"] == {"scored": 3, "all_scored_fields_correct": 1, "with_at_least_one_wrong": 1}
    assert s["total"]["wrong"] == 1 and s["total"]["missed"] == 1 and s["total"]["not_scored"] == 7
    assert s["wrong_cells"] == [{"id": "b", "field": "city", "kind": "spurious", "gold": None, "output": "x"}]


# ---------------------------------------------------------------- calling (with fake model functions)

def test_run_calls_one_call_per_sentence_plus_one_warmup_and_stores_errors():
    seen = []

    def groq(system, user):
        seen.append(user)
        if user == "hello there":
            raise TimeoutError("slow")
        return '{"party_size": 2}'
    recs = []
    calls = H.run_calls(ROWS, {"groq": groq}, sink=recs.append, pace={})
    assert seen[0] == H.WARMUP_TEXT and seen[1:] == [r["text"] for r in ROWS]  # warm-up first, then each sentence once, in order
    assert len(seen) == len(ROWS) + 1
    assert calls["groq"]["per_id"]["t2"]["raw"] is None and calls["groq"]["per_id"]["t2"]["error"] == "TimeoutError"
    assert calls["groq"]["per_id"]["t1"]["latency_s"] >= 0 and len(recs) == len(ROWS)


def test_run_calls_system_prompt_has_the_fixed_date():
    systems = []
    H.run_calls(ROWS[:1], {"lora": lambda s, u: systems.append(s) or "{}"}, pace={})
    assert "Today's date is 2026-12-14" in systems[0] and "last asked about: nothing" in systems[0]


def test_warmup_text_is_not_in_the_real_set():
    assert all(r["text"].strip().lower() != H.WARMUP_TEXT.lower() for r in H.load_set())


def test_a_fatal_warmup_error_stops_the_run():
    class AuthenticationError(Exception):
        pass

    def bad(system, user):
        raise AuthenticationError("no")
    with pytest.raises(H.WarmupFailed):
        H.run_calls(ROWS, {"groq": bad}, pace={})


# ---------------------------------------------------------------- latency and files

def test_latency_stats_nearest_rank():
    vals = [float(i) for i in range(1, 21)]  # 1..20
    d = H.latency_stats(vals)
    assert d["median_s"] == 10.5 and d["p95_s"] == 19.0 and d["n"] == 20 and d["max_s"] == 20.0
    assert H.latency_stats([]) == {"n": 0, "median_s": None, "p95_s": None, "max_s": None}


def test_latency_uses_only_successful_calls():
    calls = fake_calls({"t1": "{}", "t2": None, "t3": "{}", "t4": "{}"}, {})
    assert H.call_latencies(calls, "groq") == [0.5, 0.5, 0.5]


def test_unique_path_never_overwrites(tmp_path):
    p = str(tmp_path / "r.json")
    assert H.unique_path(p) == p
    open(p, "w").close()
    assert H.unique_path(p) == str(tmp_path / "r.2.json")
    open(str(tmp_path / "r.2.json"), "w").close()
    assert H.unique_path(p) == str(tmp_path / "r.3.json")


# ---------------------------------------------------------------- --from: recompute from stored answers only

@pytest.fixture
def stored(tmp_path, monkeypatch):
    set_p, gold_p = tmp_path / "set.jsonl", tmp_path / "gold.json"
    set_p.write_text("\n".join(json.dumps(r) for r in ROWS), encoding="utf-8")
    gold_p.write_text(json.dumps(GOLD), encoding="utf-8")
    calls = fake_calls(
        groq={"t1": '{"date": "2026-12-15", "time": "19:00", "party_size": 2}', "t2": '{"city": "pune"}', "t3": "{}", "t4": "{}"},
        lora={"t1": '{"party_size": 2}', "t2": "{}", "t3": "{}", "t4": "{}"})
    result = H.build_result(ROWS, GOLD, calls, {"tag": "unit", "n_sentences": len(ROWS)})
    res_p = tmp_path / "hinglish_heldout_unit_2026-12-18.json"
    res_p.write_text(json.dumps(result), encoding="utf-8")
    return str(res_p), str(set_p), str(gold_p), result


def test_from_recomputes_the_same_scores_without_any_call(stored, monkeypatch):
    res_p, set_p, gold_p, first = stored

    def boom(*a, **k):
        raise AssertionError("a model call was attempted")
    monkeypatch.setattr(H, "run_calls", boom)
    import sys
    import types
    fake_groq = types.ModuleType("groq")
    fake_groq.Groq = boom  # building a real Groq client would fail the test
    monkeypatch.setitem(sys.modules, "groq", fake_groq)
    import backend.llm.lora_extractor as le
    monkeypatch.setattr(le, "_model", boom)  # loading the LoRA model would fail the test
    before = open(res_p, "rb").read()
    again, out = H.rescore(res_p, gold_p, set_p)
    assert again["scores"]["versions"] == first["scores"]["versions"]
    assert again["calls"] == first["calls"] and again["run"]["rescored_from"] == os.path.basename(res_p)
    assert out != res_p and os.path.exists(out) and open(res_p, "rb").read() == before  # original untouched
    out2 = H.rescore(res_p, gold_p, set_p)[1]
    assert out2 != out and os.path.exists(out)  # a second recompute makes a third file, never overwrites


def test_from_picks_up_a_corrected_gold(stored):
    res_p, set_p, gold_p, first = stored
    g = json.loads(open(gold_p).read())
    g["items"]["t2"] = gold_item({"city": "pune"})  # the gold now says t2 has a city
    open(gold_p, "w").write(json.dumps(g))
    again, _ = H.rescore(res_p, gold_p, set_p, write=False)
    assert again["scores"]["versions"]["groq_alone"]["by_field"]["city"]["correct"] == 1
    assert first["scores"]["versions"]["groq_alone"]["by_field"]["city"]["wrong"] == 1


# ---------------------------------------------------------------- the command line

def test_main_without_yes_prints_the_plan_and_calls_nothing(monkeypatch, capsys):
    import backend.llm.groq_extractor as g
    monkeypatch.setattr(g.GroqExtractor, "_complete_once", lambda *a: (_ for _ in ()).throw(AssertionError("called")))
    monkeypatch.setattr(H, "run_calls", lambda *a, **k: (_ for _ in ()).throw(AssertionError("called")))
    assert H.main(["--tag", "x"]) == 1
    text = capsys.readouterr().out
    assert "58 sentences" in text and "'total': 118" in text and "Nothing was called" in text


def test_main_yes_without_key_stops_before_any_call(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(H, "RESULTS_DIR", str(tmp_path))
    monkeypatch.setattr(H, "run_calls", lambda *a, **k: (_ for _ in ()).throw(AssertionError("called")))
    assert H.main(["--tag", "x", "--yes", "--models", "groq"]) == 2
    assert not os.listdir(tmp_path)


def test_main_refuses_to_overwrite_a_result(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "x")
    monkeypatch.setattr(H, "RESULTS_DIR", str(tmp_path))
    monkeypatch.setattr(H, "run_calls", lambda *a, **k: (_ for _ in ()).throw(AssertionError("called")))
    from datetime import date
    existing = tmp_path / f"hinglish_heldout_x_{date.today().isoformat()}.json"
    existing.write_text("keep")
    assert H.main(["--tag", "x", "--yes", "--models", "groq"]) == 2
    assert existing.read_text() == "keep"


def test_planned_call_count():
    assert H.planned_calls(58, ["groq", "lora"]) == {"groq": 59, "lora": 59, "total": 118}


# ---------------------------------------------------------------- the gold file (read as data only)

def test_gold_file_is_complete_and_consistent_with_the_set():
    rows, gold = H.load_set(), H.load_gold()
    assert len(rows) == 58
    H.validate_gold(gold, rows)
    items = gold["items"]
    for i in ("hx056", "hx057"):  # depends on the previous turn / injection
        assert all(f in items[i]["not_scored"] for f in H.FIELDS)
    assert items["hx006"]["gold"]["date"] == {"options": ["2026-12-18", "2026-12-25"]}
    assert items["hx013"]["not_scored"].get("date")  # Diwali
    assert gold["meta"]["as_of"] == "2026-12-14"
    # every judgement call carries a reason
    assert all(j["reason"] and j["kind"] for it in items.values() for j in it["judgement"])


def test_validate_gold_rejects_a_field_in_both_or_neither():
    bad = {"items": {"t1": gold_item({"date": "2026-12-15"})}}
    bad["items"]["t1"]["not_scored"]["date"] = "x"
    rows = [{"id": "t1", "text": "x"}]
    with pytest.raises(ValueError):
        H.validate_gold(bad, rows)
    del bad["items"]["t1"]["gold"]["time"]
    bad["items"]["t1"]["not_scored"].pop("date")
    with pytest.raises(ValueError):
        H.validate_gold(bad, rows)


def test_main_full_run_with_fake_models_writes_one_dated_file_then_refuses_a_second(stored, monkeypatch, tmp_path, capsys):
    res_p, set_p, gold_p, _ = stored
    import backend.llm.groq_extractor as g
    import backend.llm.lora_extractor as le
    seen = {"groq": [], "lora": []}
    orig_once, orig_lora = g.GroqExtractor._complete_once, le.LoraExtractor._complete

    def fake_once(self, system, user):  # the replay instance has the stored-answer client
        return orig_once(self, system, user) if isinstance(self._client, H._StoredClient) else (seen["groq"].append(user) or '{"party_size": 2}')

    def fake_lora(self, system, user):  # replay subclasses override _complete; only the plain LoraExtractor gets here
        return seen["lora"].append(user) or "{}"
    monkeypatch.setattr(g.GroqExtractor, "_complete_once", fake_once)
    monkeypatch.setattr(le.LoraExtractor, "_complete", fake_lora)
    monkeypatch.setenv("GROQ_API_KEY", "not-a-real-key")
    monkeypatch.setattr(H, "PACE_S", {})
    import sys
    import types
    made = {}
    fake_groq = types.ModuleType("groq")
    fake_groq.Groq = lambda **kw: made.update(kw) or object()
    monkeypatch.setitem(sys.modules, "groq", fake_groq)
    out_dir = tmp_path / "results"
    monkeypatch.setattr(H, "RESULTS_DIR", str(out_dir))
    argv = ["--tag", "fake", "--yes", "--set", set_p, "--gold", gold_p]
    assert H.main(argv) == 0
    files = sorted(os.listdir(out_dir))
    assert len(files) == 2 and any(f.endswith(".calls.jsonl") for f in files)  # the result and the per-call log
    for m in ("groq", "lora"):
        assert seen[m] == [H.WARMUP_TEXT] + [r["text"] for r in ROWS]  # one warm-up, then one call per sentence
    data = json.load(open(out_dir / [f for f in files if f.endswith(".json") and "calls" not in f][0]))
    assert data["provenance"] == H.PROVENANCE and "wrong" in data["definitions"] and data["run"]["asking"] is None
    assert set(data["scores"]["versions"]) == set(H.VERSIONS)
    assert "sk-" not in json.dumps(data) and "not-a-real-key" not in json.dumps(data)
    assert made["max_retries"] == 0  # the SDK would otherwise re-send a 429 inside the timed window
    assert H.main(argv) == 2  # same tag, same day: refused
    assert len(seen["groq"]) == len(ROWS) + 1


# ---------------------------------------------------------------- the real run: failure handling

def test_every_model_is_warmed_up_before_any_test_sentence():
    order = []

    def groq(system, user):
        order.append(("groq", user))
        return "{}"

    def lora(system, user):
        order.append(("lora", user))
        raise OSError("adapter missing")
    with pytest.raises(H.WarmupFailed) as ei:
        H.run_calls(ROWS, {"groq": groq, "lora": lora}, pace={})
    assert ei.value.model == "lora"
    # groq answered only its warm-up; no test sentence was sent to anyone
    assert order == [("groq", H.WARMUP_TEXT), ("lora", H.WARMUP_TEXT)]


def test_any_warmup_error_aborts_not_only_auth_errors():
    def bad(system, user):
        raise ValueError("bad request")
    with pytest.raises(H.WarmupFailed):
        H.run_calls(ROWS, {"groq": bad}, pace={})


def test_a_rate_limit_stops_that_models_loop(monkeypatch):
    class RateLimitError(Exception):
        pass
    n = {"c": 0}

    def groq(system, user):
        n["c"] += 1
        if n["c"] == 3:  # warm-up is call 1, so this is the second test sentence
            raise RateLimitError("429")
        return "{}"
    calls = H.run_calls(ROWS, {"groq": groq}, pace={})
    assert n["c"] == 3 and list(calls["groq"]["per_id"]) == ["t1", "t2"]  # t3, t4 never called
    assert calls["groq"]["stopped"] == "RateLimitError"


def test_pacing_sleeps_outside_the_timed_window():
    slept, ticks = [], []

    def groq(system, user):
        return "{}"
    calls = H.run_calls(ROWS, {"groq": groq}, pace={"groq": 2.5}, sleep=lambda s: slept.append(s))
    assert slept and set(slept) == {2.5}
    assert len(slept) == 1 + (len(ROWS) - 1)  # after the warm-up, then between sentences
    assert all(e["latency_s"] < 1 for e in calls["groq"]["per_id"].values())  # the sleeps (fake) are not in the latency


def test_lora_non_json_is_an_answer_with_latency_not_a_failed_call():
    def lora(system, user):
        if user == "hello there":
            raise ValueError("not JSON")
        return '{"party_size": 2}'
    calls = H.run_calls(ROWS, {"lora": lora}, pace={})
    e = calls["lora"]["per_id"]["t2"]
    assert e["raw"] is None and e["invalid_output"] is True and e["latency_s"] >= 0
    res = H.score_all(ROWS, GOLD, calls)
    assert res["call_status"]["lora"]["failed"] == 0 and res["call_status"]["lora"]["invalid_output"] == 1
    assert res["stored_answer_status"]["lora_alone"]["invalid_output"] == 1
    assert len(H.call_latencies(calls, "lora")) == len(ROWS)  # its latency counts
    assert res["versions"]["lora_rules"]["n_sentences"] == len(ROWS)  # the merge falls back to the rules; the sentence stays in


def test_failed_calls_are_excluded_and_reported_loudly():
    calls = fake_calls(groq={"t1": '{"party_size": 2}', "t2": None, "t3": None, "t4": "{}"}, lora={i: "{}" for i in ("t1", "t2", "t3", "t4")})
    res = H.score_all(ROWS, GOLD, calls)
    v = res["versions"]
    assert v["groq_rules"]["n_sentences"] == 2 and v["groq_alone"]["n_sentences"] == 2
    assert v["rules"]["n_sentences"] == 4 and v["lora_alone"]["n_sentences"] == 4
    assert res["call_status"]["groq"]["failed_ids"] == ["t2", "t3"]
    assert len(res["warnings"]) == 1 and "groq: 2 of 4" in res["warnings"][0]
    text = H.format_report({"run": {"n_sentences": 4, "tag": "u"}, "scores": res})
    assert "WARNING: groq" in text


def test_calls_log_can_be_rescored(tmp_path):
    log = tmp_path / "hinglish_heldout_x_2026-12-18.calls.jsonl"
    log.write_text("\n".join(json.dumps(r) for r in [
        {"model": "groq", "id": "t1", "raw": '{"party_size": 2}', "error": None, "latency_s": 0.4},
        {"model": "groq", "id": "t2", "raw": None, "error": "RateLimitError", "latency_s": 0.1}]), encoding="utf-8")
    set_p, gold_p = tmp_path / "set.jsonl", tmp_path / "gold.json"
    set_p.write_text("\n".join(json.dumps(r) for r in ROWS), encoding="utf-8")
    gold_p.write_text(json.dumps(GOLD), encoding="utf-8")
    res, out = H.rescore(str(log), str(gold_p), str(set_p))
    assert out.endswith(".rescored.json") and os.path.exists(out)
    assert res["scores"]["call_status"]["groq"]["answered"] == 1 and res["scores"]["warnings"]


def test_main_writes_the_result_even_when_a_warmup_fails(stored, monkeypatch, tmp_path):
    res_p, set_p, gold_p, _ = stored
    import backend.llm.lora_extractor as le
    monkeypatch.setattr(le.LoraExtractor, "_complete", lambda self, system, user: (_ for _ in ()).throw(OSError("adapter missing")))
    monkeypatch.setattr(H, "PACE_S", {})
    monkeypatch.setattr(H, "RESULTS_DIR", str(tmp_path / "results"))
    assert H.main(["--tag", "w", "--yes", "--models", "lora", "--set", set_p, "--gold", gold_p]) == 3
    files = os.listdir(tmp_path / "results")
    res_file = [f for f in files if f.endswith(".json") and "calls" not in f][0]
    data = json.load(open(tmp_path / "results" / res_file))
    assert data["run"]["aborted"] == "lora warm-up failed: OSError" and data["scores"]["versions"]["rules"]["n_sentences"] == len(ROWS)
