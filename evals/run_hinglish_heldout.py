"""Scores the extractors on the Hinglish held-out set (finetune/data/hinglish_heldout/hinglish_test.jsonl).

Two stages.

1. CALLS (needs --yes). Each model is called ONCE per sentence, one at a time, timed with perf_counter, after one warm-up call on
   a sentence that is not in the test set. The raw answers are stored in a dated JSON under evals/results/. A file is never
   overwritten: pick a new --tag.
       GROQ_API_KEY=... .venv/bin/python -m evals.run_hinglish_heldout --tag frozen1 --yes
       .venv/bin/python -m evals.run_hinglish_heldout --tag lora1 --models lora --yes     # only the local LoRA model (another tag)
   Every model is warmed up before any test sentence is sent, so a model that cannot start costs one call, not 59. The Groq client
   is built with max_retries=0 (the SDK default of 2 would re-send a 429 inside the timed window), and calls are paced 2.5 s
   apart outside the timed window. A rate-limit error stops that model's loop. The result file is written even when the run stops
   early; the per-call log (.calls.jsonl) can also be given to --from.
   Without --yes it only prints the plan (number of calls) and stops.
2. SCORING, from the stored answers only (no model call):
       .venv/bin/python -m evals.run_hinglish_heldout --from evals/results/hinglish_heldout_frozen1_<date>.json
   (the .calls.jsonl log is accepted too). This recomputes every version and writes a new "...rescored.json" next to it. The rule extractor is re-run and re-timed
   (it is local and needs no model).

Versions: rules; groq+rules and lora+rules (the project's own merge, the stored answer fed through a fake client / replay);
hybrid_nodatefill (HybridExtractor with fill_date=False, same way); groq_alone and lora_alone (stored JSON parsed and
validated with Slots, no rules, no guards, invalid values dropped).

Scoring needs the gold file evals/hinglish_gold.json (written from the labels and the text, against today = 2026-12-14).
"""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
import sys
import time
from datetime import date, datetime
from typing import Callable, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SET_PATH = os.path.join(ROOT, "finetune", "data", "hinglish_heldout", "hinglish_test.jsonl")
GOLD_PATH = os.path.join(ROOT, "evals", "hinglish_gold.json")
RESULTS_DIR = os.path.join(ROOT, "evals", "results")

SCORING_TODAY = date(2026, 12, 14)  # a Monday: fixed, whatever the real date is
FIELDS = ["date", "time", "party_size", "city", "cuisine", "customer_name", "email"]
WARMUP_TEXT = "book a table for two tomorrow at seven pm in Pune"  # not in the test set (checked at run time)
VERSIONS = ["rules", "groq_rules", "lora_rules", "hybrid_nodatefill", "groq_alone", "lora_alone"]
VERSION_NEEDS = {"rules": None, "groq_rules": "groq", "groq_alone": "groq", "lora_rules": "lora", "hybrid_nodatefill": "lora", "lora_alone": "lora"}
PROVENANCE = ("58 Claude-written utterances, test only; the gold was normalised on 2026-12-18 by an agent; a few lines of the set "
              "were seen by the project author before scoring, and no code was changed after that")
