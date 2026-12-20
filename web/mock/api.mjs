// A scripted stand-in for the backend, for UI work and UI tests only. It follows context/stage1-contract.md.
// `createApi()` returns `handle(method, url, body) -> {status, body}`, so tests call it directly and `server.mjs` only adds HTTP.
// The chat does not understand language: it picks out a city, cuisine, date, time, guests, name, email or a restaurant by name or number.

// Ids, names, cities and cuisines are the 12 in backend/booking/seed.py. Area, price, hours, description and facts are mock fill-in.
const CITIES = { bangalore: "Bangalore", chennai: "Chennai", delhi: "Delhi", hyderabad: "Hyderabad", indore: "Indore", jaipur: "Jaipur", mumbai: "Mumbai", pune: "Pune" };
const R = (id, name, city, cuisine, area, price, open, close, description) => ({ id, name, city, cuisine, area, price, open, close, description });
const SEED = [
  R("r001", "Saffron Courtyard", "indore", "north indian", "Vijay Nagar", 2, "12:00", "23:00", "Slow-cooked curries and tandoor breads in a quiet courtyard. Dinner is the busy time."),
  R("r002", "Sarafa Nights", "indore", "street food", "Sarafa", 1, "12:00", "23:00", "Indore's late-night street food, with seats and a roof."),
  R("r003", "Bamboo Garden", "indore", "chinese", "Palasia", 2, "12:00", "23:00", "Wok-fired noodles and dim sum, in a garden with a bamboo screen."),
  R("r004", "Marine Drive Grill", "mumbai", "seafood", "Marine Lines", 3, "12:00", "23:30", "Fish landed that morning, grilled or in coconut curry, facing the sea."),
  R("r005", "Bandra Pasta House", "mumbai", "italian", "Bandra West", 2, "12:00", "23:00", "Hand-rolled pasta and a short wine list. Loud at dinner."),
  R("r006", "Chandni Tandoor", "delhi", "north indian", "Chandni Chowk", 2, "11:00", "23:00", "Old Delhi kebabs and breads from a clay oven."),
  R("r007", "Lutyens Table", "delhi", "continental", "Khan Market", 3, "12:00", "23:30", "A short seasonal menu, grilled mains and a long dessert list."),
  R("r008", "Lalbagh Dosa Co", "bangalore", "south indian", "Jayanagar", 1, "11:00", "22:30", "Crisp dosas, idlis and filter coffee, served quickly."),
  R("r009", "Koregaon Kitchen", "pune", "multi-cuisine", "Koregaon Park", 2, "12:00", "23:00", "Something for every table: Indian, Chinese and a few continental plates."),
  R("r010", "Pink City Thali", "jaipur", "rajasthani", "C-Scheme", 2, "12:00", "22:30", "Dal baati churma and laal maas, the way they are made at home."),
  R("r011", "Charminar Biryani House", "hyderabad", "hyderabadi", "Banjara Hills", 2, "12:00", "23:30", "Dum biryani cooked in sealed pots, with kebabs to start."),
  R("r012", "Marina Filter Coffee", "chennai", "south indian", "Besant Nagar", 1, "11:00", "22:30", "Banana-leaf meals, tiffin and strong filter coffee, near the beach."),
];
const GRID = Array.from({ length: 22 }, (_, i) => `${String(12 + Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`); // 12:00 to 22:30
const FACTS = ["Vegetarian dishes on every part of the menu", "Indoor and outdoor seating", "The table is held for 15 minutes", "Step-free entrance"];
const slugify = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
export const RESTAURANTS = SEED.map(({ open, close, ...r }) => ({ ...r, slug: slugify(r.name), hours: { open, close } }));

const NOT_FOUND = "We couldn't find a booking with that ID and email.";
const mins = (hhmm) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));
const hash = (s) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) >>> 0, 7);
const NUMBERS = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12 };
const NUM = `\\d{1,2}|${Object.keys(NUMBERS).join("|")}`;
const num = (w) => (/^\d+$/.test(w) ? Number(w) : NUMBERS[w]);
const WEEKDAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];
const ORDINALS = [["first", "pehla", "पहला", "1st"], ["second", "doosra", "dusra", "दूसरा", "2nd"], ["third", "teesra", "तीसरा", "3rd"], ["fourth", "chautha", "चौथा", "4th"]];

