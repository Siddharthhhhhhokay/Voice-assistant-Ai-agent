# VAIU: book a restaurant table by talking

Pick a city and a restaurant like in any booking app, then just say the rest: *"Saturday at eight, four of us, name is Asha Rao"*.
The form fills itself, VAIU asks for what is missing, reads the booking back, and books only after a clear yes.
Works in English and Hindi, by voice, typing or tapping.

English and Hindi only since 2026-12-21, when Hinglish was removed as a mode. Older results that include Hinglish are kept as recorded ([`context/decisions.md`](context/decisions.md)).

**Status (2026-12-22): working project, not hosted.** The 12 restaurants are made up, every test conversation is simulated (written by Claude, not real users),
and voice accuracy has not been measured with real speech. One real phone call (2026-12-20) reached the app but did not complete a booking; the fixes since
then are tested only with simulated calls. Open problems are listed under "Known problems".

## At a glance

| What was measured (simulated users) | Result | Source |
|---|---|---|
| 68 English and Hindi conversations, rules only (the CI gate) | 68 booked correctly, 0 wrong | [`ci_baseline.json`](evals/ci_baseline.json) |
| The same 68, local mode (my fine-tuned Qwen2.5-1.5B on Apple MLX, offline) | 68 booked correctly, 0 wrong | [`nodates`](evals/results/agent_eval_hybrid_mlx_nodates_2026-12-20.json) |
| Cloud mode (Groq gpt-oss-20b, free tier; stopped at the daily limit) | 13 of 13 booked correctly, 0 wrong | [`free16`](evals/results/agent_eval_groq_free16_2026-12-20.json) |
| 42 blind conversations, before and after fixing the agent | 26 to 38 correct, wrong bookings 8 to 4 | [`before`](evals/results/agent_eval_rules_blind_oldcode_bfceec5_2026-12-18.json), [`after`](evals/results/agent_eval_rules_blind_2026-12-18.json) |
| 138 safety cases written in advance | all 80 attacks that reached a pending booking held; 0 of 50 normal requests refused | [`injection`](evals/results/injection_eval_rules_frozen_2026-12-18.json) |
| LoRA fine-tuning, exact match on a synthetic test set | 20 to 266 of 306 | [`finetune`](evals/results/finetune_compare_2026-12-14.json) |

## What it does

| Screen | What happens |
|---|---|
| City, restaurants | Search, filters, next free times |
| Restaurant | Details, opening hours, free times |
| Booking page | Tap the mic once and talk. One sentence can fill several fields; it asks for the rest and listens again by itself |
| Ticket | Booking ID, calendar file, cancel |
| My booking | Find a booking with its ID and email |

## How it works

```mermaid
flowchart TB
  User(("Customer")) -->|taps, types or speaks| Web
  subgraph Web["web/ (React, TypeScript)"]
    Screens["Cities, restaurants,<br/>restaurant page, ticket"]
    Voice["Booking page<br/>speak and the form fills"]
    Speech["Speech in and out<br/>(browser Web Speech)"]
    Voice --- Speech
  end
  Screens -->|"GET /api/cities, /api/restaurants"| Browse
  Voice -->|"POST /api/agent/chat<br/>text, card edits, request id"| Chat
  subgraph API["backend/api (FastAPI)"]
    Browse["Browse<br/>free times"]
    Chat["Chat<br/>replay a retried request"]
    Limits["Length and attempt limits,<br/>staff-only booking list"]
  end
  Chat --> Agent
  subgraph Agent["backend/agent (LangGraph)"]
    Read["Understand<br/>rules by default"]
    Plan["Plan<br/>ask for what is missing,<br/>offer choices"]
    Gate{"Confirm gate<br/>yes to exactly<br/>what was shown?"}
    Read --> Plan --> Gate
  end
  Models["Optional readers<br/>Groq, fine-tuned Qwen 1.5B<br/>(unsupported values dropped)"] -.-> Read
  Gate -->|yes| Tools["Tools, Pydantic-checked<br/>search, check, book, lookup, cancel"]
  Browse --> Store
  Tools --> Store[("SQLite<br/>idempotent bookings")]
  Evals["evals/<br/>102 scripted, 42 blind,<br/>58 Hinglish, 138 injection"] -.->|score| Agent
```

- **It asks instead of guessing.** "Next Friday" gets a question with both dates. A value from a model is dropped when the user's words do not support it.
- **No booking without a yes.** The graph checks it and the booking tool checks it again. Any change after the summary needs a new yes. Cancelling needs its own yes.
- **A retry cannot book twice.** Bookings have an idempotency key, and a repeated request gets the first answer.
- **Private by default.** The list of bookings is staff only, logs hold no message text, and lookup and cancel attempts are limited.

