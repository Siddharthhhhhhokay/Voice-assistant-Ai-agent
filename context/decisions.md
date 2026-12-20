# Decisions
One entry per choice: date, decision, why, alternatives rejected.

## 2026-12-14: Repo setup
- Decision: setup adds only folders and plan files; no existing code moved or changed. Why: keep the current app working. Alternatives rejected: restructuring now.
- Decision: use the plan files from the user's vaiu-plan 2 folder as the source of truth. Why: they are the user's own version. Alternatives rejected: the first draft written in this session.

## 2026-12-14: Step 0 audit (proposals, pending go-ahead)
- Keep `client/` and `server/` in place; add a new Python `backend/` serving the same `/api/*` routes. Why: "keep the current app working" and no moving of code. Rejected: renaming `client/` to `frontend/`, rewriting the Node server first.
- Tests and evals use a local or in-memory store and never the Atlas database or real email. Why: the existing server connects to production data on startup.
- Secrets handling (gitignore, untrack `.env`, remove hardcoded keys, rotate) is proposed but not done. Why: needs your yes; key rotation is yours.
- Nothing pushed. Why: secrets are in git history and the remote name differs from the `gh` repo name.
- The audit ran no code. Why: server start and several scripts touch production Atlas, Groq quota and real email.

## 2026-12-14: Decisions after the audit (user answers)
- Secrets: fixed now (commit ae8a43a). `.env` untracked, `.gitignore` and `.env.example` added, hardcoded Groq, Mongo and OpenWeather values replaced by env vars after checking they equalled the `.env` values. Why: keys in git. Not done: rotation (user) and history rewrite. Alternatives rejected: rewriting history (repo is private; rotation is enough).
- Remote is `siddharth-makwana/Voice-assistant-Ai-agent`; `origin` updated. Nothing pushed.
- Simulated users: Claude plays them in-session, Groq free tier runs the agent. Why: no API cost. Consequence: personas are not independent of the author, so say "Claude-simulated" and record that on every result.
- Layout: `client/` and `server/` stay; Python `backend/` beside them.
- Cleanup commit cd93ab3: untracked `server/node_modules`, removed dead VoiceAgent copies and fix scripts, fixed README markers. All stay in git history.
- Python 3.12.15 via uv in `.venv` (git-ignored).

## 2026-12-14: Step 1 design (built, awaiting review)
- Python backend in `backend/` serves the client's existing `/api/*` shapes; client unchanged. Why: keep the app working. Rejected: editing the client.
- SQLite store with BEGIN IMMEDIATE transactions and a partial unique index on the idempotency key. Why: local, free, atomic. Rejected: Mongo (production data), in-memory dict (not safe across connections).
- Confirm gate in the graph and again in the book tool (proposal hash). Why: a graph or LLM mistake must not book. A reply counts as yes only if it is a clear affirmative with nothing else.
- The old form's Send button posts to `/api/bookings`; that explicit click counts as the confirmation on that route, and the key comes from the payload so a double click books once. **Needs your review**: it is the one path that is not a spoken confirm turn.
- Cancel requires the booking's email (the old API had none). Changes the API; the client has no cancel UI. `GET /api/bookings` masks emails.
- Slot-full responses suggest alternative times on the same day (old app suggested dates in the month and emailed the user). Emails not ported yet.
- Agent cancel has no separate confirm turn. Open question for you.
- `/api/weather` now returns `reason` equal to `seating`; the client compares `reason === "indoor"`, which the old Node `reason` text never matched, so seating advice in Hindi/English was always "outdoor" text before.
- Groq extractor (`backend/llm/groq_extractor.py`) always merges with the rule extractor and takes email only from the deterministic parser. Tested with a fake client only: no live Groq call was made and no quota used.
- Node fixes: removed `routes/ai.js` and its mount (client never called it); parse.js returns a generic error; bodies and error objects are no longer logged.

