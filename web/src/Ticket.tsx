import { useState } from "react";
import { cancelBooking, type Booking, type Lang, type Proposal } from "./api";
import { cityName, formatDate, formatTime } from "./format";
import type { Strings } from "./i18n";
import { Check } from "./icons";

export type Booked = { booking: Booking; proposal: Proposal | null; cancelled?: boolean };

export function Ticket({ t, lang, booked, onNew, onCancelled }: {
  t: Strings; lang: Lang; booked: Booked; onNew(): void; onCancelled(): void;
}) {
  const { booking, proposal, cancelled } = booked;
  const [state, setState] = useState<"booked" | "asking" | "working" | "failed">("booked");
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(booking.booking_id);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch { /* the ID stays selectable */ }
  };
  const cancel = async () => {
    setState("working");
    try {
      await cancelBooking(booking.booking_id, proposal?.email ?? "");
      onCancelled(); // the ticket shows what the app knows, however the booking was cancelled
    } catch {
      setState("failed");
    }
  };
  return (
    <div className="ticket" data-cancelled={cancelled || undefined}>
      <p className="stamp" role="status">{!cancelled && <Check />}{cancelled ? t.cancelled : t.booked}</p>
      {proposal && <p className="restaurant">{proposal.restaurant}</p>}
      {proposal && <p className="place">{cityName(proposal.city, lang)}</p>}
      <p className="when">{formatDate(booking.date, lang)}<br />{formatTime(booking.time, lang)}</p>
      <dl>
        <div><dt>{t.slot.party_size}</dt><dd>{booking.party_size}</dd></div>
        {proposal && <div><dt>{t.slot.customer_name}</dt><dd>{proposal.customer_name}</dd></div>}
        {proposal && <div><dt>{t.slot.email}</dt><dd>{proposal.email}</dd></div>}
      </dl>
      <div className="stub">
        <div>
          <p className="label">{t.bookingId}</p>
          <p className="id">{booking.booking_id}</p>
        </div>
        <button type="button" className="quiet" onClick={copy} aria-live="polite">{copied ? t.copied : t.copy}</button>
      </div>
      {!cancelled && state !== "booked" ? (
        <div className="ask" role="group" aria-label={t.cancelAsk}>
          <p role={state === "failed" ? "alert" : undefined}>{state === "failed" ? t.cancelFail : t.cancelAsk}</p>
          <div className="pair">
            <button type="button" className="secondary" disabled={state === "working"} autoFocus onClick={() => setState("booked")}>{t.cancelNo}</button>
            <button type="button" className="danger" disabled={state === "working"} onClick={cancel}>{state === "working" ? t.cancelling : t.cancelYes}</button>
          </div>
        </div>
      ) : (
        <div className="pair">
          {!cancelled && proposal && <button type="button" className="secondary" onClick={() => setState("asking")}>{t.cancel}</button>}
          <button type="button" className="primary" onClick={onNew}>{t.newBooking}</button>
        </div>
      )}
    </div>
  );
}
