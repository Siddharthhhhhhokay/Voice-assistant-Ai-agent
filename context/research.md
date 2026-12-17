# Similar work and what it means for VAIU

Researched 2026-12-18 by four agents; a second agent opened each source and corrected the facts. For several papers only the abstract page was read: read the full text before citing numbers anywhere.

## Gaps worth closing
| Gap in VAIU | Source | What it says | Stage |
|---|---|---|---|
| Only typed text is tested | [tau-Voice](https://arxiv.org/html/2603.13686v1) (2026, preprint) | A text agent completed 85% of tasks; voice agents 31-51% with clean audio, 26-38% in realistic conditions (English) | 4 |
| Simulated users are too easy | [Mind the Sim2Real Gap](https://arxiv.org/abs/2603.11245) (2026) | 451 people compared with 31 simulators: simulators are "excessively cooperative" and make an "easy mode" | 4 |
| The simulated user's own mistakes are not counted | [tau2-bench](https://arxiv.org/html/2506.07982) (2025) | 6-13% of audited conversations had a simulator error that mattered | 4 |
| Agent picks the restaurant | [MuddleBench](https://arxiv.org/abs/2612.05041) (2026); [Swiggy Dineout tools](https://mcp.swiggy.com/builders/docs/reference/dineout/) | Agents often act without asking when information is missing; Swiggy separates find, details, slots and book | 1 |
| Whisper settings and scoring not fixed | [ServiceNow on code-switching](https://huggingface.co/blog/ServiceNow-AI/code-switching) (2026, no Hindi); [normalisation pitfalls](https://arxiv.org/abs/2409.02449) (2024); [script-aware scoring](https://arxiv.org/html/2203.16578) (2022) | The language setting and text clean-up change the score | 4 |
| Attacks inside an answer are barely tested | [ASPI](https://arxiv.org/abs/2605.17324) (2026); [AgentDojo](https://arxiv.org/abs/2406.13352) (2024) | Attack success for one model went from 1.8% to 34.0% when delivered as a clarification answer | 4 |
| No hand-over when stuck, no AI notice | [Google Duplex](https://research.google/blog/google-duplex-an-ai-system-for-accomplishing-real-world-tasks-over-the-phone/) (2018) | Monitors itself and signals a human operator when it cannot finish | 1 |
| No approved facts, no other restaurant when full | [Slang AI](https://slang.ai/product) | Offers sister locations; questions outside approved information go to a person | 1 |
| No notes or large-group rule | [PolyAI case study](https://poly.ai/customers/big-table-group); [LiveKit example](https://cdn.jsdelivr.net/gh/livekit/agents@main/examples/hotel_receptionist/book_restaurant.py) | Records allergies; hands over groups that are too large | 1 |
| No reminder | [EazyDiner](https://www.eazydiner.com/food-trends/no-shows-reconfirmation-waitlist-recovery) | Asks the guest to reconfirm before the visit | 3 |
| No privacy notice, retention or deletion | [DPDP Rules 2025, Gazette](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf) | Dated 13 Nov 2025; notice and most duties start 18 months after publication | 2 |
| Broken saves are not tested | [LiveKit testing guide](https://docs.livekit.io/testing/unit-tests.md) | Tests with tools replaced by failing ones | 2 |
| One run per conversation | [tau-bench](https://arxiv.org/abs/2406.12045) (2024) | gpt-4o under 50% of tasks, and under 25% when it must succeed 8 times in a row (retail) | 4 |

## What VAIU already does well
- The yes is enforced in code, twice. The LiveKit and Pipecat examples that were read rely on the prompt or only check that fields are filled.
- A retry cannot book twice. None of the open-source examples that were read show this.
- Success is judged by what is in the database, the same idea as tau-bench.
- Simulated results are labelled as simulated.

## Optional, only if time is left
[Code-Mixed-Dialog](https://github.com/sumanbanerjee1/Code-Mixed-Dialog) (Apache-2.0, 2018): Hindi-English restaurant chats written by others, useful as an outside check of the extractor.
[IndicConformer](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) (MIT): a third speech model.
[HiACC](https://pmc.ncbi.nlm.nih.gov/articles/PMC12329218/) (CC BY-NC): Hinglish recordings from other speakers, non-commercial use only.
