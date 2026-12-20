// The booking page: speak, and the form fills itself. Fake speech, the mock backend behind a stubbed fetch.
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "../src/App";
import { NONE, NOW, TODAY, TOMORROW, backend, heading, here, open, reply, restaurant, voiceRig, waitPath } from "./helpers";

const KK = "/pune/koregaon-kitchen";
const SAT = "2026-12-19";
const SUN = "2026-12-20";
let be: ReturnType<typeof backend>;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
  localStorage.clear(); sessionStorage.clear();
  document.title = "";
  be = backend();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); vi.useRealTimers(); });

/** The page with speech the test drives. */
function page(path = `${KK}/book`, opts: Parameters<typeof voiceRig>[0] = {}) {
  const v = voiceRig(opts);
  window.history.replaceState(null, "", path);
  const u = userEvent.setup();
  const view = render(<StrictMode><App input={v.input} output={v.output} /></StrictMode>); // as main.tsx does: effects run twice in development
  return { u, v, ...view };
}
const field = (name: string | RegExp) => screen.getByLabelText(name);
/** The guests output, when it says exactly this. */
const guests = (text: string) => { const o = document.getElementById("f-guests"); return o?.textContent === text ? o : null; };
const group = (k: string) => document.querySelector(`[data-field="${k}"]`) as HTMLElement;
const mic = () => screen.getByRole("button", { name: /^(Start talking|Stop listening|Stop|बोलना शुरू करें)$/ });
/** The page, loaded: the restaurant is there and the first sync has been answered. */
const ready = async (path?: string, opts: Parameters<typeof voiceRig>[0] = {}) => {
  for (const time of ["19:00", "20:00", "21:00"]) for (const slug of ["koregaon-kitchen", "saffron-courtyard", "sarafa-nights"]) for (const d of [TODAY, TOMORROW, SAT, SUN, "2026-12-25"]) be.api.pin(slug, d, time, "free");
  const p = page(path, opts);
  await waitFor(() => expect(document.querySelector("h1")?.textContent).toBeTruthy());
  if (opts.supported !== false) await waitFor(() => expect(mic()).toBeEnabled());
  await waitFor(() => expect(be.chatCalls().length).toBeGreaterThan(0)); // the first sync
  await waitFor(() => expect(document.querySelector("[data-state]")).toHaveAttribute("data-state", "idle"));
  return p;
};

