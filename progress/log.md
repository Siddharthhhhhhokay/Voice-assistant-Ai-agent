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
