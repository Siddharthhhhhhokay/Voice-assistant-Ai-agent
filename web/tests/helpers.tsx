import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, vi } from "vitest";
import App from "../src/App";
import { clearCache } from "../src/data";
import type { ChatReply, Slots } from "../src/api";
import type { SpeechHandlers, SpeechInput, SpeechOutput } from "../src/speech";
import { RESTAURANTS, createApi } from "../mock/api.mjs";

/** 18 December 2026, 10:00 in India. Dates are computed in Asia/Kolkata, whatever the machine's zone. */
export const NOW = new Date("2026-12-18T10:00:00+05:30");
export const TODAY = "2026-12-18";
export const TOMORROW = "2026-12-19";

export const NONE: Slots = { city: null, cuisine: null, date: null, time: null, party_size: null, customer_name: null, email: null, restaurant_id: null };
export const reply = (o: Partial<ChatReply>): ChatReply => ({
  reply: "ok", stage: "collecting", asking: null, lang: "en", slots: NONE, restaurant: null, restaurants: [], proposal: null, alternatives: [], date_options: [],
  booking: null, cancelled_booking_id: null, ...o });

export type Call = { url: string; method: string; body: any };
type Scripted = ChatReply | "down" | 500;

/** The mock API behind a stubbed `fetch`. `chat` replies can be scripted first; `fail` makes a matching request fail once. */
export function backend() {
  clearCache();
  const api = createApi();
  const calls: Call[] = [];
  const chat: Scripted[] = [];
  const said: Scripted[] = []; // answers to what was said (a request with text), so that the `set` requests around it still reach the mock
  const fail: { match: RegExp; result: "down" | 500 }[] = [];
  const gate: { hold: Promise<void> | null; all?: boolean } = { hold: null }; // while set, answers to what was said (or to every chat request, with `all`) wait for it
  const lose: string[] = []; // chat texts whose answer is lost on the way back after the server has done the work
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    const bad = fail.findIndex((f) => f.match.test(url));
    if (url === "/api/agent/chat" && (body.text || gate.all) && gate.hold) await gate.hold;
    const scripted = url === "/api/agent/chat" ? (body.text ? said.shift() ?? chat.shift() : chat.shift()) : undefined;
    const result = bad >= 0 ? fail.splice(bad, 1)[0]!.result : scripted;
    if (result === "down") throw new TypeError("Failed to fetch");
    if (result === 500) return new Response("{}", { status: 500 });
    if (result) return new Response(JSON.stringify(result), { status: 200 });
    const out = api.handle(method, url, body);
    const lost = url === "/api/agent/chat" ? lose.indexOf(body.text) : -1;
    if (lost >= 0) { lose.splice(lost, 1); throw new TypeError("Failed to fetch"); }
    return new Response(JSON.stringify(out.body), { status: out.status });
  }));
  return { api, calls, chat, said, gate, fail, lose, chatCalls: () => calls.filter((c) => c.url === "/api/agent/chat") };
}

export function fakeSpeech() {
  let h: SpeechHandlers | null = null;
  const input: SpeechInput = { supported: true, start: vi.fn((_l, x) => { h = x; }), stop: vi.fn(), abort: vi.fn() };
  const output: SpeechOutput = { supported: true, speak: vi.fn(), stop: vi.fn() };
  return { input, output, fire: (f: (h: SpeechHandlers) => void) => act(() => f(h!)) };
}

/**
 * Speech for the booking page: what is heard comes from the test, and speech ends when the test says so (or at once with `auto`).
 * `overlaps` counts listenings that began while something was still being said: it must stay 0.
 */
export function voiceRig(opts: { auto?: boolean; supported?: boolean } = {}) {
  let h: SpeechHandlers | null = null;
  let finish: (() => void) | null = null;
  const log = { starts: 0, overlaps: 0, spoken: [] as { text: string; lang: string }[], langs: [] as string[] };
  const input: SpeechInput = {
    supported: opts.supported ?? true,
    start: vi.fn((lang, x) => { h = x; log.starts++; log.langs.push(lang); if (finish) log.overlaps++; }),
    stop: vi.fn(),
    abort: vi.fn(() => { const x = h; h = null; x?.onEnd(); }),
  };
  const output: SpeechOutput = {
    supported: true,
    speak: vi.fn((text: string, lang: string, done: () => void) => {
      log.spoken.push({ text, lang });
      if (opts.auto) setTimeout(done, 0); else finish = done;
    }),
    stop: vi.fn(() => { finish = null; }),
  };
  // the page works on its own after each step (an answer arrives, speech ends): the act() stays open until it has settled
  const step = (f: () => void) => act(async () => { f(); await new Promise((r) => setTimeout(r, 40)); });
  return {
    input, output, log, step,
    heard: (text: string) => step(() => { const x = h!; h = null; x.onInterim(text); x.onFinal(text); x.onEnd(); }),
    interim: (text: string) => step(() => h!.onInterim(text)),
    silence: () => step(() => { const x = h!; h = null; x.onError("no-speech"); x.onEnd(); }),
    fail: (kind: Parameters<SpeechHandlers["onError"]>[0]) => step(() => { const x = h!; h = null; x.onError(kind); x.onEnd(); }),
    endSpeech: () => step(() => { const f = finish; finish = null; f?.(); }),
    isSpeaking: () => finish != null,
    isListening: () => h != null,
    listening: () => waitFor(() => expect(h).not.toBeNull()),
    spoke: (n: number) => waitFor(() => expect(log.spoken.length).toBeGreaterThanOrEqual(n)),
  };
}

export const restaurant = (slug: string) => RESTAURANTS.find((r: any) => r.slug === slug);

/** Opens the app at an address, as a shared link or a refresh would. */
export function open(path: string, speech = fakeSpeech()) {
  window.history.replaceState(null, "", path);
  const u = userEvent.setup();
  const view = render(<App input={speech.input} output={speech.output} />);
  return { u, speech, ...view };
}

export const heading = (name: string | RegExp) => screen.findByRole("heading", { level: 1, name });
export const here = () => window.location.pathname + window.location.search;
export const waitPath = (p: string | RegExp) => waitFor(() => (typeof p === "string" ? expect(here()).toBe(p) : expect(here()).toMatch(p)));

export async function openAssistant(u: ReturnType<typeof userEvent.setup>) {
  await u.click(screen.getByRole("button", { name: /^(Assistant|सहायक)$/ }));
  return screen.getByRole("complementary");
}
