"""Count exact and near-duplicate inputs between train and val/test (lowercased; digits and names masked).
Writes finetune/data/test_dedup.jsonl (test rows with no near-duplicate in train)."""
import json, re, sys
D = "finetune/data/"
load = lambda f: [json.loads(l) for l in open(D + f, encoding="utf-8")]
train, val, test = load("train.jsonl"), load("val.jsonl"), load("test.jsonl")
names = set()
for r in train + val + test:
    n = r["slots"].get("customer_name")
    if n: names.update(n.lower().split())
def norm(t):
    t = t.lower()
    t = re.sub(r"\S+@\S+", " EMAIL ", t)
    t = re.sub(r"bk_[0-9a-f]+", " BK ", t)
    t = re.sub(r"\d+", " N ", t)
    t = " ".join("NAME" if w.strip(".,!?") in names else w for w in t.split())
    return re.sub(r"[^\w\sऀ-ॿ]", "", t).strip()
exact = lambda t: re.sub(r"\s+", " ", t.lower().strip())
tr_exact = {exact(r["text"]) for r in train}; tr_norm = {norm(r["text"]) for r in train}
out = {}
for name, rows in (("val", val), ("test", test)):
    e = sum(exact(r["text"]) in tr_exact for r in rows); n = sum(norm(r["text"]) in tr_norm for r in rows)
    out[name] = {"n": len(rows), "exact_dup_of_train": e, "near_dup_of_train": n}
    if name == "test":
        for src in sorted({r["source"] for r in rows}):
            sub = [r for r in rows if r["source"] == src]
            out["test_" + src] = {"n": len(sub), "near_dup_of_train": sum(norm(r["text"]) in tr_norm for r in sub)}
keep = [r for r in test if norm(r["text"]) not in tr_norm]
with open(D + "test_dedup.jsonl", "w", encoding="utf-8") as f:
    for r in keep: f.write(json.dumps(r, ensure_ascii=False) + "\n")
out["test_dedup_n"] = len(keep)
print(json.dumps(out, indent=1))
json.dump(out, open("finetune/data/overlap_report.json", "w"), indent=1)
