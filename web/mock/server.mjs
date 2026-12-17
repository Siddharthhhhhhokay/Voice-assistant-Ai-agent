// A scripted stand-in for the backend, for UI work only. Nothing here understands language:
// each message fills the next missing detail. "full" offers other times, "next friday" offers two dates, "fail" returns a 500.
import { createServer } from "node:http";

const port = Number(process.env.VAIU_API_PORT || 4000);
const BLANK = { city: null, cuisine: null, date: null, time: null, party_size: null, customer_name: null, email: null };
const sessions = new Map();
const day = (n) => { const d = new Date(Date.now() + n * 864e5); return new Date(d - d.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const ASK = { city: "Which city should I book in?", date: "Which date would you like?", time: "What time should I book?", party_size: "For how many people?",
  customer_name: "What name should I save the booking under?", email: "What's your email address?" };

function chat({ session_id, text, set }) {
  const s = sessions.get(session_id) ?? { slots: { ...BLANK }, stage: "collecting", turn: 0 };
  sessions.set(session_id, s);
  const out = (o) => ({ reply: "", stage: s.stage, asking: null, lang: "en", slots: s.slots, proposal: null, alternatives: [], date_options: [], booking: null, ...o });
  const low = text.toLowerCase();
  if (s.stage === "awaiting_confirm" && ["yes", "haan", "हाँ"].includes(low)) {
    const p = s.proposal, booking = { booking_id: "bk_4f7a91c2d03e", status: "confirmed", date: p.date, time: p.time, party_size: p.party_size };
    sessions.set(session_id, { slots: { ...BLANK }, stage: "done", turn: 0 });
    return { ...out(), stage: "done", slots: BLANK, booking, reply: `Done. Your booking is confirmed. ${p.restaurant}, ${p.date} at ${p.time}, for ${p.party_size}.` };
  }
  if (set) Object.assign(s.slots, set);
  else if (low.includes("next friday")) return out({ asking: "date", date_options: [day(1), day(8)], reply: "Do you mean this Friday or the one after?" });
  else if (low.includes("full")) { s.slots.time = null; return out({ asking: "time", alternatives: ["19:00", "19:30", "20:30"], reply: `20:00 on ${s.slots.date ?? day(1)} is full. Which of these works?` }); }
  else if (s.turn++ === 0) Object.assign(s.slots, { city: "pune", date: day(1), time: "20:00", party_size: 4 });
  else if (!s.slots.customer_name) s.slots.customer_name = text;
  else if (!s.slots.email) s.slots.email = text;
  const asking = Object.keys(ASK).find((k) => s.slots[k] == null) ?? null;
  if (asking) { s.stage = "collecting"; return out({ asking, reply: ASK[asking] }); }
  s.stage = "awaiting_confirm";
  s.proposal = { restaurant: "Koregaon Kitchen", ...s.slots };
  const p = s.proposal;
  return out({ proposal: p, reply: `Please confirm: ${p.restaurant} in ${p.city}, ${p.date} at ${p.time}, for ${p.party_size}, under the name ${p.customer_name}, email ${p.email}. Shall I book it?` });
}

createServer((req, res) => {
  let raw = "";
  req.on("data", (c) => (raw += c));
  req.on("end", () => setTimeout(() => {
    const send = (code, body) => { res.writeHead(code, { "Content-Type": "application/json" }); res.end(JSON.stringify(body)); };
    const body = raw ? JSON.parse(raw) : {};
    if (req.url === "/api/agent/chat") return body.text?.includes("fail") ? send(500, { error: "Internal error" }) : send(200, chat(body));
    const m = req.url.match(/^\/api\/bookings\/(\w+)\/cancel$/);
    if (m && req.method === "PATCH") return send(200, { message: "Booking cancelled successfully", booking_id: m[1], status: "cancelled" });
    send(404, { error: "not found" });
  }, 400));
}).listen(port, "127.0.0.1", () => console.log(`mock API on ${port}`));
