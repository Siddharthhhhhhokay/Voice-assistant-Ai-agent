// The assistant: the chat from before the screens existed, now a panel beside them. Same behaviour, same checks.
// What was the booking card (rows to edit, the ticket in the side column) is now a set of screens: see screens.test.tsx.
import { cleanup, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { findTime, formatDate, formatTime, friendly } from "../src/format";
import { NONE, NOW, TODAY, TOMORROW, backend, heading, open, openAssistant, reply, restaurant, waitPath } from "./helpers";

const KK = restaurant("koregaon-kitchen");
const FULL = { ...NONE, city: "pune", date: TOMORROW, time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" };
const PROPOSAL = { restaurant: "Koregaon Kitchen", city: "pune", date: TOMORROW, time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" };
const toConfirm = reply({ reply: "Shall I book it?", stage: "awaiting_confirm", slots: FULL, proposal: PROPOSAL });
const done = reply({ reply: "Done.", stage: "done", booking: { booking_id: "bk_0123456789ab", date: TOMORROW, time: "20:00", party_size: 4 } });

let be: ReturnType<typeof backend>;
const seedBooking = (status = "confirmed") => be.api.bookings.set("bk_0123456789ab", {
  booking_id: "bk_0123456789ab", status, restaurant: KK, date: TOMORROW, time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" });

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
  localStorage.clear(); sessionStorage.clear();
  be = backend();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

const say = async (u: ReturnType<typeof open>["u"], text: string) => {
  const box = screen.getByRole("textbox", { name: "Speak or type" });
  await u.type(box, text + "{Enter}");
};

test("formats dates and times; agent replies are shown as they are, apart from a lower-case city", () => {
  expect(formatDate(`${TODAY.slice(0, 4)}-12-19`, "en")).toMatch(/^\w{3} 19 Dec$/);
  expect(formatDate("2027-01-02", "en")).toContain("2027");
  expect([formatTime("20:00", "en"), formatTime("12:30", "en"), formatTime("00:00", "en")]).toEqual(["8:00 pm", "12:30 pm", "12:00 am"]);
  expect(friendly("pune में, रात 8:00 बजे", "hi")).toBe("पुणे में, रात 8:00 बजे");
  expect(friendly("Booked 12:30 pm and 10:00 am, Saturday 19 December", "en")).toBe("Booked 12:30 pm and 10:00 am, Saturday 19 December"); // already said the way people say it
  expect(friendly("in pune, email a@pune.com, ID bk_201530123456", "en")).toBe("in Pune, email a@pune.com, ID bk_201530123456");
});

test("a time said the way formatTime says it is found again, in both languages", () => {
  for (const lang of ["en", "hi"] as const)
    for (const t of ["00:30", "02:00", "08:00", "11:30", "12:00", "12:30", "13:00", "15:30", "16:00", "19:30", "20:00", "22:30"])
      expect(findTime(`Saturday 19 December: ${formatTime(t, lang)} is full`), `${lang} ${t}`).toBe(t);
  expect(findTime("no time here")).toBeNull();
});

test("typing sends the text; the Confirm button appears only with a proposal", async () => {
  be.chat.push(reply({ reply: "What name?", asking: "customer_name", slots: { ...FULL, customer_name: null, email: null } }), toConfirm);
  const { u } = open("/");
  const panel = await openAssistant(u);
  await say(u, "table in pune");
  expect(await within(panel).findByText("What name?")).toBeInTheDocument();
  expect(be.chatCalls()[0]!.body).toMatchObject({ text: "table in pune" });
  await waitPath(/^\/pune/); // what was said shows on the screens
  expect(within(panel).queryByRole("button", { name: "Confirm booking" })).toBeNull();
  await say(u, "Asha Rao");
  await within(panel).findByText("Shall I book it?");
  expect(within(panel).getByRole("button", { name: "Confirm booking" })).toBeEnabled();
  expect(be.chatCalls()[1]!.body.session_id).toBe(be.chatCalls()[0]!.body.session_id);
});

test("a ticket appears only after the API returns a booking; cancelling sends the email; New booking starts over", async () => {
  seedBooking();
  be.chat.push(toConfirm, 500, done);
  const { u } = open("/");
  const panel = await openAssistant(u);
  await say(u, "everything");
  await within(panel).findByText("Shall I book it?");
  await u.click(within(panel).getByRole("button", { name: "Confirm booking" }));
  expect(await within(panel).findByRole("alert")).toHaveTextContent("Something went wrong");
  expect(screen.queryByText("bk_0123456789ab")).toBeNull();
  await u.click(within(panel).getByRole("button", { name: "Try again" }));
  expect(await screen.findByText("bk_0123456789ab")).toBeInTheDocument();
  expect(be.chatCalls().slice(1, 3).map((c) => c.body.text)).toEqual(["yes", "yes"]);
  expect(await screen.findByText("Koregaon Kitchen", { selector: ".ticket-name" })).toBeInTheDocument();

  await u.click(screen.getByRole("button", { name: "Cancel booking" }));
  expect(be.calls.filter((c) => c.method === "PATCH")).toHaveLength(0); // asks first
  await u.click(screen.getByRole("button", { name: "Yes, cancel" }));
  expect(await heading("Cancelled")).toBeInTheDocument();
  expect(be.calls.find((c) => c.method === "PATCH")).toMatchObject({ url: "/api/bookings/bk_0123456789ab/cancel", body: { email: "asha@example.com" } });

  await u.click(screen.getByRole("button", { name: "Book another table" }));
  expect(await heading("Where are you eating?")).toBeInTheDocument();
  await say(u, "again");
  await waitFor(() => expect(be.chatCalls()).toHaveLength(4));
  expect(be.chatCalls()[3]!.body.session_id).not.toBe(be.chatCalls()[0]!.body.session_id);
});

test("a failed cancel says the booking still stands", async () => {
  seedBooking();
  be.chat.push(toConfirm, done);
  be.fail.push({ match: /cancel/, result: 500 });
  const { u } = open("/");
  const panel = await openAssistant(u);
  await say(u, "everything");
  await within(panel).findByText("Shall I book it?");
  await say(u, "yes");
  await u.click(await screen.findByRole("button", { name: "Cancel booking" }));
  await u.click(screen.getByRole("button", { name: "Yes, cancel" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("still stands");
  expect(screen.queryByText("Cancelled", { selector: "h1" })).toBeNull();
});

test("tapping a choice in the panel sends `set`, not text", async () => {
  be.chat.push(reply({ reply: "Full.", asking: "time", slots: { ...FULL, time: null }, alternatives: ["19:30"] }), reply({ reply: "ok" }));
  const { u } = open("/");
  const panel = await openAssistant(u);
  await say(u, "a table");
  await u.click(await within(panel).findByRole("button", { name: "7:30 pm" }));
  await waitFor(() => expect(be.chatCalls()).toHaveLength(2));
  expect(be.chatCalls()[1]!.body).toMatchObject({ text: "", set: { time: "19:30" } });
});

test("network failure offers a retry of the same message", async () => {
  be.chat.push("down", reply({ reply: "Which city?" }));
  const { u } = open("/");
  const panel = await openAssistant(u);
  await say(u, "hello");
  expect(await within(panel).findByRole("alert")).toHaveTextContent("Couldn't reach the server");
  await u.click(within(panel).getByRole("button", { name: "Try again" }));
  expect(await within(panel).findByText("Which city?")).toBeInTheDocument();
  expect(be.chatCalls()[1]!.body).toEqual(be.chatCalls()[0]!.body);
  expect(within(panel).getAllByText("hello")).toHaveLength(1);
});

test("speech: interim text shows, the final text is sent, and talking stops the spoken reply", async () => {
  const { u, speech: s } = open("/");
  const panel = await openAssistant(u);
  await u.click(within(panel).getByRole("button", { name: "Speak" }));
  s.fire((h) => h.onInterim("table for"));
  expect(screen.getByDisplayValue("table for")).toBeInTheDocument();
  expect(be.chatCalls()).toHaveLength(0);
  s.fire((h) => { h.onFinal("table for two"); h.onEnd(); });
  await waitFor(() => expect(s.output.speak).toHaveBeenCalled());
  expect(be.chatCalls()[0]!.body.text).toBe("table for two");
  vi.mocked(s.output.stop).mockClear();
  await u.click(within(panel).getByRole("button", { name: "Interrupt and speak" }));
  expect(s.output.stop).toHaveBeenCalled();
  s.fire((h) => { h.onError("permission"); h.onEnd(); });
  expect(within(panel).getByText(/Microphone access is blocked/)).toBeInTheDocument();
  expect(within(panel).getByRole("button", { name: "Speak" })).toBeEnabled();
});

test("muted replies are not spoken", async () => {
  const { u, speech: s } = open("/");
  const panel = await openAssistant(u);
  await u.click(within(panel).getByRole("button", { name: "Mute spoken replies" }));
  await say(u, "hi");
  await within(panel).findByText(/Which city/);
  expect(s.output.speak).not.toHaveBeenCalled();
});

test("language switch translates the screens, the panel and the confirmation word", async () => {
  be.chat.push({ ...toConfirm, lang: "hi" }, done);
  const { u } = open("/");
  await u.click(screen.getByRole("button", { name: "हिंदी" }));
  expect(await heading("आप कहाँ खाना खाएँगे?")).toBeInTheDocument();
  expect(document.documentElement.lang).toBe("hi");
  const panel = await openAssistant(u);
  expect(within(panel).getByRole("heading", { name: "आज कहाँ खाना है?" })).toBeInTheDocument();
  await u.type(screen.getByRole("textbox", { name: "बोलें या टाइप करें" }), "टेबल{Enter}");
  await within(panel).findByText("Shall I book it?");
  await u.click(within(panel).getByRole("button", { name: "बुकिंग पक्की करें" }));
  await waitFor(() => expect(be.chatCalls()[1]?.body.text).toBe("हाँ"));
});

test("the language switch has only EN and हिं buttons", async () => {
  open("/");
  const group = await screen.findByRole("group", { name: "Language" });
  const buttons = within(group).getAllByRole("button");
  expect(buttons.map((b) => b.textContent)).toEqual(["EN", "हिं"]);
  expect(buttons.map((b) => b.getAttribute("aria-label"))).toEqual(["English", "हिंदी"]);
  expect(screen.queryByRole("button", { name: /hinglish/i })).toBeNull();
  expect(buttons[0]).toHaveAttribute("aria-pressed", "true");
});

test("a stored Hinglish preference falls back to English, and the switch still works", async () => {
  localStorage.setItem("vaiu-lang", "hinglish");
  const { u } = open("/");
  expect(await heading("Where are you eating?")).toBeInTheDocument();
  expect(document.documentElement.lang).toBe("en");
  expect(screen.getByRole("button", { name: "English" })).toHaveAttribute("aria-pressed", "true");
  await u.click(screen.getByRole("button", { name: "हिंदी" }));
  expect(await heading("आप कहाँ खाना खाएँगे?")).toBeInTheDocument();
  expect(localStorage.getItem("vaiu-lang")).toBe("hi");
});

test("a server reply with lang hinglish is shown in English, without errors", async () => {
  be.chat.push({ ...toConfirm, lang: "hinglish" as never });
  const { u } = open("/");
  const panel = await openAssistant(u);
  await say(u, "table in pune");
  expect(await within(panel).findByText("Shall I book it?")).toBeInTheDocument();
  expect(document.documentElement.lang).toBe("en");
  expect(within(panel).getByText("Shall I book it?")).toHaveAttribute("lang", "en");
});

test("without speech recognition, typing still works and a note explains", async () => {
  const s = (await import("./helpers")).fakeSpeech();
  const { u } = open("/", { ...s, input: { ...s.input, supported: false } });
  const panel = await openAssistant(u);
  expect(within(panel).getByText(/This browser can't listen/)).toBeInTheDocument();
  expect(within(panel).queryByRole("button", { name: "Speak" })).toBeNull();
  expect(within(panel).getByRole("textbox", { name: "Speak or type" })).toBeEnabled();
});

test("a retry after a lost answer repeats the same request, so the booking still shows", async () => {
  seedBooking();
  be.chat.push(toConfirm, "down", done);
  const { u } = open("/");
  const panel = await openAssistant(u);
  await say(u, "table in pune");
  await within(panel).findByText("Shall I book it?");
  await u.click(within(panel).getByRole("button", { name: "Confirm booking" }));
  await u.click(within(await within(panel).findByRole("alert")).getByRole("button"));
  expect(await screen.findByText("bk_0123456789ab")).toBeInTheDocument();
  expect(be.chatCalls()[2]!.body).toEqual(be.chatCalls()[1]!.body);
  expect(be.chatCalls()[1]!.body.request_id).not.toBe(be.chatCalls()[0]!.body.request_id);
});

test("cancelling through the chat updates the ticket, but only for that booking", async () => {
  seedBooking();
  be.chat.push(toConfirm, done,
    reply({ reply: "Other cancelled.", stage: "done", cancelled_booking_id: "bk_ffffffffffff" }),
    reply({ reply: "It is cancelled.", stage: "done", slots: { ...NONE, email: "asha@example.com" }, cancelled_booking_id: "bk_0123456789ab" }));
  const { u } = open("/");
  const panel = await openAssistant(u);
  for (const x of ["table in pune", "yes"]) { await say(u, x); await waitFor(() => expect(screen.getByRole("textbox", { name: "Speak or type" })).toHaveValue("")); }
  await screen.findByText("bk_0123456789ab");
  await say(u, "cancel the other one");
  await within(panel).findByText("Other cancelled.");
  expect(screen.getByRole("button", { name: "Cancel booking" })).toBeInTheDocument();
  await say(u, "cancel this");
  await within(panel).findByText("It is cancelled.");
  expect(await heading("Cancelled")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Cancel booking" })).not.toBeInTheDocument();
});
