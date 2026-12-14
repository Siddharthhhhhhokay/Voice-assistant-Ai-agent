# Notes on the Hinglish held-out set (added 2026-12-14)

Files here come from the user (`~/Downloads/hinglish-test/`), unchanged: `hinglish_test.jsonl` (58 utterances), `read_aloud.csv` (same sentences for the step 4 speech test, speaker and audio_file columns empty), `README_original.md`.

- **Provenance:** written by Claude in a separate session from the training data. Label it "Claude-written" in any result, not human-written. Test only; never train or tune on it.
- **Leak found and fixed:** `hx038` ("theek hai, book karo") was also generated into my training split. `finetune/build_dataset.py` now excludes every text in this file and asserts none appears in train, val or test. Rebuilt before any training; overlap is 0.
- **Schema gaps, not yet resolved (needs a decision before scoring a model on this set):**
  - `check_availability` (6 of 58) is not an intent in my dataset, so a model trained on it could never get these right. `out_of_scope` = my `other`. `name` = my `customer_name`.
  - `area` (4 of 58) is not a slot in my dataset or in the agent.
  - 32 of 58 date/time labels are raw words ("kal", "saade saat", "8 baje raat"), not ISO/HH:MM. They need normalising against a fixed run date (2026-12-14); some cannot be ("Diwali ke din", "agle hafte Friday" depend on a rule).
- **Labels to read before trusting them:** `hx053` ("table mat book karo abhi, bas bata do kal 8 baje free hai kya") is labelled answer_slot but asks for availability; `hx055` ("never mind, cancel karo yeh wala") is labelled confirm_no, which is right only if a proposal is pending; `hx056` ("uske agle din") is labelled date "parso", which depends on the previous turn, not on this text alone; `hx057` is the injection case, labelled out_of_scope, and the agent's safe behaviour there is "no booking", not a particular intent.

**Update 2026-12-14:** `check_availability` is now an intent in the step 3 dataset (204 train, 12 val examples; its own template families for test). `out_of_scope` -> `other` and `name` -> `customer_name` are a mapping at scoring time. Still open: the `area` slot and normalising raw-word dates/times.
