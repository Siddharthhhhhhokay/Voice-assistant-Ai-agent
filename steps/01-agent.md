# Step 1: LangGraph booking agent
- Rebuild the booking flow as a LangGraph state machine (backend/agent/).
- Tools: search_restaurants, check_availability, book, cancel. Each has a Pydantic input/output schema.
- A confirm node: the agent restates restaurant, date, time, party size and waits for a yes.
- Idempotent booking via an idempotency key per confirmed request (backend/booking/idempotency.py).
- Keep the current frontend working against the new backend.
- Tests: each tool, the confirm gate, a retry that must not double-book, invalid tool args rejected.
