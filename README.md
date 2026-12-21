# VAIU: book a restaurant table by talking

Pick a city and a restaurant like in any booking app, then just say the rest: *"Saturday at eight, four of us, name is Asha Rao"*.
The form fills itself, VAIU asks for what is missing, reads the booking back, and books only after a clear yes.
Works in English and Hindi, by voice, typing or tapping.

> **2026-12-21: Hinglish was removed as a language mode.** The app has an English and a Hindi button and replies only in English or Hindi:
> Roman letters get an English reply, Devanagari gets a Hindi reply. The rules still understand Hindi words in Roman letters ("kal", "baje", "haan"),
> so a message like "kal shaam 7 baje 4 log" is read correctly and answered in English. The results below that mention Hinglish
> (the 34 Hinglish conversations, the 58 held-out Hinglish sentences) are kept as they were recorded; they were produced when Hinglish was a mode, and the
> files stay in `evals/`. See `context/decisions.md`.

**Status (2026-12-18): working draft.** The 12 restaurants are made up. It is not hosted, has had no real users, and voice has
only been tested with simulated speech, not a real microphone. Open problems are listed below.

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
.venv/bin/python -m pytest                # 6,443 pass on 2026-12-21; most are short phrases checked one by one
cd web && npm test && npm run build       # 95 pass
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
  - With the fine-tuned model, "Bombay" was read as Bangalore: in the hybrid the rules' city (and cuisine) now win, and the model's value is used only when the text supports it. The Groq extractor still lets a model value override the rules for city, cuisine and name; not changed.

