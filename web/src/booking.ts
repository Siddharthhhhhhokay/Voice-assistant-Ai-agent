import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, type ChatReply, type Proposal, type Restaurant, type Slots } from "./api";
import { parseChoice, restaurantPath } from "./choice";
import {
  FIELDS, SLOT, askedField, difference, fieldOf, forgotten, fromSlots, isComplete, isEmpty, matches, proposalKey, valid, type FieldKey, type Fields,
} from "./draft";
import { useFlow } from "./flow";
import { findTime, formatDate, formatTime, friendly, todayISO } from "./format";
import type { Turn } from "./handsfree";
import { useNavigate, useSearch } from "./router";
import { useT } from "./ui";

/** What a task that fills the form may ask of the voice loop: run a tap as an answer (when it runs), or stop it. */
export type Voice = { feed(task: () => Promise<Turn>): boolean };

const STORE = "vaiu-draft";
type Stored = { slug: string; guests: number | null; date: string | null; time: string | null };
const readStored = (slug: string): Partial<Stored> => {
  try { const s = JSON.parse(sessionStorage.getItem(STORE) ?? "null") as Stored | null; return s?.slug === slug ? s : {}; } catch { return {}; }
};
const writeStored = (s: Stored) => { try { sessionStorage.setItem(STORE, JSON.stringify(s)); } catch { /* private mode */ } };

/**
 * The booking on the booking page: five details, edited by voice or by hand, kept in step with the server's session.
 *
 * The page holds the truth for what is shown. Every request sends only what the server lacks (`difference`), one at a time.
 * An answer fills the fields the person has not touched since the request left; a field they touched is theirs. The summary
 * (and with it Confirm) exists only while the server's proposal says exactly what the page shows.
 */
