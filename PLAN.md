# VAIU upgrade plan

## Plan to finish (agreed 2026-12-18)
This supersedes the order of the step table below; the table keeps the history and the resume numbers.

| # | Work | Done when | Status |
|---|---|---|---|
| 1 | Secure and merge | MongoDB, OpenWeather and Gmail passwords rotated (**user**); uncommitted edits on `main` reviewed; branch merged | todo |
| 2 | Fix understanding: names, spoken times, holidays, "next Friday"; agent rephrases instead of repeating | scored once on a blind set of about 40 conversations written by an agent that never saw the parsing code | in progress |
| 3 | New UI in Vite + React + TypeScript, connected to `/api/agent/chat` (today's client never calls the agent) | a booking works by voice and typing in EN/HI/Hinglish on phone and laptop | built in `web/`, typing checked against the real agent; voice not tried yet |
| 4 | Hinglish speech: Whisper vs browser speech recognition | word error rate in `evals/results/`; user records about 50 clips from `read_aloud.csv` | todo |
| 5 | Safety and tracing: run the injection set; traces without emails or keys | block and false-refusal rates in `evals/results/` | todo |
| 6 | Ship: Docker, hosted demo with synthetic restaurants, short README, 2-minute video, resume bullets | a stranger can book on the hosted demo | todo |

Left out on purpose: more fine-tuning, the Zomato data (licence unverified), accounts, payments.

UI: one screen, conversation left and a booking card right that fills in live (a bottom sheet on mobile). Warm off-white, near-black text,
one deep green accent, one font that covers Devanagari, thin lines, dark mode, no emojis or gradients. Mic is the main control with
listening / thinking / speaking states; typing always works. Tap a detail to correct it; Confirm is disabled until all details are in.
Also needed: slot-full alternatives, a confirmation ticket, cancellation, and clear mic and network errors. The chat API must return the slots.

| Step | What | Resume number it produces | Status |
|---|---|---|---|
| 0 | Audit the current repo and fit this plan to it | none | done 2026-12-14 (awaiting go-ahead) |
| 1 | LangGraph booking agent with typed tools, confirm step, idempotent booking | (feeds step 2) | built, 142 tests pass, awaiting your review |
| 2 | Agent eval set: ~100 EN/HI/Hinglish conversations + N Claude-simulated user personas | task success %, tool-call accuracy %, wrong-booking rate | partly done: 102 scripted conversations scored with the rules extractor and with a local 3B LLM extractor. Groq run limited by the free tier (100 requests/day). 20 live persona conversations played (rules agent): 18/20 success, 0 wrong bookings. Bugs fixed; scripted rerun 102/102 (rules), 24/102 (local 3B, unchanged), persona replay 5/5 (all regression checks, not held out). Groq run still not done. Awaiting your review |
| 3 | LoRA fine-tune a small model for intent + slot extraction | accuracy vs a baseline (old Groq LLaMA model is gone), latency, cost | LoRA-tuned Qwen2.5-1.5B: 266/306 exact match on our synthetic test set vs 20/306 untuned. Hinglish held-out not scored; no hosted-model baseline yet. Awaiting your review |
| 4 | Hinglish speech: Whisper vs current speech-to-text | word error rate % | todo |
| 5 | Safety + tracing: prompt-injection tests, Opik traces | injection block rate %, refusal rate % | todo |
| 6 | README, demo video, resume bullets | none | todo |

## Target layout (fitted to the real code by step 0)
Existing code stays where it is. `frontend/` becomes the existing `client/`; the Node server stays in `server/` and keeps running until the Python backend matches it.
```
vaiu/
  CLAUDE.md  PLAN.md  steps/  context/  progress/
  client/                   existing React app (unchanged)
  server/                   existing Node/Express app (unchanged, stays runnable)
  backend/                  NEW Python (FastAPI), serves the same /api/* routes the client calls
    api/                    routes
    agent/                  graph.py, state.py, tools.py, schemas.py, prompts/
    booking/                store.py, idempotency.py  (local SQLite or in-memory; never Atlas)
    llm/                    Groq client + fine-tuned model client
    speech/                 Whisper STT, current STT adapter, TTS
    safety/                 injection checks, refusals
    tracing.py              Opik
  evals/
    conversations/  personas/
    run_agent_eval.py  run_injection_eval.py  run_wer_eval.py
    results/                dated JSON, the only source for resume numbers
  finetune/
    data/  train_lora.ipynb  eval_compare.py  model_card.md
  tests/                    pytest
  docker-compose.yml  .env.example  README.md
```
Changes from the first layout: `frontend/` is `client/`; added `server/`; the restaurant data store is new (the app has none); the new backend must not touch the Atlas database or send real email in tests and evals.

## Risks per step
| Step | Risk |
|---|---|
| 1 | The app has no restaurant data, so `search_restaurants` needs a small seed set (synthetic, say so). System Python is 3.9.6; current LangGraph needs a newer Python, so a venv with 3.10+ is required. The existing confirm step is not wired (see architecture), so the agent defines the real confirm gate. Keep the client working by matching the `/api/*` shapes, or by a small client change that you approve. |
| 2 | "Claude-simulated personas" conflicts with the no-paid-API rule (see Open decisions). Groq free-tier rate limits cap how many full conversations can run per day; say before bulk runs. Simulated users mean every number must be labelled simulated. |
| 3 | 16 GB Apple M5: LoRA on a 1.5B model is possible locally but slow; free Colab is the plan. Colab session limits and the intent+slot dataset being synthetic (the test set may be easier than real speech). |
| 4 | The current STT is the browser Web Speech API: no API and no audio-file input, so the comparison needs a recorded browser session or Chrome fake-audio capture (unverified). Whisper large runs slowly on CPU; use a small model locally or Colab. Need Hinglish recordings (self-recorded or synthetic TTS; label which). |
| 5 | Opik free tier limits. Traces must not carry keys or emails. Attack set is written by us, so the block rate is only on our set. |
| 6 | Resume bullets can only use numbers that exist in `evals/results/`. Secrets in git history must be dealt with before any public push. |

## Decisions made (2026-12-14, see context/decisions.md)
1. Secrets fixed: `.gitignore`, `.env` untracked, `.env.example`, keys read from env. Old values are still in git history: **rotate the Groq key, Mongo password, OpenWeather key and Gmail app password yourself.**
2. Remote: `origin` = `siddharth-makwana/Voice-assistant-Ai-agent`. Nothing pushed yet.
3. Simulated users are played by Claude in the session (no API cost). The agent under test uses Groq free tier. The resume says "Claude-simulated".
4. `client/` and `server/` stay; new Python `backend/` beside them.
5. Cleanup done as its own commit.
6. Python 3.12.15 in `.venv` (created with uv, git-ignored).

## Still open
- Remaining hygiene found in the audit, not yet fixed: `parse.js` returns stack traces to the client; `/api/ai` is an open Groq proxy; request bodies (with emails) are logged; client shows `DEBUG:` messages. Fix when step 1 touches these routes, or say if you want it sooner.
