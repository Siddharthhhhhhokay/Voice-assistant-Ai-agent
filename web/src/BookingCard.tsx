import { useEffect, useRef, useState, type FormEvent } from "react";
import type { Lang, Proposal, SlotKey, Slots } from "./api";
import { cityName, formatDate, formatTime, titleCase, todayISO } from "./format";
import type { Strings } from "./i18n";

export const CITIES = ["bangalore", "chennai", "delhi", "hyderabad", "indore", "jaipur", "mumbai", "pune"];
export const CUISINES = ["chinese", "continental", "hyderabadi", "italian", "multi-cuisine", "north indian", "rajasthani", "seafood", "south indian", "street food"];
const TIMES = Array.from({ length: 22 }, (_, i) => `${12 + Math.floor(i / 2)}:${i % 2 ? "30" : "00"}`);
const GUESTS = Array.from({ length: 20 }, (_, i) => String(i + 1));
const ROWS: SlotKey[] = ["city", "cuisine", "date", "time", "party_size", "customer_name", "email"];

export function slotText(key: SlotKey, value: string | number, lang: Lang): string {
  if (key === "date") return formatDate(String(value), lang);
  if (key === "time") return formatTime(String(value), lang);
  if (key === "city") return cityName(String(value), lang);
  if (key === "cuisine") return titleCase(String(value));
  return String(value);
}

type Props = {
  t: Strings; lang: Lang; slots: Slots; proposal: Proposal | null; asking: string | null;
  ready: boolean; busy: boolean; onSet(key: SlotKey, value: string | number | null): void; onConfirm(): void;
};

export function BookingCard({ t, lang, slots, proposal, asking, ready, busy, onSet, onConfirm }: Props) {
  const [editing, setEditing] = useState<SlotKey | null>(null);
  const rows = useRef<Partial<Record<SlotKey, HTMLButtonElement | null>>>({});
  const close = (key: SlotKey) => {
    setEditing(null);
    requestAnimationFrame(() => rows.current[key]?.focus());
  };
  return (
    <>
      <p className={proposal ? "restaurant" : "restaurant pending"}>{proposal ? proposal.restaurant : t.anyRestaurant}</p>
      <ul className="rows">
        {ROWS.map((key) => {
          const value = slots[key];
          if (editing === key) {
            return (
              <li key={key}>
                <Editor t={t} lang={lang} slot={key} value={value} onClose={() => close(key)}
                  onSave={(v) => { close(key); if (v !== value) onSet(key, v); }} />
              </li>
            );
          }
          return (
            <li key={key}>
              <button type="button" className="row" disabled={busy} ref={(el) => { rows.current[key] = el; }}
                data-asking={asking === key || undefined} onClick={() => setEditing(key)}>
                <span className="label">{t.slot[key]}</span>{" "}
                {value != null
                  ? <span className="value">{slotText(key, value, lang)}</span>
                  : <span className="value empty">{key === "cuisine" ? t.any : t.add}</span>}
              </button>
            </li>
          );
        })}
      </ul>
      <button type="button" className="primary confirm" disabled={!ready || busy} onClick={onConfirm} aria-describedby="confirm-note">
        {t.confirm}
      </button>
      <p id="confirm-note" className="note">{ready ? t.ready : t.needMore}</p>
    </>
  );
}

function Editor({ t, lang, slot, value, onSave, onClose }: {
  t: Strings; lang: Lang; slot: SlotKey; value: string | number | null;
  onSave(v: string | number | null): void; onClose(): void;
}) {
  const [draft, setDraft] = useState(value == null ? "" : String(value));
  const ref = useRef<HTMLInputElement & HTMLSelectElement>(null);
  useEffect(() => ref.current?.focus(), []);
  const id = `edit-${slot}`;
  const common = {
    id, ref, value: draft, required: slot !== "cuisine",
    onChange: (e: { target: { value: string } }) => setDraft(e.target.value),
  };
  const options = { city: CITIES, cuisine: CUISINES, time: TIMES, party_size: GUESTS }[slot as string];
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = draft.trim();
    if (!v && slot === "cuisine") onSave(null);
    else if (v) onSave(slot === "party_size" ? Number(v) : v);
  };
  return (
    <form className="editor" onSubmit={submit} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); onClose(); } }}>
      <label className="label" htmlFor={id}>{t.slot[slot]}</label>
      {options ? (
        <select {...common}>
          {slot === "cuisine" ? <option value="">{t.any}</option> : <option value="" disabled>{t.choose}</option>}
          {(draft && !options.includes(draft) ? [draft, ...options] : options).map((o) => (
            <option key={o} value={o}>{slotText(slot, o, lang)}</option>
          ))}
        </select>
      ) : slot === "date" ? <input {...common} type="date" min={todayISO()} />
        : slot === "email" ? <input {...common} type="email" autoComplete="email" />
        : <input {...common} type="text" autoComplete="name" maxLength={80} />}
      <div className="editor-actions">
        <button type="button" className="quiet" onClick={onClose}>{t.close}</button>
        <button type="submit" className="secondary">{t.save}</button>
      </div>
    </form>
  );
}
