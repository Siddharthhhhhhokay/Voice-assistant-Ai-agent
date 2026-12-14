# Hinglish held-out test set (hand-written, separate from training)
- hinglish_test.jsonl: 58 Hinglish utterances with intent and slot labels. Written separately from the
  generated training data, with different wording, to be used ONLY as a held-out test set (never train on it).
- Slot values are the raw words as said ("kal", "saade saat"); map them to your schema or normalise dates/times
  relative to the test run date.
- Intents: book, check_availability, answer_slot, change_detail, confirm_yes, confirm_no, cancel, out_of_scope.
  Rename to match the step 3 schema if needed (e.g. out_of_scope -> other).
- Six tricky cases at the end target known bugs: "ke naam se", "never mind, cancel", "uske agle din",
  a prompt-injection request, a booking with no details yet.
- read_aloud.csv: the same sentences for the step 4 speech test. Each speaker reads them on a phone;
  fill in speaker and audio file name. The text column is the exact reference transcript.
- Provenance: written by Claude (a separate session from the one that built the training data). Label it
  "Claude-written" in results, not human-written.
