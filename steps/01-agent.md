# Step 1: LangGraph agent

Goal: a booking agent built as a LangGraph state machine.

## Build
- Tools: `search_restaurants`, `check_availability`, `book`, `cancel`.
- Pydantic schemas for every tool's input and output. Every tool call is validated.
- A confirm node. `book` is unreachable until the user has explicitly confirmed in a separate turn.
- Idempotency keys on `book` (and `cancel`), so a retry never double-books.
- Wire the LLM through `backend/llm/` using Groq or Gemini free tiers only.

## Tests (pytest)
- Each tool: valid input, invalid input, expected output.
- The confirm gate: no booking without a confirm turn; ambiguous replies do not confirm.
- Retry without double-booking: the same idempotency key twice gives one booking.

## Done when
- Tests pass.
- The existing app still works.
- The user has reviewed. No resume number is claimed from this step.
