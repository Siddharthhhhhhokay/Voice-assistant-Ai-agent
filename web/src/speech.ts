import type { Lang } from "./api";

export type SpeechErrorKind = "permission" | "no-speech" | "no-mic" | "speech-network";
export type SpeechHandlers = {
  onInterim(text: string): void;
  onFinal(text: string): void;
  onError(kind: SpeechErrorKind): void;
  /** Always the last call, after a final text, an error or an abort. */
  onEnd(): void;
};
/** Anything that turns speech into text. The browser version is below; a Whisper version can replace it. */
export interface SpeechInput {
  readonly supported: boolean;
  start(lang: Lang, handlers: SpeechHandlers): void;
  /** Finish and deliver what was heard. */
  stop(): void;
  /** Drop what was heard. */
  abort(): void;
}

type Recognition = {
  lang: string; interimResults: boolean; continuous: boolean; maxAlternatives: number;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void; stop(): void; abort(): void;
};
type SpeechWindow = { SpeechRecognition?: new () => Recognition; webkitSpeechRecognition?: new () => Recognition };

const ERRORS: Record<string, SpeechErrorKind> = {
  "not-allowed": "permission", "service-not-allowed": "permission", "no-speech": "no-speech",
  "audio-capture": "no-mic", network: "speech-network",
};

export function browserSpeechInput(): SpeechInput {
  const w = window as unknown as SpeechWindow;
  const Ctor = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  let current: Recognition | null = null;
  let dropped = false;
  return {
    supported: Boolean(Ctor),
    start(lang, h) {
      if (!Ctor || current) return;
      const rec = new Ctor();
      current = rec;
      dropped = false;
      let heard = "";
      let failed = false;
      rec.lang = lang === "en" ? "en-IN" : "hi-IN";
      rec.interimResults = true;
      rec.continuous = false;
      rec.maxAlternatives = 1;
      rec.onresult = (e) => {
        heard = Array.from(e.results, (r) => r[0]?.transcript ?? "").join(" ").replace(/\s+/g, " ").trim();
        h.onInterim(heard);
      };
      rec.onerror = (e) => {
        if (e.error === "aborted") return;
        failed = true;
        h.onError(ERRORS[e.error] ?? "speech-network");
      };
      rec.onend = () => {
        current = null;
        if (!dropped && !failed) {
          if (heard) h.onFinal(heard);
          else h.onError("no-speech");
        }
        h.onEnd();
      };
      try {
        rec.start();
      } catch {
        current = null;
        h.onError("speech-network");
        h.onEnd();
      }
    },
    stop() { current?.stop(); },
    abort() { dropped = true; current?.abort(); },
  };
}

export interface SpeechOutput {
  readonly supported: boolean;
  speak(text: string, lang: Lang, onEnd: () => void): void;
  stop(): void;
}

export function browserSpeechOutput(): SpeechOutput {
  const synth = "speechSynthesis" in window ? window.speechSynthesis : null;
  return {
    supported: Boolean(synth),
    speak(text, lang, onEnd) {
      if (!synth) return onEnd();
      synth.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = lang === "hi" ? "hi-IN" : "en-IN";
      u.onend = u.onerror = onEnd;
      synth.speak(u);
    },
    stop() { synth?.cancel(); },
  };
}
