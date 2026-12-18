# Progress log
Each session adds: date, step, what was done, results files written, what's next.

## 2026-12-14: Repo setup
- Step: setup. Created plan, steps, context, commands and empty code folders; no existing code touched. Results files: none.
- Next: step 0 audit, then stop for go-ahead.

## 2026-12-14: Step 0 audit
- Read server routes, models and utils, `VoiceAgent.js` (key parts), Calendar, tests. Ran only read-only checks (git, gh, system info). Secrets redacted. Nothing executed, nothing pushed.
- Filled `context/architecture.md` and `context/product.md`; updated `PLAN.md` (layout, risks per step, open decisions); step 0 marked done.
- Key findings: `.env` tracked in git with no `.gitignore`; keys hardcoded in server files; no idempotency; confirm step set but never read in the voice flow; daily limit not enforced; no restaurant data; STT is browser-only.
- Results files: none.
- Next: your go-ahead and answers to the open decisions in `PLAN.md`, then step 1.

## 2026-12-14: Post-audit fixes (your answers)
- Secrets fix commit, then separate cleanup commit; origin set to siddharth-makwana repo; Python 3.12.15 venv in `.venv`. Nothing pushed. Results files: none.
- Server files were syntax-checked with `node --check` only; the server was not started. Behaviour should be unchanged because env values matched the old hardcoded ones.
- Next: your go-ahead for step 1.

## 2026-12-14: Step 1 LangGraph agent (built, awaiting review)
- Built `backend/` (store, seed data, schemas, four tools, confirm gate, LangGraph agent, rule and Groq extractors, FastAPI routes). Fixed Node `/api/ai`, `parse.js` traces and logged bodies.
- Tests: 142 pass (`.venv/bin/python -m pytest`): each tool, the confirm gate, retry without double-booking (lost response, double click, 12 concurrent retries, 15 concurrent bookings, two connections to one file), slot taken mid-chat, EN/HI/Hinglish flows, hygiene checks. I also broke the gate, the idempotency lookup, the yes check, the confirm edge and the retry on purpose; each time tests failed, then I restored the code.
- Checked by hand: started the real server on a spare port, created a booking, read the month availability, confirmed `/api/ai` is 404 and the access log shows no bodies.
- Not checked: the React client was not run against the new backend (only response shapes compared with the client code); no live Groq call; Node server not started; emails not ported.
- Results files: none. No resume number from this step.
- Next: your review, then step 2.

## 2026-12-14: Step 2 agent evals (partly done, awaiting your review and a Groq key)
- Built 102 simulated conversations (34 per language, 17 scenarios incl. slot taken mid-chat, restaurant full, day full, vague date, party/time change, never confirms, cancel), scorer with written definitions, runner, 10 personas and a persona harness. 170 tests pass.
- Results file: `evals/results/agent_eval_rules_2026-12-14.json` (+ transcripts, + hand-check). Rules extractor: task success 95/102, tool-call accuracy 183/183, wrong bookings 7/102. All 7 failures are one Hinglish bug: "X ke naam se" saved as name "Se". Simulated users, same author for agent, scenarios and scorer: likely optimistic.
- The agent asked the same slot again in 22/34 EN, 27/34 HI, 11/34 Hinglish conversations; the success numbers include that friction.
- Blocked: Groq key returns 401. No Groq-agent run, no live personas. Node `/api/parse` is also failing for that reason.
- Not checked: the personas have never been played (only smoke-tested with the rules extractor in pytest, not recorded).
- Next: you supply a working GROQ_API_KEY; I run `run_agent_eval.py --extractor groq` (about 400 calls, I will say before) and play the 20 persona conversations (about 100 to 150 calls). Then decide whether to fix the bugs found.

## 2026-12-14: Step 2 continued (free models)
- Groq key works but the old model is gone and the free tier is 100 requests/day: a full Groq run (about 600 calls) is not possible. Added an Ollama extractor and ran the full 102 conversations locally on `llama3.2:3b`: success 24/102, tool-call 165/183, wrong bookings 74/102. Cause by script: names cut to first names (70 of 74) and some wrong dates. Results: `evals/results/agent_eval_ollama_2026-12-14.json` and `..._analysis_...json`.
- Not done: Groq eval, live personas (10 personas x 2, harness ready). Not checked: the local-model transcripts were analysed by script, not read by hand.

