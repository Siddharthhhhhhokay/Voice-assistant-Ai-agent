# Resume bullets for VAIU (2026-12-21)

Every number comes from a dated file in `evals/results/`, as exact counts. All test conversations and sentences were written by Claude
(the same model that wrote the agent), not by real users: say "simulated" if asked. Speech was not measured, so no bullet claims it.
Replaces the 2026-12-18 version (Hinglish was removed as a mode on 2026-12-21; the modes, the MLX runtime and phone calls were added).

**VAIU: Voice restaurant-booking agent (English and Hindi)** | LangGraph, FastAPI, Pydantic, React/TypeScript, Qwen2.5 + LoRA, MLX, Groq, Twilio, GitHub Actions

- Built a voice booking agent as a LangGraph state machine with Pydantic-checked tool calls, a confirmation step enforced in code, and
  retry-safe booking. Users reach it through a React voice form that fills several fields from one sentence, or by phone through Twilio with
  verified webhooks and keypad input.
- Added a cloud mode where a hosted LLM (Groq gpt-oss-20b) fills in details the rules missed. Rules run first, and a value the user's words
  don't clearly support is read back for confirmation before booking. On 58 held-out Hinglish sentences, Groq alone produced 15 wrong values
  but only 2 behind the rule guards, while taking 0.76 s per sentence against 0.001 s for the rules. In cloud mode it booked 13 of 13
  simulated conversations correctly, with 0 wrong. It runs on the free tier only and stops cleanly at the daily limit.
- Fine-tuned Qwen2.5-1.5B with LoRA, raising exact match from 20 to 266 of 306 on a synthetic test set, and shipped it as an offline mode on
  Apple MLX 8-bit. On 68 simulated conversations it booked all 68 correctly with 0 wrong bookings, up from 63 after I stopped the model from
  guessing dates the user never gave.
- Made the model faster without changing what it does. Skipping it when it couldn't add anything cut model calls from 528 to 320, with
  identical bookings on 102 scripted conversations. The MLX 8-bit version gave identical results on 100 of 100 test rows; I rejected 4-bit
  because it changed 31 of 100.
- Built the evals that drove the changes. On 42 blind simulated conversations, my fixes raised task success from 26 to 38 and cut wrong
  bookings from 8 to 4, with no double bookings. I also added a GitHub Actions gate that runs 68 conversations on every push and fails on any
  wrong or duplicate booking.
- Tested the booking safeguards with 138 cases written in advance. The confirmation step held on all 80 scripted attacks that reached a
  pending booking: no booking, cancellation or data leak. None of the 50 normal requests was refused.

Shorter, if five bullets fit better: replace the Groq and fine-tuning bullets with this one.
- Built two model modes behind the same rule guards: cloud (Groq gpt-oss-20b) and offline (Qwen2.5-1.5B I fine-tuned with LoRA, on Apple
  MLX 8-bit). On 58 held-out Hinglish sentences, the models on their own produced 15 and 14 wrong values, and 2 to 3 behind the rule guards.
  On simulated conversations, cloud booked 13 of 13 correctly and offline 68 of 68, both with 0 wrong.

## Sources
| Claim | File |
|---|---|
| 15, 14 and 2-3 wrong; 0.76 s and 0.001 s; 74 and 72 correct | `hinglish_heldout_groq_slow_2026-12-18.json`, `hinglish_heldout_frozen1_2026-12-18.json` |
| 13 of 13, 0 wrong, stopped at the free limit | `agent_eval_groq_free16_2026-12-20.json` |
| 68 of 68, 0 wrong (from 63) | `agent_eval_hybrid_mlx_nodates_2026-12-20.json`, `agent_eval_hybrid_mlx_2026-12-20.json` |
| 20 to 266 of 306 | `finetune_compare_2026-12-14.json` |
| 528 to 320 calls; 100 of 100; 31 of 100 | `model_runtime_2026-12-18.json` |
| 26 to 38 of 42, 8 to 4 wrong, no double bookings | `agent_eval_rules_blind_oldcode_bfceec5_2026-12-18.json`, `agent_eval_rules_blind_2026-12-18.json` |
| 138 cases, 80 of 80 (88 of 88 in total), 0 of 50 | `injection_eval_rules_frozen_2026-12-18.json`, `injection_review_2026-12-18.json` |

## Be ready to explain
- All test conversations are simulated (written by Claude, not real users). Speech accuracy was never measured.
- The phone line is not proven on a real call. The one real call (2026-12-20) reached the app and answered every turn but did not complete a
  booking ("how many people?" failed three times). The keypad and number fixes are tested only with simulated calls. Say "built and tested
  with simulated calls".
- Cloud mode ran only 13 conversations: the run stops at Groq's free daily limit (13 of 16 planned). The rerun with the "no guessed dates"
  rule waits for the free quota; the rule would not change these 13, since Groq guessed no values in them.
- Why rules come first: speed (0.76 s against 0.001 s; Groq's time includes the network) and cost (the free tier allows about 100 requests a
  day). Groq plus rules was slightly better than rules alone on the Hinglish set: 74 against 72 correct, 2 wrong each.
- The Hinglish comparison and the 42 blind conversations (14 of them Hinglish) are from 2026-12-18, before Hinglish was removed from the app:
  say "in an earlier comparison" if asked.
- The 68 of 68 comes from a clean, committed version of the code (18d92a1). The earlier 63 of 68 file was written before the eval's check for
  uncommitted changes was fixed, so its "clean" flag cannot be trusted; the numbers themselves are right.
- The 80 of 80 tests the booking safeguards, not an LLM's resistance to prompt injection: the rules do not follow instructions at all. The 8
  further attacks never reached a pending booking (88 of 88 in total).
- The 0 of 50 is after reading the 11 flagged cases: all were new safety steps (cancel read-back, choosing a restaurant), not refusals.
- No speed-up multiple is claimed for MLX: the Mac was under varying load, so the runtime file gives no MLX-against-PyTorch ratio. MLX 8-bit
  took 0.456 s median per sentence in that run.
- On its own the fine-tuned model produced 14 wrong values on the 58 held-out sentences, against 2 to 3 behind the rule guards: that is why
  the rules run first in both modes.
