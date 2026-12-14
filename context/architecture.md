# Architecture (audit, 2026-12-14)

Method: read the code, ran nothing. No `npm install`, no server start, no script run (the server connects to a hardcoded production MongoDB Atlas database on startup, and several scripts call Groq or send email). Secret values were redacted when reading. Nothing below was observed at runtime.

## Stack
| Part | What |
|---|---|
| `client/` | React 19, create-react-app (`react-scripts` 5), axios, date-fns. Dev proxy to `http://localhost:4000`. |
| `server/` | Node, Express 5, Mongoose 9, `groq-sdk`, nodemailer (Gmail), axios, uuid. Port 4000. |
| Database | MongoDB Atlas, URI hardcoded in `server/index.js` (the `.env` value is ignored). |
| LLM | Groq `llama-3.3-70b-versatile`. |
| Weather | OpenWeatherMap 5-day forecast, key hardcoded in `server/utils/weather.js`. |
| Speech | Browser Web Speech API (see below). No server-side speech. |
| Local machine | Apple M5, 16 GB RAM, macOS 27.2.1, Python 3.9.6 (system), Node 26.7.0, 189 GB free disk. |

## Components
```
Browser (client/src/VoiceAgent.js, 1006 lines)
  Web Speech API  --text-->  rule-based slot filler  --text-->  POST /api/parse  (Groq, JSON slots)
        ^                              |                         POST /api/weather
   speechSynthesis (TTS)               |                         GET  /api/bookings/availability/:y/:m
                                       v                         POST /api/bookings  (create)
                               BookingForm "Send" button
Express (server/index.js)
  routes/parse.js      Groq slot extraction (EN prompt, HI prompt)
  routes/ai.js         Groq chat passthrough. Not called by the client.
  routes/bookings.js   list, availability, check-availability, create, cancel
  routes/weather.js    forecast + indoor/outdoor decision
  utils/emailService   customer confirmation, owner notification, "unavailable" email
  models/Booking.js    Mongoose model
```

## Booking flow today
1. User speaks or types. Language is `en-IN` or `hi-IN`, chosen by a toggle button.
2. `handleUserText` runs: weather keywords first, otherwise it fills the slot the agent last asked about (name, email, guests, date, time, city). Order is fixed in `askForNextSlot`. Regex helpers parse numbers, dates, times, cities, and spoken email ("at the rate", "dot").
3. `POST /api/parse` asks Groq to extract slots as JSON (temperature 0). Output has markdown fences stripped and is `JSON.parse`d. A Hindi-only post-process fixes "kal/parso/aaj" dates.
4. When all slots are filled the agent says "Should I confirm the booking?" and sets `waitingFor = "confirm"`.
5. **Nothing reads `"confirm"`** (grep: only set at `VoiceAgent.js:403`). The voice flow never calls `postBooking`. `postBooking` runs only from the form's Send button (`VoiceAgent.js:888`). The README says the frontend waits for "Yes"; in this file it does not. The other copies (`VoiceAgent_WORKING_ORIGINAL.js`, `.backup`, `_corrupted`) were not read.
6. `POST /api/bookings` validates fields, counts bookings for the same date and time, returns 409 if 5 or more, otherwise fetches weather, saves with a fresh `uuidv4` `bookingId`, then emails the customer and the owner.
7. Cancel: `PATCH /api/bookings/:bookingId/cancel` sets `status = "cancelled"`. The client has no cancel UI that I found.

## LLM calls
- `/api/parse`: Groq chat completion, system prompt with examples, user text, temperature 0, no schema enforcement, no retry. Parse failure returns `{parsed: null}` and the client falls back to its regexes.
- `/api/ai`: Groq passthrough taking arbitrary `messages` from the caller. Unused by the client. It is an open Groq proxy with no auth.
- The Groq key is hardcoded in several server files (five matched `gsk_`).

## Speech
- STT: `window.SpeechRecognition || webkitSpeechRecognition`, `lang` = `en-IN` or `hi-IN`. There is no Hinglish mode. In practice Chrome transcribes code-mixed speech in whichever language is set.
- TTS: `speechSynthesis`, same `lang`.
- Consequence for step 4: the current STT runs inside Chrome, has no API, and cannot be fed an audio file. Scoring it needs either a recorded browser session or Chrome with fake audio capture (`--use-file-for-fake-audio-capture`). The second route is unverified. Chrome's recognition also sends audio to Google's servers.

## Data
- One implicit restaurant. There is no restaurant model, menu, table or capacity data. `location` is the user's city mapped to a hardcoded coordinates table (10 cities, unknown city silently falls back to Indore).
- Collection `bookings`: `bookingId` (unique), `customerName`, `email`, `numberOfGuests`, `bookingDate` (Date), `bookingTime` (string), `location{city,lat,lon}`, `weatherInfo`, `seatingPreference`, `status`, `createdAt`.
- Limits: 5 bookings per date+time slot (enforced in `POST` and `check-availability`). 10 per day is used only by the calendar endpoint, not enforced at booking time. Party size does not affect capacity.

## Tests
- `client/src/App.test.js` is the unmodified CRA sample ("learn react"). It would fail.
- `server/test_*.js`, `verify_*.js`, `reproduce_*.js`, `check_bookings.js` are ad-hoc scripts that hit the real database, Groq or email. They are not tests. Not run.
- No pytest, no CI, no Python in the repo.

## What is broken or risky
Secrets
1. `.env` is tracked in git (added in commit `96907d7`) and there is no `.gitignore` at the root. This contradicts CLAUDE.md. The values stay in history even after untracking.
2. A Groq key is hardcoded in several server files, the MongoDB URI (with credentials) in `server/index.js`, the OpenWeather key in `utils/weather.js`. No `.env.example`.
3. The GitHub repo is private (`gh repo view`), which limits exposure, but the keys should still be treated as exposed and rotated. Rotation is the user's action.
4. `parse.js` returns the stack trace and raw error object to the client on failure.
5. Request bodies, including emails and messages, are logged.

Booking correctness
6. No idempotency: every POST gets a new `uuidv4`. A client retry or double click makes two bookings.
7. Count-then-save is not atomic. Concurrent requests can exceed the 5-per-slot limit.
8. The confirm gate is client-only, and per finding 5 it is not wired in the voice flow. The server books on any POST.
9. Cancel has no authentication or ownership check. Any caller who knows or guesses a `bookingId` can cancel.
10. A rejected booking (409) sends an "unavailable" email to the address supplied.
11. The daily limit (10) is shown on the calendar but not enforced.
12. Dates: `new Date(y, m, d).toISOString().split("T")[0]` shifts a day back in timezones ahead of UTC (for example IST). Matching `bookingDate` by exact `Date` equality is timezone-fragile. Not reproduced, reasoned from the code.
13. `bookingTime` is free text from the client fallback (`extractTime(text) || text.trim()`), so invalid times can reach the server. Guests of 0 or very large are not validated server-side.

Repo hygiene
14. README still contains merge conflict markers.
15. 2,671 files under `server/node_modules` are tracked.
16. Dead files: three `VoiceAgent` copies, root `fix_*`, `repair_*`, `restore_*`, `apply_email_patches.js`, `debug_instructions.txt`, and `server/fix_*.js`.
17. The client has `DEBUG:` messages shown to the user in the weather flow.
