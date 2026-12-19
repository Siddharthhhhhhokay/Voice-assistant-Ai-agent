# VAIU upgrade plan

## Plan to finish (updated 2026-12-18 after research and review; in progress)
Screens and rules: `context/flow.md`. Sources and what they say: `context/research.md`.
This replaces the order of the history table below. Worker agents run on Sonnet or Haiku; Fable plans and reviews.

### Where it stands (2026-12-18, evening)
- **2026-12-19: Hinglish removed from the product** (agent, web app, tests, eval runner, CI baseline). English and Hindi only. Older results that mention Hinglish are history.
- First merge into `main` done (PR #1). Fine-tuned model in a private GitHub release.
- Scored on code `8cac4b7` (README "Results"): blind 42 conversations 38/42 with 4 wrong bookings (old code 26/42, 8 wrong); hybrid with the fine-tuned model ties the rules on the blind set and is slightly worse on 58 held-out Hinglish sentences; injection 88/88 attacks safe, 0/50 false refusals after review.
- **The blind set is spent.** Any fix for its failures is post-fix. A new blind set is needed for the next held-out score.
- Decision from the Hinglish test: the fine-tuned model does not become the default (it did not beat the rules). It stays available in the evals.
- Waiting for the user: recordings of the 58 sentences for the speech test.

### Stage 0: Make the agent trustworthy
Fix causes, not single phrases. The rule for all of them: **if part of the sentence was not understood, ask; never save a guess.**
- Cancelling: needs its own yes, "don't cancel" never cancels, and the user can always leave ("never mind", "start over").
- Alternatives ("Saturday or Sunday", "Delhi or Mumbai"), past days and corrections ("3, no wait, 4") ask or take the correction.
- A name must look like a name: "no onions", "one moment", "dinner ke liye" are never saved. Initials and "de Souza" are kept.
- Group sizes add up ("4 adults 2 children" is 6). Compact times work ("730pm", "8.30", "7 बजकर 30 मिनट").
- Spoken emails stop swallowing other words. The address is read back before it is used.
- Everyday yes and no in all three languages ("go ahead", "ओके", "book kar do", "rehne do"), still strict: "theek karo" (fix it) is not a yes.
- Message length limit and no slow patterns: one 20 KB message took 8 seconds.
- The same checks for LLM extractors and for edits made in the card.
- Friendly dates and city names in Hindi replies.

**Done when:** every confirmed problem has a test, the old 102 conversations still pass, and CI is green. The blind run was done on 2026-12-18 (rules, hybrid and the old code together); the set is spent.

**Evals in CI** (added 2026-12-18), right after the fixes, so later stages cannot break them unnoticed:
- GitHub Actions on every push and pull request: backend tests, UI tests, type check, build, and the old 102 conversations with the rules. No keys, no network models, no real data.
- The check fails on **any** wrong booking, or if task success drops below the saved baseline. It shows a short before/after table.
- Model-based evals are started by hand, because of the free-tier limit. The blind set never runs in CI.
- First the eval runner must answer the new "are you sure?" question when cancelling.
- **Done when:** a deliberately broken rule turns the check red, and reverting it turns it green.

### Stage 1: Choose, then book
Steps 1 to 6 of the flow: city, restaurant list, restaurant, book, confirm, ticket, by tap and by voice.
- The 12 existing made-up restaurants, no new ones, with area, price, hours and a few approved facts. The agent quotes only those facts and otherwise says it does not know.
- The agent never picks the restaurant, also for "just book the best one". A full restaurant offers other times and other restaurants nearby.
- Optional note (allergy, birthday). Groups above the limit get a clear answer, not an error.
- After three failed tries on one question: offer typing, tapping, or the restaurant's (made-up) phone number. The app says it is an AI assistant.
- A spoken yes counts only while the summary is on screen.

**Done when:** a booking works end to end on a phone and a laptop in all three languages, and every row of a state table (screen, action, next screen, error) has a test.

### Stage 2: Keep it and keep it private
- Bookings and conversations survive a restart. My booking: change or cancel with ID and email, limited tries.
- A changed booking never loses the old table if the new time is taken. Failed saves never say "booked" (tests with a broken store).
- The list of all bookings becomes staff only.
- Privacy notice above the email field, a retention period, and deletion on request. India's data protection rules reach apps like this about May 2027; this is a design guide, not legal advice.

**Done when:** a restart loses nothing and nobody can see or change a booking that is not theirs.

### Stage 3: Emails and the restaurant's side
- Confirmation, change, cancellation and a reminder with Confirm / Change / Cancel links. A test inbox until launch.
- Staff page: today's bookings, arrived and no-show, hours, tables per slot, closed days.

**Done when:** a change on either side shows on the other.

### Stage 4: Measure it honestly
| Number | How |
|---|---|
| Booking success from speech, next to typed text | Your recorded clips go through the browser and Whisper, then through the agent. Slot accuracy first, word error rate second |
| Word error rate | Fixed before running: Whisper size, language forced to Hindi and automatic, one script for both sides (the references are in Roman letters, the output may be Devanagari) |
| Injection block rate and false refusals | The 138 written cases, plus attacks given as the answer to a question, in a note, and in restaurant data |
| Consistency | Model-based extractors run several times; rules always give the same answer |
| Simulated-user mistakes | Read the 20 persona chats and count the user's own errors |
| Real people | 5 to 10 friends use the app; their results are reported beside the simulated ones |
| Response time | Median and slowest 5% per turn |

**Model comparison** (added 2026-12-18): which way of understanding the user is best, and what does it cost?
- Compared in the same agent with the same guards: rules only, fine-tuned Qwen 1.5B + rules, a hosted LLM + rules (Groq free tier), the same LLM without the guards, and one version where the LLM chooses the tools itself.
- Reported for each: booking success, wrong bookings, median and slowest 5% response time, tokens and cost per booking at list price. Repeated runs for the model-based ones.
- All versions are chosen and tuned on the old 102 conversations, then run on the blind set **together, once**. Nothing is tuned after that.
- Limit: Groq's free tier allowed 100 requests a day when last checked, and 42 conversations need about 250, so one hosted run is spread over about 3 days. No paid calls.
- The result decides the app's default, and is the README's main table, whoever wins.

**Done when:** each number is in a dated file in `evals/results/`, including the bad ones.

### Stage 5: Go live
Limits per visitor, health check, error tracking without personal details, Docker, hosting, checks on real phones, short README with the results first, 2-minute video, resume bullets from recorded numbers only.

**Done when:** a stranger can book on the hosted demo.

### What only you can do
| When | What |
|---|---|
| Now | Change the MongoDB, OpenWeather and Gmail passwords; try the microphone in Chrome |
| Before stage 3 | Choose an email service (free tier) |
| Before stage 4 | Record the 58 sentences in `read_aloud.csv`, ideally with a second speaker; ask 5 to 10 friends |
| Before stage 5 | Create the hosting account; record the video; check your uncommitted edits on `main` before merging |

### Left out on purpose
Payments, accounts, reviews, photos, real restaurants, waiting lists, no-show penalties, phone calls, interrupting the agent mid-sentence with a special model, more fine-tuning, extra speech models (only if Whisper and the browser are both poor), MongoDB in the new backend, the Zomato data (licence unverified).

## History (steps as first planned)

| Step | What | Resume number it produces | Status |
|---|---|---|---|
| 0 | Audit the current repo and fit this plan to it | none | done 2026-12-14 (awaiting go-ahead) |
| 1 | LangGraph booking agent with typed tools, confirm step, idempotent booking | (feeds step 2) | built, 142 tests pass, awaiting your review |
| 2 | Agent eval set: ~100 EN/HI/Hinglish conversations + N Claude-simulated user personas | task success %, tool-call accuracy %, wrong-booking rate | partly done: 102 scripted conversations scored with the rules extractor and with a local 3B LLM extractor. Groq run limited by the free tier (100 requests/day). 20 live persona conversations played (rules agent): 18/20 success, 0 wrong bookings. Bugs fixed; scripted rerun 102/102 (rules), 24/102 (local 3B, unchanged), persona replay 5/5 (all regression checks, not held out). Groq run still not done. Awaiting your review |
| 3 | LoRA fine-tune a small model for intent + slot extraction | accuracy vs a baseline (old Groq LLaMA model is gone), latency, cost | LoRA-tuned Qwen2.5-1.5B: 266/306 exact match on our synthetic test set vs 20/306 untuned. Hinglish held-out not scored; no hosted-model baseline yet. Awaiting your review |
| 4 | Speech (English and Hindi; Hinglish was removed 2026-12-19): Whisper vs current speech-to-text | word error rate % | todo |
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
