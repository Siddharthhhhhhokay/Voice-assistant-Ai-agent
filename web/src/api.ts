export type Lang = "en" | "hi";
/** The two languages the app speaks. Anything else (a stored or server-sent "hinglish", from before it was removed) is English. */
export const toLang = (v: unknown): Lang => (v === "hi" ? "hi" : "en");
export type SlotKey = "city" | "cuisine" | "date" | "time" | "party_size" | "customer_name" | "email";
export type Slots = {
  city: string | null;
  cuisine: string | null;
  date: string | null;
  time: string | null;
  party_size: number | null;
  customer_name: string | null;
  email: string | null;
  restaurant_id?: string | null;
};
export type Restaurant = {
  id: string; slug: string; name: string; city: string; cuisine: string; area: string; price: 1 | 2 | 3;
  hours: { open: string; close: string }; description: string;
  next_times?: string[]; available?: boolean; facts?: string[]; slots?: { time: string; available: boolean }[];
};
export type City = { id: string; name: string; restaurants: number };
export type Proposal = {
  restaurant: string; restaurant_id?: string; city: string; date: string; time: string; party_size: number; customer_name: string; email: string;
};
export type Booking = { booking_id: string; date: string; time: string; party_size: number };
export type ChatReply = {
  reply: string;
  stage: "collecting" | "awaiting_confirm" | "cancelling" | "done";
  asking: SlotKey | "restaurant" | "booking_id" | null;
  lang: Lang;
  slots: Slots;
  restaurant?: Restaurant | null;
  restaurants?: Restaurant[];
  proposal: Proposal | null;
  alternatives: string[];
  date_options: string[];
  booking: Booking | null;
  cancelled_booking_id: string | null;
  /** Names of slots the assistant filled in but could not check against what was said ("date", "time"). An older server omits it. */
  unverified?: string[];
};
export type ChatRequest = { session_id: string; request_id: string; text: string; set?: Partial<Slots> };
export type Lookup = {
  booking_id: string; status: "confirmed" | "cancelled" | string; restaurant: Restaurant; date: string; time: string; party_size: number; customer_name: string;
};

/** `kind` says what to tell the person: "network" (no answer), "notfound" (400/404, `message` is the server's text) or "server". */
export class ApiError extends Error {
  /** Names of the `set` details the server refused ("customer_name"), when it says which. */
  fields: string[] = [];
  constructor(public kind: "network" | "server" | "notfound", public status = 0, message = "") {
    super(message || kind);
  }
}

const TIMEOUT_MS = 30_000;

async function request<T>(url: string, method: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  signal?.addEventListener("abort", () => ctl.abort(), { once: true });
  try {
    let res: Response;
    try {
      res = await fetch(url, {
        method, signal: ctl.signal,
        ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
      });
    } catch {
      throw new ApiError("network");
    }
    if (!res.ok) {
      let message = "";
      let fields: string[] = [];
      try {
        const body = (await res.json()) as { error?: unknown; details?: { field?: unknown }[] };
        message = String(body.error ?? "");
        fields = (Array.isArray(body.details) ? body.details : []).map((d) => String(d.field ?? "").replace(/^set\./, "")).filter(Boolean);
      } catch { /* no body */ }
      const error = new ApiError(res.status === 404 || res.status === 400 ? "notfound" : "server", res.status, message);
      error.fields = fields;
      throw error;
    }
    try {
      return (await res.json()) as T;
    } catch {
      throw new ApiError("server", res.status);
    }
  } finally {
    clearTimeout(timer);
  }
}

const query = (p: Record<string, string | number | null | undefined>) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(p)) if (v != null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
};

export const sendChat = async (body: ChatRequest): Promise<ChatReply> => {
  const r = await request<ChatReply>("/api/agent/chat", "POST", body);
  return { ...r, lang: toLang(r.lang) };
};

export const cancelBooking = (id: string, email: string) =>
  request<{ message: string; status: string }>(`/api/bookings/${encodeURIComponent(id)}/cancel`, "PATCH", { email });

export const getCities = (signal?: AbortSignal) => request<City[]>("/api/cities", "GET", undefined, signal);

export const getRestaurants = (p: { city: string; cuisine?: string | null; date?: string | null; time?: string | null; guests?: number | null }, signal?: AbortSignal) =>
  request<Restaurant[]>(`/api/restaurants${query(p)}`, "GET", undefined, signal);

export const getRestaurant = (slug: string, p: { date?: string | null; guests?: number | null }, signal?: AbortSignal) =>
  request<Restaurant>(`/api/restaurants/${encodeURIComponent(slug)}${query(p)}`, "GET", undefined, signal);

export const lookupBooking = (booking_id: string, email: string) => request<Lookup>("/api/bookings/lookup", "POST", { booking_id, email });

export type Mode = "cloud" | "local" | "rules";
/** How the assistant is running: what was asked for, and what is running (they differ when the asked-for mode could not start). */
export type Health = { requested: Mode; active: Mode };

const MODES: readonly string[] = ["cloud", "local", "rules"];
const isMode = (v: unknown): v is Mode => typeof v === "string" && MODES.includes(v);

/** Reads GET /api/health defensively: anything unexpected is "no answer". The server's own `fallback_reason` text is never kept. */
export function parseHealth(raw: unknown): Health | null {
  const mode = (raw as { mode?: { requested?: unknown; active?: unknown } } | null)?.mode;
  if (!mode || !isMode(mode.active)) return null;
  return { active: mode.active, requested: isMode(mode.requested) ? mode.requested : mode.active };
}

export const getHealth = async (signal?: AbortSignal): Promise<Health | null> => parseHealth(await request<unknown>("/api/health", "GET", undefined, signal));
