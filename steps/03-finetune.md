# Step 3: Fine-tune

Goal: a small open model that does intent and slot extraction.

## Build
- An intent + slot dataset in `finetune/data/` with a held-out test split. Say plainly how it was made (synthetic, hand-written, or mixed).
- LoRA-tune a ~1.5B open model on free Colab.
- Compare with Groq LLaMA on the same held-out split: intent accuracy, slot F1, latency, cost.
- `finetune/model_card.md`: data, method, results, limits.

## Rules
- The test split is never used for training or tuning.
- No paid compute. Free Colab and free API tiers only.
- Results go to a dated JSON in `evals/results/`.

## Done when
- Results JSON and model card exist.
- Tests cover the data loading and scoring code.
- The user has reviewed.