test("it opens straight away: the restaurant, the languages line and an example until the first words, then the five fields", async () => {
  const { u, v } = await ready();
  expect(document.title).toBe("Book a table: Koregaon Kitchen – vaiu");
  expect(screen.getByText("Speak in English or हिंदी")).toBeInTheDocument();
  expect(screen.getByText(/Saturday at eight, four of us, name is Asha Rao/)).toBeInTheDocument();
  for (const label of ["Guests", "Date", "Time", "Name", "Email"]) expect(within(screen.getByRole("form", { name: "Your booking" })).getByText(label)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Assistant" })).toBeNull(); // this page is the assistant
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us, name is Asha Rao");
  await waitFor(() => expect(screen.queryByText("Speak in English or हिंदी")).toBeNull());
});

test("one sentence fills several fields at once, each highlighted; the next question is spoken, the field marked, and it listens again by itself", async () => {
  const { u, v } = await ready();
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us, name is Asha Rao");
  await waitFor(() => expect(field("Name")).toHaveValue("Asha Rao"));
  expect(guests("4 guests")).toBeTruthy();
  expect(field("Date")).toHaveValue(SAT);
  expect(field("Time")).toHaveValue("20:00");
  for (const k of ["guests", "date", "time", "name"]) expect(group(k)).toHaveAttribute("data-flash");
  expect(group("email")).not.toHaveAttribute("data-flash");
  expect(group("email")).toHaveAttribute("data-asking");
  expect(within(group("email")).getByText(/What's your email address/)).toBeInTheDocument();
  await v.spoke(1);
  expect(v.log.spoken[0]!.text).toBe("What's your email address?");
  expect(v.log.starts).toBe(1); // it is talking: not listening
  expect(v.isListening()).toBe(false);
  await v.endSpeech();
  await v.listening(); // and now it listens again, without a tap
  expect(v.log.starts).toBe(2);
  expect(v.log.overlaps).toBe(0);
  expect(be.chatCalls().filter((c) => c.body.text).map((c) => c.body.text)).toEqual(["Saturday at eight, four of us, name is Asha Rao"]);
  await waitFor(() => expect(group("name")).not.toHaveAttribute("data-flash"), { timeout: 3000 }); // the highlight is short
});

test("the whole booking by voice: the summary is read out, a spoken yes books once, and the ticket opens", async () => {
  const { u, v } = await ready();
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us, name is Asha Rao");
  await v.spoke(1); await v.endSpeech(); await v.listening();
  await v.heard("my email is asha@example.com");
  expect(await screen.findByRole("heading", { name: "Check and confirm" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Confirm booking" })).toBeEnabled();
  await v.spoke(2);
  expect(v.log.spoken[1]!.text).toMatch(/Shall I book it/);
  expect(v.log.spoken[1]!.text).toContain("Saturday 19 December at 8:00 pm"); // said the way people say it
  expect(v.log.spoken[1]!.text).not.toMatch(/\(yes|\d{4}-\d{2}|20:00/);
  expect(be.api.bookings.size).toBe(0);
  await v.endSpeech(); await v.listening();
  await v.heard("yes");
  await waitPath(/^\/booking\/bk_/);
  expect(await heading("Booked")).toBeInTheDocument();
  expect(be.api.bookings.size).toBe(1);
  expect(v.input.abort).toHaveBeenCalled(); // hands-free ended with the booking
  expect(be.chatCalls().filter((c) => c.body.text === "yes")).toHaveLength(1);
  expect(v.log.overlaps).toBe(0);
});

/** A booking made by one typed sentence, so that a test can start from the summary. */
const summarise = async (u: ReturnType<typeof userEvent.setup>) => {
  await u.type(screen.getByLabelText("Type a whole sentence"), "Saturday at eight, four of us, name is Asha Rao, email is asha@example.com{Enter}");
  expect(await screen.findByRole("heading", { name: "Check and confirm" })).toBeInTheDocument();
};

test("a correction at any time changes the field and highlights it again; the new summary needs its own yes", async () => {
  const { u, v } = await ready();
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us, name is Asha Rao, email is asha@example.com");
  await v.spoke(1); await v.endSpeech(); await v.listening();
  await waitFor(() => expect(group("guests")).not.toHaveAttribute("data-flash"), { timeout: 3000 });
  await v.heard("no, make it five");
  await waitFor(() => expect(guests("5 guests")).toBeInTheDocument());
  expect(group("guests")).toHaveAttribute("data-flash");
  expect(group("name")).not.toHaveAttribute("data-flash");
  await v.spoke(2);
  expect(v.log.spoken[1]!.text).toContain("for 5");
  expect(be.api.bookings.size).toBe(0);
  await v.endSpeech(); await v.listening();
  await v.heard("yes");
  await waitPath(/^\/booking\/bk_/);
  expect([...be.api.bookings.values()][0]).toMatchObject({ party_size: 5 });
});

test("an unclear day is shown as chips, not guessed; tapping one while it listens answers for the person and it carries on", async () => {
  const { u, v } = await ready();
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday or Sunday at eight for four");
  const chips = await screen.findByRole("group", { name: "Which day do you mean?" });
  expect(within(chips).getAllByRole("button").map((b) => b.textContent)).toEqual(["Sat 19 Dec", "Sun 20 Dec"]);
  expect(field("Date")).toHaveValue(""); // never filled with a guess
  expect(group("date")).toHaveAttribute("data-asking");
  await v.spoke(1);
  expect(v.log.spoken[0]!.text).toBe("Which day do you mean?");
  await v.endSpeech(); await v.listening();
  await u.click(within(chips).getByRole("button", { name: "Sun 20 Dec" }));
  await waitFor(() => expect(field("Date")).toHaveValue(SUN));
  expect(screen.queryByRole("group", { name: "Which day do you mean?" })).toBeNull();
  await v.spoke(2); // the next question, asked aloud
  expect(v.log.spoken[1]!.text).toMatch(/name/i);
  await v.endSpeech(); await v.listening();
  expect(v.log.overlaps).toBe(0);
  expect(be.chatCalls().at(-1)!.body.set).toMatchObject({ date: SUN });
});

test("two silences in a row stop it, and it says so; it never starts by itself again", async () => {
  const { u, v } = await ready();
  await u.click(mic());
  await v.listening();
  await v.silence();
  await v.listening();
  expect(mic()).toHaveAccessibleName("Stop listening");
  await v.silence();
  expect(v.isListening()).toBe(false);
  expect(await screen.findByText("I stopped listening. Tap the mic to carry on.")).toBeInTheDocument();
  expect(mic()).toHaveAccessibleName("Start talking");
  expect(v.log.starts).toBe(2);
});

test("Escape, typing in a field and leaving the page each stop it", async () => {
  const a = await ready();
  await a.u.click(mic());
  await a.v.listening();
  await a.u.keyboard("{Escape}");
  expect(a.v.input.abort).toHaveBeenCalled();
  await waitFor(() => expect(mic()).toHaveAccessibleName("Start talking"));
  cleanup();

  const b = await ready();
  await b.u.click(mic());
  await b.v.listening();
  await b.u.type(field("Name"), "Ro");
  await waitFor(() => expect(mic()).toHaveAccessibleName("Start talking"));
  expect(b.v.input.abort).toHaveBeenCalled();
  expect(field("Name")).toHaveValue("Ro");
  cleanup();

  const c = await ready();
  await c.u.click(mic());
  await c.v.listening();
  await c.u.click(screen.getByRole("link", { name: "vaiu home" })); // leaving the page
  await waitPath("/");
  expect(c.v.input.abort).toHaveBeenCalled();
  expect(c.v.output.stop).toHaveBeenCalled();
});

test("tapping the mic while it speaks or thinks stops it too", async () => {
  const { u, v } = await ready();
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us");
  await v.spoke(1);
  expect(v.isSpeaking()).toBe(true);
  await u.click(mic());
  expect(v.output.stop).toHaveBeenCalled();
  await v.endSpeech(); // a late end of the speech changes nothing
  expect(v.isListening()).toBe(false);
  expect(v.log.starts).toBe(1);
  expect(mic()).toHaveAccessibleName("Start talking");
});

test("muted: nothing is spoken, the next question is on the screen, and it listens straight away", async () => {
  localStorage.setItem("vaiu-muted", "1");
  const { u, v } = await ready();
  expect(screen.getByRole("button", { name: "Turn on spoken replies" })).toHaveAttribute("aria-pressed", "true");
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us, name is Asha Rao");
  await v.listening();
  expect(v.log.starts).toBe(2);
  expect(v.log.spoken).toHaveLength(0);
  expect(screen.getAllByText("What's your email address?").length).toBeGreaterThan(0);
  await u.click(screen.getByRole("button", { name: "Turn on spoken replies" }));
  expect(localStorage.getItem("vaiu-muted")).toBe("0");
});

test("a tap on a field while the answer is on its way is not overwritten by that answer", async () => {
  const { u, v } = await ready();
  let release!: () => void;
  be.gate.hold = new Promise<void>((r) => { release = r; });
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us, name is Asha Rao"); // the answer waits at the gate
  await u.click(screen.getByRole("button", { name: "One guest more" })); // 2 guests, tapped while thinking
  expect(guests("2 guests")).toBeInTheDocument();
  be.gate.hold = null;
  release();
  await waitFor(() => expect(field("Name")).toHaveValue("Asha Rao")); // what was not touched is filled
  expect(field("Time")).toHaveValue("20:00");
  await waitFor(() => expect(be.chatCalls().at(-1)!.body.set).toMatchObject({ party_size: 2 })); // and the tap reaches the server
  expect(guests("2 guests")).toBeInTheDocument(); // not 4
  expect(v.log.overlaps).toBe(0);
});

test("a refused microphone leaves the same form, with a line to type a whole sentence, filled the same way", async () => {
  const { u, v } = await ready();
  await u.click(mic());
  await v.listening();
  await v.fail("permission");
  expect(await screen.findByText(/Microphone access is blocked/)).toBeInTheDocument();
  expect(mic()).toHaveAccessibleName("Start talking");
  await u.type(screen.getByLabelText("Type a whole sentence"), "Saturday at eight, four of us{Enter}");
  await waitFor(() => expect(field("Time")).toHaveValue("20:00"));
  expect(guests("4 guests")).toBeTruthy();
  expect(field("Date")).toHaveValue(SAT);
  expect(v.log.spoken).toHaveLength(0); // typed: no hands-free, nothing spoken
});

test("a browser that cannot listen: the mic is off and the typing line is there from the start", async () => {
  const { u } = await ready(undefined, { supported: false });
  expect(mic()).toBeDisabled();
  expect(screen.getAllByText(/can't listen/).length).toBeGreaterThan(0);
  await u.type(screen.getByLabelText("Type a whole sentence"), "four of us at eight{Enter}");
  await waitFor(() => expect(field("Time")).toHaveValue("20:00"));
});

test("a yes is only ever a yes to the summary that was on the screen: a change after it needs a new yes", async () => {
  const { u } = await ready(undefined, { supported: false });
  await summarise(u);
  const confirm = screen.getByRole("button", { name: "Confirm booking" });
  expect(confirm).toBeEnabled();
  // the name is changed and the answer to that is still on its way when the yes is typed
  let release!: () => void;
  be.gate.hold = new Promise<void>((r) => { release = r; });
  be.gate.all = true;
  await u.clear(field("Name"));
  await u.type(field("Name"), "Rohit");
  await u.click(screen.getByLabelText("Type a whole sentence")); // leaving the field sends it
  expect(screen.queryByRole("button", { name: "Confirm booking" })).toBeNull(); // the summary is gone as soon as the page differs from it
  expect(screen.getByText("You changed something. Check it, then confirm.")).toBeInTheDocument();
  await u.type(screen.getByLabelText("Type a whole sentence"), "yes{Enter}");
  be.gate.hold = null;
  release();
  expect(await screen.findByRole("button", { name: "Confirm booking" })).toBeEnabled(); // the new summary
  expect(field("Name")).toHaveValue("Rohit");
  expect(be.chatCalls().some((c) => c.body.text === "yes")).toBe(false);
  expect(be.api.bookings.size).toBe(0);
  await u.click(screen.getByRole("button", { name: "Confirm booking" }));
  await waitPath(/^\/booking\/bk_/);
  expect([...be.api.bookings.values()]).toHaveLength(1);
  expect([...be.api.bookings.values()][0]).toMatchObject({ customer_name: "Rohit" });
});

test("text fields are sent when the person leaves them, not on every key; a refused name is marked and the rest still goes", async () => {
  const { u } = await ready();
  const before = be.chatCalls().length;
  await u.type(field("Email"), "asha@example.com");
  expect(be.chatCalls()).toHaveLength(before);
  await u.type(field("Name"), "Unknown"); // leaves the email field: it is sent
  await waitFor(() => expect(be.chatCalls().at(-1)!.body.set).toEqual({ email: "asha@example.com" }));
  await u.tab();
  expect(await screen.findByText("Use the name as it is spoken, with letters only.")).toBeInTheDocument();
  expect(field("Name")).toHaveAttribute("aria-invalid", "true");
  expect(field("Name")).toHaveValue("Unknown"); // what was typed stays
  await u.clear(field("Name"));
  await u.type(field("Name"), "Asha Rao");
  await u.tab();
  await waitFor(() => expect(screen.queryByText("Use the name as it is spoken, with letters only.")).toBeNull());
  await u.type(field("Email"), "x");
  await u.clear(field("Email"));
  await u.type(field("Email"), "asha@");
  await u.tab();
  expect(await screen.findByText(/Enter a valid email/)).toBeInTheDocument(); // not even sent
});

test("a refresh keeps the booking: the address, the name and email, and the summary", async () => {
  const { u, unmount } = await ready(undefined, { supported: false });
  await summarise(u);
  expect(here()).toBe(`${KK}/book?date=${SAT}&time=20%3A00&guests=4`);
  unmount();
  await ready(here(), { supported: false });
  expect(await screen.findByRole("heading", { name: "Check and confirm" })).toBeInTheDocument();
  expect(field("Name")).toHaveValue("Asha Rao");
  expect(field("Email")).toHaveValue("asha@example.com");
  expect(field("Date")).toHaveValue(SAT);
  expect(be.chatCalls().filter((c) => c.body.text)).toHaveLength(1); // the sentence was typed once
  expect(be.api.bookings.size).toBe(0);
});

test("what was picked on the restaurant page is filled in, and only that", async () => {
  await ready(`${KK}/book?date=${SUN}&time=19%3A00&guests=3`);
  expect(field("Date")).toHaveValue(SUN);
  expect(field("Time")).toHaveValue("19:00");
  expect(guests("3 guests")).toBeInTheDocument();
  expect(field("Name")).toHaveValue("");
  expect(be.chatCalls()[0]!.body).toMatchObject({ text: "", set: { restaurant_id: "r009", date: SUN, time: "19:00", party_size: 3 } });
  cleanup();
  sessionStorage.clear();
  await ready(); // nothing picked: nothing is filled
  expect(field("Date")).toHaveValue("");
  expect(field("Time")).toHaveValue("");
});

test("a full time shows the nearest free times under the time field, and other restaurants free then", async () => {
  const { u, v } = await ready("/indore/saffron-courtyard/book");
  be.api.pin("saffron-courtyard", SAT, "20:00", "full");
  be.api.pin("sarafa-nights", SAT, "20:00", "free");
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us, name is Asha Rao, email is asha@example.com");
  const times = await screen.findByRole("group", { name: "Free times here" });
  expect(within(times).getAllByRole("button").length).toBeGreaterThan(0);
  await waitFor(() => expect(field("Time")).toHaveValue("")); // the server found it full: not left on a time that is taken
  expect(field("Date")).toHaveValue(SAT); // the other details are kept
  expect(field("Name")).toHaveValue("Asha Rao");
  expect(group("time")).toHaveAttribute("data-asking");
  const other = screen.getByRole("link", { name: /Sarafa Nights/ });
  expect(other).toHaveAttribute("href", `/indore/sarafa-nights/book?date=${SAT}&time=20%3A00&guests=4`); // free at the time that was full: the link keeps it
  await v.spoke(1);
  expect(v.log.spoken[0]!.text).toMatch(/full/i); // the server's words are spoken
  expect(document.querySelector(".words")).toHaveTextContent(/^Full at 8:00 pm\. What time\?$/); // and shown short: the chips below say the rest
  const first = within(times).getAllByRole("button")[0]!;
  await u.click(first);
  await waitFor(() => expect(field("Time")).not.toHaveValue(""));
  expect(screen.queryByRole("group", { name: "Free times here" })).toBeNull();
  await screen.findByRole("heading", { name: "Check and confirm" }); // the details were kept: one tap and it is ready to confirm
});

test("a time the day's tables already show as taken is marked at once, with the nearest free times", async () => {
  const { u, v } = await ready();
  be.api.pin("koregaon-kitchen", SAT, "20:00", "full");
  be.api.pin("koregaon-kitchen", SAT, "19:30", "free");
  await u.click(mic());
  await v.listening();
  await v.heard("Saturday at eight, four of us");
  const chips = await screen.findByRole("group", { name: "Free times here" });
  expect(within(group("time")).getByText("Full at 8:00 pm")).toBeInTheDocument();
  expect(within(chips).getByRole("button", { name: "7:30 pm" })).toBeInTheDocument();
  expect(field("Time")).toHaveValue("20:00"); // it stays what was said until the person chooses
  await u.click(within(chips).getByRole("button", { name: "7:30 pm" }));
  await waitFor(() => expect(field("Time")).toHaveValue("19:30"));
  expect(screen.queryByRole("group", { name: "Free times here" })).toBeNull();
});

test("when the table goes between the summary and the yes, the details stay and free times are offered", async () => {
  const { u } = await ready(undefined, { supported: false });
  await summarise(u);
  be.api.pin("koregaon-kitchen", SAT, "20:00", "full");
  await u.click(screen.getByRole("button", { name: "Confirm booking" }));
  expect(await screen.findByRole("group", { name: "Free times here" })).toBeInTheDocument();
  expect(be.api.bookings.size).toBe(0);
  expect(field("Name")).toHaveValue("Asha Rao");
  expect(screen.queryByRole("button", { name: "Confirm booking" })).toBeNull();
});

test("Confirm after an answer that was lost: a retry or a refresh uses the same request id and books once", async () => {
  const { u, unmount } = await ready(undefined, { supported: false });
  await summarise(u);
  be.lose.push("yes"); // the server books, the answer never arrives
  await u.click(screen.getByRole("button", { name: "Confirm booking" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach the server");
  expect(be.api.bookings.size).toBe(1);
  const first = be.chatCalls().at(-1)!.body.request_id;
  await u.click(screen.getByRole("button", { name: "Try again" })); // a retry in the page
  await waitPath(/^\/booking\/bk_/);
  expect(be.api.bookings.size).toBe(1);
  expect(be.chatCalls().filter((c) => c.body.text === "yes").map((c) => c.body.request_id)).toEqual([first, first]);
  unmount();
});

test("a refresh after the lost answer, and Confirm again: still one booking", async () => {
  const { u, unmount } = await ready(undefined, { supported: false });
  await summarise(u);
  be.lose.push("yes");
  await u.click(screen.getByRole("button", { name: "Confirm booking" }));
  await screen.findByRole("alert");
  const first = be.chatCalls().at(-1)!.body.request_id;
  unmount();
  const again = await ready(here(), { supported: false });
  await again.u.click(await screen.findByRole("button", { name: "Confirm booking" }));
  await waitPath(/^\/booking\/bk_/);
  expect(be.api.bookings.size).toBe(1);
  expect(be.chatCalls().filter((c) => c.body.text === "yes").map((c) => c.body.request_id)).toEqual([first, first]);
});

test("the old confirm address opens the booking page with the same choices; no restaurant is a not-found page", async () => {
  open(`${KK}/confirm?date=${SAT}&time=20%3A00&guests=4`);
  await waitPath(`${KK}/book?date=${SAT}&time=20%3A00&guests=4`);
  cleanup();
  open("/pune/nowhere/book");
  expect(await heading("Page not found")).toBeInTheDocument();
});

test("a link with the wrong city is corrected", async () => {
  await ready("/mumbai/koregaon-kitchen/book");
  await waitPath(`${KK}/book`);
});

test("Hindi: the help line and the example are in Hindi, it listens for Hindi, and a Hindi answer is spoken in Hindi", async () => {
  localStorage.setItem("vaiu-lang", "hi");
  be.said.push(reply({ reply: "आपका ईमेल क्या है?", lang: "hi", asking: "email", slots: { ...NONE, city: "pune", restaurant_id: "r009", date: SAT, time: "20:00", party_size: 4, customer_name: "आशा राव" }, restaurant: restaurant("koregaon-kitchen") }));
  const p = await ready();
  expect(screen.getByText("English या हिंदी में बोलें")).toBeInTheDocument();
  expect(screen.getByText(/शनिवार रात आठ बजे, चार लोग, नाम आशा राव/)).toBeInTheDocument();
  await p.u.click(screen.getByRole("button", { name: "बोलना शुरू करें" }));
  await p.v.listening();
  expect(p.v.log.langs[0]).toBe("hi");
  await p.v.heard("शनिवार रात आठ बजे, चार लोग, नाम आशा राव");
  await p.v.spoke(1);
  expect(p.v.log.spoken[0]).toEqual({ text: "आपका ईमेल क्या है?", lang: "hi" });
  expect(field("नाम")).toHaveValue("आशा राव");
  expect(guests("4 लोग")).toBeInTheDocument();
});

test("a stored Hinglish preference (from before it was removed) falls back to English and it listens in English", async () => {
  localStorage.setItem("vaiu-lang", "hinglish");
  const p = await ready();
  expect(screen.getByText("Speak in English or हिंदी")).toBeInTheDocument();
  expect(screen.getByText(/Saturday at eight, four of us, name is Asha Rao/)).toBeInTheDocument();
  expect(document.documentElement.lang).toBe("en");
  await p.u.click(mic());
  await p.v.listening();
  expect(p.v.log.langs[0]).toBe("en");
});

test("a server reply that says lang hinglish is shown and spoken as English, without errors", async () => {
  be.said.push(reply({ reply: "What is your email?", lang: "hinglish" as never, asking: "email", slots: { ...NONE, city: "pune", restaurant_id: "r009", date: SAT, time: "20:00", party_size: 4, customer_name: "Asha Rao" }, restaurant: restaurant("koregaon-kitchen") }));
  const p = await ready();
  await p.u.click(mic());
  await p.v.listening();
  await p.v.heard("Saturday at eight, four of us, name is Asha Rao");
  await p.v.spoke(1);
  expect(p.v.log.spoken[0]).toEqual({ text: "What is your email?", lang: "en" });
  expect(field("Name")).toHaveValue("Asha Rao");
});

test("the live words are shown while listening, and the help goes with the first words, not with the first tap", async () => {
  const { u, v } = await ready(`${KK}/book?date=${SUN}&time=19%3A00&guests=3`); // arriving with picks: a question is on the screen too
  const help = () => screen.queryByText("Speak in English or हिंदी");
  expect(help()).toBeInTheDocument();
  await u.click(mic());
  await v.listening();
  expect(help()).toBeInTheDocument(); // tapping the mic is not hearing words
  expect(screen.getByText(/Saturday at eight, four of us, name is Asha Rao/)).toBeInTheDocument();
  await v.interim("Sunday");
  expect(help()).toBeNull();
  expect(document.querySelector(".words[data-live]")).toHaveTextContent(/^Sunday$/);
  await v.interim("Sunday at seven");
  expect(document.querySelector(".words[data-live]")).toHaveTextContent(/^Sunday at seven$/);
});

test("a typed sentence also takes the help away", async () => {
  const { u } = await ready(undefined, { supported: false });
  expect(screen.getByText("Speak in English or हिंदी")).toBeInTheDocument();
  await u.type(screen.getByLabelText("Type a whole sentence"), "four of us{Enter}");
  await waitFor(() => expect(screen.queryByText("Speak in English or हिंदी")).toBeNull());
});