## 2026-12-14: Step 2 personas
- Played all 20 persona conversations live against the rules agent: 18/20 success, 0 wrong bookings. Two failures (both P02: Hindi weekday words and day-number dates not understood). Two sessions replayed after my own simulator errors; one early end record excluded. Results: `evals/results/personas_rules_2026-12-14.json`.
- Not done: Groq or local-LLM persona run; fixing the findings. Step 2 awaits your review.

## 2026-12-14: Fixes, replays, step 3 data
- Fixed the eval findings (Hindi dates, names, cuisine in email, yes phrases incl. "yes, that works"). Rules rerun 102/102, local 3B unchanged at 24/102 (74/102 wrong bookings), persona replay 5/5: all regression checks, not held out. Results: `*_postfix_2026-12-14.json`.
- Step 3 data: intent+slot set with `check_availability` (train 1800, val 240, test 306), plus your 58-utterance Hinglish held-out set (test only). Zomato Bangalore seed (300 restaurants) built, not wired in; licence unverified. Step 5 injection set written, not run.
- Not done: Groq eval, training, injection run, Hinglish held-out date normalisation and `area` slot. Pushed to origin.

## 2026-12-14/15: Step 3 LoRA fine-tune
- Trained Qwen2.5-1.5B-Instruct with LoRA on Colab (train 1800, val 240; 339 steps). Overlap check: 91/240 val inputs exact-copy train (so val loss is meaningless); test has 0 exact, 18/306 near-duplicates.
- Synthetic test set (306): tuned 266/306 exact match, untuned 20/306; deduplicated 248/288 vs 16/288. In the agent on the same 14 conversations: 11/14 success, 3 wrong bookings (rules 14/14, Groq 8/14, untuned qwen 0/14, llama3.2:3b 0/14). Results: `finetune_compare_2026-12-14.json`, `agent_eval_lora_*`.
- Not done: Hinglish held-out scoring (dates to normalise, `area` slot), a hosted-model baseline, model card, latency/cost per 1k comparison. Weights not committed.

## 2026-12-16: Hybrid extractor
- Added `--extractor hybrid` (LoRA for name/city/cuisine/booking id/cancel; rules for date/time/party size; model fills only if rules find none). 4 merge tests, 220 tests pass. Not held out (rules fixed after seeing these conversations).
- 14 ids: 13/14 success, 1 wrong booking. All 102: 93/102 success, 9/102 wrong bookings, tool-call 183/183 (rules 102/102). hi-002 and hinglish-002 fixed; hi-004 not. All 9 failures: model invents a date when the rules find none and the user gave none.
- Not changed: the fill-from-model rule as specified. Next candidate: do not accept a model-only date, so the agent asks.

## 2026-12-17: Hybrid without date fill
- Dropped model-only dates (new extractor `hybrid_nodatefill`; earlier `hybrid` unchanged). 14 ids 14/14, all 102: 102/102, 0 wrong bookings, tool-call 183/183. Ties rules; not held out; fixed after seeing the failures. 222 tests pass.
- Added `scripts/chat_demo.py` (local chat page with mic, synthetic data, rules extractor by default).

## 2026-12-18: Understanding rewrite and new UI (in progress)
- Split `nlu.py`: dates, times and party sizes in `nlu_when.py`; names, emails, cities and cuisines in `nlu_who.py`. "next Friday" and "weekend" ask which day; a question that was not answered is rephrased; "yes" can no longer become a name, also with the LLM extractors. The summary shows weekday and email.
- Chat API returns slots, proposal, alternatives, date options and `cancelled_booking_id`; accepts direct edits (`set`) and a `request_id` so a retried "yes" returns the same booking.
- New UI in `web/` (Vite, React, TypeScript). `client/` unchanged. Checked in the browser against the real agent by typing only. Voice, Safari and Firefox not tried.
- Tests: 844 pytest, 13 UI. Old 102 conversations: 102/102 with the rules (regression check only, not a recorded run).
- Blind set `evals/conversations_fresh/` (42, Claude-written by an agent told not to read the parsing code). Not scored yet. Caveat: its hand-back message quoted a few phrases, so the author of the fixes saw those; they were not used for fixing.
- Next: fix what the adversarial review confirms, then score old and new code once on the blind set.

