# vaiu web

React + TypeScript (Vite). Talks only to `/api/*`. The screens and the API are described in `../context/stage1-contract.md`.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api to 127.0.0.1:4000 (set VAIU_API_PORT to change)
npm run mock       # the contract's API with 12 restaurants, no backend needed (same port; VAIU_MOCK_DELAY=0 for no delay)
npm test && npm run build
```

| Address | Screen |
|---|---|
| `/` | Cities |
| `/:city?date&time&guests&cuisine` | Restaurants |
| `/:city/:slug?date&time&guests` | Restaurant |
| `/:city/:slug/book` | The booking page: speak, and the form fills itself (`/confirm` redirects here) |
| `/booking/:id`, `/booking` | Ticket, find a booking |

The choices live in the address, the name, email and session in `sessionStorage`.

The booking page (`context/voice-form.md`) is `src/screens/Book.tsx`. The hands-free loop (listen, think, speak the next question, listen again; two silences, a tap, Escape, typing or leaving stop it) is `src/handsfree.ts`, with no React in it. `src/booking.ts` keeps the five details in step with the server (it sends only what the server lacks, one request at a time, and never lets an older answer overwrite a field that was edited since), and `src/draft.ts` holds its pure rules. Fake speech for tests is `voiceRig` in `tests/helpers.tsx`. The assistant (chat and voice, `src/Assistant.tsx`) shares the session
with the screens through `src/flow.tsx`: what is tapped is sent to the session before the next message, and what is said moves the screens.
There is no router library: `src/router.tsx` is the History API with a scroll position per history entry.

`mock/api.mjs` is the whole mock (`createApi()`); `mock/server.mjs` only puts it on HTTP, and the tests call it through a stubbed `fetch`.
In the mock's chat, "fail" gives a 500, "next friday" offers two dates, and a sentence with "maybe" marks what it fills in as `unverified` (the booking form shows "Check this" on those fields).
`GET /api/health` answers cloud mode; `createApi({ mode: { requested: "local", active: "rules", fallback_reason: "..." } })` or `api.setMode(false)` (404, like an older server) shows the footer's other cases.
Dates are computed in Asia/Kolkata.

Speech input is behind the `SpeechInput` interface in `src/speech.ts`; the browser version uses Web Speech, which in Chrome sends audio to Google.
