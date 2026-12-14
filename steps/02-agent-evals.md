# Step 2: Agent evals

Goal: measure the agent from step 1.

## Build
About 100 simulated conversations in English, Hindi and Hinglish, stored in `evals/conversations/`. Include these cases:
- Slot taken mid-conversation.
- Restaurant full.
- Vague dates ("next Friday", "kal", "parso").
- Party size changes.
- The user never confirms.

A runner that plays each conversation against the agent and scores it.

## Report, per language
- Task success %.
- Tool-call accuracy %.
- Wrong-booking rate.

## Rules
- Hand-check a sample of the scored conversations and record what was checked and what was found.
- Write results to a dated JSON in `evals/results/` that says how it was measured.
- State plainly that the conversations are simulated.

## Done when
- Results JSON exists and the hand-check is recorded.
- Tests cover the scorer.
- The user has reviewed.