DEFINITIONS = {
    "cell": "one (sentence, field) pair. Fields: " + ", ".join(FIELDS) + ". Intent, area and booking_id are not scored.",
    "correct": "gold has a value and the output has the same value (after trimming; city, cuisine, email lowercased; name compared case-insensitively; time must be exactly HH:MM). For an options gold (an ambiguous 'next Friday'): the output has date_options equal to the two gold dates and no single date.",
    "missed": "gold has a value and the output has none. Also: gold has one date and the output gave only date_options (it asked instead of choosing); gold has options and the output gave nothing.",
    "wrong": "the output differs from gold (a different value, a single date where gold is an options pair, or options that differ), OR the output has a value (or date_options) where gold has none (spurious). Wrong is the headline number: a wrong value is what makes the agent book the wrong thing.",
    "absent_ok": "gold has none and the output has none (not counted as correct, reported separately).",
    "not_scored": "the gold marks the cell not scored (ambiguous or out of scope); the output is ignored.",
    "sentence_all_correct": "no wrong and no missed cell among the scored cells of the sentence. Sentences with no scored cell are left out of the denominator.",
    "sentence_with_wrong": "at least one wrong cell in the sentence.",
    "asking": "every extractor is called with asking=None (no knowledge of which slot the agent last asked about) and today fixed at 2026-12-14.",
    "groq_alone / lora_alone": "stored answer: strip code fences, json.loads, each non-null key validated one at a time with backend.agent.schemas.Slots; an invalid value is dropped, an answer that is not a JSON object is dropped whole. No rules, no grounding guards.",
    "groq_rules / lora_rules": "GroqExtractor.extract / LoraExtractor.extract (the project's merge with the rules and its grounding guards), the stored answer replayed.",
    "hybrid_nodatefill": "HybridExtractor(fill_date=False).extract with the stored LoRA answer replayed.",
    "limits": "Slots validates types and ranges only (party_size 1-20); date and time formats are NOT checked, so a model value such as '8 pm' or 'tomorrow' survives in the *_alone versions and scores wrong. asking=None penalises bare one-word answers (hx022-hx028) for every version equally. Only one model answer per sentence: no repeats, so no variance estimate.",
    "failed_calls": "a sentence whose model call failed (network, rate limit, no answer) is left out of every version that needs that model, and the report warns with the count and ids. A LoRA answer that is not JSON is NOT a failed call: the model answered, its latency counts, the alone version has nothing for it (missed) and the merge falls back to the rules, as in the product.",
    "latency": "median and p95 (nearest rank) of successful calls, seconds. rules: local, timed in this run; groq: one request including network; lora: local generation on the machine that ran the calls. One call at a time, after one warm-up call (the warm-up and model load are not counted).",
}


# ----------------------------------------------------------------------------- data

