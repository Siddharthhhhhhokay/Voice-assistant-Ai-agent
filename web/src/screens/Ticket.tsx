import { useState, type FormEvent } from "react";
import { ApiError, cancelBooking, lookupBooking, type Lookup } from "../api";
import { prime, useQuery } from "../data";
import { cityName, cuisineName, formatDate, formatTime } from "../format";
import { useFlow } from "../flow";
import { useNavigate } from "../router";
import { Busy, Heading, Problem, Screen, Skeleton, useT } from "../ui";
import { Check } from "../icons";
import { validEmail } from "../draft";

const pad = (n: number) => String(n).padStart(2, "0");
const utc = (d: Date) => `${d.getUTCFullYear()}${pad(d.getUTCMonth() + 1)}${pad(d.getUTCDate())}T${pad(d.getUTCHours())}${pad(d.getUTCMinutes())}00Z`;
const esc = (s: string) => s.replace(/[\;,]/g, (c) => "\\" + c).replace(/\r?\n/g, "\\n");

/** A calendar file for the booking: the table is for two hours, in India time (UTC+5:30, no daylight saving). */
export function calendarFile(b: Lookup, title: string, now = new Date()): string {
  const [y, m, d] = b.date.split("-").map(Number) as [number, number, number];
  const [h, min] = b.time.split(":").map(Number) as [number, number];
  const start = new Date(Date.UTC(y, m - 1, d, h, min) - 330 * 60000);
  const end = new Date(start.getTime() + 120 * 60000);
  const r = b.restaurant;
  return [
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//vaiu//booking//EN", "CALSCALE:GREGORIAN", "BEGIN:VEVENT",
    `UID:${b.booking_id}@vaiu`, `DTSTAMP:${utc(now)}`, `DTSTART:${utc(start)}`, `DTEND:${utc(end)}`,
    `SUMMARY:${esc(title)}`, `LOCATION:${esc(`${r.name}, ${r.area}, ${cityName(r.city, "en")}`)}`,
    `DESCRIPTION:${esc(`Booking ID ${b.booking_id}. ${b.party_size} guests.`)}`, "END:VEVENT", "END:VCALENDAR",
  ].join("\r\n") + "\r\n";
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/calendar;charset=utf-8" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function Ticket({ id }: { id: string }) {
  const t = useT();
  const { lang, emailFor, cancelled, markCancelled } = useFlow();
  // Only the email this booking was made or found with opens it by itself. Any other saved email (an earlier booking's,
  // or what was typed for a different one) is never tried, so a link never opens on "no booking found" before anyone acted.
  const email = (emailFor(id) ?? "").trim();
  const found = useQuery(email ? `ticket|${id}|${email.toLowerCase()}` : null, () => lookupBooking(id, email));
  const [step, setStep] = useState<"idle" | "asking" | "working" | "failed">("idle");
  const [copied, setCopied] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);

  if (!email || found.error?.kind === "notfound") {
    return (
      <Screen title={t.pageTitle.lookup}>
        <Heading>{t.findBooking}</Heading>
        <LookupForm id={id} note={email ? t.noBooking : t.emailForBooking} />
      </Screen>
    );
  }
  const b = found.data;
  const isCancelled = !!b && (b.status === "cancelled" || cancelled.has(b.booking_id));

  const copy = async () => {
    try { await navigator.clipboard.writeText(id); setCopied(true); setTimeout(() => setCopied(false), 2000); } catch { /* the ID stays selectable */ }
  };
  const cancel = async () => {
    setStep("working");
    try { await cancelBooking(id, email); markCancelled(id); setStep("idle"); } catch { setStep("failed"); }
  };
  const save = () => {
    try { download(`${id}.ics`, calendarFile(b!, t.calendarTitle(b!.restaurant.name))); setSaveFailed(false); } catch { setSaveFailed(true); }
  };

  return (
    <Screen title={`${isCancelled ? t.ticketCancelled : t.ticketBooked}${b ? `, ${b.restaurant.name}` : ""}`} ready={!found.loading}>
      <Heading className="status-heading">{found.loading ? t.pageTitle.ticket : <>{!isCancelled && <Check />}{isCancelled ? t.ticketCancelled : t.ticketBooked}</>}</Heading>
      {found.error && <Problem error={found.error} onRetry={found.reload} />}
      {found.loading && <Busy><Skeleton w="60%" h="1.5em" /><div className="gap" /><Skeleton w="40%" h="2.4em" /><div className="gap" /><Skeleton w="80%" /></Busy>}
      {b && (
        <article className="ticket" data-cancelled={isCancelled || undefined} aria-label={t.pageTitle.ticket}>
          <p className="ticket-name">{b.restaurant.name}</p>
          <p className="muted">{b.restaurant.area}, {cityName(b.restaurant.city, lang)}<span className="dot" aria-hidden="true">·</span>{cuisineName(b.restaurant.cuisine, lang)}</p>
          <p className="when">{formatDate(b.date, lang)}<br />{formatTime(b.time, lang)}</p>
          <dl className="summary">
            <div><dt>{t.guestsRow}</dt><dd>{t.guestsN(b.party_size)}</dd></div>
            <div><dt>{t.name}</dt><dd>{b.customer_name}</dd></div>
            <div><dt>{t.email}</dt><dd>{email}</dd></div>
            <div><dt>{t.bookingIdLabel}</dt><dd className="id">{b.booking_id}</dd></div>
          </dl>
          <div className="actions">
            <button type="button" className="secondary" onClick={() => void copy()} aria-live="polite">{copied ? t.copiedId : t.copyId}</button>
            {!isCancelled && <button type="button" className="secondary" onClick={save}>{t.addCalendar}</button>}
          </div>
          {saveFailed && <p className="error" role="alert">{t.saveFailed}</p>}
          {!isCancelled && step === "idle" && <button type="button" className="danger" onClick={() => setStep("asking")}>{t.cancelBooking}</button>}
          {!isCancelled && step !== "idle" && (
            <div className="ask" role="group" aria-label={t.cancelSure}>
              <p role={step === "failed" ? "alert" : undefined}>{step === "failed" ? t.cancelFailed : t.cancelSure}</p>
              <div className="pair">
                <button type="button" className="secondary" disabled={step === "working"} autoFocus onClick={() => setStep("idle")}>{t.cancelKeep}</button>
                <button type="button" className="danger" disabled={step === "working"} onClick={() => void cancel()}>{step === "working" ? t.cancelWorking : t.cancelYes}</button>
              </div>
            </div>
          )}
          <BookAnother />
        </article>
      )}
    </Screen>
  );
}

