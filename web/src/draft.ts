import type { ChatReply, Proposal, Slots } from "./api";

/** The five details of the booking page, as the form shows them. */
export type Fields = { guests: number | null; date: string | null; time: string | null; name: string; email: string };
export type FieldKey = keyof Fields;
export const FIELDS: FieldKey[] = ["guests", "date", "time", "name", "email"];

/** The server's names for them. */
export const SLOT: Record<FieldKey, "party_size" | "date" | "time" | "customer_name" | "email"> = {
  guests: "party_size", date: "date", time: "time", name: "customer_name", email: "email",
};
const FIELD_OF: Record<string, FieldKey> = { party_size: "guests", date: "date", time: "time", customer_name: "name", email: "email" };

export const EMPTY: Fields = { guests: null, date: null, time: null, name: "", email: "" };

export const isEmpty = (f: Fields, k: FieldKey) => (k === "name" || k === "email" ? !f[k].trim() : f[k] == null);
export const isComplete = (f: Fields) => FIELDS.every((k) => !isEmpty(f, k));

export const validEmail = (s: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(s.trim());
/** Letters, spaces and . ' - only: the same rule the server applies to a name that is typed. */
export const validName = (s: string) => /^[\p{L}\p{M}][\p{L}\p{M} .'-]*$/u.test(s.trim()) && s.trim().length <= 80;
export const valid = (k: FieldKey, f: Fields) => (k === "name" ? validName(f.name) : k === "email" ? validEmail(f.email) : true);

export const fromSlots = (s: Slots): Fields => ({ guests: s.party_size, date: s.date, time: s.time, name: s.customer_name ?? "", email: s.email ?? "" });

/** The form field for a slot name the server lists as unverified; slots the form does not show (city, cuisine) give null. */
export const fieldOf = (slot: unknown): FieldKey | null => (typeof slot === "string" && Object.hasOwn(FIELD_OF, slot) ? FIELD_OF[slot]! : null);

/** The field a question is about ("party_size" is the guests). */
export const askedField = (asking: ChatReply["asking"]): FieldKey | null => (asking ? FIELD_OF[asking] ?? null : null);

const clean = (f: Fields, k: FieldKey) => (k === "name" || k === "email" ? f[k].trim() : f[k]);

/** The details to send: those the page has and the server does not (the server cannot be told to forget one). */
export function difference(draft: Fields, held: Fields | null, skip: ReadonlySet<FieldKey> = new Set()): Partial<Slots> {
  const out: Record<string, unknown> = {};
  for (const k of FIELDS) {
    if (skip.has(k) || isEmpty(draft, k) || !valid(k, draft)) continue;
    const mine = clean(draft, k);
    if (mine !== (held ? clean(held, k) : null)) out[SLOT[k]] = mine;
  }
  return out as Partial<Slots>;
}

/** The server holds a detail that the page has emptied: it cannot be told to forget it, so the booking starts again in a new session. */
export const forgotten = (draft: Fields, held: Fields | null): boolean =>
  !!held && FIELDS.some((k) => isEmpty(draft, k) && !isEmpty(held, k));

/** The page shows exactly what the server's proposal says. */
export const matches = (f: Fields, p: Proposal | null | undefined): boolean =>
  !!p && f.guests === p.party_size && f.date === p.date && f.time === p.time && f.name.trim() === p.customer_name && f.email.trim().toLowerCase() === p.email.toLowerCase();

/** One request id for one proposal and one sentence: a retry asks the same question and never books twice. */
export const proposalKey = (p: Proposal, text: string) =>
  [p.restaurant_id ?? p.restaurant, p.date, p.time, p.party_size, p.customer_name, p.email, text.trim().toLowerCase()].join("|");

/** Which fields changed from `before` to `after`. */
export const changed = (before: Fields, after: Fields): FieldKey[] =>
  FIELDS.filter((k) => !isEmpty(after, k) && clean(before, k) !== clean(after, k));
