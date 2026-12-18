import type { Lang } from "./api";
import type { SpeechErrorKind, SpeechInput, SpeechOutput } from "./speech";

/**
 * The hands-free loop of the booking page: listen, think, speak the next question, listen again, without a tap in between.
 * It knows nothing about bookings or React. The page gives it `send`, which turns what was heard into what to say next.
 *
 * It starts only with `start()` (the person taps the mic) and ends with `stop()`: a tap, Escape, typing, leaving the page,
 * the booking, two silences in a row or a microphone that does not work. It never listens while it is speaking.
 */
export type HandsFreeState = "idle" | "listening" | "thinking" | "speaking";
export type StopReason = "tap" | "escape" | "typing" | "leave" | "done" | "silence" | "error";

/** What to do after an answer: `say` is spoken (when not muted) before listening again; `done` ends the loop instead. */
export type Turn = { say: string | null; lang?: Lang; done?: boolean };

export type HandsFreeOptions = {
  input: SpeechInput;
  output: SpeechOutput;
  /** The language to listen for. */
  lang(): Lang;
  muted(): boolean;
  /** What was heard, answered: the page puts it in the form and says what to say next. */
  send(text: string): Promise<Turn>;
  /** Words heard so far; `final` once the person has stopped talking. */
  onHeard(text: string, final: boolean): void;
  onState(state: HandsFreeState): void;
  onStop?(reason: StopReason, error?: SpeechErrorKind): void;
  /** How many silences in a row end the loop. */
  silences?: number;
  /** Speech synthesis sometimes never reports the end (no voices installed): after this long, listening goes on. */
  speakTimeout?(text: string): number;
};

export class HandsFree {
  private state: HandsFreeState = "idle";
  private gen = 0; // changes on every stop: anything started before it is ignored
  private heard = 0; // identifies one listening
  private spoken = 0; // identifies one speaking
  private quiet = 0; // silences in a row
  private pending = 0; // answers being worked out
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(private o: HandsFreeOptions) {}

  get current() { return this.state; }
  get active() { return this.state !== "idle"; }

  /** The mic button: starts the loop, or stops it when it is running. */
  toggle() { if (this.active) this.stop("tap"); else this.start(); }

  start() {
    if (this.active) return;
    this.gen++;
    this.quiet = 0;
    this.listen();
  }

  stop(reason: StopReason = "tap", error?: SpeechErrorKind) {
    if (!this.active) return;
    this.gen++; this.heard++; this.spoken++; this.pending = 0;
    clearTimeout(this.timer);
    this.o.input.abort();
    this.o.output.stop();
    this.set("idle");
    this.o.onStop?.(reason, error);
  }

  /**
   * An answer that did not come by voice (a tap on a choice) while the loop runs. What was being heard or said is dropped.
   * Returns false when the loop is not running: the caller then does the work itself, in silence.
   */
  feed(task: () => Promise<Turn>): boolean {
    if (!this.active) return false;
    this.interrupt();
    void this.run(task);
    return true;
  }

  private set(s: HandsFreeState) {
    if (s === this.state) return;
    this.state = s;
    this.o.onState(s);
  }

  private interrupt() {
    this.heard++; this.spoken++;
    clearTimeout(this.timer);
    this.o.input.abort();
    this.o.output.stop();
  }

  private listen() {
    const { input } = this.o;
    this.set("listening");
    if (!input.supported) return this.stop("error", "no-mic");
    const id = ++this.heard;
    const gen = this.gen;
    const live = () => id === this.heard && gen === this.gen;
    let got = false;
    let failure: SpeechErrorKind | null = null;
    input.start(this.o.lang(), {
      onInterim: (text) => { if (live()) this.o.onHeard(text, false); },
      onFinal: (text) => {
        if (!live() || got) return;
        const said = text.trim();
        if (!said) return; // counted as a silence when the recognition ends
        got = true;
        this.quiet = 0;
        this.o.onHeard(said, true);
        void this.run(() => this.o.send(said));
      },
      onError: (kind) => { if (live()) failure = kind; },
      onEnd: () => {
        if (!live() || got) return;
        if (failure && failure !== "no-speech") return this.stop("error", failure);
        if (++this.quiet >= (this.o.silences ?? 2)) return this.stop("silence");
        this.listen();
      },
    });
  }

  private async run(task: () => Promise<Turn>) {
    const gen = this.gen;
    this.pending++;
    this.set("thinking");
    let turn: Turn;
    try { turn = await task(); } catch { turn = { say: null, done: true }; }
    if (gen !== this.gen) return;
    this.pending--;
    if (this.pending > 0) return; // a newer answer is still on its way: it decides
    if (turn.done) return this.stop("done");
    this.after(turn);
  }

  private after(turn: Turn) {
    const text = turn.say?.trim();
    if (!text || this.o.muted() || !this.o.output.supported) return this.listen();
    const id = ++this.spoken;
    const gen = this.gen;
    let over = false;
    const end = () => {
      if (over || id !== this.spoken || gen !== this.gen) return;
      over = true;
      clearTimeout(this.timer);
      this.listen();
    };
    this.set("speaking");
    this.timer = setTimeout(() => { if (!over && id === this.spoken && gen === this.gen) { this.o.output.stop(); end(); } }, (this.o.speakTimeout ?? defaultTimeout)(text));
    this.o.output.speak(text, turn.lang ?? this.o.lang(), end);
  }
}

const defaultTimeout = (text: string) => 4000 + text.length * 120;
