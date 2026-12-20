"""Runs a small extra set of messy messages through each mode's extractor and scores the slots it reads.

    .venv/bin/python evals/run_messy_input.py                       # rules only (no network)
    .venv/bin/python evals/run_messy_input.py --modes rules,local   # local needs the model files; VAIU_MODEL_RUNTIME=mlx|torch
    .venv/bin/python evals/run_messy_input.py --modes rules,cloud --yes   # cloud: Groq free tier only, about 1 call per row

Input: vaiu-plan/messy-input-test/sample_cases.jsonl (override with --cases), one JSON object per line:
    text      the message ("text", "input" or "utterance")                        required
    expected  the gold slots ("expected", "slots" or "gold"), e.g. {"city": "Mumbai", "party_size": 5, "date": "2026-12-18"}  optional
    asking    the slot the agent had just asked about                            optional
    today     "YYYY-MM-DD" for relative dates (default 2026-12-14)               optional
    id        a row name for the report                                          optional
Slot names may be written city, cuisine, date, time, party_size (or party, people, guests), customer_name (or name), email,
booking_id, cancel. A slot the gold lists as null/"" means "the message has no such value".

Scoring, per slot named in the gold: correct (same value), missed (nothing read) or wrong (another value, or a value where the gold
says none). A slot read but not in the gold is "extra": it is counted, not scored. Unverified (see evals/modes_eval.py): the slots the
mode used but marked unverified; how many of them are right, how many wrong slots were flagged, and how many wrong slots were NOT
flagged ("silent wrong", the dangerous ones).
This is an extractor-level test: one message in, slots out. It does not run the booking agent.
"""
import argparse
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evals import modes_eval  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(ROOT)
DEFAULT_CASES = os.path.join(REPO, "vaiu-plan", "messy-input-test", "sample_cases.jsonl")
DEFAULT_TODAY = "2026-12-14"
TEXT_KEYS = ("text", "input", "utterance")
GOLD_KEYS = ("expected", "slots", "gold")
SLOTS = ("city", "cuisine", "date", "time", "party_size", "customer_name", "email", "booking_id", "cancel")
ALIASES = {"location": "city", "food": "cuisine", "day": "date", "party": "party_size", "people": "party_size", "guests": "party_size",
           "size": "party_size", "covers": "party_size", "num_people": "party_size", "name": "customer_name", "reference": "booking_id"}


# ---------------------------------------------------------------- loading

def load_cases(path: str):
    """(rows, skipped). Each row: {"id", "text", "expected" (dict or None), "asking", "today"}.
    A line that is not a JSON object, or has no text, is skipped and listed with its line number."""
    rows, skipped = [], []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                skipped.append({"line": n, "reason": "not valid JSON"})
                continue
            if isinstance(obj, str):
                obj = {"text": obj}
            if not isinstance(obj, dict):
                skipped.append({"line": n, "reason": "not a JSON object"})
                continue
            text = next((obj[k] for k in TEXT_KEYS if isinstance(obj.get(k), str) and obj[k].strip()), None)
            if text is None:
                skipped.append({"line": n, "reason": f"no text field ({', '.join(TEXT_KEYS)})"})
                continue
            gold = next((obj[k] for k in GOLD_KEYS if isinstance(obj.get(k), dict)), None)
            rows.append({"id": str(obj.get("id", f"row-{n}")), "text": text, "expected": canon_gold(gold) if gold is not None else None,
                         "asking": obj.get("asking") if isinstance(obj.get("asking"), str) else None,
                         "today": obj.get("today") if isinstance(obj.get("today"), str) else None})
    return rows, skipped


def canon_gold(gold: dict) -> dict:
    """Gold keys under their canonical slot names; unknown keys are dropped (they are not slots the extractor reads)."""
    out = {}
    for k, v in gold.items():
        k = ALIASES.get(k, k)
        if k in SLOTS:
            out[k] = v
    return out


# ---------------------------------------------------------------- comparing

def norm_time(v):
    """'8:30 pm', '8pm', '20:30', '20:30:00' -> '20:30'; anything else is compared as written."""
    s = str(v).strip().casefold()
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*(am|pm)?", s)
    if not m:
        return s
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == "pm" and h < 12:
        h += 12
    elif ap == "am" and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}"


