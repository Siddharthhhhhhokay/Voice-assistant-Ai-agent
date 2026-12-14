# VAIU upgrade plan

Status values: `todo`, `in progress`, `done`. Update this table at the end of every step.

| # | Step | File | Status | Resume number it produces |
|---|------|------|--------|---------------------------|
| 0 | Audit | [steps/00-audit.md](steps/00-audit.md) | todo | none (fills `context/architecture.md`) |
| 1 | LangGraph agent | [steps/01-agent.md](steps/01-agent.md) | todo | none yet (unit-test counts only; no resume claim) |
| 2 | Agent evals | [steps/02-agent-evals.md](steps/02-agent-evals.md) | todo | task success %, tool-call accuracy %, wrong-booking rate, per language |
| 3 | LoRA fine-tune | [steps/03-finetune.md](steps/03-finetune.md) | todo | intent accuracy and slot F1 vs Groq LLaMA; latency; cost |
| 4 | Hinglish speech | [steps/04-speech.md](steps/04-speech.md) | todo | word error rate, Whisper vs current speech-to-text |
| 5 | Safety and tracing | [steps/05-safety.md](steps/05-safety.md) | todo | injection block rate, false-refusal rate |
| 6 | Ship | [steps/06-ship.md](steps/06-ship.md) | todo | README results table, demo video, 3 resume bullets |

Every number above is a placeholder for what the step will measure. No value exists until a dated JSON in `evals/results/` records it.

## Target layout
This is the intended layout. Step 0 fits it to the real code, so expect edits to this section after the audit.

```
CLAUDE.md
PLAN.md
.env.example
.claude/commands/        next-step.md, run-evals.md
steps/                   00-audit.md ... 06-ship.md
context/                 product.md, architecture.md, decisions.md, hinglish.md
progress/log.md
backend/
  api/                   HTTP layer
  agent/                 LangGraph state machine
    prompts/
  booking/               booking logic, availability, idempotency
  llm/                   Groq / Gemini clients
  speech/                speech-to-text
  safety/                injection defences
evals/
  conversations/         simulated EN / HI / Hinglish conversations
  results/               dated JSON results (source of every resume number)
finetune/
  data/                  intent + slot dataset, train / held-out test split
tests/                   pytest
client/                  existing React app (unchanged)
server/                  existing Node/Express app (unchanged)
```
