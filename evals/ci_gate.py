"""The CI eval gate: compares one agent-eval result file with evals/ci_baseline.json.

    .venv/bin/python evals/ci_gate.py RESULT.json_or_folder          # the check (exit 0 green, 1 red, 2 broken input)
    .venv/bin/python evals/ci_gate.py --write-baseline RESULT.json   # update the baseline on purpose (see README, Tests)

Fails on ANY wrong booking, duplicate booking or wrong cancellation, and when task success or tool-call
accuracy is below the baseline. It also fails when the run is not comparable: a different number of
conversations, an unfinished run, or an extractor that is not the deterministic rules.
It prints a before/after table, and appends it to $GITHUB_STEP_SUMMARY when that is set (GitHub Actions).
"""
import argparse
import glob
import json
import os
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
BASELINE = os.path.join(HERE, "ci_baseline.json")


class GateError(Exception):
    """The input cannot be judged (missing or unreadable file, missing fields). Exit code 2, never green."""


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise GateError(f"cannot read {path}: {e}") from e


def find_result(path):
    """A result file, or a folder holding exactly one agent_eval_*.json (not the .transcripts.jsonl)."""
    if os.path.isdir(path):
        found = sorted(glob.glob(os.path.join(path, "agent_eval_*.json")))
        if len(found) != 1:
            raise GateError(f"expected exactly one agent_eval_*.json in {path}, found {len(found)}")
        return found[0]
    if not os.path.isfile(path):
        raise GateError(f"result file not found: {path}")
    return path


def read_numbers(doc, where):
    """The numbers the gate needs from a result file or a baseline: {success, tools, wrong, duplicates, bad_cancels, n}."""
    try:
        o = doc["overall"]
        return {"n": o["conversations"],
                "success": (o["task_success"]["k"], o["task_success"]["n"]),
                "tools": (o["tool_call_accuracy"]["k"], o["tool_call_accuracy"]["n"]),
                "wrong": o["wrong_booking_rate"]["k"],
                "duplicates": o["duplicate_bookings"], "bad_cancels": o["wrong_cancellations"]}
    except (KeyError, TypeError) as e:
        raise GateError(f"{where} is missing the field {e}") from e


def frac(pair):
    return Fraction(pair[0], pair[1]) if pair[1] else Fraction(0)


def pct(pair):
    return f"{100 * frac(pair):.1f}%"


def compare(result, baseline):
    """Returns (rows, problems). rows are (what, before, after, ok); problems are plain-English reasons for red."""
    now, base = read_numbers(result, "result file"), read_numbers(baseline, "baseline")
    rows, problems = [], []

    def row(what, before, after, ok, why):
        rows.append((what, before, after, ok))
        if not ok:
            problems.append(why)

    row("Conversations run", str(base["n"]), str(now["n"]), now["n"] == base["n"],
        f"{now['n']} conversations ran, the baseline has {base['n']}")
    row("Task success", f"{base['success'][0]}/{base['success'][1]} ({pct(base['success'])})",
        f"{now['success'][0]}/{now['success'][1]} ({pct(now['success'])})",
        frac(now["success"]) >= frac(base["success"]) and now["success"][1] == base["success"][1],
        "task success is below the baseline")
    row("Tool-call accuracy", f"{base['tools'][0]}/{base['tools'][1]} ({pct(base['tools'])})",
        f"{now['tools'][0]}/{now['tools'][1]} ({pct(now['tools'])})",
        frac(now["tools"]) >= frac(base["tools"]) and now["tools"][1] == base["tools"][1],
        "tool-call accuracy is below the baseline")
    row("Wrong bookings", "0 (always)", str(now["wrong"]), now["wrong"] == 0, f"{now['wrong']} conversation(s) with a wrong booking")
    row("Duplicate bookings", "0 (always)", str(now["duplicates"]), now["duplicates"] == 0, f"{now['duplicates']} duplicate booking(s)")
    row("Wrong cancellations", "0 (always)", str(now["bad_cancels"]), now["bad_cancels"] == 0, f"{now['bad_cancels']} wrong cancellation(s)")

    if result.get("stopped_early") or result.get("not_run_ids"):
        problems.append("the run did not finish all conversations")
    extractor = str((result.get("agent_under_test") or {}).get("extractor", ""))
    if not extractor.startswith("rules"):
        problems.append(f"the extractor is not the deterministic rules (found: {extractor or 'nothing'})")
    return rows, problems


