import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { ApiError, sendChat, type ChatReply, type ChatRequest, type Lang, type Proposal, type SlotKey, type Slots } from "./api";
import { BookingCard, slotText } from "./BookingCard";
import { cityName, formatDate, formatTime, friendly } from "./format";
import { STRINGS } from "./i18n";
import { Arrow, Bars, Chevron, Mic, Sound, Stop } from "./icons";
import { browserSpeechInput, browserSpeechOutput, type SpeechErrorKind, type SpeechInput, type SpeechOutput } from "./speech";
import { Ticket, type Booked } from "./Ticket";

type Message = { id: number; from: "user" | "agent"; text: string; lang: Lang };
type Failure = { kind: "network" | "server"; body: ChatRequest };

const EMPTY: Slots = { city: null, cuisine: null, date: null, time: null, party_size: null, customer_name: null, email: null };
const LANGS: { id: Lang; label: string; name: string }[] = [
  { id: "en", label: "EN", name: "English" }, { id: "hi", label: "हिं", name: "हिंदी" }, { id: "hinglish", label: "Hinglish", name: "Hinglish" },
];
const newSession = () => "web-" + (crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36));
const requestId = () => "req-" + (crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36)); // kept on retry
const load = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const store = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } };
const hasAny = (s: Slots) => Object.values(s).some((v) => v != null);

const NARROW = "(max-width: 899px)";
function useNarrow() {
  const [narrow, setNarrow] = useState(() => window.matchMedia?.(NARROW).matches ?? false);
  useEffect(() => {
    const q = window.matchMedia?.(NARROW);
    const on = () => setNarrow(q.matches);
    q?.addEventListener("change", on);
    return () => q?.removeEventListener("change", on);
  }, []);
  return narrow;
}

