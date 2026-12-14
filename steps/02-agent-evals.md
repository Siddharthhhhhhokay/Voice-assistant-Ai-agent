# Step 2: Agent eval set
- ~100 simulated conversations in evals/conversations/ (JSON): English, Hindi, Hinglish.
- Include hard cases: slot taken mid-chat, restaurant full, vague date ("next Friday"), user changes party size,
  user cancels, user never confirms.
- Each case states the expected final booking (or none) and expected tool calls.
- run_agent_eval.py reports task success %, tool-call accuracy %, wrong-booking rate, per language.
- Hand-check a sample and record how many were verified. Save results to evals/results/.

## Simulated users
- Write N Claude-simulated user personas in evals/personas/ (pick N before running, e.g. 20): language mix,
  patience, how vague they are, whether they change their mind or try to break the agent.
- Claude, in the session, plays each persona turn by turn against the live agent (Groq free tier); no API cost for the user side. These are not scripted turns, and each transcript is saved.
- Report per-persona and overall task success, turns to complete, wrong bookings.
- Record N exactly in the results file. The resume says that exact N, "simulated", never "N+".