def load_set(path: str = SET_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    ids = [r["id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate ids in the set")
    return rows


def load_gold(path: str = GOLD_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def validate_gold(gold: dict, rows: list[dict]) -> None:
    """Every id has a gold entry; every field is either scored (a value or null) or not scored, never both or neither."""
    items = gold["items"]
    if set(items) != {r["id"] for r in rows}:
        raise ValueError(f"gold ids differ from set ids: {sorted(set(items) ^ {r['id'] for r in rows})}")
    for i, it in items.items():
        g, ns = it["gold"], it["not_scored"]
        for f in FIELDS:
            if (f in g) == (f in ns):
                raise ValueError(f"{i}.{f}: must be in exactly one of gold / not_scored")
        if set(g) - set(FIELDS) or set(ns) - set(FIELDS):
            raise ValueError(f"{i}: unknown field")
        d = g.get("date")
        if isinstance(d, dict):
            if len(d.get("options", [])) != 2:
                raise ValueError(f"{i}: options needs two dates")
            for x in d["options"]:
                date.fromisoformat(x)
        elif d is not None:
            date.fromisoformat(d)
        t = g.get("time")
        if t is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
            raise ValueError(f"{i}: time not HH:MM")
        p = g.get("party_size")
        if p is not None and not isinstance(p, int):
            raise ValueError(f"{i}: party_size not int")


# ----------------------------------------------------------------------------- normalising and scoring one cell

def _s(v) -> Optional[str]:
    if v is None:
        return None
    v = str(v).strip()
    return v or None


def norm_value(field: str, v):
    """The comparable form of one value (gold or output). None means no value."""
    if v is None:
        return None
    if field == "party_size":
        if isinstance(v, bool):
            return None
        try:
            return int(v)
        except (TypeError, ValueError):
            return None
    v = _s(v)
    if v is None:
        return None
    if field in ("city", "cuisine", "email"):
        return v.lower()
    if field == "customer_name":
        return " ".join(v.casefold().split())
    return v  # date, time: exact


def norm_output(slots: dict) -> dict:
    """Slots dict -> comparable output: the 7 fields plus date_options (a frozenset of two or None)."""
    out = {f: norm_value(f, slots.get(f)) for f in FIELDS}
    opts = slots.get("date_options")
    out["date_options"] = frozenset(str(x).strip() for x in opts) if opts else None
    return out


def score_cell(field: str, gold_value, out: dict) -> tuple[str, str]:
    """(category, kind) for one scored cell. category: correct | missed | wrong | absent_ok."""
    val, opts = out[field], (out["date_options"] if field == "date" else None)
    if gold_value is None:
        if val is not None:
            return "wrong", "spurious"
        if opts is not None:
            return "wrong", "spurious_options"
        return "absent_ok", ""
    if isinstance(gold_value, dict):  # options gold, date only
        want = frozenset(gold_value["options"])
        if val is not None:
            return "wrong", "picked_one_of_options" if val in want else "different"
        if opts is None:
            return "missed", ""
        return ("correct", "") if opts == want else ("wrong", "options_mismatch")
    want = norm_value(field, gold_value)
    if val is None:
        return "missed", "asked_with_options" if opts is not None else ""
    return ("correct", "") if val == want else ("wrong", "different")


def score_sentence(gold_item: dict, slots: dict) -> dict:
    """field -> {category, kind, gold, output}. Not-scored fields get category not_scored."""
    out = norm_output(slots)
    cells = {}
    for f in FIELDS:
        if f in gold_item["not_scored"]:
            cells[f] = {"category": "not_scored", "kind": "", "gold": None, "output": _show(f, out)}
            continue
        cat, kind = score_cell(f, gold_item["gold"][f], out)
        cells[f] = {"category": cat, "kind": kind, "gold": gold_item["gold"][f], "output": _show(f, out)}
    return cells


def _show(field, out):
    if field == "date" and out["date_options"] is not None and out["date"] is None:
        return {"options": sorted(out["date_options"])}
    return out[field]


def summarise_version(per_id_cells: dict) -> dict:
    """per_id_cells: id -> field -> cell. Counts per field and in total, plus sentence-level counts."""
    cats = ["correct", "missed", "wrong", "absent_ok", "not_scored"]
    fields = {f: {c: 0 for c in cats} for f in FIELDS}
    kinds: dict = {}
    sent_all_ok = sent_wrong = sent_scored = 0
    wrong_cells = []
    for i, cells in per_id_cells.items():
        scored = [c for c in cells.values() if c["category"] != "not_scored"]
        for f, c in cells.items():
            fields[f][c["category"]] += 1
            if c["category"] == "wrong":
                kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
                wrong_cells.append({"id": i, "field": f, "kind": c["kind"], "gold": c["gold"], "output": c["output"]})
        if not scored:
            continue
        sent_scored += 1
        has_wrong = any(c["category"] == "wrong" for c in scored)
        has_missed = any(c["category"] == "missed" for c in scored)
        sent_wrong += has_wrong
        sent_all_ok += (not has_wrong and not has_missed)
    total = {c: sum(fields[f][c] for f in FIELDS) for c in cats}
    return {"n_sentences": len(per_id_cells), "by_field": fields, "total": total, "wrong_by_kind": kinds,
            "sentences": {"scored": sent_scored, "all_scored_fields_correct": sent_all_ok, "with_at_least_one_wrong": sent_wrong},
            "wrong_cells": wrong_cells}


# ----------------------------------------------------------------------------- stored answers -> slots

def _loads(raw: str):
    return json.loads(re.sub(r"```(?:json)?", "", raw).strip())


def alone_slots(raw: Optional[str], invalid_output: bool = False) -> tuple[dict, dict]:
    """A stored answer on its own: (slots dict, info). No rules, no guards. Invalid values are dropped."""
    from backend.agent.schemas import Slots
    info = {"status": "ok", "invalid_fields": []}
    if raw is None:
        return {}, {"status": "invalid_output" if invalid_output else "call_error", "invalid_fields": []}
    try:
        data = _loads(raw)
    except Exception:  # noqa: BLE001
        return {}, {"status": "invalid_json", "invalid_fields": []}
    if not isinstance(data, dict):
        return {}, {"status": "not_an_object", "invalid_fields": []}
    slots = {}
    for k, v in data.items():
        if v is None or k not in Slots.model_fields or k == "cancel":
            continue
        try:
            slots[k] = Slots.model_validate({k: v}).model_dump()[k]
        except Exception:  # noqa: BLE001
            info["invalid_fields"].append(k)
    return slots, info


class _StoredClient:
    """A fake Groq client that returns one stored answer (or raises the stored error)."""

    def __init__(self):
        from types import SimpleNamespace
        self.raw: Optional[str] = None
        self.error = "no answer stored"
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        from types import SimpleNamespace
        if self.raw is None:
            raise RuntimeError(self.error)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.raw))])


