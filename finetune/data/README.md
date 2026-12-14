# Intent + slot dataset (step 3)

**Synthetic.** Built by `finetune/build_dataset.py` from templates and word pools written by Claude, plus 67 hand-written test messages. No real users, no real speech. Labels are the values the generator chose, not the output of any extractor.

| Split | Examples | Source |
|---|---|---|
| train | 1800 | templates, train pools |
| val | 240 | templates, train pools (closed phrase pools such as yes/no may repeat train phrases; open-ended text never does) |
| test | 306 | 239 from templates with **different template families, names and yes/no/other phrases** than train/val, plus 67 hand-written |

Task: given today's date (fixed 2026-12-14, a Monday), the slot the assistant just asked about (or none) and the user's message, output `{"intent": ..., "slots": {...}}`. Intents: book, check_availability, answer_slot, change_detail, confirm_yes, confirm_no, cancel, other. Slots: city, cuisine, date (ISO), time (HH:MM), party_size, customer_name, email, booking_id. Languages: English, Hindi (Devanagari), Hinglish.

Checks the build enforces: no test message text in train/val; no test-pool name in train/val; hand-written test texts not in train/val.

Limits: test messages in the template part share the generator's overall style, so an accuracy on them is likely higher than on real users; the 67 hand-written ones are the harder part and are reported separately. Intent mix is skewed to `book`; `change_detail` has only a few examples in val. Counts: see `stats.json`. The test split was not looked at while writing the training templates beyond writing its own pools, and must not be used for training or tuning.

A second, separate held-out set is in `hinglish_heldout/` (58 Claude-written Hinglish utterances, test only). The generator excludes all of its texts; see `hinglish_heldout/NOTES.md` for its schema gaps.

Correction (2026-12-14): an earlier note said the test split had 361 examples; the real count is 306 (239 template + 67 hand-written). `check_availability` was added as an intent the same day, to match the separate Hinglish held-out set.
