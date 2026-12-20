// The assistant's mode in the footer, and the details it could not check marked on the booking form.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "../src/App";
import { parseHealth } from "../src/api";
import { NONE, NOW, backend, heading, open, reply, restaurant, voiceRig } from "./helpers";

const KK = "/pune/koregaon-kitchen";
const SAT = "2026-12-19";
let be: ReturnType<typeof backend>;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
  localStorage.clear(); sessionStorage.clear();
  document.title = "";
  be = backend();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); vi.useRealTimers(); });

const mode = (requested: string, active: string, fallback_reason: string | null = null) => ({ requested, active, fallback_reason });
const footer = () => screen.getByRole("contentinfo");
const healthCalls = () => be.calls.filter((c) => c.url === "/api/health");
/** The badge, once the page is up and the health answer has had its turn. */
const settle = async () => { await heading(/./); await waitFor(() => expect(healthCalls().length).toBeGreaterThan(0)); await new Promise((r) => setTimeout(r, 20)); };

// ---- the badge ----

test.each([
  ["cloud", "Cloud mode"], ["local", "Local mode (offline)"], ["rules", "Rules only"],
] as const)("the footer says %s mode, quietly, with no note", async (m, text) => {
  be.api.setMode(mode(m, m));
  open("/");
  expect(await within(footer()).findByText(text)).toBeInTheDocument();
  expect(footer().querySelector(".mode")).toHaveAttribute("data-mode", m);
  expect(footer().querySelector(".mode-note")).toBeNull();
  expect(footer().textContent).not.toMatch(/unavailable/);
});

test("when the asked-for mode could not start, the footer says which is running and why in a fixed phrase, never the server's reason", async () => {
  be.api.setMode(mode("local", "rules", "model files missing at /Users/someone/models/qwen (ImportError: mlx)"));
  open("/");
  expect(await within(footer()).findByText("Rules only")).toBeInTheDocument();
  expect(within(footer()).getByText("Local mode unavailable, using rules")).toBeInTheDocument();
  expect(document.body.textContent).not.toMatch(/ImportError|qwen|someone/);
  cleanup();
  be.api.setMode(mode("cloud", "rules", "GROQ_API_KEY is not set"));
  open("/");
  expect(await within(footer()).findByText("Cloud mode unavailable, using rules")).toBeInTheDocument();
  expect(document.body.textContent).not.toMatch(/GROQ_API_KEY/);
});

test("health is asked once at the start, and not again when the person moves between pages", async () => {
  be.api.setMode(mode("cloud", "cloud"));
  const { u } = open("/");
  await within(footer()).findByText("Cloud mode");
  await u.click(screen.getAllByRole("link", { name: "My booking" })[0]!);
  await heading("Find your booking");
  expect(healthCalls()).toHaveLength(1);
  expect(within(footer()).getByText("Cloud mode")).toBeInTheDocument();
});

test.each([
  ["a server without the endpoint (404)", () => be.api.setMode(false)],
  ["a server error (500)", () => be.fail.push({ match: /\/api\/health/, result: 500 })],
  ["no connection", () => be.fail.push({ match: /\/api\/health/, result: "down" })],
])("no badge when health fails: %s, and the page works", async (_name, arrange) => {
  arrange();
  open("/");
  await settle();
  expect(footer().querySelector(".mode")).toBeNull();
  expect(within(footer()).getByText("Demo: the restaurants are made up.")).toBeInTheDocument();
  expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
});

test.each([
  ["no mode", {}], ["a null mode", { mode: null }], ["an unknown active mode", { mode: { requested: "cloud", active: "quantum" } }],
  ["not an object", "ok"],
])("no badge when health says something unexpected: %s", async (_name, body) => {
  expect(parseHealth(body)).toBeNull();
  be.api.setMode(body as any);
  open("/");
  await settle();
  expect(footer().querySelector(".mode")).toBeNull();
});

test("an unknown asked-for mode is read as the running one: no note", () => {
  expect(parseHealth({ mode: { requested: "elsewhere", active: "local" } })).toEqual({ requested: "local", active: "local" });
  expect(parseHealth({ mode: { active: "rules" } })).toEqual({ requested: "rules", active: "rules" });
});