export function createApi({ now = () => Date.now(), mode = { requested: "cloud", active: "cloud", fallback_reason: null } } = {}) {
  let health = mode; // GET /api/health; `setMode` changes it, `false` makes the endpoint answer 404 like a server that predates it
  const bookings = new Map();
  const sessions = new Map();
  const answers = new Map(); // session_id -> [request_id, reply]: a retry gets the same answer
  const pins = new Map(); // "slug|date|time" -> "full" | "free"; tests use it to make a slot full or free
  const bySignature = new Map();
  let counter = 0;

  const ist = () => new Date(now() + 330 * 60000);
  const today = () => ist().toISOString().slice(0, 10);
  const nowMinutes = () => ist().getUTCHours() * 60 + ist().getUTCMinutes();
  const day = (n) => new Date(ist().getTime() + n * 864e5).toISOString().slice(0, 10);

  const slotTimes = (r) => GRID.filter((t) => mins(t) >= mins(r.hours.open) && mins(t) <= mins(r.hours.close) - 30);
  const booked = (r, date, time) => [...bookings.values()].filter((b) => b.status === "confirmed" && b.restaurant.id === r.id && b.date === date && b.time === time).length;
  function free(r, date, time) {
    if (date < today() || (date === today() && mins(time) <= nowMinutes())) return false;
    const pin = pins.get(`${r.slug}|${date}|${time}`);
    if (pin) return pin === "free";
    const peak = mins(time) >= 1170 && mins(time) <= 1290 ? 1 : 0; // 19:30 to 21:30
    return hash(`${r.id}${date}${time}`) % 5 + peak + booked(r, date, time) < 4;
  }
  const slotsFor = (r, date) => slotTimes(r).map((time) => ({ time, available: free(r, date, time) }));
  const nearest = (times, around, n = 3) => (around ? [...times].sort((a, b) => Math.abs(mins(a) - mins(around)) - Math.abs(mins(b) - mins(around))) : times).slice(0, n).sort();

  const view = (r, { date, time } = {}) => {
    const out = { ...r };
    if (date) {
      const open = slotsFor(r, date).filter((s) => s.available).map((s) => s.time);
      out.next_times = nearest(open, time);
      if (time) out.available = free(r, date, time);
    }
    return out;
  };
  const list = ({ city, cuisine, date, time }) => {
    const rows = RESTAURANTS.filter((r) => (!city || r.city === city) && (!cuisine || r.cuisine === cuisine)).map((r) => view(r, { date, time }));
    return date && time ? [...rows.filter((r) => r.available), ...rows.filter((r) => !r.available)] : rows;
  };

  // ---- the assistant ----
  const BLANK = () => ({ city: null, cuisine: null, date: null, time: null, party_size: null, customer_name: null, email: null, restaurant_id: null });
  const ASK = { city: "Which city should I book in?", party_size: "For how many people?", date: "Which date would you like?", time: "What time should I book?",
    customer_name: "What name should I save the booking under?", email: "What's your email address?" };
  const find = (id) => RESTAURANTS.find((r) => r.id === id) ?? null;
  // finished text, as the real backend writes it ("Saturday 19 December at 8:00 pm"): the page shows and speaks it as it is
  const WEEKDAY = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const MONTH = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const sayDate = (iso) => `${WEEKDAY[new Date(`${iso}T00:00:00Z`).getUTCDay()]} ${Number(iso.slice(8))} ${MONTH[Number(iso.slice(5, 7)) - 1]}`;
  const sayTime = (t) => `${Number(t.slice(0, 2)) % 12 || 12}:${t.slice(3)} ${Number(t.slice(0, 2)) < 12 ? "am" : "pm"}`;
  const when = (p) => `${p.restaurant}, ${sayDate(p.date)} at ${sayTime(p.time)}, for ${p.party_size}`;

  function chat({ session_id, text = "", set }) {
    const s = sessions.get(session_id) ?? { slots: BLANK(), stage: "collecting", proposal: null, unverified: new Set() };
    sessions.set(session_id, s);
    const slots = s.slots;
    const restaurant = () => find(slots.restaurant_id);
    const out = (o) => ({ reply: "", stage: s.stage, asking: null, lang: "en", slots: { ...slots }, proposal: null, alternatives: [], date_options: [],
      booking: null, cancelled_booking_id: null, restaurant: restaurant(), unverified: [...s.unverified].filter((k) => slots[k] != null), ...o });
    const low = text.toLowerCase().trim();

    if (s.stage === "awaiting_confirm" && !set && ["yes", "haan", "हाँ", "y", "yes.", "yes please", "sure", "ok", "book it"].includes(low)) {
      const p = s.proposal, r = find(p.restaurant_id);
      // the same session and the same proposal always give the same booking, like the real backend's idempotency key
      const sig = [session_id, r.id, p.date, p.time, p.party_size, p.customer_name.toLowerCase(), p.email.toLowerCase()].join("|");
      if (!bySignature.has(sig) && !free(r, p.date, p.time)) { s.stage = "collecting"; slots.time = null; s.proposal = null; return full(r, p.date, p.time); }
      const id = bySignature.get(sig) ?? `bk_${(0x4f7a91c2d000 + ++counter).toString(16)}`;
      bySignature.set(sig, id);
      if (!bookings.has(id)) bookings.set(id, { booking_id: id, status: "confirmed", restaurant: r, date: p.date, time: p.time, party_size: p.party_size, customer_name: p.customer_name, email: p.email });
      const booking = { booking_id: id, date: p.date, time: p.time, party_size: p.party_size };
      Object.assign(slots, BLANK());
      s.unverified.clear();
      s.stage = "done"; s.proposal = null;
      return out({ stage: "done", booking, restaurant: null, reply: `Done. Your booking is confirmed: ${when(p)}. Your booking ID is ${id}.` });
    }
    const hadProposal = s.stage === "awaiting_confirm";
    if (s.stage === "done") s.stage = "collecting";

    const was = { ...slots };
    if (set) {
      // like the real backend: a detail typed by hand is checked, and the whole request is refused with the fields named
      const bad = Object.entries(set).filter(([k, v]) => v != null && (
        (k === "customer_name" && (!/^[\p{L}\p{M}][\p{L}\p{M} .'-]*$/u.test(v) || /^(yes|no|unknown)$/i.test(v))) || (k === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)) ||
        (k === "party_size" && !(Number.isInteger(v) && v >= 1 && v <= 20)) || (k === "time" && !GRID.includes(v)))).map(([k]) => k);
      if (bad.length) return { error: "Invalid request", status: 400, details: bad.map((k) => ({ field: `set.${k}`, message: "not valid" })) };
      for (const [k, v] of Object.entries(set)) {
        if (k === "restaurant_id" && v == null) continue; // like the real backend, a null is ignored (only cuisine can be cleared)
        if (k === "restaurant_id") {
          const r = find(v);
          if (!r) return { error: "Unknown restaurant", status: 400 };
          slots.restaurant_id = r.id; slots.city = r.city;
        } else if (v != null || k === "cuisine") slots[k] = v;
      }
    }
    for (const k of Object.keys(set ?? {})) if (set[k] !== was[k]) s.unverified.delete(k); // a detail the person sets by hand is theirs
    const read0 = { ...slots };
    if (text && !set) read(low, text, slots, was, s);
    // like the real backend, a detail the rules could not read from the words is used but unverified; the mock marks what "maybe" fills in
    for (const k of ["date", "time", "party_size", "customer_name"]) if (slots[k] !== read0[k]) s.unverified[/\bmaybe\b/.test(low) ? "add" : "delete"](k);
    if (slots.restaurant_id && find(slots.restaurant_id).city !== slots.city) slots.restaurant_id = null; // a different city clears the restaurant
    if (hadProposal && JSON.stringify(was) !== JSON.stringify(slots)) s.proposal = null;

    if (slots.date) s.options = null;
    if (!slots.city) return ask("city");
    if (!slots.restaurant_id) {
      const rows = list({ city: slots.city, cuisine: slots.cuisine, date: slots.date, time: slots.time });
      s.stage = "collecting";
      return out({ asking: "restaurant", restaurants: rows, reply: rows.length ? `Which restaurant in ${CITIES[slots.city]}? ${rows.map((r, i) => `${i + 1}. ${r.name}`).join(", ")}.` : `I don't have a ${slots.cuisine} place in ${CITIES[slots.city]}. Want to try another cuisine?` });
    }
    if (!slots.date && s.options) { s.stage = "collecting"; return out({ asking: "date", date_options: s.options, reply: "Which day do you mean?" }); }
    for (const k of ["party_size", "date", "time", "customer_name", "email"]) if (slots[k] == null) return ask(k);
    const r = restaurant();
    if (!free(r, slots.date, slots.time)) return full(r, slots.date, slots.time);
    s.stage = "awaiting_confirm";
    s.proposal = { restaurant: r.name, restaurant_id: r.id, city: r.city, date: slots.date, time: slots.time, party_size: slots.party_size, customer_name: slots.customer_name, email: slots.email };
    return out({ proposal: s.proposal, reply: `Please confirm: ${when(s.proposal)}, under the name ${slots.customer_name}, email ${slots.email}. Shall I book it? (yes / no)` });

    function ask(key) { s.stage = "collecting"; return out({ asking: key, reply: ASK[key] }); }
    function full(r, date, time) {
      const others = list({ city: r.city, date, time }).filter((x) => x.id !== r.id && x.available);
      const times = nearest(slotsFor(r, date).filter((x) => x.available).map((x) => x.time), time);
      slots.time = null;
      return out({ stage: "collecting", asking: "time", alternatives: times, restaurants: others, proposal: null,
        reply: `${sayTime(time)} on ${sayDate(date)} is full at ${r.name}. ${times.length ? `Free times there: ${times.map(sayTime).join(", ")}.` : "No other times that day."}` });
    }
  }

  function read(low, raw, slots, was, s) {
    const email = raw.match(/[^\s@]+@[^\s@]+\.[^\s@]+/);
    if (email) slots.email = email[0];
    for (const c of Object.keys(CITIES)) if (low.includes(c)) { if (slots.city !== c) slots.restaurant_id = null; slots.city = c; }
    for (const c of new Set(RESTAURANTS.map((r) => r.cuisine))) if (low.includes(c)) slots.cuisine = c;
    if (low.includes("any cuisine")) slots.cuisine = null;
    if (/\btoday\b|\baaj\b/.test(low)) slots.date = day(0);
    if (/\btomorrow\b|\bkal\b/.test(low)) slots.date = day(1);
    const later = (name) => day((WEEKDAYS.indexOf(name) - ist().getUTCDay() + 6) % 7 + 1); // the next one, never today
    const days = WEEKDAYS.filter((d) => new RegExp(`\\b${d}\\b`).test(low));
    if (days.length === 1) { slots.date = later(days[0]); s.options = null; }
    else if (days.length === 2 && /\bor\b/.test(low)) s.options = days.map(later).sort();
    const iso = low.match(/\b(\d{4}-\d{2}-\d{2})\b/);
    if (iso) slots.date = iso[1];
    const t = low.match(new RegExp(`\\b(?:at|around)\\s+(${NUM})(?::(\\d{2}))?\\s*(am|pm)?`)) ?? low.match(/\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b/);
    if (t) { let h = num(t[1]); if (t[3] === "pm" && h < 12) h += 12; else if (!t[3] && h < 11) h += 12; slots.time = `${String(h).padStart(2, "0")}:${t[2] ?? "00"}`; }
    const g = low.match(new RegExp(`\\b(?:for|table of|make it)\\s+(${NUM})\\b(?!:)(?!\\s*(?:am|pm))`)) ?? low.match(new RegExp(`\\b(${NUM})\\s*(?:people|persons|guests|log|of us)\\b`));
    if (g) slots.party_size = num(g[1]);
    const nm = raw.match(/\bname (?:is|to)\s+([\p{L}][\p{L} .'-]*?)(?=\s*(?:,|$|\band\b|\bemail\b))/iu);
    if (nm) slots.customer_name = nm[1].trim();
    if (was.restaurant_id == null || !slots.restaurant_id || low.includes("change")) {
      const rows = list({ city: slots.city, cuisine: slots.cuisine });
      const n = ORDINALS.findIndex((o) => o.some((w) => low.includes(w)));
      const byName = rows.find((r) => low.includes(r.name.toLowerCase()) || r.name.toLowerCase().split(" ").some((w) => w.length > 5 && low.includes(w)));
      const pick = byName ?? (n >= 0 && s.shown?.[n]) ?? null;
      if (pick) { slots.restaurant_id = pick.id; slots.city = pick.city; }
      s.shown = rows;
    }
    const asked = !email && !t && !g && !iso && !nm && !days.length && was.customer_name == null && slots.restaurant_id && slots.party_size != null && slots.date && slots.time;
    if (asked && !/^(yes|no|haan)$/.test(low) && raw.trim().length < 60) slots.customer_name = raw.trim();
  }

  const lookup = (b) => ({ booking_id: b.booking_id, status: b.status, restaurant: view(b.restaurant), date: b.date, time: b.time, party_size: b.party_size, customer_name: b.customer_name });

  function handle(method, rawUrl, body = {}) {
    const url = new URL(rawUrl, "http://mock");
    const q = (k) => url.searchParams.get(k) || undefined;
    const path = url.pathname;
    const ok = (b) => ({ status: 200, body: b });
    const err = (status, error) => ({ status, body: { error } });
    const bad = ["date", "time"].find((k) => q(k) && !(k === "date" ? /^\d{4}-\d{2}-\d{2}$/ : /^\d{2}:\d{2}$/).test(q(k)));
    if (method === "GET" && bad) return err(400, `${bad} is not valid`);

    if (method === "GET" && path === "/api/health") return health ? ok({ status: "ok", mode: health, phone: false }) : err(404, "not found");
    if (method === "GET" && path === "/api/cities") {
      const n = {};
      for (const r of RESTAURANTS) n[r.city] = (n[r.city] ?? 0) + 1;
      return ok(Object.keys(n).sort().map((id) => ({ id, name: CITIES[id], restaurants: n[id] })));
    }
    if (method === "GET" && path === "/api/restaurants") return ok(list({ city: q("city")?.toLowerCase(), cuisine: q("cuisine")?.toLowerCase(), date: q("date"), time: q("time") }));
    const one = path.match(/^\/api\/restaurants\/([\w-]+)$/);
    if (method === "GET" && one) {
      const r = RESTAURANTS.find((x) => x.slug === one[1]);
      if (!r) return err(404, "Restaurant not found");
      return ok({ ...view(r, { date: q("date") }), facts: [`Open ${r.hours.open} to ${r.hours.close}`, ...FACTS.slice(hash(r.id) % 2, hash(r.id) % 2 + 2), "A made-up restaurant for this demo"], ...(q("date") ? { slots: slotsFor(r, q("date")) } : {}) });
    }
    if (method === "POST" && path === "/api/bookings/lookup") {
      const b = bookings.get(body.booking_id);
      return b && b.email.toLowerCase() === String(body.email ?? "").trim().toLowerCase() ? ok(lookup(b)) : err(404, NOT_FOUND);
    }
    const cancel = path.match(/^\/api\/bookings\/(\w+)\/cancel$/);
    if (method === "PATCH" && cancel) {
      const b = bookings.get(cancel[1]);
      if (!b || b.email.toLowerCase() !== String(body.email ?? "").trim().toLowerCase()) return err(404, NOT_FOUND);
      b.status = "cancelled";
      return ok({ message: "Booking cancelled successfully", booking_id: b.booking_id, status: "cancelled" });
    }
    if (method === "GET" && path === "/api/bookings") return err(403, "Staff only");
    if (method === "POST" && path === "/api/agent/chat") {
      if (String(body.text ?? "").includes("fail")) return err(500, "Internal error");
      const hit = body.request_id && answers.get(body.session_id);
      if (hit && hit[0] === body.request_id) return ok(hit[1]);
      if (String(body.text ?? "").toLowerCase().includes("next friday")) return ok({ ...chat({ session_id: body.session_id }), asking: "date", date_options: [day(1), day(8)], reply: "Do you mean this Friday or the one after?" });
      const r = chat(body);
      if (r.error) return { status: r.status, body: { error: r.error, ...(r.details ? { details: r.details } : {}) } };
      if (body.request_id) answers.set(body.session_id, [body.request_id, r]);
      return ok(r);
    }
    return err(404, "not found");
  }

  return {
    handle,
    /** How GET /api/health reports the mode (`{ requested, active, fallback_reason }`), or `false` for a server without that endpoint. */
    setMode: (m) => { health = m; },
    /** Make a slot full or free whatever the booked count says (used by tests and demos). */
    pin: (slug, date, time, state) => pins.set(`${slug}|${date}|${time}`, state),
    bookings,
    today,
  };
}
