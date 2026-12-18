import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ApiError, sendChat, type ChatReply, type ChatRequest, type Lang, type Restaurant, type Slots } from "./api";
import { listPath, parseChoice, restaurantPath, type Choice } from "./choice";
import { friendly } from "./format";
import { matchRoute, useLocation, useNavigate } from "./router";

export type Person = { name: string; email: string };
export type Message = { id: number; from: "user" | "agent"; text: string; lang: Lang; reply?: ChatReply };
export type Failure = { kind: "network" | "server"; run(): void };
export type LastBooking = { id: string; email: string };

const read = (s: Storage, k: string) => { try { return s.getItem(k); } catch { return null; } };
const write = (s: Storage, k: string, v: string | null) => { try { v == null ? s.removeItem(k) : s.setItem(k, v); } catch { /* private mode */ } };
const uuid = (p: string) => p + (crypto.randomUUID?.() ?? Math.random().toString(36).slice(2) + Date.now().toString(36));
const fresh = () => uuid("web-");

type Flow = {
  lang: Lang; setLang(l: Lang): void;
  person: Person; setPerson(p: Partial<Person>): void;
  lastBooking: LastBooking | null; remember(b: LastBooking | null): void;
  /** The email a booking made or found in this tab was made with, so its ticket link can open; undefined for any other ID. */
  emailFor(id: string): string | undefined;
  cancelled: ReadonlySet<string>; markCancelled(id: string): void;
  /** Restaurants the screens have loaded: a slug becomes the id the server wants. */
  know(rs: Restaurant[]): void;
  // the assistant
  messages: Message[]; last: ChatReply | null; busy: boolean; failure: Failure | null;
  say(text: string, opts?: { label?: string }): void;
  choose(set: Partial<Slots>, label: string): void;
  restart(): void;
  /** The id the server wants for a restaurant the screens have loaded. */
  restaurantId(slug: string): string | null;
  /**
   * One request on the shared session, outside the chat log (the booking page). It does not touch the name and email the person
   * is typing: the page decides what to take from the answer. `fresh` starts a new session first. `confirm` names a question that
   * may be asked again (a retry, a refresh): it keeps one request id, so it never books twice.
   */
  exchange(body: { text?: string; set?: Partial<Slots> }, opts?: { fresh?: boolean; confirm?: string }): Promise<ChatReply>;
};

const FlowContext = createContext<Flow | null>(null);
export const useFlow = () => { const f = useContext(FlowContext); if (!f) throw new Error("FlowProvider missing"); return f; };

