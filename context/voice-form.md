# Booking page: speak and the form fills itself

Status: built 2026-12-18 as a draft, tried with simulated speech only. User decision 2026-12-18. City and restaurant screens stay like a normal app. The booking page is where VAIU shows what it can do.
This replaces the "Your details" and "Confirm" screens of `stage1-contract.md`; everything else there stays.

## Flow
1. "Book a table" on a restaurant opens `/:city/:slug/book` straight away. Guests, date and time are optional before it; whatever was already picked is filled in.
2. The page shows the restaurant, then the **voice area**, then the **form**: guests, date, time, name, email.
3. The user taps the mic once and talks: "Saturday at eight, four of us, name is Asha Rao". The words appear live.
4. Every detail that was understood lands in its field at once, with a short highlight. One sentence can fill several fields.
5. The app asks aloud for the next missing detail, marks that field, and listens again by itself. The user does not tap between answers.
6. When all five are in, the same page becomes the summary. The app reads it out and asks "Shall I book it?". The user says yes or taps Confirm. Then the ticket.

## Rules
- Hands-free starts only after the user taps the mic, and stops on: tap, Escape, typing, leaving the page, two silences in a row, or the booking. It never listens while the app is talking. Muted: it skips speaking and listens straight away.
- Every field can also be tapped and edited at any time. Voice and tapping change the same booking; an edit is never overwritten by an older reply.
- Say any correction at any time: "no, make it five", "change the name to Rohit". The changed field highlights again.
- Unsure: the field shows the choices as chips ("Fri 25 Dec", "Fri 1 Jan") or the question with an example. It is never filled with a guess.
- Confirm is possible only for exactly what the page shows. Any change after the summary needs a new yes. Uses the existing chat API (`set`, `proposal`, "yes" with `request_id`); no new booking path.
- A time that is full: the nearest free times appear as chips under the time field.
- Nothing is lost on refresh or Back.
- No speech support or mic refused: the same form, with a line to type a whole sentence instead, filled the same way.
- The line "Speak in English, हिंदी or Hinglish" and one example sentence in the chosen language are shown until the first words are heard.
- The assistant button stays on the city and restaurant screens and is hidden here: this page is the assistant.

## Look
One calm page. The mic is large, the live words are the biggest text on the page while listening, and the form fills below. On a laptop: voice area left, form right. On a phone: voice area on top and the mic within thumb reach.
States are clear without reading: idle, listening (moves with the sound level if available), thinking, speaking. Reduced motion respected. No gradients, no glow, no robot or sparkle icons.
