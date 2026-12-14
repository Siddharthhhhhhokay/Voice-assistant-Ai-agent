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