def _replay_extractors(today: Callable):
    """The project's own extractor classes, with the model call replaced by a stored answer. The LoRA model is never loaded."""
    from backend.llm.groq_extractor import GroqExtractor
    from backend.llm.lora_extractor import HybridExtractor, LoraExtractor

    class ReplayLora(LoraExtractor):
        raw: Optional[str] = None
        error = "no answer stored"

        def _complete(self, system, user):
            if self.raw is None:
                raise RuntimeError(self.error)
            return self.raw

    class ReplayHybrid(HybridExtractor):
        raw: Optional[str] = None
        error = "no answer stored"

        def _complete(self, system, user):
            if self.raw is None:
                raise RuntimeError(self.error)
            return self.raw

    client = _StoredClient()
    return GroqExtractor(today, client=client), client, ReplayLora(today), ReplayHybrid(today, fill_date=False)


def call_failed(calls: dict, model: str, i: str) -> bool:
    """True when there is no usable answer for this sentence from this model (never called, or the call failed).
    A model answer that is not valid JSON is an answer (flag invalid_output), not a failed call."""
    e = calls[model]["per_id"].get(i)
    return e is None or (e.get("raw") is None and not e.get("invalid_output"))


def _raw_of(calls: dict, model: str, i: str):
    e = calls[model]["per_id"].get(i)
    if e is None:
        return None, "missing"
    return e.get("raw"), e.get("error") or "no answer"


def compute_outputs(rows: list[dict], calls: dict, today: Callable = lambda: SCORING_TODAY) -> tuple[dict, dict, dict]:
    """Every version's slots for every sentence, from the stored answers. Returns (outputs, rules_latency_s, info).
    outputs[version][id] = slots dict. No model call is made; the rule extractor is run and timed here."""
    from backend.agent.nlu import RuleExtractor
    rules = RuleExtractor(today)
    groq, gclient, lora, hybrid = _replay_extractors(today)
    outputs = {v: {} for v in VERSIONS if VERSION_NEEDS[v] is None or VERSION_NEEDS[v] in calls}
    info = {"groq_alone": {}, "lora_alone": {}, "fallbacks": {}, "excluded": {m: [] for m in ("groq", "lora") if m in calls}}
    rules.extract(WARMUP_TEXT, None)  # warm-up, not counted
    rules_lat = {}
    for r in rows:
        i, text = r["id"], r["text"]
        t0 = time.perf_counter()
        base = rules.extract(text, None)
        rules_lat[i] = time.perf_counter() - t0
        outputs["rules"][i] = base.model_dump()
        if "groq" in calls and call_failed(calls, "groq", i):
            info["excluded"]["groq"].append(i)
        elif "groq" in calls:
            raw, err = _raw_of(calls, "groq", i)
            gclient.raw, gclient.error = raw, err
            outputs["groq_rules"][i] = groq.extract(text, None).model_dump()
            s, inf = alone_slots(raw)
            outputs["groq_alone"][i], info["groq_alone"][i] = s, inf
        if "lora" in calls and call_failed(calls, "lora", i):
            info["excluded"]["lora"].append(i)
        elif "lora" in calls:
            raw, err = _raw_of(calls, "lora", i)
            lora.raw = hybrid.raw = raw
            lora.error = hybrid.error = err
            outputs["lora_rules"][i] = lora.extract(text, None).model_dump()
            outputs["hybrid_nodatefill"][i] = hybrid.extract(text, None).model_dump()
            s, inf = alone_slots(raw, bool(calls["lora"]["per_id"][i].get("invalid_output")))
            outputs["lora_alone"][i], info["lora_alone"][i] = s, inf
    info["fallbacks"] = {"groq_rules": dict(groq.stats["fallback"]), "lora_rules": dict(lora.stats["fallback"]),
                         "hybrid_nodatefill": dict(hybrid.stats["fallback"]),
                         "hybrid_model_only_dates_dropped": len(hybrid.stats["model_only_dates_dropped"])}
    return outputs, rules_lat, info


