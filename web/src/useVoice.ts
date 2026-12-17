import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useFlow } from "./flow";
import { HandsFree, type HandsFreeState, type StopReason, type Turn } from "./handsfree";
import type { SpeechErrorKind, SpeechInput, SpeechOutput } from "./speech";

const MUTED = "vaiu-muted";
const load = () => { try { return localStorage.getItem(MUTED) === "1"; } catch { return false; } };

/** The hands-free loop (handsfree.ts) for the booking page: its state for the screen, Escape, muting, and leaving the page. */
export function useVoice(input: SpeechInput, output: SpeechOutput, send: (text: string) => Promise<Turn>) {
  const { lang } = useFlow();
  const [state, setState] = useState<HandsFreeState>("idle");
  const [heard, setHeard] = useState("");
  const [talked, setTalked] = useState(false); // something was heard: the first-use help can go
  const [error, setError] = useState<SpeechErrorKind | null>(null);
  const [stopped, setStopped] = useState<StopReason | null>(null);
  const [muted, setMutedState] = useState(load);
  const langRef = useRef(lang); langRef.current = lang;
  const mutedRef = useRef(muted); mutedRef.current = muted;
  const sendRef = useRef(send); sendRef.current = send;

  const hf = useMemo(() => new HandsFree({
    input, output,
    lang: () => langRef.current,
    muted: () => mutedRef.current,
    send: (text) => sendRef.current(text),
    onHeard: (text, final) => { setHeard(text); if (final) setTalked(true); },
    onState: (s) => { setState(s); if (s === "listening") setHeard(""); },
    onStop: (reason, kind) => { setStopped(reason); setError(kind ?? null); },
  }), [input, output]);

  useEffect(() => () => hf.stop("leave"), [hf]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") hf.stop("escape"); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [hf]);

  const start = useCallback(() => { setError(null); setStopped(null); hf.start(); }, [hf]);
  const toggle = useCallback(() => (hf.active ? hf.stop("tap") : start()), [hf, start]);
  const setMuted = useCallback((m: boolean) => {
    setMutedState(m);
    try { localStorage.setItem(MUTED, m ? "1" : "0"); } catch { /* private mode */ }
    if (m) output.stop(); // said so while it speaks: it goes straight on to listening
  }, [output]);

  return {
    hf, state, heard, talked, markTalked: () => setTalked(true), error, stopped, muted, setMuted, toggle,
    /** Typing in the form ends hands-free. */
    typing: () => hf.stop("typing"),
    canSpeak: output.supported,
  };
}