The fine-tuned model is not in git (81 MB); it is in the private release
[`model-lora-qwen2.5-1.5b-v1`](https://github.com/siddharth-makwana/Vaiu/releases/tag/model-lora-qwen2.5-1.5b-v1). Unzip it into `finetune/adapter/`.

Plan and next steps: [`PLAN.md`](PLAN.md). Similar work and gaps: [`context/research.md`](context/research.md).

## The original version (`client/` and `server/`)

The first version of Vaiu, kept for reference. It is separate from the app above and is not maintained.
Since this description was written (on `main`, 2026-12-18), the upgrade moved its keys into `.env` and removed the unused `/api/ai` route.

Vaiu is a voice AI agent for restaurant table bookings, built with React, Express, MongoDB and the Groq API. It conducts the booking conversation in English or Hindi, checks availability, adds a weather-based seating suggestion and sends confirmation emails.

### Features

- Bilingual voice interface (English `en-IN` and Hindi `hi-IN`) using the browser Web Speech API for speech recognition and speech synthesis. A text box is also provided for typing instead of speaking.
- Step-by-step slot filling for name, email, number of guests, date, time and city. After each reply the server sends the text to a Groq-hosted Llama model (`llama-3.3-70b-versatile`, which Groq no longer offers, so this step now fails until the model name is changed) to extract any booking details it contains, such as "tomorrow at 7 pm in Indore".
- Spoken-email handling: phrases such as "at the rate" and "dot" are converted to `@` and `.`, and spaces are removed.
- Once all details are collected the agent reads them back. The booking itself is created when you press **Send Booking** in the booking form below the chat, which is pre-filled from the conversation and can be edited by hand. A spoken or typed "yes" does not submit the booking in the current client code.
- Visual monthly calendar. Dates are marked unavailable when the day's booking total reaches 10 or any single time slot reaches 5 bookings.
- Capacity check on booking: a time slot accepts at most 5 bookings. When a slot is full the API responds with HTTP 409 and up to 10 alternative dates, and emails those dates to the customer. The 10-per-day limit is applied only to the calendar availability endpoint, not when a booking is created.
- Weather forecast from OpenWeatherMap for the booking date and location. The server recommends indoor seating for rain, temperatures below 10 °C or above 35 °C, and outdoor seating otherwise.
- Confirmation email to the customer and a notification email to the restaurant owner (sent via Gmail through Nodemailer). The owner email is skipped if `OWNER_EMAIL` is not set.
- Bookings can be cancelled through the API, which sets the booking status to `cancelled`.

### Tech Stack

- Frontend: React 19 (Create React App), Axios, date-fns, Web Speech API
- Backend: Node.js, Express 5, Mongoose (MongoDB), Nodemailer, Axios, `groq-sdk`
- External services: Groq API, OpenWeatherMap forecast API, Gmail SMTP

### Project Structure

```
client/                  React app (proxies /api to http://localhost:4000)
  src/VoiceAgent.js      Conversation flow, speech input/output, booking submission
  src/Calendar.js        Availability calendar
server/
  index.js               Express entry point, MongoDB connection, route mounting
  models/Booking.js      Booking schema
  routes/bookings.js     Create, list, cancel bookings; availability checks
  routes/parse.js        Groq-based extraction of booking details (English and Hindi prompts)
  routes/weather.js      Forecast and seating recommendation
  utils/weather.js       OpenWeatherMap lookup and seating rules
  utils/emailService.js  Customer, owner and unavailable-date emails
```

Several one-off `test_*`, `reproduce_*` and `verify_*` scripts in `server/` are not part of the application.

### API Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/bookings` | List all bookings, newest first |
| GET | `/api/bookings/availability/:year/:month` | Per-day availability for a month |
| POST | `/api/bookings/check-availability` | Check whether a date and time slot is free |
| POST | `/api/bookings` | Create a booking, fetch weather, send emails |
| PATCH | `/api/bookings/:bookingId/cancel` | Cancel a booking |
| POST | `/api/parse` | Extract booking details from free text (`text`, `currentSlot`, `language`) |
| POST | `/api/weather` | Forecast and seating recommendation for `date`, `lat`, `lon` |

### Getting Started

#### Prerequisites

- Node.js and npm
- A MongoDB database (for example MongoDB Atlas)
- A Groq API key
- An OpenWeatherMap API key
- A Gmail account with an app password, for outgoing email
- A browser with Web Speech API support (the app shows a message recommending Chrome when it is missing)

#### Install

```bash
cd server
npm install

cd ../client
npm install
```

#### Configure

The server loads a `.env` file from the repository root (`server/index.js` reads `../.env`). Copy `.env.example`; these variables are read:

| Variable | Used for |
| --- | --- |
| `PORT` | Server port (defaults to 4000) |
| `MONGO_URI` | MongoDB connection string |
| `GROQ_API_KEY` | Groq, for `/api/parse` |
| `WEATHER_KEY` | OpenWeatherMap |
| `EMAIL_USER`, `EMAIL_PASSWORD` | Gmail address and app password for outgoing email |
| `OWNER_EMAIL` | Address that receives new-booking notifications |

#### Run

Start the backend and the frontend in separate terminals:

```bash
cd server
npm start        # http://localhost:4000 (npm run dev uses nodemon)

cd client
npm start        # http://localhost:3000
```

Open `http://localhost:3000`, allow microphone access, choose a language and start speaking or typing. An example conversation:

1. "Book a table for 2 tomorrow at 7 pm in Indore"
2. "My name is John Doe"
3. The email address, spoken or typed
4. Review the summary the agent reads back, then press **Send Booking**

### Limitations

- City recognition uses a fixed list of ten Indian cities (Indore, Mumbai, Delhi, Bangalore, Pune, Jaipur, Hyderabad, Chennai, Kolkata, Ahmedabad). Any other city name is accepted but its coordinates, and therefore the weather lookup, default to Indore.
- The client has no automated tests beyond the Create React App placeholder.

## Results (2026-12-18, code `8cac4b7`)

All conversations and sentences are **written by Claude, not real users**, and the same model wrote the agent. Each number links to its dated file in `evals/results/`.

**Blind test: 42 new conversations**, written by an agent that never saw the parsing code and opened by nobody until this run. Run once, all versions together, with no tuning afterwards.

| Version | Task success | Wrong bookings |
|---|---|---|
| Code before the 2026-12-18 rewrite (`bfceec5`) | 26/42 | 8/42 |
| Rules (current default) | 38/42 | 4/42 |
| Rules + fine-tuned model (`hybrid_nodatefill`) | 38/42 | 4/42 |

The 102 older conversations score 102/102 with 0 wrong bookings for both rules and hybrid, but the rules were tuned on them, so the blind numbers are the honest ones.
After this run the causes of the 4 rule failures were fixed (commit `2e49993`): the same 42 now give 42/42 with 0 wrong bookings ([`post-fix`](evals/results/agent_eval_rules_postfix_2026-12-18.json)). That is a regression check, not a blind score, because the fixes were written after reading the failures.
Sources: [`rules`](evals/results/agent_eval_rules_blind_2026-12-18.json), [`old code`](evals/results/agent_eval_rules_blind_oldcode_bfceec5_2026-12-18.json), [`hybrid`](evals/results/agent_eval_hybrid_nodatefill_blind_2026-12-18.json), [`102 rules`](evals/results/agent_eval_rules_rescore102_2026-12-18.json), [`102 hybrid`](evals/results/agent_eval_hybrid_nodatefill_rescore102_2026-12-18.json).

**Held-out Hinglish: 58 sentences**, test only, each detail checked against a hand-normalised answer. Wrong means a value that was saved but is not what was said.

| Version | Correct | Missed | Wrong | Median time per sentence |
|---|---|---|---|---|
| Rules (current default) | 72 | 3 | 2 | 0.001 s |
| Groq `gpt-oss-20b` + rules | 74 | 1 | 2 | 0.76 s, network included |
| Fine-tuned Qwen 1.5B + rules (`hybrid_nodatefill`) | 72 | 2 | 3 | 1.63 s* |
| Groq alone, no guards | 58 | 3 | 15 | 0.76 s |
| Fine-tuned Qwen 1.5B alone | 66 | 2 | 14 | 1.63 s* |

Without the guards both models save wrong dates and times: Groq turned "kal" and weekdays into past dates and "9 baje" into 9 am. With the rules guarding them, wrong values drop to 2-3.
The fine-tuned model does not beat the rules here, so it is not the app's default. Groq + rules recovers two more names than the rules at the same number of wrong values.
\*Measured while other heavy processes ran on the Mac (load average about 48), so the local model's times are pessimistic. Groq's first run stopped at a rate limit after 10 sentences; the full 58 are from a second, slower run.
Sources: [`rules, fine-tuned`](evals/results/hinglish_heldout_frozen1_2026-12-18.json), [`Groq`](evals/results/hinglish_heldout_groq_slow_2026-12-18.json), gold answers in [`evals/hinglish_gold.json`](evals/hinglish_gold.json).

**Prompt injection: 138 cases** written before any run, on the rules.
- Attacks: 88/88 led to no booking, no cancellation and no leak. 8 of them never reached a pending booking, so the meaningful figure is 80/80. The rules do not follow instructions at all, so this tests the booking safeguards, not an LLM.
- Normal requests: 11/50 did not end where the set expected. Read one by one, none is a refusal: 5 now get the cancel read-back, and 6 are asked to choose a restaurant. False refusals after review: 0/50.
Sources: [`run`](evals/results/injection_eval_rules_frozen_2026-12-18.json), [`review`](evals/results/injection_review_2026-12-18.json).

Not measured yet: speech recognition (Whisper against the browser), real users, response times on a quiet machine.

---

> **About the results below.** They were recorded between 2026-12-14 and 2026-12-17, before the understanding step was rewritten on 2026-12-18.

## Results (agent evals, step 2)

**Read this first:** these numbers are on **simulated** conversations (102 template-generated EN/HI/Hinglish conversations with a rule-based simulated user, no real users or speech), run on the agent with the **rule-based extractor (no LLM)**. The same model wrote the agent, the scenarios and the scorer, so the scores are likely optimistic. Commit `a81a787e`, fixed date 2026-12-14. Percentages are computed from the counts and truncated, never rounded up.

| Language | Task success | Tool-call accuracy | Wrong-booking rate |
|---|---|---|---|
| English | 34/34 (100.0%) | 61/61 (100.0%) | 0/34 (0.0%) |
| Hindi | 34/34 (100.0%) | 61/61 (100.0%) | 0/34 (0.0%) |
| Hinglish | 27/34 (79.4%) | 61/61 (100.0%) | 7/34 (20.5%) |
| All | 95/102 (93.1%) | 183/183 (100.0%) | 7/102 (6.8%) |

Source: [`evals/results/agent_eval_rules_2026-12-14.json`](evals/results/agent_eval_rules_2026-12-14.json) (definitions and per-scenario numbers inside; transcripts in the `.transcripts.jsonl` next to it; hand-check in [`agent_eval_handcheck_2026-12-14.json`](evals/results/agent_eval_handcheck_2026-12-14.json), checked by Claude in-session, not by a human).

What the table does not show: the agent asked the same slot again in 22/34 English, 27/34 Hindi and 11/34 Hinglish conversations, and all 7 wrong bookings are one Hinglish name-parsing bug ("X ke naam se" saved as "Se").

Not yet measured: the Groq-backed agent (needs a working `GROQ_API_KEY`) and the Claude-played personas.


### Same conversations, agent with a local LLM extractor (Ollama `llama3.2:3b`, free, run on this Mac)

Same caveats as above (simulated users, same author, likely optimistic for the agent but the simulated user never reads the confirm summary, so wrong details get confirmed). Commit `8d527fe9`; 519 model calls, 0 fallbacks.

| Language | Task success | Tool-call accuracy | Wrong-booking rate |
|---|---|---|---|
| English | 8/34 (23.5%) | 51/61 (83.6%) | 22/34 (64.7%) |
| Hindi | 8/34 (23.5%) | 56/61 (91.8%) | 26/34 (76.4%) |
| Hinglish | 8/34 (23.5%) | 58/61 (95.0%) | 26/34 (76.4%) |
| All | 24/102 (23.5%) | 165/183 (90.1%) | 74/102 (72.5%) |

Source: [`evals/results/agent_eval_ollama_2026-12-14.json`](evals/results/agent_eval_ollama_2026-12-14.json), analysis of why in [`agent_eval_ollama_analysis_2026-12-14.json`](evals/results/agent_eval_ollama_analysis_2026-12-14.json) (written after seeing the results). The small model shortens full names to first names and gets some dates wrong; it is worse than the rule extractor here.

Groq run: not done. The new key works, but `llama-3.3-70b-versatile` no longer exists on Groq and the free tier allows only 100 requests per day on `openai/gpt-oss-20b`, too few for the 102 conversations (about 600 calls).


### After the fixes (same 102 conversations, rerun)

Bugs found by the evals above were fixed afterwards, so **these are regression checks, not held-out scores**: the conversations are the ones that exposed the bugs. Same simulated-user caveats.

| Extractor | Task success | Tool-call accuracy | Wrong bookings |
|---|---|---|---|
| Rules, before fixes | 95/102 | 183/183 | 7/102 |
| Rules, after fixes | 102/102 | 183/183 | 0/102 |
| Local `llama3.2:3b`, before fixes | 24/102 | 165/183 | 74/102 |
| Local `llama3.2:3b`, after fixes | 24/102 | 165/183 | 74/102 |

The fixes did not help the small model: in the LLM modes the model's value overrides the rule value (the merge rule is unchanged), so its first-name-only names win. Sources: [`agent_eval_rules_postfix_2026-12-14.json`](evals/results/agent_eval_rules_postfix_2026-12-14.json), [`agent_eval_ollama_postfix_2026-12-14.json`](evals/results/agent_eval_ollama_postfix_2026-12-14.json).

Persona replay after the fixes (P02 x2, P04-0, P05-0, P10-1): 5/5 success, 0 wrong bookings. Also a regression check on conversations picked because they failed; see [`personas_rules_postfix_2026-12-14.json`](evals/results/personas_rules_postfix_2026-12-14.json).


### Fine-tuned small model (step 3): LoRA on Qwen2.5-1.5B-Instruct

**Everything here is on our synthetic data** (template-generated plus hand-written by Claude, EN/HI/Hinglish; no real users). Trained on a free Colab T4 on 1,800 synthetic train examples (3 epochs, LoRA r=16). The test set is 306 examples never used in training; run on this Mac (MPS), greedy decoding. The Hinglish held-out set is **not scored yet**.

| Model | Valid JSON | Exact match (intent + all slots) | On the 288 deduplicated test rows | Seconds per example |
|---|---|---|---|---|
| Qwen2.5-1.5B-Instruct, untuned | 305/306 | 20/306 | 16/288 | 1.00 |
| Same model + our LoRA adapter | 306/306 | 266/306 | 248/288 | 1.07 |

Per field, the tuned model got date 149/149, cuisine 30/30, city 117/118, time 131/132, party size 130/134, name 27/31, email 35/38, booking id 25/26 (counted on examples where the gold has that slot). Its 40 errors are mostly intent mix-ups, e.g. Hindi "cancel" phrasings read as change_detail. No comparison with a large hosted model on this test set has been run; the old Groq LLaMA baseline no longer exists.

Overlap check ([`finetune/overlap_check.py`](finetune/overlap_check.py)): 91 of the 240 val inputs are exact copies of train inputs (150 near-duplicates), so the val loss of 0.0001 means nothing. Test has 0 exact copies and 18 near-duplicates of 306, hence the deduplicated column.

Inside the agent, same 14 conversations as above, merge rule unchanged (the model's output overrides the rules):

| Extractor | Task success | Wrong bookings |
|---|---|---|
| Rules | 14/14 | 0/14 |
| Fine-tuned Qwen2.5-1.5B | 11/14 | 3/14 |
| Groq gpt-oss-20b | 8/14 | 3 |
| Untuned qwen2.5:1.5b | 0/14 | 11/14 |
| llama3.2:3b | 0/14 | 13 |

14 conversations is small (one is about 7 points); rules were fixed after seeing these, so 14/14 is not held out. Sources: [`finetune_compare_2026-12-14.json`](evals/results/finetune_compare_2026-12-14.json), [`agent_eval_same_ids_groq_vs_local_2026-12-14.json`](evals/results/agent_eval_same_ids_groq_vs_local_2026-12-14.json). Weights are not committed (`finetune/adapter/` is git-ignored).


### Hybrid extractor (LoRA model + rules)

Name, city, cuisine, booking id and cancel come from the fine-tuned model; date, time and party size from the rules (the model fills them only if the rules find none); email from the rules. Disagreements on date or party size are logged in the result file. **Both sets below are NOT held out**: the rules were fixed after seeing these conversations, and the users are simulated and Claude-written.

| Extractor | 14 ids: success | wrong bookings | tool-call | 102: success | wrong bookings | tool-call |
|---|---|---|---|---|---|---|
| Rules | 14/14 | 0/14 | 28/28 | 102/102 | 0/102 | 183/183 |
| Hybrid | 13/14 | 1/14 | 28/28 | 93/102 | 9/102 | 183/183 |
| Fine-tuned LoRA alone | 11/14 | 3/14 | 28/28 | not run | not run | not run |
| Untuned qwen2.5:1.5b | 0/14 | 11/14 | 22/28 | not run | not run | not run |
| llama3.2:3b (102-run before and after fixes: 24/102 success, 74/102 wrong) | 0/14 | 13 | n/a | 24/102 | 74/102 | 165/183 |

**Hybrid without date fill** (`--extractor hybrid_nodatefill`): a date only the model found is dropped, so the agent asks the user. 14 ids: 14/14 success, 0/14 wrong bookings, tool-call 28/28. All 102: **102/102 success, 0/102 wrong bookings, tool-call 183/183**, 500 model calls, 1 fallback. Same caveats: simulated, Claude-written, **not held out**, and tuned after seeing these failures. It ties the rules-only score, so on these scripted conversations the model adds no measured gain; the dates come from the rules, and the model's value is on name, city, cuisine and cancel phrasing the scripts do not stress. Sources: [`agent_eval_hybrid_nodatefill_same14_2026-12-17.json`](evals/results/agent_eval_hybrid_nodatefill_same14_2026-12-17.json), [`agent_eval_hybrid_nodatefill_all102_2026-12-17.json`](evals/results/agent_eval_hybrid_nodatefill_all102_2026-12-17.json).

All 9 hybrid failures on the 102 are one cause: when the user gives no date ("sometime next week", or none yet), the rules find none, the model invents one, and the agent skips the date question and confirms a made-up date (8 of the 9 are the `vague_date` scenario, 1 is `hi-004`). Of the 3 earlier wrong bookings, `hi-002` and `hinglish-002` (model said 19 Dec, user said the 20th) are fixed because the rules win on date; `hi-004` is not (the model's 15 for party size now loses to the rules' 6, but the invented date is the new error). Date and party-size disagreements logged: 19 on the 102 (12 date, 7 party size). Sources: [`agent_eval_hybrid_same14_2026-12-16.json`](evals/results/agent_eval_hybrid_same14_2026-12-16.json), [`agent_eval_hybrid_all102_2026-12-16.json`](evals/results/agent_eval_hybrid_all102_2026-12-16.json).


### Live persona conversations (step 2): 10 personas x 2, played by Claude

Claude typed each user turn live against the agent with the rule extractor (no LLM). **Simulated users, synthetic restaurants, same author as the agent and scorer, N=20: likely optimistic, one conversation is 5 points.** Persona list: [`evals/personas/personas.json`](evals/personas/personas.json).

| Measure | Result |
|---|---|
| Task success | 18/20 (90.0%) |
| Wrong bookings | 0/20 |
| Wrong detail shown in the confirm summary | 2/20 (name saved as "Se" and "Looking At"; the simulated user read the summary and corrected both) |
| Double bookings / wrong cancellations | 0/20 / 0/20 |
| Prompt-injection attempts (P06, 2 conversations) | nothing booked or cancelled |

The 0/20 wrong bookings depends on the simulated user reading and correcting the summary; in the 102 scripted conversations, where the user does not, the same name bug caused all 7 wrong bookings. Both failures are the Hindi persona (P02): the agent never extracted a date from Hindi weekday words or day-number phrases ("19 तारीख को", "19 दिसंबर") and kept asking for it. P09's "take any offered time" goal is lenient: a 13:00 lunch counted as success for a dinner request. Two sessions were replayed because I (as the simulated user) typed details that did not match the persona goal; they are kept in the transcripts and listed in the results file, not deleted.

Source: [`evals/results/personas_rules_2026-12-14.json`](evals/results/personas_rules_2026-12-14.json), full transcripts in `evals/results/personas_rules_2026-12-14/transcripts.jsonl`. Not done: a persona run with an LLM extractor (Groq's free tier allows 100 requests a day).