def percentile_nearest_rank(values: list[float], p: float) -> Optional[float]:
    if not values:
        return None
    s = sorted(values)
    return s[max(0, math.ceil(p / 100 * len(s)) - 1)]


def latency_stats(values: list[float]) -> dict:
    return {"n": len(values), "median_s": statistics.median(values) if values else None,
            "p95_s": percentile_nearest_rank(values, 95), "max_s": max(values) if values else None}


def call_latencies(calls: dict, model: str) -> list[float]:
    return [e["latency_s"] for e in calls[model]["per_id"].values()
            if (e.get("raw") is not None or e.get("invalid_output")) and e.get("latency_s") is not None]


def score_all(rows: list[dict], gold: dict, calls: dict, today: Callable = lambda: SCORING_TODAY) -> dict:
    """The whole scoring stage from stored answers."""
    validate_gold(gold, rows)
    outputs, rules_lat, info = compute_outputs(rows, calls, today)
    versions, per_id = {}, {}
    for v, outs in outputs.items():
        cells = {i: score_sentence(gold["items"][i], outs[i]) for i in outs}
        per_id[v] = cells
        versions[v] = summarise_version(cells)
    latency = {"rules": latency_stats(list(rules_lat.values()))}
    for m in ("groq", "lora"):
        if m in calls:
            latency[m] = latency_stats(call_latencies(calls, m))
    call_status, warnings = {}, []
    for m in ("groq", "lora"):
        if m in calls:
            ids = [r["id"] for r in rows]
            failed = [i for i in ids if call_failed(calls, m, i)]
            call_status[m] = {"answered": len(ids) - len(failed), "failed": len(failed), "failed_ids": failed,
                              "invalid_output": sum(1 for e in calls[m]["per_id"].values() if e.get("invalid_output")),
                              "stopped": calls[m].get("stopped")}
            if failed:
                dep = [v for v in VERSIONS if VERSION_NEEDS[v] == m]
                warnings.append(f"WARNING: {m}: {len(failed)} of {len(ids)} calls gave no answer ({', '.join(failed[:12])}{' ...' if len(failed) > 12 else ''}"
                                f"{'; stopped: ' + str(calls[m]['stopped']) if calls[m].get('stopped') else ''}). These sentences are left out of "
                                f"{', '.join(dep)}; their wrong and missed counts cover fewer sentences than the rules row.")
    return {"warnings": warnings, "versions": versions, "latency": latency, "call_status": call_status, "stored_answer_status": {
        "groq_alone": _count(info["groq_alone"]), "lora_alone": _count(info["lora_alone"])},
        "fallbacks": info["fallbacks"], "outputs": {v: {i: _jsonable(s) for i, s in o.items()} for v, o in outputs.items()},
        "cells": per_id}


def _count(d: dict) -> dict:
    c: dict = {}
    for inf in d.values():
        c[inf["status"]] = c.get(inf["status"], 0) + 1
        for f in inf["invalid_fields"]:
            c["invalid_field:" + f] = c.get("invalid_field:" + f, 0) + 1
    return c


def _jsonable(x):
    return json.loads(json.dumps(x, default=lambda o: sorted(o) if isinstance(o, (set, frozenset)) else str(o)))


# ----------------------------------------------------------------------------- calling the models (stage 1)

class WarmupFailed(Exception):
    """A model could not answer the warm-up call: nothing else is sent (to any model) so no quota or time is wasted."""

    def __init__(self, model: str, error: str):
        super().__init__(f"{model} warm-up failed: {error}")
        self.model, self.error = model, error


STOP_ON = ("RateLimitError", "DailyLimitReached", "AuthenticationError", "PermissionDeniedError")  # this model's loop stops
PACE_S = {"groq": 12.0}  # 2.5 s hit the free-tier rate limit after 10 calls on 2026-12-18; the recorded Groq run used 12 s  # seconds between Groq calls, slept OUTSIDE the timed window (free-tier requests-per-minute limit)


