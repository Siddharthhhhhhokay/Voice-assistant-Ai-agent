# vaiu web

React + TypeScript (Vite). Talks only to `/api/*`.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api to 127.0.0.1:4000 (set VAIU_API_PORT to change)
npm run mock       # scripted stand-in API on the same port, for UI work without the backend
npm test && npm run build
```

Speech input is behind the `SpeechInput` interface in `src/speech.ts`; the browser version uses Web Speech, which in Chrome sends audio to Google.
