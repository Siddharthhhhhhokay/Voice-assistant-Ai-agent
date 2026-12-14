# Step 3: Fine-tune a small model
- Build an intent + slot dataset in finetune/data/ (train/val/test split; test never seen in training).
- LoRA-tune a small open model (e.g. Qwen2.5-1.5B) in train_lora.ipynb on free Colab.
- eval_compare.py: fine-tuned vs Groq LLaMA on the same test set: exact-match accuracy, slot F1, latency, cost per 1k.
- Write model_card.md (data, size, method, limits). Save results to evals/results/.
