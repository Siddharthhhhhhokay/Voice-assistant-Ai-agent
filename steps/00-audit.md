# Step 0: Audit

Goal: understand the code as it is. Build nothing.

## Do
Read the repo and report on:
- Stack: languages, frameworks, dependencies, how to run it.
- Booking flow: from the user's words to a saved booking, including availability limits and emails.
- How the LLM is called: provider, model, prompt, how output is parsed.
- How speech is handled: speech-to-text and text-to-speech, and where each runs.
- Data: database, models, what is stored, any seed data.
- Tests: what exists, whether they run.
- What is broken or risky: dead files, leaked secrets, hardcoded values, missing validation, double-booking risk.

Fill in `context/architecture.md` with the findings.
Fit the target layout in `PLAN.md` to the real code (for example, if the backend is Node, say how the new Python code sits beside it).

## Do not
- Build, move, or change any existing code.
- Print any secret value.

## Done when
- `context/architecture.md` is filled in.
- `PLAN.md` layout matches reality.
- An entry is added to `progress/log.md` and decisions are in `context/decisions.md`.
- You stop and wait for the user's go-ahead.
