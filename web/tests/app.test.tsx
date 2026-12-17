import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "../src/App";
import type { ChatReply, Slots } from "../src/api";
import { formatDate, formatTime, friendly } from "../src/format";
import type { SpeechHandlers, SpeechInput, SpeechOutput } from "../src/speech";

const NONE: Slots = { city: null, cuisine: null, date: null, time: null, party_size: null, customer_name: null, email: null };
const FULL: Slots = { ...NONE, city: "pune", date: "2026-12-19", time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" };
const PROPOSAL = { restaurant: "Koregaon Kitchen", city: "pune", date: "2026-12-19", time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" };
const reply = (o: Partial<ChatReply>): ChatReply => ({
  reply: "ok", stage: "collecting", asking: null, lang: "en", slots: NONE, proposal: null, alternatives: [], date_options: [], booking: null, cancelled_booking_id: null, ...o });
const toConfirm = reply({ reply: "Shall I book it?", stage: "awaiting_confirm", slots: FULL, proposal: PROPOSAL });
const done = reply({ reply: "Done.", stage: "done", booking: { booking_id: "bk_0123456789ab", date: "2026-12-19", time: "20:00", party_size: 4 } });

let calls: { url: string; method: string; body: any }[];
let queue: (object | "down" | 500)[];
beforeEach(() => {
  calls = []; queue = [];
  localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    calls.push({ url, method: init.method!, body: JSON.parse(String(init.body)) });
    const next = queue.shift();
    if (next === "down") throw new TypeError("Failed to fetch");
    if (next === 500) return new Response("{}", { status: 500 });
    return new Response(JSON.stringify(next ?? reply({})), { status: 200 });
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function fakeSpeech() {
  let h: SpeechHandlers | null = null;
  const input: SpeechInput = { supported: true, start: vi.fn((_l, x) => { h = x; }), stop: vi.fn(), abort: vi.fn() };
  const output: SpeechOutput = { supported: true, speak: vi.fn(), stop: vi.fn() };
  return { input, output, fire: (f: (h: SpeechHandlers) => void) => act(() => f(h!)) };
}
const type = async (u: ReturnType<typeof userEvent.setup>, text: string) => u.type(screen.getByRole("textbox", { name: "Speak or type" }), text + "{Enter}");
const card = () => within(screen.getByRole("complementary"));

test("formats dates, times and agent replies", () => {
  const y = new Date().getFullYear();
  expect(formatDate(`${y}-12-19`, "en")).toMatch(/^\w{3} 19 Dec$/);
  expect(formatDate(`${y + 1}-01-02`, "en")).toContain(String(y + 1));
  expect([formatTime("20:00", "en"), formatTime("12:30", "en"), formatTime("00:00", "en")]).toEqual(["8:00 pm", "12:30 pm", "12:00 am"]);
  expect(friendly("pune में, 20:00 बजे", "hi")).toBe("पुणे में, रात 8:00 बजे");
  expect(friendly("in pune, email a@pune.com, ID bk_201530123456", "en")).toBe("in Pune, email a@pune.com, ID bk_201530123456");
});

test("typing sends the text and fills the card; Confirm waits for the proposal", async () => {
  const u = userEvent.setup();
  queue = [reply({ reply: "What name?", asking: "customer_name", slots: { ...FULL, customer_name: null, email: null } }), toConfirm];
  render(<App {...fakeSpeech()} />);
  await type(u, "table in pune");
  expect(await screen.findByText("What name?")).toBeInTheDocument();
  expect(calls[0]!.body).toMatchObject({ text: "table in pune" });
  expect(card().getByRole("button", { name: /City Pune/ })).toBeInTheDocument();
  expect(card().getByRole("button", { name: "Confirm booking" })).toBeDisabled();
  await type(u, "Asha Rao");
  await screen.findByText("Shall I book it?");
  expect(card().getAllByRole("button", { name: "Confirm booking" }).at(-1)).toBeEnabled();
  expect(calls[1]!.body.session_id).toBe(calls[0]!.body.session_id);
});

test("shows a ticket only after the API returns a booking, then cancels with the email", async () => {
  const u = userEvent.setup();
  queue = [toConfirm, 500, done, { message: "ok", status: "cancelled" }];
  render(<App {...fakeSpeech()} />);
  await type(u, "everything");
  await screen.findByText("Shall I book it?");
  await u.click(card().getAllByRole("button", { name: "Confirm booking" }).at(-1)!);
  expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong");
  expect(screen.queryByText("Booked")).toBeNull();
  await u.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("bk_0123456789ab")).toBeInTheDocument();
  expect(calls.slice(1, 3).map((c) => c.body.text)).toEqual(["yes", "yes"]);
  expect(card().getByText("Koregaon Kitchen")).toBeInTheDocument();

  await u.click(screen.getByRole("button", { name: "Cancel booking" }));
  expect(calls).toHaveLength(3); // asks first
  await u.click(screen.getByRole("button", { name: "Yes, cancel" }));
  expect(await screen.findByText("Cancelled")).toBeInTheDocument();
  expect(calls[3]).toMatchObject({ url: "/api/bookings/bk_0123456789ab/cancel", method: "PATCH", body: { email: "asha@example.com" } });

  await u.click(screen.getByRole("button", { name: "New booking" }));
  expect(screen.getByRole("heading", { name: "Where would you like to eat?" })).toBeInTheDocument();
  await type(u, "again");
  await waitFor(() => expect(calls).toHaveLength(5));
  expect(calls[4]!.body.session_id).not.toBe(calls[0]!.body.session_id);
});

test("a failed cancel says the booking still stands", async () => {
  const u = userEvent.setup();
  queue = [toConfirm, done, 500];
  render(<App {...fakeSpeech()} />);
  await type(u, "everything");
  await screen.findByText("Shall I book it?");
  await type(u, "yes");
  await u.click(await screen.findByRole("button", { name: "Cancel booking" }));
  await u.click(screen.getByRole("button", { name: "Yes, cancel" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("still stands");
  expect(screen.queryByText("Cancelled")).toBeNull();
});

test("editing a row and tapping a choice send `set`, not text", async () => {
  const u = userEvent.setup();
  queue = [toConfirm, reply({ reply: "Full.", asking: "time", slots: { ...FULL, time: null }, alternatives: ["19:30"] }), toConfirm];
  render(<App {...fakeSpeech()} />);
  await type(u, "everything");
  await screen.findByText("Shall I book it?");
  await u.click(card().getByRole("button", { name: /Guests 4/ }));
  await u.selectOptions(screen.getByLabelText("Guests"), "6");
  await u.click(screen.getByRole("button", { name: "Save" }));
  await u.click(await screen.findByRole("button", { name: "7:30 pm" }));
  await waitFor(() => expect(calls).toHaveLength(3));
  expect(calls[1]!.body).toMatchObject({ text: "", set: { party_size: 6 } });
  expect(calls[2]!.body).toMatchObject({ text: "", set: { time: "19:30" } });
});

test("network failure offers a retry of the same message", async () => {
  const u = userEvent.setup();
  queue = ["down", reply({ reply: "Which city?" })];
  render(<App {...fakeSpeech()} />);
  await type(u, "hello");
  expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach the server");
  await u.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("Which city?")).toBeInTheDocument();
  expect(calls[1]!.body).toEqual(calls[0]!.body);
  expect(screen.getAllByText("hello")).toHaveLength(1);
});

test("speech: interim text shows, the final text is sent, and talking stops the spoken reply", async () => {
  const u = userEvent.setup();
  const s = fakeSpeech();
  render(<App {...s} />);
  await u.click(screen.getByRole("button", { name: "Speak" }));
  s.fire((h) => h.onInterim("table for"));
  expect(screen.getByDisplayValue("table for")).toBeInTheDocument();
  expect(calls).toHaveLength(0);
  s.fire((h) => { h.onFinal("table for two"); h.onEnd(); });
  await waitFor(() => expect(s.output.speak).toHaveBeenCalled());
  expect(calls[0]!.body.text).toBe("table for two");
  vi.mocked(s.output.stop).mockClear();
  await u.click(screen.getByRole("button", { name: "Interrupt and speak" }));
  expect(s.output.stop).toHaveBeenCalled();
  s.fire((h) => { h.onError("permission"); h.onEnd(); });
  expect(screen.getByText(/Microphone access is blocked/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Speak" })).toBeEnabled();
});

test("muted replies are not spoken", async () => {
  const u = userEvent.setup();
  const s = fakeSpeech();
  render(<App {...s} />);
  await u.click(screen.getByRole("button", { name: "Mute spoken replies" }));
  await type(u, "hi");
  await screen.findByText("ok");
  expect(s.output.speak).not.toHaveBeenCalled();
});

test("language switch translates the UI and the confirmation word", async () => {
  const u = userEvent.setup();
  queue = [{ ...toConfirm, lang: "hi" }, done];
  render(<App {...fakeSpeech()} />);
  await u.click(screen.getByRole("button", { name: "हिंदी" }));
  expect(screen.getByRole("heading", { name: "आज कहाँ खाना है?" })).toBeInTheDocument();
  expect(document.documentElement.lang).toBe("hi");
  await u.type(screen.getByRole("textbox", { name: "बोलें या टाइप करें" }), "टेबल{Enter}");
  await screen.findByText("Shall I book it?");
  await u.click(screen.getAllByRole("button", { name: "बुकिंग पक्की करें" }).at(-1)!);
  await waitFor(() => expect(calls[1]?.body.text).toBe("हाँ"));
});

test("without speech recognition, typing still works and a note explains", () => {
  const s = fakeSpeech();
  render(<App input={{ ...s.input, supported: false }} output={s.output} />);
  expect(screen.getByText(/This browser can't listen/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Speak" })).toBeNull();
  expect(screen.getByRole("textbox", { name: "Speak or type" })).toBeEnabled();
});

test("a retry after a lost answer repeats the same request, so the booking still shows", async () => {
  const u = userEvent.setup();
  queue = [toConfirm, "down", done];
  render(<App {...fakeSpeech()} />);
  await type(u, "table in pune");
  await screen.findByText("Shall I book it?");
  await u.click(card().getAllByRole("button", { name: "Confirm booking" })[0]!);
  await u.click(within(await screen.findByRole("alert")).getByRole("button"));
  expect(await screen.findByText("bk_0123456789ab")).toBeInTheDocument();
  expect(calls[2]!.body).toEqual(calls[1]!.body);
  expect(calls[1]!.body.request_id).not.toBe(calls[0]!.body.request_id);
});

test("cancelling through the chat updates the ticket, but only for that booking", async () => {
  const u = userEvent.setup();
  queue = [toConfirm, done, reply({ reply: "Other cancelled.", stage: "done", cancelled_booking_id: "bk_ffffffffffff" }),
    reply({ reply: "It is cancelled.", stage: "done", slots: { ...NONE, email: "asha@example.com" }, cancelled_booking_id: "bk_0123456789ab" })];
  render(<App {...fakeSpeech()} />);
  for (const x of ["table in pune", "yes"]) { await type(u, x); await waitFor(() => expect(screen.getByRole("textbox", { name: "Speak or type" })).toHaveValue("")); }
  await screen.findByText("bk_0123456789ab");
  await type(u, "cancel the other one");
  await screen.findByText("Other cancelled.");
  expect(card().getByRole("button", { name: "Cancel booking" })).toBeInTheDocument();
  await type(u, "cancel this");
  await screen.findByText("It is cancelled.");
  expect(card().getByText("Cancelled")).toBeInTheDocument();
  expect(card().queryByRole("button", { name: "Cancel booking" })).not.toBeInTheDocument();
});

test("cuisine can go back to Any", async () => {
  const u = userEvent.setup();
  queue = [reply({ slots: { ...NONE, cuisine: "italian" } }), reply({ reply: "Which city?" })];
  render(<App {...fakeSpeech()} />);
  await type(u, "italian please");
  await u.click(await card().findByRole("button", { name: /Cuisine Italian/ }));
  await u.selectOptions(card().getByRole("combobox"), "Any");
  await u.click(card().getByRole("button", { name: "Save" }));
  await screen.findByText("Which city?");
  expect(calls[1]!.body).toMatchObject({ text: "", set: { cuisine: null } });
});