function BookAnother() {
  const t = useT();
  const { restart } = useFlow();
  const navigate = useNavigate();
  return <button type="button" className="button primary wide" onClick={() => { restart(); navigate("/"); }}>{t.bookAnother}</button>;
}

/** Booking ID and email, no account: also where a link with an unknown email lands. */
export function LookupForm({ id = "", note }: { id?: string; note?: string }) {
  const t = useT();
  const { person, setPerson, remember } = useFlow();
  const navigate = useNavigate();
  const [bookingId, setBookingId] = useState(id);
  const [tried, setTried] = useState(false);
  const [state, setState] = useState<"idle" | "working" | "missing" | ApiError>("idle");
  const idBad = !bookingId.trim();
  const emailBad = !validEmail(person.email);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (idBad || emailBad) return;
    setState("working");
    try {
      const found = await lookupBooking(bookingId.trim(), person.email.trim());
      prime(`ticket|${found.booking_id}|${person.email.trim().toLowerCase()}`, found);
      remember({ id: found.booking_id, email: person.email.trim() });
      navigate(`/booking/${found.booking_id}`);
    } catch (err) {
      setState(err instanceof ApiError && err.kind === "notfound" ? "missing" : err instanceof ApiError ? err : new ApiError("server"));
    }
  };

  return (
    <form className="form" onSubmit={submit} noValidate>
      <p className={state === "missing" ? "error" : "lede"} role={state === "missing" ? "alert" : undefined}>{state === "missing" ? t.noBooking : note ?? t.findHelp}</p>
      {state instanceof ApiError && <Problem error={state} />}
      <div className="field" data-bad={(tried && idBad) || undefined}>
        <label htmlFor="booking-id">{t.bookingIdInput}</label>
        <input id="booking-id" name="booking_id" autoComplete="off" autoCapitalize="none" spellCheck={false} value={bookingId} aria-invalid={tried && idBad}
          onChange={(e) => setBookingId(e.target.value)} />
        {tried && idBad && <p className="error" role="alert">{t.idMissing}</p>}
      </div>
      <div className="field" data-bad={(tried && emailBad) || undefined}>
        <label htmlFor="lookup-email">{t.email}</label>
        <input id="lookup-email" name="email" type="email" inputMode="email" autoComplete="email" autoCapitalize="none" value={person.email} aria-invalid={tried && emailBad}
          onChange={(e) => setPerson({ email: e.target.value })} />
        {tried && emailBad && <p className="error" role="alert">{person.email.trim() ? t.emailInvalid : t.emailMissing}</p>}
      </div>
      <div className="bar"><span /><button type="submit" className="button primary" disabled={state === "working"}>{state === "working" ? t.finding : t.find}</button></div>
    </form>
  );
}

export function Lookup() {
  const t = useT();
  return (
    <Screen title={t.pageTitle.lookup}>
      <Heading>{t.findBooking}</Heading>
      <LookupForm />
    </Screen>
  );
}
