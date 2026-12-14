# VAIU upgrade plan

| Step | What | Resume number it produces | Status |
|---|---|---|---|
| 0 | Audit the current repo and fit this plan to it | none | todo |
| 1 | LangGraph booking agent with typed tools, confirm step, idempotent booking | (feeds step 2) | todo |
| 2 | Agent eval set: ~100 EN/HI/Hinglish conversations + N Claude-simulated user personas | task success %, tool-call accuracy %, wrong-booking rate | todo |
| 3 | LoRA fine-tune a small model for intent + slot extraction | accuracy vs Groq LLaMA, latency, cost | todo |
| 4 | Hinglish speech: Whisper vs current speech-to-text | word error rate % | todo |
| 5 | Safety + tracing: prompt-injection tests, Opik traces | injection block rate %, refusal rate % | todo |
| 6 | README, demo video, resume bullets | none | todo |

## Target layout
```
vaiu/
  CLAUDE.md  PLAN.md  steps/
  frontend/                 current web app
  backend/
    api/                    FastAPI routes
    agent/                  graph.py, state.py, tools.py, schemas.py, prompts/
    booking/                store.py, idempotency.py
    llm/                    Groq client + fine-tuned model client
    speech/                 Whisper STT, current STT, TTS
    safety/                 injection checks, refusals
    tracing.py              Opik
  evals/
    conversations/          test cases
    run_agent_eval.py  run_injection_eval.py  run_wer_eval.py
    results/                dated JSON, the only source for resume numbers
  finetune/
    data/  train_lora.ipynb  eval_compare.py  model_card.md
  tests/
  docker-compose.yml  .env.example  README.md
```
Step 0 may change this layout to fit the existing code. Record any change here.
