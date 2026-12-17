// The hands-free loop alone: fake speech in, fake speech out, no page.
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Lang } from "../src/api";
import { HandsFree, type HandsFreeState, type StopReason, type Turn } from "../src/handsfree";
import type { SpeechErrorKind, SpeechHandlers, SpeechInput, SpeechOutput } from "../src/speech";

const tick = async () => { for (let i = 0; i < 6; i++) await Promise.resolve(); };

/** Speech that only moves when the test says so. `overlaps` counts how often listening began while something was being said. */
function rig(opts: { muted?: boolean; outputSupported?: boolean; answer?: (text: string) => Promise<Turn> | Turn; silences?: number } = {}) {
  let h: SpeechHandlers | null = null;
  let finishSpeaking: (() => void) | null = null;
  const log = { states: [] as HandsFreeState[], heard: [] as string[], stops: [] as [StopReason, SpeechErrorKind?][], spoken: [] as { text: string; lang: Lang }[], overlaps: 0, starts: 0 };
  const input: SpeechInput = {
    supported: true,
    start: vi.fn((_l: Lang, x: SpeechHandlers) => { h = x; log.starts++; if (finishSpeaking) log.overlaps++; }),
    stop: vi.fn(),
    abort: vi.fn(() => { const x = h; h = null; x?.onEnd(); }),
  };
  const output: SpeechOutput = {
    supported: opts.outputSupported ?? true,
    speak: vi.fn((text: string, lang: Lang, done: () => void) => { log.spoken.push({ text, lang }); finishSpeaking = done; }),
    stop: vi.fn(() => { finishSpeaking = null; }),
  };
  const state = { muted: opts.muted ?? false, lang: "en" as Lang };
  const hf = new HandsFree({
    input, output, lang: () => state.lang, muted: () => state.muted, silences: opts.silences,
    send: async (text) => (opts.answer ? opts.answer(text) : { say: `ok ${text}` }),
    onHeard: (t, final) => { if (final) log.heard.push(t); },
    onState: (s) => log.states.push(s),
    onStop: (r, e) => log.stops.push([r, e]),
  });
  const act = async (f: () => unknown) => { f(); await tick(); };
  return {
    hf, input, output, log, state, flush: tick,
    say: (t: string) => act(() => { h!.onInterim(t); h!.onFinal(t); h!.onEnd(); }),
    silence: () => act(() => { h!.onError("no-speech"); h!.onEnd(); }),
    endQuietly: () => act(() => h!.onEnd()),
    fail: (k: SpeechErrorKind) => act(() => { h!.onError(k); h!.onEnd(); }),
    endSpeech: () => act(() => { const f = finishSpeaking; finishSpeaking = null; f?.(); }),
    speaking: () => finishSpeaking != null,
  };
}

beforeEach(() => { vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] }); });
afterEach(() => vi.useRealTimers());

test("one tap starts it: listen, think, say the next question, then listen again by itself", async () => {
  const r = rig({ answer: (t) => ({ say: `Got ${t}. What name?` }) });
  r.hf.start();
  expect(r.log.states).toEqual(["listening"]);
  await r.say("Saturday at eight");
  expect(r.log.states).toEqual(["listening", "thinking", "speaking"]);
  expect(r.log.spoken).toEqual([{ text: "Got Saturday at eight. What name?", lang: "en" }]);
  expect(r.log.starts).toBe(1); // not listening yet: it is talking
  await r.endSpeech();
  expect(r.log.states.at(-1)).toBe("listening");
  expect(r.log.starts).toBe(2);
  await r.say("Asha Rao");
  await r.endSpeech();
  expect(r.log.starts).toBe(3);
  expect(r.log.overlaps).toBe(0);
});

test("it never listens while it speaks, even when the recognition ends or fails during the speech", async () => {
  const r = rig();
  r.hf.start();
  await r.say("hello");
  expect(r.speaking()).toBe(true);
  expect(r.input.start).toHaveBeenCalledTimes(1);
  await r.endSpeech();
  expect(r.log.overlaps).toBe(0);
  await r.say("again");
  await r.endSpeech();
  expect(r.log.overlaps).toBe(0);
});

test("muted: it skips speaking and listens straight away", async () => {
  const r = rig({ muted: true });
  r.hf.start();
  await r.say("table for two");
  expect(r.output.speak).not.toHaveBeenCalled();
  expect(r.log.states).toEqual(["listening", "thinking", "listening"]);
  expect(r.log.starts).toBe(2);
});

test("a browser that cannot speak behaves like muted, and nothing to say means listening again", async () => {
  const a = rig({ outputSupported: false });
  a.hf.start();
  await a.say("hi");
  expect(a.log.starts).toBe(2);
  const b = rig({ answer: () => ({ say: null }) });
  b.hf.start();
  await b.say("hi");
  expect(b.log.starts).toBe(2);
  expect(b.output.speak).not.toHaveBeenCalled();
});

test("two silences in a row stop it; a heard sentence in between starts the count again", async () => {
  const r = rig({ muted: true });
  r.hf.start();
  await r.silence();
  expect(r.hf.active).toBe(true);
  expect(r.log.starts).toBe(2);
  await r.say("four of us"); // resets
  await r.silence();
  expect(r.hf.active).toBe(true);
  await r.silence();
  expect(r.hf.active).toBe(false);
  expect(r.log.stops).toEqual([["silence", undefined]]);
  expect(r.log.states.at(-1)).toBe("idle");
});

