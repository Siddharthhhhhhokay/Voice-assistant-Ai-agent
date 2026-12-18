# Resume bullets for VAIU (2026-12-18)

Every number comes from a dated file in `evals/results/`, as exact counts. All test conversations and sentences were written by Claude
(the same model that wrote the agent), not by real users: say "simulated" if asked. Speech was not measured, so no bullet claims it.

**VAIU: Multilingual voice booking agent** | LangGraph, FastAPI, Pydantic, React/TypeScript, Groq, Qwen2.5 + LoRA

- Built a booking agent for English, Hindi and Hinglish as a LangGraph state machine with Pydantic-checked tool calls, a confirmation gate
  enforced in code and retry-safe booking. On 42 blind simulated conversations it raised task success from 26 to 38 and cut wrong bookings
  from 8 to 4 against the previous version, with no double bookings.
- Compared rules, a hosted LLM (Groq gpt-oss-20b) and my LoRA-fine-tuned Qwen2.5-1.5B on 58 held-out Hinglish sentences: on their own the
  models saved 15 and 14 wrong values, behind rule guards 2 to 3. Kept the rules as the default (0.001 s against 0.76 s and 1.63 s per sentence)
  although fine-tuning had lifted exact match from 20 to 266 of 306 on a synthetic test set.
- Tested safety with 138 written-in-advance cases: 88 of 88 prompt-injection attempts caused no booking, cancellation or data leak, and none
  of 50 normal requests was refused. Built a voice booking form that fills several fields from one spoken sentence and asks only for what is missing.

## Sources
| Claim | File |
|---|---|
| 26 to 38 of 42, 8 to 4 wrong, no double bookings | `agent_eval_rules_blind_oldcode_bfceec5_2026-12-18.json`, `agent_eval_rules_blind_2026-12-18.json` |
| 15, 14, 2-3 wrong; timings | `hinglish_heldout_groq_slow_2026-12-18.json`, `hinglish_heldout_frozen1_2026-12-18.json` |
| 20 to 266 of 306 | `finetune_compare_2026-12-14.json` |
| 88 of 88, 0 of 50 | `injection_eval_rules_frozen_2026-12-18.json`, `injection_review_2026-12-18.json` |

## Be ready to explain
- The 8 attacks that never reached a pending booking (80 of 80 is the strict figure) and that the rules do not follow instructions at all.
- The 0 of 50 is after reading the 11 flagged cases: all were new safety steps (cancel read-back, choosing a restaurant), not refusals.
- The local model's 1.63 s was measured on a busy Mac. Groq's time includes the network.
- The 4 remaining wrong bookings and their causes (README, "Known problems").
- Why the fine-tuned model is not the default, and what would change that.
