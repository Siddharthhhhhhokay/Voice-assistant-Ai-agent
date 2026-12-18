import { useEffect, useRef, useState, type FormEvent } from "react";
import { cityName, formatDate, formatTime } from "./format";
import { useFlow } from "./flow";
import { STRINGS } from "./i18n";
import { Arrow, Bars, Close, Mic, Sound, Stop } from "./icons";
import type { SpeechErrorKind, SpeechInput, SpeechOutput } from "./speech";
import { useT } from "./ui";

const load = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const store = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };

/**
 * The chat, with voice, beside the screens. It shares the session and the booking with the tap screens:
 * what is said changes the screens (in flow.tsx) and what is tapped is sent before the next message.
 */
export function Assistant({ input: ear, output: mouth, open, onClose }: { input: SpeechInput; output: SpeechOutput; open: boolean; onClose(): void }) {
  const t = useT();
  const { lang, messages, busy, failure, say, choose, restart } = useFlow();
  const [draft, setDraft] = useState("");
  const [phase, setPhase] = useState<"idle" | "listening" | "speaking">("idle");
  const [micError, setMicError] = useState<SpeechErrorKind | null>(null);
  const [muted, setMuted] = useState(() => load("vaiu-muted") === "1");
  const mutedRef = useRef(muted);
  mutedRef.current = muted;
  const scroller = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const spoken = useRef(messages.at(-1)?.id ?? 0);
  const started = messages.length > 0;
  const lastMessage = messages.at(-1);
  const state = busy ? "thinking" : phase;

  useEffect(() => store("vaiu-muted", muted ? "1" : "0"), [muted]);
  useEffect(() => { const el = scroller.current; if (el && messages.length) el.scrollTop = el.scrollHeight; }, [messages, busy, failure]);
  useEffect(() => () => { ear.abort(); mouth.stop(); }, [ear, mouth]);
  useEffect(() => { if (open) field.current?.focus(); }, [open]);

  // a new answer is read aloud
  useEffect(() => {
    if (!lastMessage || lastMessage.id === spoken.current) return;
    spoken.current = lastMessage.id;
    if (lastMessage.from !== "agent" || mutedRef.current || !mouth.supported) return;
    setPhase("speaking");
    mouth.speak(lastMessage.text, lastMessage.lang, () => setPhase((p) => (p === "speaking" ? "idle" : p)));
  }, [lastMessage, mouth]);
  useEffect(() => { if (messages.length === 0) { mouth.stop(); setPhase("idle"); setMicError(null); setDraft(""); } }, [messages.length, mouth]);

  const send = (raw: string) => {
    if (!raw.trim() || busy) return;
    mouth.stop();
    setMicError(null);
    setDraft("");
    say(raw);
  };
  const listen = () => {
    if (phase === "listening") return ear.stop();
    if (busy) return;
    mouth.stop();
    setMicError(null);
    setDraft("");
    setPhase("listening");
    ear.start(lang, {
      onInterim: setDraft,
      onFinal: send,
      onError: (k) => { setDraft(""); setMicError(k); },
      onEnd: () => setPhase((p) => (p === "listening" ? "idle" : p)),
    });
  };

  const reply = lastMessage?.from === "agent" && !busy && !failure ? lastMessage.reply : undefined;
  const choices = reply ? [
    ...(reply.restaurants ?? []).map((r) => ({ key: "r" + r.id, label: `${r.name}, ${r.area}`, run: () => choose({ restaurant_id: r.id }, r.name) })),
    ...reply.date_options.map((d) => ({ key: "d" + d, label: formatDate(d, lang), run: () => choose({ date: d }, formatDate(d, lang)) })),
    ...reply.alternatives.map((x) => ({ key: "t" + x, label: formatTime(x, lang), run: () => choose({ time: x }, formatTime(x, lang)) })),
  ] : [];
  const pending = reply?.stage === "awaiting_confirm" && reply.proposal ? reply.proposal : null;
  const status = state === "idle" ? "" : t.status[state];
  const toggleMute = () => { setMuted(!muted); if (!muted) { mouth.stop(); setPhase((p) => (p === "speaking" ? "idle" : p)); } };

  return (
    <aside className="assistant" data-open={open || undefined} aria-label={t.assistant} aria-hidden={open ? undefined : true} inert={!open}
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        if (phase === "listening") { ear.abort(); setDraft(""); }
        else if (phase === "speaking") { mouth.stop(); setPhase("idle"); }
        else onClose();
      }}>
      <header className="assistant-head">
        <h2>{t.assistant}</h2>
        <div className="tools">
          {mouth.supported && (
            <button type="button" className="icon" aria-label={muted ? t.unmute : t.mute} title={muted ? t.unmute : t.mute} onClick={toggleMute}><Sound off={muted} /></button>
          )}
          {started && <button type="button" className="quiet" onClick={restart}>{t.newBooking}</button>}
          <button type="button" className="icon" aria-label={t.closeAssistant} onClick={onClose}><Close /></button>
        </div>
      </header>

      <div className="chat" ref={scroller}>
        {!started && (
          <section className="welcome">
            <h3>{t.greeting}</h3>
            <p className="intro">{t.intro}</p>
            <p className="label" id="examples">{t.examplesLabel}</p>
            <ul aria-labelledby="examples">
              {t.examples.map((x) => <li key={x}><button type="button" onClick={() => send(x)}>{x}</button></li>)}
            </ul>
          </section>
        )}
        <div className="log" role="log" aria-live="polite" aria-label="vaiu">
          {messages.map((m) => (
            <p key={m.id} className={`msg ${m.from}`} lang={STRINGS[m.lang].htmlLang}>
              <span className="sr">{m.from === "user" ? t.you : t.agent}: </span>{m.text}
            </p>
          ))}
        </div>
        {choices.length > 0 && (
          <div className="chips">
            {choices.map((c) => <button key={c.key} type="button" onClick={c.run}>{c.label}</button>)}
          </div>
        )}
        {pending && (
          <div className="pending">
            <p>{pending.restaurant}, {cityName(pending.city, lang)}<br />{formatDate(pending.date, lang)}, {formatTime(pending.time, lang)}, {t.guestsN(pending.party_size)}</p>
            <button type="button" className="button primary" onClick={() => send(t.confirmText)}>{t.confirmBooking}</button>
            <p className="note">{t.nothingYet}</p>
          </div>
        )}
        {failure && (
          <div className="failure" role="alert">
            <p>{t.err[failure.kind]}</p>
            <button type="button" className="secondary" onClick={failure.run}>{t.retry}</button>
          </div>
        )}
      </div>

      <div className="composer">
        <p className="status" role="status">{status || (micError ? t.err[micError] : !ear.supported ? t.unsupported : "")}</p>
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(draft); }}>
          {ear.supported && (
            <button type="button" className="mic" data-phase={state} disabled={busy} aria-label={t.mic[state]} onClick={listen}>
              {phase === "listening" ? <Stop /> : phase === "speaking" ? <Bars /> : <Mic />}
            </button>
          )}
          <div className="input">
            <input ref={field} name="message" value={draft} readOnly={phase === "listening"} aria-label={t.placeholder} enterKeyHint="send" autoComplete="off"
              placeholder={phase === "listening" ? `${t.status.listening}…` : t.placeholder}
              onChange={(e) => { setDraft(e.target.value); if (phase === "speaking") { mouth.stop(); setPhase("idle"); } }} />
            <button type="submit" className="send" aria-label={t.send} disabled={!draft.trim() || busy || phase === "listening"}><Arrow /></button>
          </div>
        </form>
      </div>
    </aside>
  );
}
