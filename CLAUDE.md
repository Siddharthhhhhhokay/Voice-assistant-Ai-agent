# VAIU

VAIU is a voice restaurant-booking assistant (English, Hindi, Hinglish). It is being upgraded into an AI-engineering project: a LangGraph agent, measured evals, a LoRA fine-tune, Hinglish speech evaluation, safety and tracing.

## Start of every session
Read these three files first, in order:
1. `PLAN.md`
2. `progress/log.md`
3. `context/decisions.md`

## Working rules
- Do one step at a time, from `steps/`. Do not start the next step without the user's go-ahead.
- Read the code a step touches before changing it.
- Keep the current app working. New work goes in the new folders; existing code changes only when a step says so.
- Add pytest tests for what you build.
- No paid API calls. Use Groq and Gemini free tiers only.
- Never print, log or commit keys. `.env` is git-ignored; keep `.env.example` current (names only, no values).
- Every resume number must come from a dated JSON in `evals/results/` that says how it was measured. Never round up. Say plainly when data is simulated or synthetic.
- No booking without an explicit user confirm turn.
- Booking is idempotent: the same request twice never makes two bookings.
- Every tool call is validated with Pydantic.

## End of every session
- Add an entry to `progress/log.md`.
- Record decisions in `context/decisions.md`.
- Update the status table in `PLAN.md`.