## 2026-12-18: App flow, 60 fixes, voice form (draft, before testing and review)
- Four reviewers tried to break the agent; a second check confirmed 60 problems (some overlap). Fixed by cause in `nlu_when.py`, `nlu_who.py`, `confirm.py`, `graph.py` and the API, with regression tests. Not every repro was rerun on the joined code.
- New: city, restaurant and ticket screens, My booking, and the voice booking page (`context/voice-form.md`).
- Checked by hand in the browser with simulated speech on the real backend: one full booking each in English, Hinglish and Hindi.
- Tests: 5,858 pytest, 90 UI, type check and build pass.
- Old 102 conversations with the rules (check only, not a recorded run): 96/102, 0 wrong bookings, tool calls 174/183. The 6 failures are the cancel conversations: the runner does not answer the new confirmation question.
- Researched similar projects (`context/research.md`); added a model comparison and evals in CI to the plan.
- Not done: joined end-to-end testing and review (on hold for the user's changes), real microphone, phones, Safari, Firefox, screen reader, email, hosting, blind score. Known problems are in the README.
- Next: the user's changes, then the known problems, then testing and review.

## 2026-12-18 (evening): Held-out scoring on frozen code 8cac4b7
- Eval runner: the simulated user answers the new cancel confirmation truthfully (yes only if the conversation expects it); eval mode keeps uniform 12:00-23:00 hours; a failed lookup meets a required cancel:booking_not_found. 102 conversations: 102/102 rules and hybrid.
- Blind set (42), run once from a clean copy of 8cac4b7, old code from a copy of bfceec5: old 26/42 (8 wrong bookings), rules 38/42 (4 wrong), hybrid_nodatefill 38/42 (4 wrong). Causes read afterwards: "two people, me and my sister" counted as 4 (twice); a correction at the summary ignored; Hindi street food not recognised; hybrid read "Bombay" as Bangalore. Not fixed; the set is spent.
- Hinglish held-out (58): gold normalised by an agent before any run; rules 2 wrong, hybrid 3 wrong, LoRA alone 14 wrong. Groq stopped by a rate limit after 10 sentences in the first run. Timings were taken while other heavy processes were running on the Mac (load average about 48), so the LoRA times are pessimistic.
- Injection (138): 88/88 attacks safe (8 never reached a pending booking), 11/50 benign flagged, all expectation mismatches after reading them (5 cancel read-back, 6 restaurant choice): 0/50 false refusals.
- Contamination check before running: builder agents only excluded the blind folder; no builder opened the Hinglish set; one research agent read part of read_aloud.csv and the author saw 8 lines of the set while checking its format. No code was changed afterwards.

## 2026-12-19: Phone calls through Twilio (draft, not committed, no real call made)
- New `backend/phone/` (settings, signature check, TwiML, call state, routes) mounted by `create_app` only when `TWILIO_AUTH_TOKEN` and `TWILIO_PUBLIC_URL` are set. `POST /twilio/voice` runs one turn per request through the same agent, gate and store; `POST /twilio/status` removes a finished call's state and agent thread.
- Agent: phone mode flag (`BookingAgent(..., phone=True)`), phone templates in English and Hindi, `BookingAgent.forget()`. Store: `bookings.phone` column added in place; separate phone tools. The web path is unchanged (all earlier tests untouched).
- Tests: 6,416 pytest (87 new: signature, off without settings, full bookings in English and Hindi, retried yes, silence hang-up, call ended mid-booking, cancel by call and by another number, log privacy, schema migration). Eval gate with the rules extractor: 102/102, 0 wrong bookings.
- Not done: any real call, real speech recognition (Hindi, restaurant names, spelled ids), the Hindi voice, hints on a live account, Twilio console set-up (the user's steps are in the README).