export default function App({ input, output }: { input?: SpeechInput; output?: SpeechOutput }) {
  const ear = useMemo(() => input ?? browserSpeechInput(), [input]);
  const mouth = useMemo(() => output ?? browserSpeechOutput(), [output]);

  const [lang, setLang] = useState<Lang>(() => {
    const l = load("vaiu-lang");
    return l === "hi" || l === "hinglish" ? l : "en";
  });
  const [muted, setMuted] = useState(() => load("vaiu-muted") === "1");
  const [session, setSession] = useState(newSession);
  const [messages, setMessages] = useState<Message[]>([]);
  const [last, setLast] = useState<ChatReply | null>(null);
  const [booked, setBooked] = useState<Booked | null>(null);
  const [draft, setDraft] = useState("");
  const [phase, setPhase] = useState<"idle" | "listening" | "thinking" | "speaking">("idle");
  const [failure, setFailure] = useState<Failure | null>(null);
  const [micError, setMicError] = useState<SpeechErrorKind | null>(null);
  const [sheet, setSheet] = useState(false);

  const narrow = useNarrow();
  const modal = sheet && narrow; // on a wide screen the card is simply a column

  const t = STRINGS[lang];
  const nextId = useRef(1);
  const proposal = useRef<Proposal | null>(null);
  const live = useRef(session); // replies for a session the user has left are ignored
  const mutedRef = useRef(muted);
  mutedRef.current = muted;
  const scroller = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);

  const slots = last?.slots ?? EMPTY;
  const busy = phase === "thinking";
  const ready = last?.stage === "awaiting_confirm" && !failure;
  const showTicket = booked && (!hasAny(slots) || last?.stage === "cancelling" || last?.stage === "done");
  const started = messages.length > 0;

  useEffect(() => { document.documentElement.lang = t.htmlLang; store("vaiu-lang", lang); }, [lang, t]);
  useEffect(() => store("vaiu-muted", muted ? "1" : "0"), [muted]);
  useEffect(() => { const el = scroller.current; if (el && messages.length) el.scrollTop = el.scrollHeight; }, [messages, phase, failure, last]);
  useEffect(() => { if (modal) panel.current?.focus(); }, [modal]);
  useEffect(() => () => { ear.abort(); mouth.stop(); }, [ear, mouth]);

  const add = (from: Message["from"], text: string, l: Lang) =>
    setMessages((m) => [...m, { id: nextId.current++, from, text, lang: l }]);

  const post = useCallback(async (body: ChatRequest) => {
    setFailure(null);
    setMicError(null);
    mouth.stop();
    setPhase("thinking");
    try {
      const r = await sendChat(body);
      if (live.current !== body.session_id) return;
      const replyLang = r.lang ?? "en";
      const text = friendly(r.reply, replyLang);
      if (r.proposal) proposal.current = r.proposal;
      setLast(r);
      if (r.booking) {
        setBooked({ booking: r.booking, proposal: proposal.current });
        setSheet(true);
      }
      if (r.cancelled_booking_id) {
        setBooked((b) => (b?.booking.booking_id === r.cancelled_booking_id ? { ...b, cancelled: true } : b));
      }
      add("agent", text, replyLang);
      if (mutedRef.current || !mouth.supported) setPhase("idle");
      else {
        setPhase("speaking");
        mouth.speak(text, replyLang, () => setPhase((p) => (p === "speaking" ? "idle" : p)));
      }
    } catch (e) {
      if (live.current !== body.session_id) return;
      setFailure({ kind: e instanceof ApiError ? e.kind : "server", body });
      setPhase("idle");
    }
  }, [mouth]);

  const say = (raw: string) => {
    const text = raw.trim();
    if (!text || busy) return;
    setDraft("");
    add("user", text, lang);
    void post({ session_id: session, request_id: requestId(), text });
  };
  const setSlot = (key: SlotKey, value: string | number | null) => {
    if (busy) return;
    add("user", t.changed(t.slot[key], value == null ? t.any : slotText(key, value, lang)), lang);
    void post({ session_id: session, request_id: requestId(), text: "", set: { [key]: value } });
  };
  const confirm = () => { setSheet(false); say(t.confirmText); };

  const listen = () => {
    if (phase === "listening") return ear.stop();
    if (busy) return;
    mouth.stop();
    setMicError(null);
    setDraft("");
    setPhase("listening");
    ear.start(lang, {
      onInterim: setDraft,
      onFinal: say,
      onError: (k) => { setDraft(""); setMicError(k); },
      onEnd: () => setPhase((p) => (p === "listening" ? "idle" : p)),
    });
  };

  const restart = () => {
    ear.abort();
    mouth.stop();
    const id = newSession();
    live.current = id;
    proposal.current = null;
    setSession(id);
    setMessages([]); setLast(null); setBooked(null); setDraft(""); setFailure(null); setMicError(null); setSheet(false); setPhase("idle");
    field.current?.focus();
  };

  const closeSheet = () => { setSheet(false); toggle.current?.focus(); };
  const summary = showTicket
    ? [booked.cancelled ? t.cancelled : t.booked, formatDate(booked.booking.date, lang), formatTime(booked.booking.time, lang)]
    : [slots.city && cityName(slots.city, lang), slots.date && formatDate(slots.date, lang), slots.time && formatTime(slots.time, lang),
       slots.party_size && `${slots.party_size} ${t.slot.party_size.toLowerCase()}`].filter(Boolean);
  const choices = busy || failure ? [] : [
    ...(last?.date_options ?? []).map((v) => ({ key: "date" as const, v })),
    ...(last?.alternatives ?? []).map((v) => ({ key: "time" as const, v })),
  ];
  const status = phase === "idle" ? "" : t.status[phase];

  return (
    <div className="app" data-started={started || undefined} onKeyDown={(e) => {
      if (e.key !== "Escape") return;
      if (phase === "listening") { ear.abort(); setDraft(""); }
      else if (phase === "speaking") { mouth.stop(); setPhase("idle"); }
      else if (modal) closeSheet();
    }}>
      <header inert={modal}>
        <h1 className="brand">vaiu</h1>
        <div className="tools">
          <div className="langs" role="group" aria-label={t.language}>
            {LANGS.map((l) => (
              <button key={l.id} type="button" aria-pressed={lang === l.id} aria-label={l.name} disabled={phase === "listening"} onClick={() => setLang(l.id)}>{l.label}</button>
            ))}
          </div>
          {mouth.supported && (
            <button type="button" className="icon" aria-label={muted ? t.unmute : t.mute} title={muted ? t.unmute : t.mute}
              onClick={() => { setMuted(!muted); if (!muted) { mouth.stop(); setPhase((p) => (p === "speaking" ? "idle" : p)); } }}>
              <Sound off={muted} />
            </button>
          )}
        </div>
      </header>

      <main inert={modal}>
        <div className="scroll" ref={scroller}>
          {!started && (
            <section className="welcome">
              <h2>{t.greeting}</h2>
              <p className="intro">{t.intro}</p>
              <p className="label" id="examples">{t.examplesLabel}</p>
              <ul aria-labelledby="examples">
                {t.examples.map((x) => <li key={x}><button type="button" onClick={() => say(x)}>{x}</button></li>)}
              </ul>
              <p className="note">{t.demo}</p>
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
              {choices.map(({ key, v }) => (
                <button key={key + v} type="button" onClick={() => setSlot(key, v)}>{slotText(key, v, lang)}</button>
              ))}
            </div>
          )}
          {failure && (
            <div className="failure" role="alert">
              <p>{t.err[failure.kind]}</p>
              <button type="button" className="secondary" onClick={() => void post(failure.body)}>{t.retry}</button>
            </div>
          )}
        </div>

        <div className="composer">
          <p className="status" role="status">{status || (micError ? t.err[micError] : !ear.supported ? t.unsupported : "")}</p>
          <form onSubmit={(e: FormEvent) => { e.preventDefault(); say(draft); }}>
            {ear.supported && (
              <button type="button" className="mic" data-phase={phase} disabled={busy} aria-label={t.mic[phase]} onClick={listen}>
                {phase === "listening" ? <Stop /> : phase === "speaking" ? <Bars /> : <Mic />}
              </button>
            )}
            <div className="field">
              <input ref={field} name="message" value={draft} readOnly={phase === "listening"} aria-label={t.placeholder} enterKeyHint="send" autoComplete="off"
                placeholder={phase === "listening" ? `${t.status.listening}…` : t.placeholder}
                onChange={(e) => {
                  setDraft(e.target.value);
                  if (phase === "speaking") { mouth.stop(); setPhase("idle"); }
                }} />
              <button type="submit" className="send" aria-label={t.send} disabled={!draft.trim() || busy || phase === "listening"}><Arrow /></button>
            </div>
          </form>
        </div>
      </main>

      {modal && <div className="scrim" onClick={closeSheet} />}
      <aside aria-label={t.details} data-open={sheet || undefined} data-filled={hasAny(slots) || Boolean(showTicket) || undefined}>
        <button ref={toggle} type="button" className="handle" aria-expanded={sheet} aria-controls="card"
          aria-label={`${sheet ? t.closeDetails : t.openDetails}. ${summary.join(", ")}`} onClick={() => setSheet(!sheet)}>
          <span>{sheet ? (showTicket ? t.details : t.card) : summary.join(", ") || t.card}</span><Chevron />
        </button>
        {ready && !sheet && <button type="button" className="primary quick" disabled={busy} onClick={confirm}>{t.confirm}</button>}
        <div id="card" className="card" ref={panel} tabIndex={-1}>
          {showTicket ? (
            <Ticket key={booked.booking.booking_id} t={t} lang={lang} booked={booked} onNew={restart}
              onCancelled={() => setBooked((b) => b && { ...b, cancelled: true })} />
          ) : (
            <>
              <h2 className="card-title">{t.card}</h2>
              <BookingCard t={t} lang={lang} slots={slots} proposal={last?.proposal ?? null} asking={last?.asking ?? null}
                ready={ready} busy={busy} onSet={setSlot} onConfirm={confirm} />
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