def comparable(field: str, v):
    if v is None or v == "" or v is False:
        return None
    if field == "time":
        return norm_time(v)
    if field == "cancel":
        return bool(v)
    return modes_eval.norm(field, v)


def got_values(slots) -> dict:
    """The slots an extractor returned, as {field: value} for the ones it found."""
    d = slots.model_dump() if hasattr(slots, "model_dump") else dict(slots)
    return {f: d.get(f) for f in SLOTS if d.get(f) not in (None, "", False)}


def score_row(expected, slots) -> dict:
    """Per-slot verdicts for one row. expected may be None (a row without gold: nothing is scored)."""
    got = got_values(slots)
    unverified = list((slots.get("unverified") if isinstance(slots, dict) else getattr(slots, "unverified", None)) or [])
    verdicts, extra = {}, []
    for f, v in got.items():
        if expected is None or f not in expected:
            extra.append(f)
    for f, exp in (expected or {}).items():
        e, g = comparable(f, exp), comparable(f, got.get(f))
        if e is None:
            verdicts[f] = "correct" if g is None else "wrong"
        elif g is None:
            verdicts[f] = "missed"
        else:
            verdicts[f] = "correct" if e == g else "wrong"
    unv = {"values": 0, "correct": 0, "wrong": 0, "unchecked": 0}
    for f in unverified:
        unv["values"] += 1
        v = verdicts.get(f)
        unv["correct" if v == "correct" else "wrong" if v == "wrong" else "unchecked"] += 1
    silent = [f for f, v in verdicts.items() if v == "wrong" and f not in unverified]
    return {"verdicts": verdicts, "extra": extra, "got": {f: got[f] for f in got}, "unverified": unverified,
            "unverified_counts": unv, "wrong_flagged_unverified": [f for f, v in verdicts.items() if v == "wrong" and f in unverified],
            "wrong_silent": silent}


def aggregate(scored: list) -> dict:
    """Totals over scored rows (the output of score_row, with the "expected" key present or absent)."""
    t = defaultdict(int)
    per_slot = defaultdict(lambda: defaultdict(int))
    for r in scored:
        t["rows"] += 1
        t["rows_with_gold"] += 1 if r.get("has_gold") else 0
        t["rows_all_correct"] += 1 if r.get("has_gold") and r["verdicts"] and all(v == "correct" for v in r["verdicts"].values()) else 0
        for f, v in r["verdicts"].items():
            t[v] += 1
            per_slot[f][v] += 1
        t["extra"] += len(r["extra"])
        for k, v in r["unverified_counts"].items():
            t["unverified_" + k] += v
        t["wrong_flagged_unverified"] += len(r["wrong_flagged_unverified"])
        t["wrong_silent"] += len(r["wrong_silent"])
    out = {k: t[k] for k in ("rows", "rows_with_gold", "rows_all_correct", "correct", "missed", "wrong", "extra",
                              "unverified_values", "unverified_correct", "unverified_wrong", "unverified_unchecked",
                              "wrong_flagged_unverified", "wrong_silent")}
    out["per_slot"] = {f: {k: c[k] for k in ("correct", "missed", "wrong")} for f, c in sorted(per_slot.items())}
    return out


# ---------------------------------------------------------------- running

def run_mode(rows: list, factory, default_today: date, stop_names=("DailyLimitReached",)):
    """Extract every row with factory(today). Returns (scored rows, stopped or None).
    Only a free-tier limit stop ends the run early (cleanly, the finished rows are kept); any other error propagates."""
    scored, stopped = [], None
    for row in rows:
        today = date.fromisoformat(row["today"]) if row["today"] else default_today
        try:
            slots = factory(lambda: today).extract(row["text"], row["asking"])
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ not in stop_names:
                raise
            stopped = {"reason": "Groq free-tier rate/daily limit", "cut_off_row": row["id"], "finished_rows": len(scored), "planned_rows": len(rows)}
            break
        s = score_row(row["expected"], slots)
        scored.append({"id": row["id"], "text": row["text"], "has_gold": row["expected"] is not None, "expected": row["expected"], **s})
    return scored, stopped


