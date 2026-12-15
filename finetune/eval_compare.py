"""Base Qwen2.5-1.5B-Instruct vs base + our LoRA adapter, on finetune/data/test.jsonl (never used in training).
Our SYNTHETIC test set (template-generated + hand-written by Claude). Greedy decoding, same prompt as the notebook.
Usage: python finetune/eval_compare.py [--limit N]"""
import argparse, json, os, sys, time
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from finetune.qwen_lora import QwenModel, ADAPTER, parse

FIELDS = ["customer_name", "date", "time", "party_size", "city", "cuisine", "email", "booking_id"]
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
load = lambda f: [json.loads(l) for l in open(os.path.join(D, f), encoding="utf-8")]


def score(preds, rows):
    n = len(rows)
    valid = sum(p is not None for p in preds)
    exact = sum(p is not None and p.get("intent") == json.loads(r["target"])["intent"] and (p.get("slots") or {}) == r["slots"] for p, r in zip(preds, rows))
    intent = sum(p is not None and p.get("intent") == r["intent"] for p, r in zip(preds, rows))
    per = {}
    for f in FIELDS:
        rel = [(p, r) for p, r in zip(preds, rows) if f in r["slots"]]  # rows where the gold has this slot
        per[f] = {"correct": sum(p is not None and (p.get("slots") or {}).get(f) == r["slots"][f] for p, r in rel), "of_gold": len(rel)}
        per[f]["spurious_on_rows_without_it"] = sum(p is not None and f not in r["slots"] and (p.get("slots") or {}).get(f) not in (None, "")
                                                    for p, r in zip(preds, rows))
    return {"n": n, "valid_json": f"{valid}/{n}", "exact_match": f"{exact}/{n}", "intent_accuracy": f"{intent}/{n}",
            "per_field_correct_of_gold": {f: f"{v['correct']}/{v['of_gold']}" for f, v in per.items()},
            "per_field_spurious": {f: v["spurious_on_rows_without_it"] for f, v in per.items()}}, exact


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--limit", type=int); a = ap.parse_args()
    test = load("test.jsonl"); dedup_ids = {r["id"] for r in load("test_dedup.jsonl")}
    if a.limit: test = test[:a.limit]
    out = {"eval": "finetune_compare", "date": "2026-12-14", "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "data": f"OUR SYNTHETIC TEST SET finetune/data/test.jsonl: {len(test)} examples (239 template-generated + 67 hand-written by Claude), never used in training. Not real users.",
           "dedup_subset": f"test_dedup.jsonl: the test rows with no near-duplicate (lowercase, digits and names masked) in train; {len(dedup_ids)} rows",
           "decoding": "greedy, max 160 new tokens, same prompt as finetune/train_lora.ipynb", "models": {}}
    fails = []
    for name, adapter in (("base_untuned", None), ("lora_finetuned", ADAPTER)):
        m = QwenModel(adapter); preds, raws, t0 = [], [], time.time()
        for r in test:
            raw = m.generate(r["today"], r["asking"], r["text"]); raws.append(raw); preds.append(parse(raw))
        secs = time.time() - t0
        full, ex_full = score(preds, test)
        ded_idx = [i for i, r in enumerate(test) if r["id"] in dedup_ids]
        ded, _ = score([preds[i] for i in ded_idx], [test[i] for i in ded_idx])
        by_lang = {l: score([p for p, r in zip(preds, test) if r["language"] == l], [r for r in test if r["language"] == l])[0]["exact_match"] for l in ("en", "hi", "hinglish")}
        out["models"][name] = {"full_test": full, "dedup_test": ded, "exact_match_by_language": by_lang,
                               "seconds_per_example": round(secs / len(test), 3), "device": m.device}
        print(name, full["exact_match"], full["valid_json"], ded["exact_match"], f"{secs/len(test):.2f}s/ex", flush=True)
        if adapter:
            for p, raw, r in zip(preds, raws, test):
                if p is None or p.get("intent") != r["intent"] or (p.get("slots") or {}) != r["slots"]:
                    fails.append({"id": r["id"], "input": r["text"], "asking": r["asking"], "expected": json.loads(r["target"]), "output": raw})
        del m
    out["lora_failures_total"] = len(fails)
    out["lora_10_worst_failures"] = fails[:10]
    out["note_on_worst"] = "'worst' = first 10 failures in file order; there is no severity score. All failures are listed in lora_failures_all."
    out["lora_failures_all"] = fails
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evals", "results", "finetune_compare_2026-12-14.json")
    assert not os.path.exists(p), "result file exists; never overwrite"
    json.dump(out, open(p, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