test("a recognition that ends with no words and no error also counts as a silence", async () => {
  const r = rig({ muted: true });
  r.hf.start();
  await r.endQuietly();
  expect(r.hf.active).toBe(true);
  await r.endQuietly();
  expect(r.log.stops).toEqual([["silence", undefined]]);
});

test("a tap, Escape or typing stops everything: no listening, no speech, no late answer", async () => {
  for (const reason of ["tap", "escape", "typing"] as const) {
    const r = rig();
    r.hf.start();
    await r.say("hello");
    expect(r.speaking()).toBe(true);
    r.hf.stop(reason);
    expect(r.output.stop).toHaveBeenCalled();
    expect(r.log.states.at(-1)).toBe("idle");
    await r.endSpeech(); // a late end of the speech does not wake it up
    expect(r.log.starts).toBe(1);
    expect(r.log.stops.at(-1)![0]).toBe(reason);
  }
  const r = rig();
  r.hf.toggle();
  expect(r.hf.current).toBe("listening");
  r.hf.toggle();
  expect(r.hf.current).toBe("idle");
});

test("stopping while it thinks drops the answer: nothing is said or listened to afterwards", async () => {
  let release!: (t: Turn) => void;
  const r = rig({ answer: () => new Promise<Turn>((res) => { release = res; }) });
  r.hf.start();
  await r.say("hello");
  expect(r.hf.current).toBe("thinking");
  r.hf.stop("tap");
  release({ say: "too late" });
  await r.flush();
  expect(r.output.speak).not.toHaveBeenCalled();
  expect(r.log.starts).toBe(1);
  expect(r.hf.current).toBe("idle");
});

test("`done` (the booking was made) ends the loop and says nothing more", async () => {
  const r = rig({ answer: () => ({ say: "Booked.", done: true }) });
  r.hf.start();
  await r.say("yes");
  expect(r.hf.current).toBe("idle");
  expect(r.output.speak).not.toHaveBeenCalled();
  expect(r.log.stops).toEqual([["done", undefined]]);
});

test("a microphone that is refused or missing stops it with the reason, and does not try again", async () => {
  for (const kind of ["permission", "no-mic", "speech-network"] as const) {
    const r = rig();
    r.hf.start();
    await r.fail(kind);
    expect(r.hf.current).toBe("idle");
    expect(r.log.stops).toEqual([["error", kind]]);
    expect(r.log.starts).toBe(1);
  }
  const none = rig();
  (none.input as { supported: boolean }).supported = false;
  none.hf.start();
  expect(none.log.stops).toEqual([["error", "no-mic"]]);
});

test("an answer that fails ends the loop instead of hanging", async () => {
  const r = rig({ answer: () => Promise.reject(new Error("down")) });
  r.hf.start();
  await r.say("hello");
  expect(r.hf.current).toBe("idle");
  expect(r.log.stops.at(-1)![0]).toBe("done");
});

test("a tap on a choice while it listens or speaks answers for the person, and it carries on from there", async () => {
  const r = rig();
  r.hf.start();
  expect(r.hf.feed(async () => ({ say: "Friday 25 December. What time?" }))).toBe(true);
  await r.flush();
  expect(r.log.states).toEqual(["listening", "thinking", "speaking"]);
  expect(r.input.abort).toHaveBeenCalled();
  expect(r.log.spoken.at(-1)!.text).toBe("Friday 25 December. What time?");
  // while it speaks
  expect(r.hf.feed(async () => ({ say: "Eight pm. And the name?" }))).toBe(true);
  await r.flush();
  expect(r.output.stop).toHaveBeenCalled();
  expect(r.log.spoken.at(-1)!.text).toBe("Eight pm. And the name?");
  await r.endSpeech();
  expect(r.log.overlaps).toBe(0);
  expect(r.hf.current).toBe("listening");
});

test("two answers on their way: only the newest one is spoken", async () => {
  const waits: ((t: Turn) => void)[] = [];
  const r = rig({ answer: () => new Promise<Turn>((res) => waits.push(res)) });
  r.hf.start();
  await r.say("first");
  r.hf.feed(() => new Promise<Turn>((res) => waits.push(res)));
  waits[0]!({ say: "old question" });
  await r.flush();
  expect(r.output.speak).not.toHaveBeenCalled(); // still waiting for the second
  waits[1]!({ say: "new question" });
  await r.flush();
  expect(r.log.spoken.map((s) => s.text)).toEqual(["new question"]);
});

test("feed does nothing when the loop is not running", () => {
  const r = rig();
  expect(r.hf.feed(async () => ({ say: "x" }))).toBe(false);
});

test("speech that never reports its end does not hang the loop", async () => {
  const r = rig();
  r.hf.start();
  await r.say("hello");
  expect(r.speaking()).toBe(true);
  await act2(() => vi.advanceTimersByTime(4000 + "ok hello".length * 120 + 10));
  expect(r.output.stop).toHaveBeenCalled();
  expect(r.hf.current).toBe("listening");
  expect(r.log.starts).toBe(2);
});

test("it listens in the language of the page and speaks in the language of the answer", async () => {
  const r = rig({ answer: () => ({ say: "आपका नाम?", lang: "hi" }) });
  r.state.lang = "hinglish";
  r.hf.start();
  expect((r.input.start as ReturnType<typeof vi.fn>).mock.calls[0]![0]).toBe("hinglish");
  await r.say("kal");
  expect(r.log.spoken[0]).toEqual({ text: "आपका नाम?", lang: "hi" });
});

const act2 = async (f: () => unknown) => { f(); await tick(); };