export function useBooking(route: { city: string; slug: string }, restaurant: Restaurant | undefined, voice: Voice) {
  const t = useT();
  const { lang, person, setPerson, exchange, restaurantId } = useFlow();
  const navigate = useNavigate();
  const search = useSearch();
  const { slug } = route;

  const [draft, setDraft] = useState<Fields>(() => {
    const c = parseChoice({ name: "book", ...route }, search);
    const s = readStored(slug);
    const day = (d: string | null | undefined) => (d && d >= todayISO() ? d : null);
    return { guests: c.guests ?? s.guests ?? null, date: c.date ?? day(s.date), time: c.time ?? s.time ?? null, name: person.name, email: person.email };
  });
  const draftRef = useRef(draft);
  const [errors, setErrors] = useState<ReadonlySet<FieldKey>>(new Set());
  const [flashing, setFlashing] = useState<ReadonlySet<FieldKey>>(new Set());
  const [asking, setAsking] = useState<FieldKey | null>(null);
  const [say, setSay] = useState("");
  const [dateOptions, setDateOptions] = useState<string[]>([]);
  const [times, setTimes] = useState<string[]>([]);
  const [elsewhere, setElsewhere] = useState<Restaurant[]>([]);
  const [refused, setRefused] = useState<string | null>(null); // the time that was full: the other restaurants were free at it
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [busy, setBusy] = useState(0);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [unverified, setUnverified] = useState<ReadonlySet<FieldKey>>(new Set()); // details the latest reply says could not be checked

  const held = useRef<Fields | null>(null); // what the server holds, after its latest answer
  const heldId = useRef<string | null>(null);
  const proposed = useRef<Proposal | null>(null);
  const rejected = useRef(new Set<FieldKey>()); // details the server refused: not sent again until they change
  const touched = useRef<Partial<Record<FieldKey, number>>>({});
  const seq = useRef(0);
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const scheduled = useRef<Promise<Turn> | null>(null);
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());
  const live = useRef(true);
  const tRef = useRef(t); tRef.current = t;
  const langRef = useRef(lang); langRef.current = lang;
  const voiceRef = useRef(voice); voiceRef.current = voice;
  useEffect(() => { live.current = true; return () => { live.current = false; timers.current.forEach(clearTimeout); }; }, []);

  const put = (next: Fields) => { draftRef.current = next; setDraft(next); };

  const flash = (keys: FieldKey[]) => {
    if (!keys.length) return;
    setFlashing((s) => new Set([...s, ...keys]));
    const timer = setTimeout(() => { timers.current.delete(timer); if (live.current) setFlashing((s) => new Set([...s].filter((k) => !keys.includes(k)))); }, 1800);
    timers.current.add(timer);
  };

  /** The page's own words for the next question: the server answers a set-only turn in English whatever the person speaks. */
  const question = (r: ChatReply, f: Fields, fullTime: string | null): string | null => {
    const s = tRef.current, l = langRef.current;
    if (r.stage === "awaiting_confirm" && r.proposal) {
      const p = r.proposal;
      return s.summaryAsk(p.restaurant, `${formatDate(p.date, l)}, ${formatTime(p.time, l)}`, s.guestsN(p.party_size), p.customer_name, p.email);
    }
    if (r.alternatives.length) return fullTime ? `${s.fullAt(formatTime(fullTime, l))}. ${s.ask.time}` : s.ask.time;
    const k = askedField(r.asking);
    return k && isEmpty(f, k) ? s.ask[k] : null;
  };

  /** Puts the server's answer into the form. A field edited since the request left is kept as it is. */
  const take = (r: ChatReply, started: number, sent: ReadonlySet<FieldKey>, quiet: boolean) => {
    const server = fromSlots(r.slots);
    held.current = server;
    heldId.current = r.restaurant?.id ?? r.slots.restaurant_id ?? null;
    proposed.current = r.stage === "awaiting_confirm" ? r.proposal : null;
    setProposal(proposed.current);
    const before = draftRef.current;
    const next = { ...before };
    for (const k of FIELDS) {
      if ((touched.current[k] ?? 0) > started) continue;
      if (!isEmpty(server, k)) (next as Record<string, unknown>)[k] = server[k];
    }
    if (r.alternatives.length && (touched.current.time ?? 0) <= started) {
      // that time is full: the page forgets it (the server has too), but remembers which it was
      refusedRef.current = next.time ?? before.time ?? findTime(r.reply);
      setRefused(refusedRef.current);
      next.time = null;
    }
    // the latest reply says which details to check: one the person edited since the request left is theirs, and not in question
    setUnverified(new Set((Array.isArray(r.unverified) ? r.unverified : []).map(fieldOf).filter((k): k is FieldKey => k != null && !isEmpty(next, k) && (touched.current[k] ?? 0) <= started)));
    const changes = FIELDS.filter((k) => !isEmpty(next, k) && next[k] !== before[k]);
    put(next);
    if (next.name !== before.name || next.email !== before.email) setPerson({ name: next.name, email: next.email });
    flash(changes.filter((k) => !sent.has(k)));
    const asked = r.stage === "collecting" ? askedField(r.asking) : null;
    if (!quiet || r.proposal) {
      setAsking(asked && isEmpty(next, asked) ? asked : null);
      setDateOptions(asked === "date" ? r.date_options : []);
      setTimes(r.alternatives);
      setElsewhere(r.alternatives.length ? (r.restaurants ?? []).filter((x) => x.id !== heldId.current) : []);
    }
    return next;
  };

  const refusedRef = useRef(refused); refusedRef.current = refused;
  const shown = useRef<string | null>(null); // the summary on the screen now: a yes is only ever a yes to that one
  const retryWith = useRef<() => void>(() => undefined);

  const run = async (text: string | null, quiet: boolean, seen: string | null = null): Promise<Turn> => {
    const rid = restaurantId(slug);
    if (!rid) return { say: null };
    const started = seq.current;
    const snapshot = draftRef.current;
    setFailure(null);
    if (!quiet) setBusy((n) => n + 1); // the first look at an empty page is not something to show
    try {
      const fresh = forgotten(snapshot, held.current);
      const base = fresh ? null : held.current;
      const set: Partial<Slots> = { ...difference(snapshot, base, rejected.current) };
      if (!base || heldId.current !== rid) set.restaurant_id = rid;
      setErrors(new Set(FIELDS.filter((k) => (!isEmpty(snapshot, k) && !valid(k, snapshot)) || rejected.current.has(k))));

      let asked = text;
      let reply: ChatReply | null = null;
      let sent = new Set<FieldKey>();
      if (Object.keys(set).length || fresh) {
        const attempt = async (s: Partial<Slots>, again: boolean): Promise<ChatReply> => {
          try { return await exchange({ set: s }, { fresh: fresh && again }); }
          catch (e) {
            const bad = e instanceof ApiError ? FIELDS.filter((k) => e.fields.includes(SLOT[k])) : [];
            if (!bad.length || !again) throw e;
            bad.forEach((k) => rejected.current.add(k));
            setErrors((x) => new Set([...x, ...bad]));
            const rest = { ...s };
            bad.forEach((k) => delete rest[SLOT[k]]);
            return attempt(rest, false);
          }
        };
        reply = await attempt(set, true);
        sent = new Set(FIELDS.filter((k) => SLOT[k] in set && !rejected.current.has(k)));
        take(reply, started, sent, quiet);
      }
      // what was said answers the summary the person was looking at: if the summary is another one now, it needs a new yes
      if (asked && (proposed.current ? proposalKey(proposed.current, "") : null) !== seen) asked = null;
      let spoken = false;
      if (asked) {
        const p = proposed.current;
        reply = await exchange({ text: asked }, p ? { confirm: proposalKey(p, asked) } : undefined);
        take(reply, started, new Set(), false);
        spoken = true;
      }
      if (!reply) return { say: null };

      if (reply.booking) {
        navigate(`/booking/${reply.booking.booking_id}`, { replace: true });
        return { say: null, done: true };
      }
      const stale = FIELDS.some((k) => (touched.current[k] ?? 0) > started);
      if (stale) { commit(); return { say: null }; }
      const words = spoken ? friendly(reply.reply, reply.lang ?? lang).replace(/\s*\([^()]*\/[^()]*\)\s*$/, "") : question(reply, draftRef.current, refusedRef.current); // "(yes / no)" is for the chat, not for a voice
      // a full time is spoken in the server's words (with the other restaurants), but shown short: the chips below say the rest
      const caption = reply.alternatives.length ? question(reply, draftRef.current, refusedRef.current) : words;
      if (!quiet || reply.proposal) setSay(caption ?? "");
      return { say: words, lang: spoken ? reply.lang : langRef.current };
    } catch (e) {
      if (live.current) setFailure(e instanceof ApiError ? e : new ApiError("server"));
      retryWith.current = () => void (text ? utter(text) : settle());
      return { say: null, done: true };
    } finally {
      if (live.current && !quiet) setBusy((n) => n - 1);
    }
  };

  const enqueue = (job: () => Promise<Turn>): Promise<Turn> => {
    const p = queue.current.then(job, job);
    queue.current = p.catch(() => undefined);
    return p;
  };
  /** A sentence, heard or typed. */
  const runRef = useRef(run); runRef.current = run;
  const shownRef = shown;
  const utter = useCallback((text: string) => { const seen = shownRef.current; return enqueue(() => runRef.current(text, false, seen)); }, [shownRef]);

  /** Sends what the page has and the server lacks. One waiting request covers any number of edits. */
  const settle = (quiet = false): Promise<Turn> => {
    if (scheduled.current) return scheduled.current;
    const p = enqueue(() => { scheduled.current = null; return run(null, quiet); });
    scheduled.current = p;
    return p;
  };
  const commit = () => { if (!voiceRef.current.feed(() => settle())) void settle(); };
  const commitRef = useRef(commit); commitRef.current = commit;

  /** Edits the form by hand. Text is sent when the person leaves the field, the rest at once. */
  const edit = useCallback((patch: Partial<Fields>, o: { send?: boolean } = { send: true }) => {
    const before = draftRef.current;
    const next = { ...before, ...patch };
    for (const k of Object.keys(patch) as FieldKey[]) {
      if (patch[k] === before[k]) continue;
      touched.current[k] = ++seq.current;
      rejected.current.delete(k);
    }
    const edited = (Object.keys(patch) as FieldKey[]).filter((k) => patch[k] !== before[k]);
    if (edited.length) setUnverified((u) => (edited.some((k) => u.has(k)) ? new Set([...u].filter((k) => !edited.includes(k))) : u)); // an edited detail is the person's own
    put(next);
    setErrors((e) => new Set([...e].filter((k) => !(k in patch))));
    setAsking((a) => (a && a in patch ? null : a));
    if (patch.date) setDateOptions([]);
    if (patch.time) { setTimes([]); setElsewhere([]); refusedRef.current = null; setRefused(null); }
    if (patch.name !== undefined || patch.email !== undefined) setPerson({ name: next.name, email: next.email });
    if (o.send) commitRef.current();
  }, [setPerson]);

  // The address and the stored choice follow the form, so a refresh or Back keeps it.
  useEffect(() => {
    const c = { city: route.city, slug, date: draft.date, time: draft.time, guests: draft.guests, cuisine: null };
    writeStored({ slug, guests: draft.guests, date: draft.date, time: draft.time });
    const to = restaurantPath(c, "/book");
    if (to !== window.location.pathname + window.location.search) navigate(to, { replace: true });
  }, [draft.guests, draft.date, draft.time]); // eslint-disable-line react-hooks/exhaustive-deps

  // Once the restaurant is known, the server learns what the page already has (and the page what the server has).
  const first = useRef(false);
  useEffect(() => {
    if (!restaurant || first.current) return;
    first.current = true;
    void settle(!FIELDS.some((k) => !isEmpty(draftRef.current, k)));
  }, [restaurant]); // eslint-disable-line react-hooks/exhaustive-deps

  const summary = useMemo(() => (proposal && busy === 0 && matches(draft, proposal) ? proposal : null), [proposal, busy, draft]);
  shown.current = summary ? proposalKey(summary, "") : null;
  return {
    draft, errors, flashing, unverified, asking, say, dateOptions, times, elsewhere, refused, summary, busy: busy > 0, failure,
    changedAfterSummary: !!proposal && !matches(draft, proposal),
    complete: isComplete(draft),
    edit, utter, commit: () => commitRef.current(), retry: () => retryWith.current(),
    confirm: () => { const yes = tRef.current.confirmText; if (!voiceRef.current.feed(() => utter(yes))) void utter(yes); },
  };
}
