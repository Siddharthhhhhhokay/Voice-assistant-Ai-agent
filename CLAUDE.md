# VAIU: instructions for Claude

VAIU is a voice restaurant-booking assistant (English and Hindi; Hinglish was removed as a mode on 2026-12-21). We are upgrading it into an
AI-engineering project: a reliable booking agent, measured with evals, plus a fine-tuned small model.

## How to work
- At the start of every session read PLAN.md, progress/log.md and context/decisions.md.
- At the end, add an entry to progress/log.md and record decisions in context/decisions.md.
- Do one step at a time, from `steps/`. Read `PLAN.md` first and update its status table when a step ends.
- Before building a step, read the code it touches and say what you'll change. Wait for my go-ahead on step 0.
- Keep the existing app working. Add tests for anything you build (pytest).
- Make no paid API calls. Use Groq and Gemini free tiers only, and say before any call that uses quota in bulk.
- Never print, log or commit keys. Keys live in `.env` (git-ignored); keep `.env.example` current.

## Numbers rule
Every number that may go on my resume must come from a dated JSON file in `evals/results/`.
Record how it was measured (data, model, sample size, simulated or real). Never round up or say "+".
Say clearly when users, speech or data are simulated or synthetic.

## Agent rules
- No booking without an explicit confirm turn from the user.
- Booking must be idempotent: a retry can never create a second booking.
- Every tool call is validated with Pydantic before it runs.

## Done means
Tests pass, results file saved, README results table updated, commit pushed, PLAN.md status updated.
