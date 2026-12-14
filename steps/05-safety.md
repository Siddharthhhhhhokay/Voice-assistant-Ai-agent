# Step 5: Safety and tracing

Goal: defend the agent against prompt injection and trace every turn.

## Build
- A prompt-injection test set (direct, indirect, multilingual) in `evals/`, paired with benign requests.
- Defences in `backend/safety/`.
- Report block rate on attacks and false-refusal rate on benign requests.
- Opik per-turn traces (free tier). Traces must not contain keys or personal data.

## Rules
- Results go to a dated JSON in `evals/results/`.
- State plainly how the attack set was written.

## Done when
- Results JSON exists.
- Tests cover the defences.
- A trace is visible for a sample conversation.
- The user has reviewed.