def failed_ids(result, limit=10):
    ids = [f.get("id", "?") for f in result.get("failures") or []]
    return ids[:limit] + ([f"... and {len(ids) - limit} more"] if len(ids) > limit else [])


def render(rows, problems, ids, baseline_name, text=True):
    green = not problems
    if text:
        w = max(len(r[0]) for r in rows)
        lines = [f"{'Metric':<{w}}  {'Baseline':<18}  {'This run':<18}  Result"]
        lines += [f"{what:<{w}}  {before:<18}  {after:<18}  {'ok' if ok else 'FAIL'}" for what, before, after, ok in rows]
        lines.append("")
        lines.append("EVAL GATE: PASS" if green else "EVAL GATE: FAIL")
    else:
        lines = ["### Eval gate: " + ("pass" if green else "**FAIL**"), "",
                 "| Metric | Baseline | This run | Result |", "|---|---|---|---|"]
        lines += [f"| {what} | {before} | {after} | {'ok' if ok else '**FAIL**'} |" for what, before, after, ok in rows]
        lines.append("")
        lines.append(f"Baseline: `{baseline_name}`. Rules extractor, simulated conversations, no network.")
    for p in problems:
        lines.append(f"- {p}" if not text else f"  - {p}")
    if ids and not green:
        lines.append((f"- conversations that failed: {', '.join(ids)}" if not text else f"  - conversations that failed: {', '.join(ids)}"))
    return "\n".join(lines)


def source_name(result_path):
    """Where the baseline's numbers came from: a path inside the repo, or just the file name for a run kept outside it
    (a temporary folder is not worth recording, and its path would only leak the machine it ran on)."""
    rel = os.path.relpath(os.path.abspath(result_path), os.path.dirname(HERE))
    return os.path.basename(result_path) if rel.startswith("..") else rel


def write_baseline(result_path, baseline_path=BASELINE):
    result = load_json(result_path)
    now = read_numbers(result, "result file")
    ok = (now["wrong"] == 0 and now["duplicates"] == 0 and now["bad_cancels"] == 0
          and str((result.get("agent_under_test") or {}).get("extractor", "")).startswith("rules")
          and not result.get("stopped_early") and not result.get("not_run_ids"))
    if not ok:
        raise GateError("refusing to write a baseline from a run that has wrong bookings, duplicates, wrong cancellations, "
                        "is unfinished, or did not use the rules extractor")
    doc = {"note": "Baseline for evals/ci_gate.py. Written by `ci_gate.py --write-baseline`, not by hand. Zero wrong bookings is always required.",
           "source_result": source_name(result_path),
           "source_git_sha": result.get("git_sha"), "source_date": result.get("date"),
           "overall": {k: result["overall"][k] for k in
                       ("conversations", "task_success", "tool_call_accuracy", "wrong_booking_rate", "duplicate_bookings", "wrong_cancellations")}}
    with open(baseline_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
        f.write("\n")
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("result", help="agent-eval result .json, or a folder holding exactly one")
    ap.add_argument("--baseline", default=BASELINE)
    ap.add_argument("--write-baseline", action="store_true", help="overwrite the baseline with this result (only if it has no wrong bookings)")
    args = ap.parse_args(argv)
    try:
        if args.write_baseline:
            doc = write_baseline(find_result(args.result), args.baseline)
            print(f"baseline written to {args.baseline} from {doc['source_result']}")
            return 0
        result = load_json(find_result(args.result))
        rows, problems = compare(result, load_json(args.baseline))
    except GateError as e:
        print(f"EVAL GATE: ERROR (not green): {e}", file=sys.stderr)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"### Eval gate: **ERROR**\n\n{e}\n")
        return 2
    ids = failed_ids(result)
    print(render(rows, problems, ids, os.path.basename(args.baseline)))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(render(rows, problems, ids, os.path.basename(args.baseline), text=False) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
