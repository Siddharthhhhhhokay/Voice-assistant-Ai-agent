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