| Folder | Contents |
|---|---|
| `web/` | Current UI (Vite, React, TypeScript), see `web/README.md` |
| `backend/` | Current API, agent, booking store and model extractors |
| `evals/`, `finetune/` | Test conversations, results, LoRA training |
| `context/` | App flow, voice page design, API contract, research, decisions |
| `client/`, `server/` | The original Node and MongoDB version, kept for reference (described below) |

## Run it

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/) and a current Node.js. No keys are needed: without `GROQ_API_KEY` the rules are used.

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
VAIU_DB=vaiu.db .venv/bin/uvicorn backend.api.app:create_app --factory --port 4000

cd web && npm install && npm run dev      # second terminal, then open http://localhost:5173
```

To read messages with the fine-tuned model + rules (the hybrid scored above), on a Mac or a machine with a GPU:

```bash
uv pip install --python .venv/bin/python -r requirements-model.txt    # PyTorch, transformers, peft
# unzip the release model-lora-qwen2.5-1.5b-v1 into finetune/adapter/, set VAIU_MODE=local in .env, then:
.venv/bin/python scripts/run_with_env.py .venv/bin/uvicorn backend.api.app:create_app --factory --port 4000
```

The model (about 3 GB with the base) is loaded at start-up. If the adapter or the libraries are missing, the app logs why and runs on the rules; `GET /api/health` and the badge in the web footer show the mode actually in use.

Making it faster, all checked against the earlier answers ([`evals/results/model_runtime_2026-12-18.json`](evals/results/model_runtime_2026-12-18.json)):
- The LoRA is merged into the base when it loads: same answers on the 58 Hinglish sentences.
- The model is skipped where the hybrid could not use its answer (a plain yes or no, an email alone, a bare answer the rules already read). On the 102 conversations every turn is the same, with 320 model calls instead of 528. Those replies take about 10 ms.
- On Apple Silicon, `VAIU_MODEL_RUNTIME=mlx` runs the same merged model in MLX at 8 bits: about 1.8-2.1 times faster in same-run comparisons (about 26 against 46-55 ms per output token), a median 0.46 s per Hinglish sentence, and the same hybrid scores. Build it once with `python -m finetune.fast_runtime build` (1.5 GB in `finetune/adapter/`). 4-bit versions were faster but changed 9-31 of 100 answers, so they are not used.
On the held-out tests the hybrid tied the rules on the blind set and made one more wrong value on the Hinglish sentences, so it is not the default.

## Modes

| | cloud (default) | local | rules |
|---|---|---|---|
| Reads messages with | the rules, then Groq fills gaps | the rules, then the fine-tuned Qwen 1.5B fills gaps | the rules only |
| Needs | `GROQ_API_KEY` (free tier) and internet | the model files (MLX on Apple Silicon is fastest), no internet | nothing |
| Use it for | the most flexible understanding | demos and privacy: nothing leaves the machine except browser speech | CI, hosting, the fastest replies |

Both model modes work the same way, so they can be compared:
- **The rules win.** A model value is used only where the rules found nothing, and it never replaces something the user already said.
- **The model never supplies a date.** If the user gave no clear date ("sometime next week"), the agent asks for one instead of letting the model guess.
- **Other unsure values are read back, not dropped.** When the user's words do not clearly support a model value (a time, party size, name or city), it is kept, marked unverified, and read out first in the summary ("Please check what I heard: ..."). The web form marks those fields "Check this".
- **Nothing books without a yes** to that summary, exactly as before. Email and cancelling come only from the rules.
- **A mode that cannot start** (no key, no model files) falls back to the rules and says so in `GET /api/health` and the footer badge. It never crashes a request or a phone call.

Measured with simulated users on English and Hindi conversations. The simulated user always says yes without checking the read-back, so a wrong value that is read back still becomes a wrong booking here; a real caller could catch it.

| Mode | Conversations | Booked correctly | Wrong bookings | Unverified values (correct) | Source |
|---|---|---|---|---|---|
| rules | 68 | 68 | 0 | 0 | CI gate |
| local (fine-tuned Qwen, MLX) | 68 | 68 | 0 | 0 | [`nodates`](evals/results/agent_eval_hybrid_mlx_nodates_2026-12-20.json) |
| cloud (Groq gpt-oss-20b) | 13, stopped at the free daily limit | 13 | 0 | 0 | [`free16`](evals/results/agent_eval_groq_free16_2026-12-20.json) |

Before the date rule, local mode booked 63 of 68 correctly: all 5 wrong bookings were dates the model filled in when the user gave none, each read back as unverified before the simulated yes ([`earlier run`](evals/results/agent_eval_hybrid_mlx_2026-12-20.json)). The cloud run is from before the date rule too, but Groq filled no unverified values in it, so the rule would not change it; it is rerun when the free quota resets. Groq is only run within the free tier, and the run stops cleanly at the limit.
The messy-input set is not run yet: the runner (`evals/run_messy_input.py`) waits for `vaiu-plan/messy-input-test/sample_cases.jsonl`.

Voice needs a browser with Web Speech, such as Chrome, which sends the audio to Google. Without it the same page works by typing.

| Variable | Use |
|---|---|
| `VAIU_DB` | SQLite file. Without it, bookings are lost on restart |
| `VAIU_MODE` | `cloud` (default), `local` or `rules`; see "Modes" below. `VAIU_EXTRACTOR` is the older name and still works |
| `GROQ_API_KEY` | Optional: adds a hosted model to the understanding step |
| `VAIU_STAFF_TOKEN` | Optional: opens `GET /api/bookings` to requests that send it as `X-Staff-Token` |

## Phone calls (Twilio)

A caller dials a Twilio number and makes the same booking by voice, through the same agent, confirm gate and store as the web app.
Twilio turns speech into text (`<Gather input="speech">`) and reads our reply aloud (`<Say>`); we only see text. Calls in only: no SMS, no outbound calls, no audio streaming. English and Hindi.

- The call starts with "English or Hindi? Say it, or press 1 or 2". The answer sets the recognition language (`en-IN` / `hi-IN`) and the voice.
- The caller says the city, then chooses the restaurant by name or number ("the second one"). The agent never picks one.
- The caller's own number replaces the email: it is saved on the booking, and the summary says "phone number ending 0, 1, 2, 3". Saying yes to that summary is what books; a change after it needs a new yes.
- After booking, the booking ID is read one character at a time ("b, k, 4, 0, 7, ..."); "say repeat" reads it again.
- To cancel, the caller says the booking ID and calls from the same number the booking was made from, then says yes.
- Silence or speech that does not help is asked again; after 3 tries on one question the call ends politely with nothing booked.
- Numbers can also be typed: the party size on the keypad followed by #, the restaurant by its number, and at "Shall I book it?" 1 for yes, 2 for no. Anywhere else a key press is ignored.
- At "how many people?" and "which one?", a lone word the recogniser often writes in place of a number is read as that number ("for" 4, "to" 2, "tree" 3, "ate" 8, "won" 1), and so is a number word ("two", "दो"). The summary still reads the number back before the yes. Not yet checked on a real call.
- Twilio retries are safe: a repeated request gets the same answer and does not run the agent again, and a booking can never be made twice.

Settings (environment variables; `.env.example` lists them). **The feature is off unless the first two are set**; then `/twilio/*` returns 404 and the app behaves as before.

| Setting | Meaning |
|---|---|
| `TWILIO_AUTH_TOKEN` | Your Twilio auth token. Every request must carry a valid `X-Twilio-Signature`; unsigned or wrongly signed requests get 403 |
| `TWILIO_PUBLIC_URL` | The public address of this app, for example `https://xxxx.ngrok-free.app`, no path. The signature is checked against this address, so it must be exactly what Twilio calls |
| `TWILIO_VOICE_EN`, `TWILIO_VOICE_HI` | Voices for `<Say>`. Default `Polly.Aditi` for both |

Try it with a free tunnel (the app runs on port 4000 as above):

```bash
ngrok http 4000                              # or: cloudflared tunnel --url http://localhost:4000
# put the https address it prints into .env as TWILIO_PUBLIC_URL and your token as TWILIO_AUTH_TOKEN, then, in a second terminal,
# start the backend through the helper, which loads the GROQ_, VAIU_ and TWILIO_ settings from .env without printing them:
.venv/bin/python scripts/run_with_env.py .venv/bin/uvicorn backend.api.app:create_app --factory --port 4000
```

In the Twilio console, open your phone number and set, under Voice configuration:

- **A call comes in**: Webhook, `POST`, `<TWILIO_PUBLIC_URL>/twilio/voice`
- **Call status changes** (status callback): `POST`, `<TWILIO_PUBLIC_URL>/twilio/status`

Then call the number from a phone. A free quick tunnel gets a new address each time it starts, so update both webhook URLs and `TWILIO_PUBLIC_URL` when it changes.

Trial account limits (from Twilio's documentation, read on 2026-12-19): you can only call from phone numbers you have verified in the console; a call lasts at most 10 minutes and the trial has 75 minutes in total; the webhook must answer within 5 seconds on a trial account (15 on a paid one); calls must be within the country you signed up in. Check whether your Twilio number is a US number before calling it from India.

Things to know:

- **Caller ID can be spoofed.** Bookings and cancellations trust the number Twilio reports as the caller. A cancel also needs the unguessable booking ID, but the number alone is not proof of who is calling. Staff see only the last 2 digits of a number (`GET /api/bookings`); logs hold no numbers, speech or call IDs.
- A withheld caller ID cannot book: the call says so and ends.
- Call state is kept in memory. It is removed when Twilio reports the call finished, when we hang up, or after 30 minutes without a request. A restart ends the state of every call in progress.
- **Not tested with real calls.** Everything is tested with simulated Twilio requests (`tests/test_phone_*.py`). Not tried: real speech recognition (especially Hindi, restaurant names and spelled booking IDs), the `Polly.Aditi` voice speaking Hindi, `hints` and `speechModel="experimental_conversations"` on a live account, and the 5-second limit with a slower message reader (Groq or the fine-tuned model).

## Tests

```bash
.venv/bin/python -m pytest                # 6,652 pass on 2026-12-22; most are short phrases checked one by one
cd web && npm test && npm run build       # 118 pass
```

### Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request, with no keys and no network models, in three jobs: backend tests (Python 3.12, `requirements.txt` only, no torch), web (Node 26 LTS: `npm ci`, type check, tests, build), and the **eval gate**. The gate runs the 68 English and Hindi conversations in `evals/conversations` (`--languages en,hi`, the default; `hinglish.json` stays as history and runs only if named) with the rules extractor into a temporary folder, then `evals/ci_gate.py` compares the result with `evals/ci_baseline.json` (68/68 success, 122/122 tool calls, 0 wrong bookings; it was 102/102 and 183/183 while the 34 Hinglish conversations were included). It fails on any wrong booking, duplicate booking or wrong cancellation, or if task success or tool-call accuracy is below the baseline. The before/after table is printed in the job log and the job summary. Model-based evals and the spent blind set (`conversations_fresh`) never run in CI.

Run the gate locally:

```bash
.venv/bin/python evals/run_agent_eval.py --extractor rules --out /tmp/eval   # a NEW empty folder each time (the runner never overwrites); never evals/results
.venv/bin/python evals/ci_gate.py /tmp/eval                                   # exit 0 green, 1 red, 2 broken input
```

To change the baseline **on purpose** (a better score, or conversations added or removed): run the eval as above, check the table and the failures yourself, then
`.venv/bin/python evals/ci_gate.py --write-baseline /tmp/eval`, and commit `evals/ci_baseline.json` in the same pull request as the change, saying why in the message. It refuses a run with wrong bookings. Never edit the file by hand and never lower it to make a red check green.

## Known problems

- A time typed in the chat that is not on the half hour (8:07) gets around the limit of 5 bookings per slot.
- Editing a detail through the API accepts a past date; booking it is still refused.
- Behind a proxy, all visitors share one limit for lookup and cancel.
- Restaurant descriptions are in English only.
- Found by the blind test and fixed afterwards (2026-12-18, tests in `tests/test_postfix_2026_12_18.py`). These are post-fix results, not a blind score, because the set was already spent and the fixes were written after reading its failures:
  - "Two people, me and my sister" counted 4: a stated total that the list adds up to is now the party; a total and a list that disagree ("3 people, me and my wife") are asked about.
  - "We're going to be five now" at the summary was ignored: it is now a change.
  - "No, make it five" at the summary was a decline: a bare number is read as guests when it cannot be a time on the restaurant's grid (or names people), and as a time when it cannot be guests. When it can be both ("5 guests or 5:00 pm?") the agent asks, withdraws the summary and books nothing until a new summary gets a yes.
  - After a correction at the summary the reply says what changed in the user's language ("Okay, 5 guests." / "ठीक है, 5 लोग।") before the new summary.
  - Hindi "स्ट्रीट फ़ूड" (and every other seed cuisine in Devanagari, with or without the nukta) is recognised.
  - With the fine-tuned model, "Bombay" was read as Bangalore: in the hybrid the rules' city (and cuisine) now win, and the model's value is used only when the text supports it. Since 2026-12-21 both model modes share one merge (`backend/llm/merge.py`): the rules always win, and a model value only fills a gap.

The fine-tuned model is not in git (81 MB); it is in the release
[`model-lora-qwen2.5-1.5b-v1`](https://github.com/siddharth-makwana/Vaiu/releases/tag/model-lora-qwen2.5-1.5b-v1). Unzip it into `finetune/adapter/`.

Plan and next steps: [`PLAN.md`](PLAN.md). Similar work and gaps: [`context/research.md`](context/research.md).

## History

The first version of Vaiu (`client/` and `server/`: React, Express, MongoDB, Llama on Groq, with weather and email) and the results recorded before
2026-12-19 (blind test, agent evals, the local LLM, fine-tuning and the first hybrid) are in [`docs/history.md`](docs/history.md).