def run_calls(rows: list[dict], fns: dict, log: Callable = lambda m: None, sink: Optional[Callable] = None,
              pace: Optional[dict] = None, sleep: Callable = time.sleep, on_calls: Optional[Callable] = None) -> dict:
    """fns: {"groq": f(system, user) -> str, "lora": f(system, user) -> str}.
    1. Every model is warmed up on a non-test sentence BEFORE any test sentence is sent; any warm-up error raises WarmupFailed.
    2. Then, model by model, each sentence is sent once, in order, one at a time, timed with perf_counter. The pause between calls
       (pace[model] seconds) is outside the timed window. A call that raises is stored as an error (type name only); a rate-limit
       or auth error also stops that model's loop (the rest are never called; calls[model]["stopped"] says why).
    A LoRA answer that is not JSON raises ValueError in LoraExtractor._complete: it is stored with invalid_output=True, since the
    model did answer and its latency counts.
    on_calls(calls) is told about the dict early, so a caller can save partial results if something raises later."""
    from backend.llm.groq_extractor import PROMPT
    pace = PACE_S if pace is None else pace
    system = PROMPT.format(today=SCORING_TODAY.isoformat(), asking="nothing")
    if any(r["text"].strip().lower() == WARMUP_TEXT.lower() for r in rows):
        raise ValueError("the warm-up sentence is in the test set")
    calls = {m: {"warmup": None, "per_id": {}} for m in fns}
    if on_calls:
        on_calls(calls)
    for model, fn in fns.items():
        t0 = time.perf_counter()
        try:
            fn(system, WARMUP_TEXT)
        except Exception as e:  # noqa: BLE001
            calls[model]["warmup"] = {"ok": False, "error": type(e).__name__, "latency_s": time.perf_counter() - t0}
            raise WarmupFailed(model, type(e).__name__) from None
        calls[model]["warmup"] = {"ok": True, "latency_s": time.perf_counter() - t0}
        log(f"{model} warm-up ok {calls[model]['warmup']['latency_s']:.2f}s")
        if pace.get(model):
            sleep(pace[model])
    for model, fn in fns.items():
        entry = calls[model]
        for k, r in enumerate(rows):
            if k and pace.get(model):
                sleep(pace[model])  # not timed
            t0 = time.perf_counter()
            invalid = False
            try:
                raw, err = fn(system, r["text"]), None
            except Exception as e:  # noqa: BLE001
                raw, err = None, type(e).__name__
                invalid = model == "lora" and isinstance(e, ValueError)
            e = {"raw": raw, "error": err, "latency_s": time.perf_counter() - t0}
            if invalid:
                e["invalid_output"] = True
            entry["per_id"][r["id"]] = e
            if sink:
                sink({"model": model, "id": r["id"], **e})
            log(f"{model} {r['id']} {'ok' if err is None else err} {e['latency_s']:.2f}s")
            if err in STOP_ON:
                entry["stopped"] = err
                log(f"{model}: stopped after {err}; the remaining sentences are not called")
                break
    return calls


# ----------------------------------------------------------------------------- files and report

def unique_path(path: str) -> str:
    """A path that does not exist yet (never overwrite): path, then path with .2, .3 ... before the extension."""
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{stem}.{n}{ext}"):
        n += 1
    return f"{stem}.{n}{ext}"


