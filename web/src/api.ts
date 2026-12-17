export type Lang = "en" | "hi" | "hinglish";
export type SlotKey = "city" | "cuisine" | "date" | "time" | "party_size" | "customer_name" | "email";
export type Slots = {
  city: string | null;
  cuisine: string | null;
  date: string | null;
  time: string | null;
  party_size: number | null;
  customer_name: string | null;
  email: string | null;
};
export type Proposal = {
  restaurant: string; city: string; date: string; time: string; party_size: number; customer_name: string; email: string;
};
export type Booking = { booking_id: string; date: string; time: string; party_size: number };
export type ChatReply = {
  reply: string;
  stage: "collecting" | "awaiting_confirm" | "cancelling" | "done";
  asking: SlotKey | "booking_id" | null;
  lang: Lang;
  slots: Slots;
  proposal: Proposal | null;
  alternatives: string[];
  date_options: string[];
  booking: Booking | null;
  cancelled_booking_id: string | null;
};
export type ChatRequest = { session_id: string; request_id: string; text: string; set?: Partial<Slots> };

export class ApiError extends Error {
  constructor(public kind: "network" | "server", public status = 0) {
    super(kind);
  }
}

const TIMEOUT_MS = 30_000;

async function request<T>(url: string, method: string, body: unknown): Promise<T> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    let res: Response;
    try {
      res = await fetch(url, {
        method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal: ctl.signal,
      });
    } catch {
      throw new ApiError("network");
    }
    if (!res.ok) throw new ApiError("server", res.status);
    try {
      return (await res.json()) as T;
    } catch {
      throw new ApiError("server", res.status);
    }
  } finally {
    clearTimeout(timer);
  }
}

export const sendChat = (body: ChatRequest) => request<ChatReply>("/api/agent/chat", "POST", body);

export const cancelBooking = (id: string, email: string) =>
  request<{ message: string; status: string }>(`/api/bookings/${encodeURIComponent(id)}/cancel`, "PATCH", { email });
