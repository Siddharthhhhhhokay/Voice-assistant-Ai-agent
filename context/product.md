# Product

VAIU is a voice assistant that books restaurant tables. A user talks (or types) in English, Hindi or Hinglish. The assistant collects the booking details, asks the user to confirm, then books the table.

## What a booking needs
Name, email, number of guests, date, time, city.

## Behaviour the product must have
- Understands English, Hindi and Hinglish (Hindi and English mixed in one sentence).
- Reads the details back and waits for an explicit "yes" before booking.
- Respects availability: the existing app allows at most 5 bookings per time slot and 10 per day (from the README; step 0 verifies this against the code).
- Emails the customer and the restaurant owner after a booking.
- Mentions weather for the booking date to suggest indoor or outdoor seating.

## Goal of the upgrade
Turn the app into an AI-engineering project where every claim is measured: an agent with tools and a confirm gate, evals per language, a fine-tuned small model, Hinglish speech scores, and safety results.

## Out of scope
Payments, real restaurant integrations, paid APIs.