def main(argv=None, factories=None):
    """factories: {mode: (factory, label)} to replace the real extractors (tests)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=DEFAULT_CASES)
    ap.add_argument("--modes", default="rules", help="comma-separated: rules, local, cloud")
    ap.add_argument("--today", default=DEFAULT_TODAY, help="fixed 'today' for rows that give none")
    ap.add_argument("--max-rows", type=int, default=None, help="run at most N rows (plan a cloud run within the free quota)")
    ap.add_argument("--yes", action="store_true", help="required for cloud: confirms the planned Groq free-tier calls")
    ap.add_argument("--free-quota", type=int, default=modes_eval.FREE_DAILY_CALLS)
    ap.add_argument("--out", default=os.path.join(ROOT, "results"))
    ap.add_argument("--tag", default="")
    args = ap.parse_args(argv)
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    bad = [m for m in modes if m not in modes_eval.MODES]
    if bad or not modes:
        ap.error(f"--modes must be from {', '.join(modes_eval.MODES)}")
    if not os.path.isfile(args.cases):
        print(f"No messy-input cases file at {args.cases}\nPut the file there (JSONL, one object per line with a text field "
              f"{TEXT_KEYS} and optionally expected slots {GOLD_KEYS}), or pass --cases PATH. Nothing was run.")
        return 0
    rows, skipped = load_cases(args.cases)
    if args.max_rows is not None:
        rows = rows[: args.max_rows]
    if not rows:
        print(f"{args.cases} has no usable rows ({len(skipped)} skipped). Nothing was run.")
        return 0
    if "cloud" in modes and not factories:
        problem = modes_eval.cloud_guard(len(rows), modes_eval.CALLS_PER_MESSAGE, "rows", args.yes, args.free_quota, flag="--max-rows")
        if problem:
            print(problem)
            return 1
    default_today = date.fromisoformat(args.today)
    started = time.time()
    per_mode, details = {}, {}
    for m in modes:
        try:
            factory, label = (factories or {}).get(m) or modes_eval.extractor_factory(m)
        except Exception as e:  # noqa: BLE001  (missing libraries, bad VAIU_MODEL_RUNTIME)
            per_mode[m] = {"unavailable": f"{type(e).__name__}: {str(e).splitlines()[0][:200] if str(e) else ''}"}
            print(f"{m}: unavailable ({per_mode[m]['unavailable']})")
            continue
        try:
            scored, stopped = run_mode(rows, factory, default_today)
        except Exception as e:  # noqa: BLE001  (model files missing, auth error ...)
            per_mode[m] = {"extractor": label, "unavailable": f"{type(e).__name__}: {str(e).splitlines()[0][:200] if str(e) else ''}"}
            print(f"{m}: could not run ({per_mode[m]['unavailable']})")
            continue
        per_mode[m] = {"extractor": label, **aggregate(scored), "stopped_early": stopped}
        details[m] = scored
        a = per_mode[m]
        print(f"{m}: rows {a['rows']}, slots correct {a['correct']} missed {a['missed']} wrong {a['wrong']} (extra {a['extra']}); "
              f"unverified {a['unverified_values']} (correct {a['unverified_correct']}, wrong {a['unverified_wrong']}); "
              f"wrong flagged {a['wrong_flagged_unverified']}, silent wrong {a['wrong_silent']}")
        if stopped:
            print(f"  stopped at the free-tier limit after {stopped['finished_rows']} of {stopped['planned_rows']} rows")
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    doc = {"eval": "messy_input", "date": stamp, "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "cases_file": os.path.relpath(args.cases, REPO) if args.cases.startswith(REPO) else os.path.basename(args.cases),
           "rows": len(rows), "skipped_lines": skipped, "fixed_today_default": args.today, "modes_requested": modes,
           "model_runtime": os.environ.get("VAIU_MODEL_RUNTIME") or "torch" if "local" in modes else None,
           "definitions": __doc__.split("Scoring,")[1].split("This is an extractor-level")[0].strip(),
           "per_mode": per_mode, "rows_detail": details, "seconds": round(time.time() - started, 1)}
    os.makedirs(args.out, exist_ok=True)
    name = f"messy_input_{'-'.join(modes)}{'_' + args.tag if args.tag else ''}_{stamp}.json"
    path = os.path.join(args.out, name)
    if os.path.exists(path):
        print(f"{name} exists: use --tag, a recorded run is never overwritten")
        return 1
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"wrote {os.path.relpath(path, REPO) if path.startswith(REPO) else path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
