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
