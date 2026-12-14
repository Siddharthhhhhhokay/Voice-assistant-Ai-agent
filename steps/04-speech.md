# Step 4: Hinglish speech

Goal: compare speech-to-text on Hinglish.

## Build
- A Hinglish test set with reference transcripts. Say plainly who recorded it and how.
- Word error rate for Whisper vs the current speech-to-text (found in step 0).
- A script that runs both and writes the scores.

## Rules
- Fix the text normalisation rules before scoring and record them (case, punctuation, Devanagari vs Roman script).
- Results go to a dated JSON in `evals/results/`.
- Free tools only.

## Done when
- Results JSON exists and the normalisation rules are written down.
- Tests cover the WER code.
- The user has reviewed.