test("Hindi: every mode, the fallback note, and the language switch changes them", async () => {
  localStorage.setItem("vaiu-lang", "hi");
  for (const [m, text] of [["cloud", "क्लाउड मोड"], ["local", "लोकल मोड (ऑफ़लाइन)"], ["rules", "केवल नियम"]] as const) {
    be.api.setMode(mode(m, m));
    open("/");
    expect(await within(footer()).findByText(text)).toBeInTheDocument();
    cleanup();
  }
  be.api.setMode(mode("local", "rules", "no files"));
  const { u } = open("/");
  expect(await within(footer()).findByText("लोकल मोड उपलब्ध नहीं, नियमों से काम चल रहा है")).toBeInTheDocument();
  expect(within(footer()).getByText("केवल नियम")).toBeInTheDocument();
  await u.click(screen.getByRole("button", { name: "English" }));
  expect(await within(footer()).findByText("Local mode unavailable, using rules")).toBeInTheDocument();
});

// ---- the marks on the booking form ----

function page(opts: Parameters<typeof voiceRig>[0] = { supported: false }, path = `${KK}/book`) {
  const v = voiceRig(opts);
  window.history.replaceState(null, "", path);
  const u = userEvent.setup();
  const view = render(<StrictMode><App input={v.input} output={v.output} /></StrictMode>);
  return { u, v, ...view };
}
const ready = async (opts?: Parameters<typeof voiceRig>[0]) => {
  for (const time of ["19:00", "20:00", "21:00"]) for (const d of [SAT, "2026-12-20", "2026-12-19"]) be.api.pin("koregaon-kitchen", d, time, "free");
  const p = page(opts);
  await waitFor(() => expect(document.querySelector("h1")?.textContent).toBeTruthy());
  await waitFor(() => expect(be.chatCalls().length).toBeGreaterThan(0));
  await waitFor(() => expect(document.querySelector("[data-state]")).toHaveAttribute("data-state", "idle"));
  return p;
};
const group = (k: string) => document.querySelector(`[data-field="${k}"]`) as HTMLElement;
const marked = () => ["guests", "date", "time", "name", "email"].filter((k) => group(k).hasAttribute("data-check"));
const say = async (u: ReturnType<typeof userEvent.setup>, text: string) => {
  const box = screen.getByRole("textbox", { name: /Type a whole sentence|पूरा वाक्य टाइप करें/ });
  await u.type(box, `${text}{Enter}`);
};

