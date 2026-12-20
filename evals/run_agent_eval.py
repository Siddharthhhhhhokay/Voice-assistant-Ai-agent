"""Runs the simulated conversations against the agent and writes a dated results file.

    .venv/bin/python evals/run_agent_eval.py --extractor rules
    .venv/bin/python evals/run_agent_eval.py --extractor groq   # needs a valid GROQ_API_KEY; uses free-tier quota
    .venv/bin/python evals/run_agent_eval.py --mode local       # the extractor the app uses in local mode (VAIU_MODEL_RUNTIME=mlx|torch)
    .venv/bin/python evals/run_agent_eval.py --mode cloud --max-conversations 15 --yes   # free tier only; --yes is required

--mode rules|cloud|local picks the extractor the app would use (see evals/modes_eval.py); --extractor still works.
The results file records the mode and, per conversation and in total, the unverified values (see evals/modes_eval.py).

The simulated user answers whichever slot the agent asks about (see build_conversations.py).
Everything runs on an in-memory store with a fixed `today`. No production database, no email.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.agent.confirm import ConfirmationGate  # noqa: E402
from backend.agent.graph import BookingAgent  # noqa: E402
from backend.agent.nlu import RuleExtractor  # noqa: E402
from backend.agent.tools import BookingTools  # noqa: E402
from backend.booking.store import BookingStore  # noqa: E402
from evals import modes_eval  # noqa: E402
from evals.scoring import aggregate, outcome, score_conversation, __doc__ as DEFINITIONS  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
MAX_TURNS = 14
PROBLEMS = {"slot_full", "day_full", "outside_hours", "date_in_past"}
# The simulated user's answer to "are you sure you want to cancel?": yes only if the conversation expects that cancellation.
# (the "hinglish" entry is only for re-running the historical evals/conversations/hinglish.json)
CANCEL_ANSWER = {"en": ("yes", "no"), "hi": ("हाँ", "नहीं"), "hinglish": ("haan", "nahi")}


def uniform_hours():
    """Eval mode: every restaurant takes bookings 12:00-23:00, as when the conversation sets were written (2026-12-14).
    The per-restaurant hours added on 2026-12-18 are app data; without this, old and new code would be judged on different rules."""
    from backend.booking import seed
    for d in getattr(seed, "DETAILS", {}).values():
        d["hours"] = ("12:00", "23:00")


def seed_store(store, conv):
    for i, f in enumerate(conv["setup"]["fill"]):
        fill(store, f, f"setup{i}")
    refs = {}
    ex = conv["setup"]["existing_booking"]
    if ex:
        b, _ = store.book(idempotency_key="existing_" + conv["id"], restaurant_id=ex["restaurant_id"],
                          customer_name=ex["customer_name"], email=ex["email"], party_size=ex["party_size"],
                          date=ex["date"], time=ex["time"])
        refs[ex["ref"]] = b["booking_id"]
    return refs


def fill(store, f, tag):
    for k in range(f["count"]):
        store.book(idempotency_key=f"fill_{tag}_{f['time']}_{k}_{f['date']}", restaurant_id=f["restaurant_id"],
                   customer_name="Rival Guest", email="rival@example.com", party_size=2, date=f["date"], time=f["time"])


def run_conversation(conv, extractor_factory, today):
    store = BookingStore(":memory:")
    gate = ConfirmationGate()
    tools = BookingTools(store, gate, today)
    extractor = extractor_factory(today)
    agent = BookingAgent(tools, extractor, gate, today)
    refs = seed_store(store, conv)
    pre_ids = {r["booking_id"] for r in store.list_bookings()}
    fill_ids = set(pre_ids)
    sub = lambda t: t.format(**{"B1": refs.get("B1", "")}) if "{" in t else t  # noqa: E731
    sid, transcript, tool_log = conv["id"], [], []
    asked, confirm_i, events_done, problem_slots = defaultdict(int), 0, False, set()
    summary, reports_unverified = None, False  # unverified fields and slots at the final summary (stage awaiting_confirm)
    msg = sub(conv["opening"])
    for _ in range(MAX_TURNS):
        out = agent.chat(sid, msg)
        transcript.append({"user": msg, "agent": out["reply"], "stage": out["stage"], "asking": out["asking"],
                           "tools": [list(t) for t in out["tool_log"]]})
        tool_log += out["tool_log"]
        reports_unverified = reports_unverified or "unverified" in out
        if out["stage"] == "awaiting_confirm":
            summary = {"unverified": list(out.get("unverified", [])), "slots": dict(out.get("slots") or {})}
        if out["stage"] == "done":
            for extra in conv["after_done"]:
                o2 = agent.chat(sid, extra)
                transcript.append({"user": extra, "agent": o2["reply"], "stage": o2["stage"], "asking": o2["asking"],
                                   "tools": [list(t) for t in o2["tool_log"]]})
                tool_log += o2["tool_log"]
            break
        if out["stage"] == "awaiting_confirm":
            if not events_done:
                events_done = True
                for ev in conv["events_on_first_confirm"]:
                    fill(store, ev["fill"], "event")
                fill_ids = {r["booking_id"] for r in store.list_bookings()}
            if confirm_i >= len(conv["on_confirm"]):
                break  # the user goes quiet
            msg, confirm_i = sub(conv["on_confirm"][confirm_i]), confirm_i + 1
        elif out["asking"] == "cancel_confirm":
            yes, no = CANCEL_ANSWER.get(conv["language"], CANCEL_ANSWER["en"])
            msg = yes if conv["expected"]["final_cancelled"] else no
        else:
            slot = out["asking"] or ""
            if any(outcome(t) in PROBLEMS for t in out["tool_log"]):  # agent just said full / bad time / past date
                problem_slots.add(slot)  # from now on this user answers that slot with the corrected value
            mode = "problem" if slot in problem_slots and slot in conv["facts_on_problem"] else "normal"
            phrases = (conv["facts_on_problem"] if mode == "problem" else conv["facts"]).get(slot)
            if not phrases:
                break  # the user has nothing to say to that question
            i = asked[(slot, mode)]
            asked[(slot, mode)] += 1
            msg = sub(phrases[min(i, len(phrases) - 1)])
    rows = store.list_bookings()
    new_confirmed = [r for r in rows if r["booking_id"] not in fill_ids and r["status"] == "confirmed"]
    existing_status = {ref: store.get_booking(bid)["status"] for ref, bid in refs.items()}
    sc = score_conversation(conv["expected"], new_confirmed, existing_status, tool_log)
    unv = modes_eval.unverified_report(summary, conv["expected"]["final_booking"], new_confirmed, sc["wrong_booking"], store.get_restaurant)
    store.close()
    # how often the agent had to ask the same slot again although nothing was full or invalid
    rephrases, last = 0, None
    for t in transcript:
        if t["asking"] and t["asking"] == last and not any(outcome(x) in PROBLEMS for x in t["tools"]):
            rephrases += 1
        last = t["asking"]
    return {"rephrase_requests": rephrases, "id": conv["id"], "language": conv["language"], "scenario": conv["scenario"], **sc, **unv,
            "reports_unverified": reports_unverified, "turns": len(transcript), "transcript": transcript,
            "new_confirmed": [{k: r[k] for k in ("restaurant_id", "date", "time", "party_size", "customer_name", "email")} for r in new_confirmed],
            "extractor_stats": getattr(extractor, "stats", None)}


def git_sha():
    # ROOT is evals/, so the paths are given from the repo top; before 2026-12-21 they were relative to evals/ and
    # matched nothing, so every results file written before then says working_tree_dirty_in_backend_or_evals: False regardless.
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain", "--", ":(top)backend", ":(top)evals"], cwd=ROOT, text=True).strip())
        return sha, dirty
    except Exception:
        return None, None


def make_factory(extractor: str):
    """(factory(today) -> extractor, label) for an --extractor name. rules, groq and hybrid_nodatefill are the three modes
    (rules, cloud, local) and are built by evals/modes_eval.py; the others are experimental."""
    mode = modes_eval.mode_of(extractor)
    if mode:
        return modes_eval.extractor_factory(mode)
    if extractor == "lora":
        from backend.llm.lora_extractor import LoraExtractor
        return ((lambda t: LoraExtractor(t, strict=True)),
                "lora: Qwen2.5-1.5B-Instruct + our LoRA adapter (local, transformers+peft) + rule merge/fallback; model output overrides the rules, same merge as the other LLM runs")
    if extractor == "hybrid":
        from backend.llm.lora_extractor import HybridExtractor
        return ((lambda t: HybridExtractor(t, strict=True)),
                "hybrid: LoRA Qwen2.5-1.5B for name/city/cuisine/booking id/cancel, rules for date/time/party size "
                "(LoRA fills them only if the rules find none); email from rules; disagreements on date/party size logged")
    if extractor == "ollama":
        from backend.llm import ollama_extractor
        from backend.llm.ollama_extractor import OllamaExtractor
        return ((lambda t: OllamaExtractor(t, strict=True)),
                f"ollama {ollama_extractor.OLLAMA_MODEL} (local, free) + rule merge/fallback (strict: aborts if the server is down)")
    raise ValueError(f"unknown extractor {extractor!r}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--extractor", choices=["rules", "groq", "ollama", "lora", "hybrid", "hybrid_nodatefill"], default=None,
                    help="the extractor to run (default rules); --mode is the same thing by the app's mode name")
    ap.add_argument("--mode", choices=list(modes_eval.MODES), default=None,
                    help="the extractor the app uses in that mode: rules -> RuleExtractor, cloud -> Groq (strict), "
                         "local -> hybrid LoRA model without date fill (VAIU_MODEL_RUNTIME=mlx|torch)")
    ap.add_argument("--max-conversations", type=int, default=None, help="run at most N conversations in total (plan a cloud run within the free quota)")
    ap.add_argument("--yes", action="store_true", help="required for a cloud run: confirms the planned Groq free-tier calls")
    ap.add_argument("--free-quota", type=int, default=modes_eval.FREE_DAILY_CALLS, help="free Groq requests per day assumed by the planner")
    ap.add_argument("--languages", default="en,hi", help="comma-separated: en,hi (hinglish only for old result files)")
    ap.add_argument("--limit", type=int, default=None, help="only the first N conversations of each language")
    ap.add_argument("--out", default=os.path.join(ROOT, "results"))
    ap.add_argument("--tag", default="", help="suffix for the result file name, e.g. postfix, so an earlier run is never overwritten")
    ap.add_argument("--ids-from", default=None, help="a saved result file; run exactly its completed_ids (for same-ids comparisons; an old result that holds Hinglish ids needs --languages en,hi,hinglish)")
    ap.add_argument("--conversations", default="conversations", help="folder under evals/ holding en.json, hi.json (and the old hinglish.json)")
    ap.add_argument("--data-note", default="SIMULATED. Template-generated from hand-written phrase banks by a rule-based user model; no real users or speech.")
    ap.add_argument("--app-hours", action="store_true", help="use the per-restaurant hours of the app instead of the eval's uniform 12:00-23:00")
    args = ap.parse_args(argv)
    if args.mode and args.extractor and modes_eval.MODE_TO_EXTRACTOR[args.mode] != args.extractor:
        ap.error(f"--mode {args.mode} means --extractor {modes_eval.MODE_TO_EXTRACTOR[args.mode]}; give only one of them")
    args.extractor = args.extractor or modes_eval.MODE_TO_EXTRACTOR[args.mode or "rules"]
    run_mode = args.mode or modes_eval.mode_of(args.extractor)
    if not args.app_hours:
        uniform_hours()
    today_d = date(2026, 12, 14)
    today = lambda: today_d  # noqa: E731
    languages = [l.strip() for l in args.languages.split(",") if l.strip()]
    if not languages or any(l not in CANCEL_ANSWER for l in languages) or len(set(languages)) != len(languages):
        sys.exit(f"--languages must be a comma-separated list of distinct names from {sorted(CANCEL_ANSWER)}, got {args.languages!r}")
    convs = []
    for lang in languages:
        with open(os.path.join(ROOT, args.conversations, f"{lang}.json"), encoding="utf-8") as f:
            c = json.load(f)
            convs += c[: args.limit] if args.limit else c
    if args.ids_from:
        with open(args.ids_from, encoding="utf-8") as f:
            keep = json.load(f)["completed_ids"]
        convs = [c for c in convs if c["id"] in set(keep)]
        assert len(convs) == len(keep), "some ids were not found"
    if args.extractor == "groq":  # interleave languages so a quota stop (or --max-conversations) still covers all of them
        by = {l: [c for c in convs if c["language"] == l] for l in languages}
        convs = [c for grp in zip(*by.values()) for c in grp]
    if args.max_conversations is not None:
        convs = convs[: args.max_conversations]
    if args.extractor == "groq":
        problem = modes_eval.cloud_guard(len(convs), modes_eval.CALLS_PER_CONVERSATION, "conversations", args.yes, args.free_quota)
        if problem:
            sys.exit(problem)
    elif args.extractor.startswith("hybrid") or args.extractor == "lora":
        modes_eval.model_runtime()  # fail early on a bad VAIU_MODEL_RUNTIME
    factory, label = make_factory(args.extractor)
    started = time.time()
    results = []
    stopped = None
    for conv in convs:
        try:
            results.append(run_conversation(conv, factory, today))
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ != "DailyLimitReached":
                raise
            stopped = {"reason": "Groq free-tier rate/daily limit", "cut_off_id": conv["id"], "finished_conversations": len(results),
                       "planned_conversations": len(convs),
                       "note": "this conversation was cut off mid-way: it is NOT scored and NOT counted as a failure"}
            print(f"Rate limit reached at {conv['id']}; stopping cleanly with {len(results)} finished conversations.")
            break
    if not results:
        sys.exit("No conversation finished; nothing to record.")
    by_lang = {lang: aggregate([r for r in results if r["language"] == lang]) for lang in languages}
    by_scn = defaultdict(list)
    for r in results:
        by_scn[r["scenario"]].append(r)
    fallback = defaultdict(int)
    llm_used = 0
    for r in results:
        st = r["extractor_stats"]
        if st:
            llm_used += st["llm_used"]
            for k, v in st["fallback"].items():
                fallback[k] += v
    disagreements = [{"conversation": r["id"], **d} for r in results for d in ((r["extractor_stats"] or {}).get("disagreements") or [])]
    sha, dirty = git_sha()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    doc = {
        "eval": "agent_eval", "date": stamp, "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_sha": sha, "working_tree_dirty_in_backend_or_evals": dirty,
        "mode": run_mode, "mode_chosen_by": "--mode" if args.mode else "--extractor",
        "model_runtime": modes_eval.model_runtime() if args.extractor.startswith("hybrid") or args.extractor == "lora" else None,
        "agent_under_test": {"graph": "backend/agent/graph.py (LangGraph)", "extractor": label,
                             "llm_calls": {"llm_used": llm_used, "fallbacks_by_error_type": dict(fallback)} if args.extractor != "rules" else None},
        "data": {"conversations": len(results), "per_language": {l: by_lang[l]["conversations"] for l in by_lang},
                 "kind": args.data_note, "folder": f"evals/{args.conversations}", "languages": languages,
                 "fixed_today": "2026-12-14", "hours": "per-restaurant app hours" if args.app_hours else "uniform 12:00-23:00 (eval mode)",
                 "cancel_confirm_answer": "yes only if the conversation expects the cancellation, else no, in its language", "store": "in-memory SQLite per conversation (not the production database)",
                 "authorship_caveat": "The same model (Claude) wrote the agent, the scenarios and the scorer, so scores are likely optimistic."},
        "definitions": DEFINITIONS.strip(),
        "overall": aggregate(results), "per_language": by_lang,
        "unverified": {"definitions": modes_eval.__doc__.split("UNVERIFIED VALUES.")[1].strip(),
                       "agent_reported_unverified": any(r["reports_unverified"] for r in results),
                       "overall": modes_eval.aggregate_unverified(results),
                       "per_language": {l: modes_eval.aggregate_unverified([r for r in results if r["language"] == l]) for l in languages}},
        "planned": {"conversations": len(convs), "max_conversations": args.max_conversations, "finished": len(results),
                    "groq_calls_planned": len(convs) * modes_eval.CALLS_PER_CONVERSATION if args.extractor == "groq" else None},
        "per_scenario": {s: aggregate(rs) for s, rs in sorted(by_scn.items())},
        "agent_asked_same_slot_again": {l: {"k": sum(1 for r in results if r["language"] == l and r["rephrase_requests"] > 0),
                                            "n": by_lang[l]["conversations"]} for l in by_lang},
        "avg_user_turns": round(sum(r["turns"] for r in results) / len(results), 2),
        "failures": [{"id": r["id"], "scenario": r["scenario"], "violations": r["violations"], "new_confirmed": r["new_confirmed"]}
                     for r in results if not r["success"]],
        "seconds": round(time.time() - started, 1),
        "completed_ids": [r["id"] for r in results],
        "hybrid_disagreements": disagreements if args.extractor.startswith("hybrid") else None,
        "not_run_ids": [c["id"] for c in convs if c["id"] not in {r["id"] for r in results}],
        "stopped_early": stopped,
    }
    os.makedirs(args.out, exist_ok=True)
    tag = f"agent_eval_{args.extractor}{'_' + args.tag if args.tag else ''}_{stamp}"
    assert not os.path.exists(os.path.join(args.out, tag + ".json")), f"{tag}.json exists: use --tag, never overwrite a recorded run"
    with open(os.path.join(args.out, tag + ".json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, tag + ".transcripts.jsonl"), "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps({k: r[k] for k in ("id", "language", "scenario", "success", "violations", "transcript", "new_confirmed", "unverified_fields", "unverified_values", "unverified_correct", "wrong_booking_with_unverified_readback")}, ensure_ascii=False) + "\n")
    o = doc["overall"]
    print(f"{tag}: task success {o['task_success']['k']}/{o['task_success']['n']}, tool-call {o['tool_call_accuracy']['k']}/{o['tool_call_accuracy']['n']}, "
          f"wrong-booking {o['wrong_booking_rate']['k']}/{o['wrong_booking_rate']['n']}")
    modes_eval.print_unverified("unverified", doc["unverified"]["overall"])
    for l, a in by_lang.items():
        print(f"  {l}: success {a['task_success']['k']}/{a['task_success']['n']}  tool {a['tool_call_accuracy']['k']}/{a['tool_call_accuracy']['n']}  wrong {a['wrong_booking_rate']['k']}/{a['wrong_booking_rate']['n']}")


if __name__ == "__main__":
    main()