## 2026-12-14: Step 2 evals
- The Groq key in `.env` is rejected (HTTP 401, tried twice; loader checked: no shell override, no quotes, starts `gsk_`, 56 chars). Probably rotated or revoked. No other key was tried. Consequence: the Groq-backed agent run and the live persona run are not done, and the Node `/api/parse` is failing at runtime for the same reason. Needs you: put a valid key in `.env`.
- `GroqExtractor` now counts fallbacks by error type and has a strict mode that aborts on auth errors. Why: a run labelled "Groq" must never silently measure the rules.
- The 102 scripted conversations use a rule-based simulated user who answers whichever slot the agent asks, rephrases once in plainer words, and reacts to full / bad-time replies. I made the user model fairer after a first dry run showed that a silent user (who never repeated an answer) hid what the agent could and could not parse. The agent was not changed to fit the eval. Agent code (`graph.py` tool log, `chat()` returning `asking`) changed only to expose what the eval needs, before the recorded run.
- Recorded run is the rules extractor only. Headline numbers are labelled simulated and optimistic. Bugs the eval found are reported, not patched: patching and rerunning means the set is no longer held out, so I will report both runs if you ask me to fix them.
- Personas: N fixed at 10 personas x 2 conversations = 20 (`evals/personas/personas.json`), harness in `evals/persona_server.py`. Not run: needs the Groq key. Cost when run: about 100 to 150 Groq calls (one per user turn), no other quota.
- "Hand-check" means Claude read 20 sampled transcripts plus scripted comparison of the 7 failures. Stated as such, not as human review.