export function FlowProvider({ children }: { children: ReactNode }) {
  const loc = useLocation();
  const navigate = useNavigate();
  const here = loc.path + loc.search;
  const hereRef = useRef(here);
  hereRef.current = here;

  const [lang, setLangState] = useState<Lang>(() => { const l = read(localStorage, "vaiu-lang"); return l === "hi" || l === "hinglish" ? l : "en"; });
  const setLang = useCallback((l: Lang) => { setLangState(l); write(localStorage, "vaiu-lang", l); }, []);
  const langRef = useRef(lang);
  langRef.current = lang;

  const [person, setPersonState] = useState<Person>(() => ({ name: read(sessionStorage, "vaiu-name") ?? "", email: read(sessionStorage, "vaiu-email") ?? "" }));
  const personRef = useRef(person);
  personRef.current = person;
  const setPerson = useCallback((p: Partial<Person>) => {
    const next = { ...personRef.current, ...p };
    personRef.current = next;
    setPersonState(next);
    write(sessionStorage, "vaiu-name", next.name);
    write(sessionStorage, "vaiu-email", next.email);
  }, []);

  const [lastBooking, setLastBookingState] = useState<LastBooking | null>(() => {
    try { return JSON.parse(read(sessionStorage, "vaiu-booking") ?? "null"); } catch { return null; }
  });
  const [bookingEmails, setBookingEmails] = useState<Record<string, string>>(() => {
    try { return JSON.parse(read(sessionStorage, "vaiu-bookings") ?? "{}") ?? {}; } catch { return {}; }
  });
  const setLastBooking = useCallback((b: LastBooking | null) => {
    setLastBookingState(b);
    write(sessionStorage, "vaiu-booking", b && JSON.stringify(b));
    if (b) setBookingEmails((k) => { const next = { ...k, [b.id]: b.email }; write(sessionStorage, "vaiu-bookings", JSON.stringify(next)); return next; });
  }, []);
  const emailFor = useCallback((id: string) => bookingEmails[id] ?? (lastBooking?.id === id ? lastBooking.email : undefined), [bookingEmails, lastBooking]);

  const [cancelled, setCancelled] = useState<ReadonlySet<string>>(new Set());
  const markCancelled = useCallback((id: string) => setCancelled((s) => new Set(s).add(id)), []);

  const session = useRef(read(sessionStorage, "vaiu-session") ?? "");
  if (!session.current) { session.current = fresh(); write(sessionStorage, "vaiu-session", session.current); }

  const known = useRef(new Map<string, Restaurant>());
  const know = useCallback((rs: Restaurant[]) => { for (const r of rs) known.current.set(r.slug, r); }, []);

  const [messages, setMessages] = useState<Message[]>([]);
  const [last, setLast] = useState<ChatReply | null>(null);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const nextId = useRef(1);
  const server = useRef<Slots | null>(null); // what the server holds, after its latest answer
  const bookingEmail = useRef("");
  const lastStage = useRef<ChatReply["stage"] | null>(null);

  const add = (from: Message["from"], text: string, l: Lang, reply?: ChatReply) =>
    setMessages((m) => [...m, { id: nextId.current++, from, text, lang: l, reply }]);

  /** What the screen and the form say, in the server's words. Away from the booking path there is nothing to tell the server. */
  const wanted = useCallback((): Partial<Slots> => {
    const url = new URL(hereRef.current, window.location.origin);
    const route = matchRoute(url.pathname.replace(/(?<=.)\/+$/, ""));
    const c = parseChoice(route, url.searchParams);
    const out: Partial<Slots> = {};
    if (c.city) {
      // the server only takes values, and forgets a cuisine when told null: a detail the screen lacks is dealt with in `stale`
      Object.assign(out, { city: c.city, cuisine: c.cuisine });
      if (c.date) out.date = c.date;
      if (c.time) out.time = c.time;
      if (c.guests) out.party_size = c.guests;
      const id = c.slug ? known.current.get(c.slug)?.id : null;
      if (id) out.restaurant_id = id;
    }
    const p = personRef.current;
    if (c.city && p.name.trim()) out.customer_name = p.name.trim();
    if (c.city && p.email.trim()) out.email = p.email.trim();
    return out;
  }, []);

  /** The keys on which the server differs from the screen. */
  const differences = useCallback((): Partial<Slots> => {
    const have = server.current as Record<string, unknown> | null;
    const set: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(wanted())) {
      const h = have?.[k] ?? null;
      if (v !== h && (v != null || have != null)) set[k] = v;
    }
    return set as Partial<Slots>;
  }, [wanted]);

  /** The server holds a detail the screen no longer has (a restaurant after Change, a time after "Any time"), and it cannot be told to forget it. */
  const stale = useCallback((): boolean => {
    const have = server.current;
    if (!have) return false;
    const url = new URL(hereRef.current, window.location.origin);
    const route = matchRoute(url.pathname.replace(/(?<=.)\/+$/, ""));
    if (!("city" in route) && route.name !== "cities") return false; // the ticket and the lookup say nothing about the booking in progress
    const c = parseChoice(route, url.searchParams);
    return !!((have.restaurant_id && !c.slug) || (have.date && !c.date) || (have.time && !c.time) || (have.party_size && !c.guests));
  }, []);

  const learn = useCallback((r: ChatReply, adopt = true) => {
    lastStage.current = r.stage;
    server.current = { ...r.slots, restaurant_id: r.restaurant?.id ?? r.slots.restaurant_id ?? null };
    if (r.restaurant) know([r.restaurant]);
    if (r.restaurants) know(r.restaurants);
    const { customer_name, email } = r.slots;
    if (adopt && customer_name) setPerson({ name: customer_name });
    if (adopt && email) setPerson({ email });
    if (r.proposal) bookingEmail.current = r.proposal.email;
    if (r.cancelled_booking_id) markCancelled(r.cancelled_booking_id);
    setLast(r);
  }, [know, setPerson, markCancelled]);

  /** A spoken or typed answer moves the screen to where the booking now is. */
  const follow = useCallback((r: ChatReply, startedAt: string) => {
    if (r.booking) {
      const email = r.proposal?.email || bookingEmail.current || personRef.current.email;
      setLastBooking({ id: r.booking.booking_id, email });
      navigate(`/booking/${r.booking.booking_id}`);
      return;
    }
    if (hereRef.current !== startedAt) return; // the person has moved on by hand; do not pull them back
    const url = new URL(hereRef.current, window.location.origin);
    const route = matchRoute(url.pathname);
    const s = r.slots;
    const c: Choice = { city: s.city, slug: r.restaurant?.slug ?? null, date: s.date, time: s.time, guests: s.party_size, cuisine: s.cuisine };
    if (!c.city) return;
    if (!c.slug && "slug" in route && !known.current.has(route.slug)) return; // the page's restaurant has not loaded, so the server could not know it
    let to = listPath(c);
    if (c.slug) {
      const onIt = "slug" in route && route.slug === c.slug;
      to = restaurantPath(c, r.proposal || (onIt && route.name === "book") ? "/book" : "");
    }
    if (to !== hereRef.current) navigate(to, { replace: new URL(to, window.location.origin).pathname === url.pathname });
  }, [navigate, setLastBooking]);

  const call = useCallback(async (body: Omit<ChatRequest, "session_id">) => {
    const r = await sendChat({ session_id: session.current, ...body });
    if (r.cancelled_booking_id) markCancelled(r.cancelled_booking_id);
    return r;
  }, [markCancelled]);

  /** Before anything is said, the server learns what has been tapped. Returns its answer if there was something to learn. */
  const sync = useCallback(async () => {
    const set = differences();
    if (!Object.keys(set).length) return null;
    const r = await call({ request_id: uuid("req-"), text: "", set });
    learn(r);
    return r;
  }, [differences, learn, call]);

  const turn = useCallback(async (body: Omit<ChatRequest, "session_id">) => {
    const startedAt = hereRef.current;
    const waiting = server.current != null && lastStage.current === "awaiting_confirm";
    // a new session starts clean; the screen's details are then sent again
    const renewed = stale();
    if (renewed) { session.current = fresh(); write(sessionStorage, "vaiu-session", session.current); server.current = null; lastStage.current = null; }
    const thread = session.current;
    setFailure(null);
    setBusy(true);
    try {
      const changed = !body.set || renewed ? await sync() : null;
      // A "yes" never confirms details the person changed after reading them: they see the new summary and say yes again.
      const r = changed && waiting && YES.test(body.text.trim()) ? changed : await call(body);
      if (thread !== session.current) return;
      learn(r);
      add("agent", friendly(r.reply, r.lang ?? "en"), r.lang ?? "en", r);
      follow(r, startedAt);
    } catch (e) {
      if (thread !== session.current) return;
      setFailure({ kind: e instanceof ApiError && e.kind === "network" ? "network" : "server", run: () => void turn(body) });
    } finally {
      if (thread === session.current) setBusy(false);
    }
  }, [sync, call, learn, follow, stale]);

  const say = useCallback((raw: string, opts: { label?: string } = {}) => {
    const text = raw.trim();
    if (!text || busy) return;
    add("user", opts.label ?? text, langRef.current);
    void turn({ request_id: uuid("req-"), text });
  }, [busy, turn]);

  const choose = useCallback((set: Partial<Slots>, label: string) => {
    if (busy) return;
    add("user", label, langRef.current);
    void turn({ request_id: uuid("req-"), text: "", set });
  }, [busy, turn]);

  const restart = useCallback(() => {
    session.current = fresh();
    write(sessionStorage, "vaiu-session", session.current);
    server.current = null;
    setMessages([]); setLast(null); setFailure(null); setBusy(false);
  }, []);

  // ---- the booking page ----
  const restaurantId = useCallback((slug: string) => known.current.get(slug)?.id ?? null, []);
  const exchange = useCallback(async (body: { text?: string; set?: Partial<Slots> }, opts: { fresh?: boolean; confirm?: string } = {}) => {
    if (opts.fresh) {
      session.current = fresh();
      write(sessionStorage, "vaiu-session", session.current);
      server.current = null; lastStage.current = null;
    }
    // one request id for one question: a retry or a refresh asks the same thing and never books twice
    const saved = JSON.parse(read(sessionStorage, "vaiu-confirm") ?? "null") as { key: string; id: string } | null;
    const id = !opts.confirm ? uuid("req-") : saved?.key === opts.confirm ? saved.id : uuid("req-");
    if (opts.confirm && saved?.key !== opts.confirm) write(sessionStorage, "vaiu-confirm", JSON.stringify({ key: opts.confirm, id }));
    const r = await call({ request_id: id, text: body.text ?? "", ...(body.set ? { set: body.set } : {}) });
    learn(r, false);
    if (r.booking) {
      write(sessionStorage, "vaiu-confirm", null);
      setLastBooking({ id: r.booking.booking_id, email: r.proposal?.email || bookingEmail.current || personRef.current.email });
    }
    return r;
  }, [call, learn, setLastBooking]);

  const value = useMemo<Flow>(() => ({
    lang, setLang, person, setPerson, lastBooking, remember: setLastBooking, emailFor, cancelled, markCancelled, know,
    messages, last, busy, failure, say, choose, restart, restaurantId, exchange,
  }), [lang, setLang, person, setPerson, lastBooking, setLastBooking, emailFor, cancelled, markCancelled, know, messages, last, busy, failure, say, choose, restart, restaurantId, exchange]);

  useEffect(() => { document.documentElement.lang = lang === "hi" ? "hi" : lang === "hinglish" ? "hi-Latn" : "en"; }, [lang]);
  return <FlowContext.Provider value={value}>{children}</FlowContext.Provider>;
}

const YES = /^(yes|y|yeah|yep|ok|okay|confirm|haan|han|ha|ji|हाँ|हां|जी)[.!\s]*$/i;