test("details the assistant could not check are marked; an edit or a later reply clears each mark", async () => {
  const { u } = await ready();
  expect(marked()).toEqual([]);
  await say(u, "maybe Saturday at eight, four of us");
  await waitFor(() => expect(marked()).toEqual(["guests", "date", "time"]));
  expect(within(group("date")).getByText("Check this")).toBeInTheDocument();
  expect(within(group("name")).queryByText("Check this")).toBeNull();
  // the field is described by its mark, for a screen reader
  expect(screen.getByLabelText("Date")).toHaveAccessibleDescription(/Check this\. I wasn't sure I heard this right\. Please check it\./);
  expect(screen.getByLabelText("Time")).toHaveAccessibleDescription(/Check this/);
  expect(screen.getByRole("group", { name: "Guests" })).toHaveAccessibleDescription(/Check this/);

  // a later reply that no longer lists the date clears it; the others stay
  await say(u, "Sunday");
  await waitFor(() => expect(marked()).toEqual(["guests", "time"]));
  expect(screen.getByLabelText("Date")).not.toHaveAccessibleDescription(/Check this/);

  // editing a field by hand clears its mark at once, and the server agrees afterwards
  await u.selectOptions(screen.getByLabelText("Time"), "19:00");
  expect(marked()).toEqual(["guests"]);
  await u.click(screen.getByRole("button", { name: "One guest more" }));
  expect(marked()).toEqual([]);
  await waitFor(() => expect(be.chatCalls().at(-1)!.body.set).toMatchObject({ party_size: 5 }));
  await new Promise((r) => setTimeout(r, 30));
  expect(marked()).toEqual([]);
});

test("a typed name or email clears its mark on the first keystroke", async () => {
  const { u } = await ready();
  be.said.push(reply({
    reply: "What's your email address?", asking: "email", unverified: ["customer_name"],
    slots: { ...NONE, city: "pune", restaurant_id: "r009", date: SAT, time: "20:00", party_size: 4, customer_name: "Asha Rao" }, restaurant: restaurant("koregaon-kitchen"),
  }));
  await say(u, "name is Asha Rao");
  await waitFor(() => expect(marked()).toEqual(["name"]));
  await u.type(screen.getByLabelText("Name"), "x");
  expect(marked()).toEqual([]);
});

test("slots the form does not show, an empty field, and unexpected values are ignored", async () => {
  const { u } = await ready();
  be.said.push(reply({
    reply: "ok", asking: "email", unverified: ["city", "cuisine", "booking_id", "email", "party_size", 7 as any, null as any, "constructor", "__proto__"],
    slots: { ...NONE, city: "pune", restaurant_id: "r009", date: SAT, time: "20:00", party_size: 4 }, restaurant: restaurant("koregaon-kitchen"),
  }));
  await say(u, "hello");
  await waitFor(() => expect(group("guests")).toHaveTextContent("4"));
  expect(marked()).toEqual(["guests"]); // email is empty: nothing to check there
});

test.each([["a missing unverified", {}], ["a null one", { unverified: null as any }], ["a string", { unverified: "date" as any }]])("%s changes nothing on the form", async (_n, extra) => {
  const { u } = await ready();
  be.said.push(reply({
    reply: "ok", asking: "email", ...extra,
    slots: { ...NONE, city: "pune", restaurant_id: "r009", date: SAT, time: "20:00", party_size: 4 }, restaurant: restaurant("koregaon-kitchen"),
  }));
  await say(u, "hello");
  await waitFor(() => expect(group("guests")).toHaveTextContent("4"));
  expect(marked()).toEqual([]);
  expect(document.querySelector(".vcheck")).toBeNull();
});

test("a field the person edits while a reply is on its way keeps their value and shows no mark", async () => {
  const { u } = await ready();
  let release!: () => void;
  be.gate.hold = new Promise<void>((r) => { release = r; });
  be.said.push(reply({
    reply: "ok", asking: "email", unverified: ["time", "date"],
    slots: { ...NONE, city: "pune", restaurant_id: "r009", date: SAT, time: "20:00", party_size: 4 }, restaurant: restaurant("koregaon-kitchen"),
  }));
  const held = { ...NONE, city: "pune", restaurant_id: "r009", date: SAT, party_size: 4 };
  be.chat.push(reply({ reply: "ok", asking: "email", unverified: ["date"], slots: { ...held, time: "19:00" }, restaurant: restaurant("koregaon-kitchen") })); // the answer to the time the person picks
  await say(u, "hello");
  await u.selectOptions(screen.getByLabelText("Time"), "19:00"); // the person's own choice, made while the answer is on its way
  release();
  await waitFor(() => expect(marked()).toEqual(["date"]));
  expect(screen.getByLabelText("Time")).toHaveValue("19:00");
});

test("Hindi: the mark and its description are in Hindi", async () => {
  localStorage.setItem("vaiu-lang", "hi");
  const { u } = await ready();
  await say(u, "maybe kal at 8 pm, for 4");
  await waitFor(() => expect(marked().length).toBeGreaterThan(0));
  const mark = within(group(marked()[0]!)).getByText("जांच लें");
  expect(mark).toBeInTheDocument();
  expect(mark).toHaveAttribute("title", "मुझे पक्का नहीं कि यह सही सुना। कृपया जांच लें।");
  expect(document.body.textContent).not.toMatch(/Check this/);
  const control = group(marked()[0]!).querySelector("select, input, [role=group]")!;
  expect(control).toHaveAccessibleDescription(/जांच लें/);
});

test("the marks do not stand in for the read-back: the confirm step and the proposal are as before", async () => {
  const { u } = await ready();
  await say(u, "maybe Saturday at eight, four of us, name is Asha Rao, email is asha@example.com");
  expect(await screen.findByRole("heading", { name: "Check and confirm" })).toBeInTheDocument();
  expect(marked()).toEqual(["guests", "date", "time", "name"]);
  expect(be.api.bookings.size).toBe(0); // marking confirms nothing
  expect(screen.getByRole("button", { name: /Confirm/ })).toBeEnabled();
});