def _sha(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def code_hashes() -> dict:
    files = ["backend/llm/groq_extractor.py", "backend/llm/lora_extractor.py", "backend/agent/nlu.py", "backend/agent/nlu_when.py",
             "backend/agent/nlu_who.py", "backend/llm/grounding.py", "backend/agent/schemas.py", "evals/run_hinglish_heldout.py"]
    return {f: _sha(os.path.join(ROOT, f)) for f in files if os.path.exists(os.path.join(ROOT, f))}


def format_report(result: dict) -> str:
    sc, lat = result["scores"], result["scores"]["latency"]
    lines = [f"Hinglish held-out scoring ({result['run']['n_sentences']} sentences, today = {SCORING_TODAY}, tag {result['run'].get('tag')})",
             PROVENANCE, ""]
    for w in sc.get("warnings", []):
        lines += [w, ""]
    head = f"{'version':<20}{'n':>4}{'correct':>8}{'missed':>8}{'WRONG':>7}{'absent_ok':>10}{'not_scored':>11}   {'sent all-ok':>12}{'sent w/ wrong':>14}"
    lines += [head, "-" * len(head)]
    for v in VERSIONS:
        if v not in sc["versions"]:
            continue
        s = sc["versions"][v]
        t, se = s["total"], s["sentences"]
        lines.append(f"{v:<20}{s['n_sentences']:>4}{t['correct']:>8}{t['missed']:>8}{t['wrong']:>7}{t['absent_ok']:>10}{t['not_scored']:>11}   "
                     f"{se['all_scored_fields_correct']:>5}/{se['scored']:<6}{se['with_at_least_one_wrong']:>8}/{se['scored']:<5}")
    for v in VERSIONS:
        if v not in sc["versions"]:
            continue
        s = sc["versions"][v]
        lines += ["", f"{v}  (wrong by kind: {s['wrong_by_kind'] or 'none'})",
                  f"  {'field':<15}{'correct':>8}{'missed':>8}{'wrong':>7}{'absent_ok':>10}{'not_scored':>11}"]
        for f in FIELDS:
            c = s["by_field"][f]
            lines.append(f"  {f:<15}{c['correct']:>8}{c['missed']:>8}{c['wrong']:>7}{c['absent_ok']:>10}{c['not_scored']:>11}")
    lines += ["", "latency (seconds)"]
    for m, d in lat.items():
        if d["n"]:
            lines.append(f"  {m:<6} n={d['n']:<3} median {d['median_s']:.4f}  p95 {d['p95_s']:.4f}  max {d['max_s']:.4f}")
    if sc["call_status"]:
        lines.append(f"  stored calls: {sc['call_status']}")
    return "\n".join(lines)


def build_result(rows: list[dict], gold: dict, calls: dict, run: dict, today: Callable = lambda: SCORING_TODAY) -> dict:
    scores = score_all(rows, gold, calls, today)
    result = {"schema": 1, "provenance": PROVENANCE, "definitions": DEFINITIONS, "run": run, "gold_meta": gold.get("meta"),
              "calls": calls, "scores": scores}
    result["report_text"] = format_report(result)
    return result


def run_info(rows, tag, models, **extra) -> dict:
    info = {"tag": tag, "run_at": datetime.now().isoformat(timespec="seconds"), "scoring_today": SCORING_TODAY.isoformat(),
            "n_sentences": len(rows), "models_called": models, "asking": None, "set_sha256": _sha(SET_PATH), "gold_sha256": _sha(GOLD_PATH),
            "code_sha256": code_hashes(), "python": sys.version.split()[0]}
    info.update(extra)
    return info


def planned_calls(n: int, models: list[str]) -> dict:
    return {m: n + 1 for m in models} | {"total": (n + 1) * len(models)}


def calls_from_jsonl(path: str) -> dict:
    """Rebuild the stored calls from the per-call log (.calls.jsonl) of a run that did not finish."""
    calls: dict = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            m = rec.pop("model")
            i = rec.pop("id")
            calls.setdefault(m, {"warmup": None, "per_id": {}})["per_id"][i] = rec
    return calls


def rescore(path: str, gold_path: str = GOLD_PATH, set_path: str = SET_PATH, write: bool = True) -> tuple[dict, Optional[str]]:
    """--from: recompute every version from the stored answers in `path` (a result file or a .calls.jsonl log).
    Makes no model call. Writes a new file next to it."""
    if path.endswith(".jsonl"):
        old = {"run": {"tag": os.path.basename(path), "n_sentences": None, "from_calls_log": True}, "calls": calls_from_jsonl(path)}
    else:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    rows, gold = load_set(set_path), load_gold(gold_path)
    run = dict(old["run"])
    run["n_sentences"] = len(rows)
    run["rescored_from"] = os.path.basename(path)
    run["rescored_at"] = datetime.now().isoformat(timespec="seconds")
    run["gold_sha256"] = _sha(gold_path)
    run["set_sha256"] = _sha(set_path)
    run["code_sha256"] = code_hashes()
    result = build_result(rows, gold, old["calls"], run)
    out = None
    if write:
        stem = os.path.splitext(path)[0]
        out = unique_path(f"{stem}.rescored.json")
        with open(out, "x", encoding="utf-8") as f:
            json.dump(result, f, indent=1, ensure_ascii=False)
    return result, out


# ----------------------------------------------------------------------------- main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tag", help="label for the result file (required for a call run); letters, digits, - and _")
    ap.add_argument("--models", default="groq,lora", help="comma list of groq, lora (default both)")
    ap.add_argument("--yes", action="store_true", help="really make the calls (without it only the plan is printed)")
    ap.add_argument("--from", dest="from_file", help="recompute from the stored answers in this file; no model call")
    ap.add_argument("--set", default=SET_PATH)
    ap.add_argument("--gold", default=GOLD_PATH)
    args = ap.parse_args(argv)

    if args.from_file:
        result, out = rescore(args.from_file, args.gold, args.set)
        print(result["report_text"])
        print(f"\nwritten: {out}")
        return 0

    rows = load_set(args.set)
    validate_gold(load_gold(args.gold), rows)
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    if not models or any(m not in ("groq", "lora") for m in models):
        ap.error("--models must be groq, lora or groq,lora")
    plan = planned_calls(len(rows), models)
    print(f"{len(rows)} sentences. Planned model calls (each sentence once, plus one warm-up per model): {plan}")
    if not args.yes:
        print("Nothing was called. Add --yes to run.")
        return 1
    if not args.tag or not re.fullmatch(r"[A-Za-z0-9_-]+", args.tag):
        ap.error("--tag is required (letters, digits, - and _)")
    if "groq" in models and not os.environ.get("GROQ_API_KEY"):
        print("GROQ_API_KEY is not set in the environment.")
        return 2
    path = os.path.join(RESULTS_DIR, f"hinglish_heldout_{args.tag}_{date.today().isoformat()}.json")
    if os.path.exists(path):
        print(f"{os.path.basename(path)} already exists; a result file is never overwritten. Use another --tag.")
        return 2
    os.makedirs(RESULTS_DIR, exist_ok=True)
    log_path = path[:-5] + ".calls.jsonl"
    open(path, "x").close()  # reserve the name now; the content is written once at the end

    fns, extra = {}, {}
    if "groq" in models:
        from groq import Groq

        from backend.llm.groq_extractor import MODEL, GroqExtractor
        # max_retries=0: the SDK default (2) would silently re-send a 429 and the back-off would land inside the timed window
        client = Groq(api_key=os.environ["GROQ_API_KEY"], max_retries=0)
        fns["groq"] = GroqExtractor(lambda: SCORING_TODAY, client=client)._complete_once
        extra["groq_model"] = MODEL
        extra["groq_max_retries"] = 0
        extra["groq_pace_s"] = PACE_S.get("groq")
    if "lora" in models:
        from backend.llm.lora_extractor import LoraExtractor
        from finetune.qwen_lora import ADAPTER
        fns["lora"] = LoraExtractor(lambda: SCORING_TODAY)._complete
        extra["lora_adapter"] = os.path.relpath(ADAPTER, ROOT)
    from backend.llm.groq_extractor import PROMPT
    extra["prompt_template"] = PROMPT

    gold = load_gold(args.gold)
    holder: dict = {}
    abort = None
    code = 0
    with open(log_path, "x", encoding="utf-8") as lf:
        def sink(rec):
            lf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            lf.flush()
        try:
            run_calls(rows, fns, log=print, sink=sink, on_calls=lambda c: holder.update(calls=c))
        except WarmupFailed as e:
            abort, code = str(e), 3
        except BaseException as e:  # noqa: BLE001  (including Ctrl-C: keep what was answered)
            abort, code = f"{type(e).__name__} during the run", 4
    # the result is written whatever happened, from the answers stored so far
    result = build_result(rows, gold, holder.get("calls", {}), run_info(rows, args.tag, models, aborted=abort, **extra))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    if abort:
        print(f"\nRUN STOPPED: {abort}. Answers received so far are saved.")
    print(result["report_text"])
    print(f"\nwritten: {path}")
    return code


if __name__ == "__main__":
    sys.exit(main())