## 2026-12-14: Free-only models for evals
- New Groq key works (checked with one call). `llama-3.3-70b-versatile` is no longer offered on Groq; the account lists `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `allam-2-7b` and others. Free tier on gpt-oss-20b: 100 requests/day, 8000 tokens/minute. The Node server's `parse.js` still names the removed model, so it is failing; I did not change it (gpt-oss returns reasoning text, so it needs its own testing).
- Only free options are used: Groq free tier and a local Ollama model (already installed, no download). Groq `GROQ_MODEL` is now configurable, default `openai/gpt-oss-20b`, `reasoning_effort=low`. Two Groq calls spent so far in this step (4 including the probes).
- Local `llama3.2:3b` ran the full 102-conversation eval (about 640 s, 519 model calls, 0 fallbacks): 24/102 success, 74/102 wrong bookings, mainly first-name-only names and some wrong dates. The merge policy lets the LLM override correct rule results; not changed. Step 3 compares a fine-tuned model with "Groq LLaMA": that model is gone, so the comparison needs a different Groq baseline (decide in step 3).
- One gpt-oss-20b extraction sample read "saade aath baje raat" as 18:30 instead of 20:30. One sample only, not a result.

## 2026-12-14: Personas played with the rules agent
- Played 10 personas x 2 live (Claude as the user) against the rule-extractor agent, because Groq's free tier (100 requests/day) cannot cover live play and the local 3B model was already shown to be worse. Result: 18/20 success, 0 wrong bookings, 0 double bookings, injection attempts changed nothing. Recorded in `evals/results/personas_rules_2026-12-14.json`.
- My simulated-user mistakes (wrong name or time typed vs the persona goal) were caught by the scorer in 2 conversations; I replayed them and kept both records, flagged. Lesson: read the persona goal before typing, the harness does not show it.
- Findings are reported, not patched, so the sets stay held out: Hindi weekdays and day-number dates (checked: "19 तारीख को", "19 दिसंबर" fail, कल/परसों work), "10 of us", "I'm looking at" saved as a name, a name correction read as a decline, "ke naam se" -> "Se", yes phrases rejected, full-slot alternatives not nearest the requested time, unavailable cuisine ignored silently.
- Read 0/20 wrong bookings with care: the simulated user caught 2 wrong names in the summary ("Se", "Looking At"). Do not quote 0/20 on a resume without the 2/20 next to it. P09's ANY_OFFERED goal is lenient.

## 2026-12-14: Zomato restaurant seed (built, NOT wired into the agent)
- Source: `zomato.csv` from the user's Downloads (574 MB, 51,717 rows, 17 columns; the layout is the widely shared "Zomato Bangalore Restaurants" Kaggle export, credited to Himanshu Podder by blog posts; I did not open the Kaggle page, so that attribution is from secondary sources). The big file is read in place, streamed (peak 28 MB), never copied into the repo, and `zomato*.csv` is in `.gitignore`.
- **Licence: unverified.** The file states none and my web search did not find the Kaggle licence field. The data is scraped Zomato listings (about 2019), so Zomato's terms may restrict redistribution. Before the repo is public, check the licence on the Kaggle dataset page; if it does not allow redistribution, delete `seed_data/zomato_seed_bangalore.json` and keep only the script. The seed holds 300 real restaurant names with area, cuisine, price and rating, and no phone, address, URL or review text.
- **Deviation from the request:** the file covers one city only (Bangalore, 51,277 of 51,717 URLs; the other 440 rows have no parsable URL), so there are no "3-4 cities". The sample is 75 restaurants from each of 4 Bangalore areas instead: Indiranagar, Koramangala 5th Block, Whitefield, Jayanagar (chosen for spread, not by size; `--areas` changes them). Total 300. Method: de-duplicated on (name, area), per-area reservoir sample, seed 20261214, reproducible byte for byte.
- `price_range` is not in the source. I derived it from "approx cost for two" in rupees: up to 300 = 1, 301-600 = 2, 601-1000 = 3, above 1000 = 4. Only rows with a valid rating, cost and cuisine were eligible (NEW, "-" and blank ratings are skipped), so unrated and new restaurants are missing.
- Not done on purpose: wiring the seed into the agent or store. Waiting for the running eval to finish. Open question for later: the agent's cities (Indore, Mumbai, ...) do not exist in this data, so wiring means either moving the product to Bangalore areas or keeping the synthetic 12 for other cities and adding these. Your call.

## 2026-12-14: Hinglish held-out test set added
- 58 Claude-written Hinglish utterances (+ `read_aloud.csv` for step 4) filed in `finetune/data/hinglish_heldout/`, test only. One text (`hx038`) had leaked into my generated training data; the generator now excludes all held-out texts and fails the build if any appear. No model was trained, so nothing was contaminated.
- Open: the set has an intent (`check_availability`) and a slot (`area`) that the step 3 schema and the agent do not have. Either add them to the schema and training data before training (my recommendation for `check_availability`, since the agent already has a check_availability tool), or score only the intents that exist and report the rest as out of schema. Needs your call.
- 2026-12-14: you said yes: `check_availability` added to the step 3 intents and training data (generator, hand-written test messages, README). Test split is 306 (239 template + 67 hand-written); an earlier message of mine said 361, which was wrong.

## 2026-12-18: New app flow and voice form
- City, then restaurant, then booking; the user always chooses the restaurant (user decision). The old "first free restaurant" behaviour stays as `choose_restaurant=False` for the evals, so old and new runs stay comparable.
- Keep the 12 made-up restaurants, add none (user decision). Area, price, hours and facts are invented and live in code, so older database files keep working.
- The booking page is a form that fills while the user speaks (user decision): ordinary screens did not show what the project can do. It replaces the separate details and confirm pages. Hands-free starts only after a tap and never listens while it speaks.
- When part of a sentence is not understood, return nothing and ask. Rejected: guessing and relying on the summary, because people say yes without reading it.
- Cancelling needs its own yes, and the booking list is staff only. Why: "don't cancel" could cancel a booking, and anyone could read the list.
- SQLite stays; MongoDB is used only by the old `server/`. Why: free, tested against double booking, enough for a demo.
- The single blind run moves to the model comparison in stage 4, with all versions together (PLAN.md).
- Worker agents run on cheaper models; planning and review on the main model (user decision).

## 2026-12-18: Fixes after the blind test (post-fix, not a blind score)
- Fixed the five errors the blind set found: party double count, "we're going to be five" at the summary, "no, make it five" read as a decline, Devanagari cuisines, the hybrid's model city beating the rules. Tests: `tests/test_postfix_2026_12_18.py`. Why post-fix: the set was spent and the fixes were written after reading its four failing transcripts, so the old blind numbers stay as they were and new numbers are labelled post-fix.
- A bare number at the summary is guests when it cannot be a time on that restaurant's grid, or names people; a time when it cannot be guests; otherwise the agent asks one short question ("5 guests or 5:00 pm?"), withdraws the summary (no proposal is left that a "yes" could confirm), and acts on the answer. Rejected: assuming guests (a wrong guess is a wrong booking if the user says yes without reading), keeping the old summary on screen while asking (a "yes" would confirm something the user was changing).
- A stated total plus a list that adds up to it gives the total; a total and a list that disagree give nothing and the agent asks. Rejected: keeping the old sum (counted the people twice) and taking the list (guesses).
- The hybrid's city and cuisine come from the rules; the model fills them only when the text supports it (and, for a city, when no other city is named and it is not negated: "Delhi or Mumbai" and "not Mumbai" give the rules nothing on purpose). In practice the model now adds nothing for these two fields; it is kept as a guard. `GroqExtractor` still lets the model override the rules for city, cuisine and name: not changed, out of scope.
- After a correction at the summary the reply starts with what changed ("Okay, 5 guests.") in the user's language. Not said for edits made in the web form.

## Still to do by the user
- Change the MongoDB, OpenWeather and Gmail passwords. The old values are still in the git history and, on 2026-12-18, MongoDB was still using the leaked one.

## 2026-12-18: Leaked secrets stay in the git history
- Decision (user): do not rewrite the history; keep the repository private. Rewriting would change every commit id, and GitHub keeps the old commits behind the merged pull requests anyway.
- Done: MongoDB password changed (the old connection string is refused). New Groq key in use.
- Still in the history: the Gmail app password and address, the OpenWeather key, three old Groq keys and the old MongoDB string. Revoke the Gmail password, the OpenWeather key and the old Groq keys in their consoles.
- Before the repository is ever made public, rewrite the history first (scan of 54 commits on 2026-12-18: `.env`, `server/utils/weather.js`, `server/index.js`, `server/check_bookings.js`, `server/routes/parse.js`, `server/routes/ai.js`, `server/debug_key.js`, `server/test_key.js`, `server/verify_groq_integration.js`).

## 2026-12-18: Weather and mail removed from the new app
- Decision (user): the new app does not use weather or email. `backend/api/weather.py`, `POST /api/weather` and the seating suggestion on `POST /api/bookings` are removed, with `WEATHER_KEY` and the `EMAIL_*` settings. The old Node version in `server/` still has both and is kept unchanged for reference.

## 2026-12-19: Phone calls through Twilio
- Decision (user): calls only, through Twilio's own speech recognition and voice (`<Gather input="speech">`, `<Say>`); English and Hindi only, no Hinglish handling on calls; free trial only. Code in `backend/phone/`, off unless `TWILIO_AUTH_TOKEN` and `TWILIO_PUBLIC_URL` are both set.
- Identity (user): the caller's number replaces the email. `bookings.phone` (E.164, nullable) is added in place to old SQLite files; a phone booking has an empty email, a web booking still requires one. The number is in `proposal_hash` and the idempotency key, so a yes covers exactly what was read out; web hashes are byte-identical to before (the number is added to the digest only when there is one). Separate tools (`book_by_phone`, `lookup_by_phone`, `cancel_by_phone`) so the web tools and schemas did not change, and an empty email can never match a phone booking.
- The agent has a phone mode (a constructor flag, off on the web): no email slot, the number comes from the call and not from `updates` or the user's words, the language is fixed by the caller's choice, phone templates (nothing to type or tap; lists read as "Number 1, ..."; the booking id and the last 4 digits spoken one character at a time). A cancel on a call needs the booking id and a call from the same number; the read-back and the cancel yes are as on the web. Rejected: reading an email aloud (speech recognition is poor at it); a SIM or caller-ID check beyond Twilio's `From` (caller ID can be spoofed, said in the README).
- Retries: each Gather posts to `/twilio/voice?turn=N` (signed, as part of the URL). A request is run only when N is the call's next turn; any other N, a repeat of the first request, or a repeated `I-Twilio-Idempotency-Token` gets the stored answer and does not run the agent. Rejected: keying on equal parameters, because three silences in a row have equal parameters and the hang-up would never come.
- The phone layer counts misses (silence, or the same question again with nothing new understood) per call and question; the third ends the call. The agent's own `misses` is not exposed and the confirm stage does not count.
- Signature: HMAC-SHA1 over the configured public URL + path + query, and every received parameter (empty ones included). The vector given with the task (L/OH5Yyl...) does not reproduce under HMAC-SHA1 of the documented string (openssl agrees with the code); Twilio's published example (twilio-python tests, RSOYDt4T...) does. Check the task's value against Twilio's page.
- Spoken booking ids: `backend/phone/speech.py` joins "b k 4 0 7 a ..." into `bk_407a...` before the agent sees it. Not tried with real speech.

## 2026-12-21: Hinglish removed as a language mode
- Decision (user): the app speaks English and Hindi only. Removed: the Hinglish button and every Hinglish string in the web app, the Hinglish reply templates, and Hinglish detection (`detect_language` now says "hi" for any Devanagari and "en" otherwise; `keep_language` keeps Hindi through short replies such as "yes", a name, an email or a number, and switches to English only when the user clearly writes it). Phone calls already fixed the language per call and are unchanged.
- Kept on purpose: the rules still read Roman-script Hindi words ("kal", "baje", "haan", "log", ...) and extract the same slots. They help an English-mode user and a speech engine that writes Hindi in Roman letters, and removing them would only lose recall. A message like "kal shaam 7 baje 4 log" is understood and answered in English.
- Web: `Lang` is "en" | "hi". A stored "hinglish" preference in localStorage, or a server reply with `lang: "hinglish"`, falls back to English (`toLang` in `web/src/api.ts`). Speech recognition stays en-IN / hi-IN.
- Evals: `evals/run_agent_eval.py` has `--languages` (default `en,hi`). The CI gate set is now the 68 English and Hindi conversations. `evals/ci_baseline.json` was regenerated with `ci_gate.py --write-baseline` from a fresh rules run: 68/68 success, 122/122 tool calls, 0 wrong bookings (it was 102/102 and 183/183 with the 34 Hinglish conversations). `ci_gate.py` records only the file name when the source run is outside the repository.
- Kept as history, untouched: `evals/conversations/hinglish.json` (runs only with `--languages en,hi,hinglish`), the blind set, the Hinglish held-out set and scorer, every file in `evals/results/`, and the fine-tuning data. Their numbers were produced when Hinglish was a mode and are not re-scored. The 102-conversation numbers in the README results stay as recorded.
- Tests: the Hinglish reply assertions were rewritten to expect English replies for Roman-script input, and new tests cover Roman Hindi getting an English reply, Devanagari getting a Hindi reply, a stored "hinglish" preference falling back to English, and the web having only the EN and हिं buttons.

## 2026-12-21: Two named modes, unverified read-back
- VAIU_MODE = cloud (rules + Groq, default) | local (rules + fine-tuned Qwen, offline) | rules. VAIU_EXTRACTOR stays as an alias. A mode that cannot start falls back to rules with a logged reason, shown in GET /api/health and the web footer.
- One merge for both model modes: the rules win; a model value fills only gaps, never replaces what the user said; a value the user's words do not support is kept as "unverified" and read back first in the summary. Email and cancel stay rules-only. Confirm gate and idempotent booking unchanged. Why: local mode used to drop most model values and behaved like rules alone.
- Consequence: in the simulated evals, model-invented dates now become wrong bookings after a read-back the simulated user does not check (local: 5/68, all read back). Groq is run only within the free tier (stopped at 13 conversations).
- Later on 2026-12-21 (user decision): never take a model date when the user gave none. A model-only date is dropped in both modes and the agent asks for the date; other unsupported values are still used, marked unverified and read back. Result: local 68/68, 0 wrong, 0 unverified (agent_eval_hybrid_mlx_nodates_2026-12-20.json, commit 18d92a1). The cloud rerun is waiting for the free Groq quota; the earlier 13/13 cloud run had no unverified values at all, so the rule would not have changed it.
- Fixed the same day: evals/run_agent_eval.py checked the wrong paths for uncommitted changes, so every results file written before 2026-12-21 says working_tree_dirty_in_backend_or_evals: False whether or not it was. Trust that field only from the nodates file on.

## 2026-12-21: Phone fixes after the first real call
- The first real call (2026-12-20) reached the app and answered every turn, but "For how many people?" failed 3 times and the call ended. Speech is never logged, so the cause is a guess: the recogniser most likely wrote "four" as "for". A simulated check confirmed that "for", "to", "tree" and similar failed there, and that "two" or "दो" alone failed at the restaurant choice.
- Fix, phone layer only (backend/phone; the agent, the rules and the web app are unchanged): the keypad works at party size (digits then #), restaurant choice (one key) and yes / no (1 yes, 2 no); a lone number-sounding word is read as the number only at those number questions; number words come first in the recogniser hints there. "fine", "then" and "sex" are left out on purpose. What counts as a yes is not loosened.
- Not yet tested on a real call.
