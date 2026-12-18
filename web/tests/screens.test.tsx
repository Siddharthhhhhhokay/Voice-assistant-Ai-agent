import { act, cleanup, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { clearCache } from "../src/data";
import { STRINGS } from "../src/i18n";
import { calendarFile } from "../src/screens/Ticket";
import { NONE, NOW, TODAY, TOMORROW, backend, heading, here, open, openAssistant, reply, restaurant, waitPath } from "./helpers";

let be: ReturnType<typeof backend>;
const KK = "/pune/koregaon-kitchen";
const person = (name = "Asha Rao", email = "asha@example.com") => { sessionStorage.setItem("vaiu-name", name); sessionStorage.setItem("vaiu-email", email); };
const names = () => screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
  localStorage.clear(); sessionStorage.clear();
  document.title = "";
  be = backend();
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); vi.useRealTimers(); });

// ---------- 1. city ----------
test("city: lists only cities that have restaurants, with counts, and a skeleton while loading", async () => {
  open("/");
  expect(screen.getByRole("status")).toHaveTextContent("Loading");
  expect(await heading("Where are you eating?")).toBeInTheDocument();
  const list = await screen.findByRole("list", { name: "Where are you eating?" });
  const items = within(list).getAllByRole("link").map((a) => a.textContent);
  expect(items).toHaveLength(8);
  expect(items.join("|")).toContain("Indore3 restaurants");
  expect(items.join("|")).toContain("Pune1 restaurant");
  expect(items.join("|")).not.toMatch(/Kolkata|Ahmedabad/);
  expect(document.title).toBe("Choose a city – vaiu");
  expect(document.activeElement).toBe(document.body); // a first visit does not steal focus
});

test("city: the last city comes first, and search narrows the list", async () => {
  localStorage.setItem("vaiu-last-city", "pune");
  const { u } = open("/");
  const links = async () => (await screen.findAllByRole("link", { name: /restaurant/ })).map((a) => a.getAttribute("href"));
  expect((await links())[0]).toBe("/pune");
  expect(screen.getByText("Last time")).toBeInTheDocument();
  await u.type(screen.getByRole("searchbox", { name: "Search cities" }), "mum");
  expect(await links()).toEqual(["/mumbai"]);
  await u.clear(screen.getByRole("searchbox"));
  await u.type(screen.getByRole("searchbox"), "kolkata");
  expect(screen.getByText(/We don't have restaurants in “kolkata” yet/)).toBeInTheDocument();
  expect((await links()).length).toBe(8); // and the cities we do have are listed
  await u.clear(screen.getByRole("searchbox"));
  await u.type(screen.getByRole("searchbox"), "chen{Enter}");
  await waitPath("/chennai");
});

test("city: an error offers a retry, and offline is said plainly", async () => {
  be.fail.push({ match: /cities/, result: "down" });
  const { u } = open("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't reach the server");
  await u.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("link", { name: /Pune/ })).toBeInTheDocument();
  vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
  act(() => { window.dispatchEvent(new Event("offline")); });
  expect(screen.getByText(/You're offline/)).toBeInTheDocument();
});

// ---------- 2. restaurants ----------
test("restaurants: several cuisines show the filter, and it narrows the list", async () => {
  const { u } = open("/indore");
  await heading("Restaurants in Indore");
  await screen.findByRole("link", { name: "Saffron Courtyard" });
  expect(names()).toEqual(["Saffron Courtyard", "Sarafa Nights", "Bamboo Garden"]);
  const chips = within(screen.getByRole("group", { name: "Cuisine" }));
  expect(chips.getAllByRole("button").map((b) => b.textContent)).toEqual(["All", "Chinese", "North Indian", "Street Food"]);
  await u.click(chips.getByRole("button", { name: "Chinese" }));
  expect(here()).toContain("cuisine=chinese");
  expect(names()).toEqual(["Bamboo Garden"]);
  await u.click(chips.getByRole("button", { name: "All" }));
  expect(names()).toHaveLength(3);
});

test("restaurants: a city with one restaurant looks intentional, with no cuisine filter", async () => {
  open("/pune");
  await screen.findByRole("link", { name: "Koregaon Kitchen" });
  expect(screen.getByText("Pune has one restaurant for now.")).toBeInTheDocument();
  expect(screen.queryByRole("group", { name: "Cuisine" })).toBeNull();
  expect(screen.getByText(/Something for every table/)).toBeInTheDocument(); // the description is shown, there is room for it
  expect(screen.getByText(/Open 12:00 pm to 11:00 pm/)).toBeInTheDocument();
});

test("restaurants: cities with two restaurants of two cuisines still show the filter; the five single cities never do", async () => {
  for (const [city, filter] of [["delhi", true], ["mumbai", true], ["chennai", false], ["jaipur", false], ["hyderabad", false], ["bangalore", false]] as const) {
    cleanup();
    open(`/${city}`);
    await screen.findAllByRole("heading", { level: 2 });
    expect(!!screen.queryByRole("group", { name: "Cuisine" })).toBe(filter);
  }
});

test("restaurants: with a date and time, full ones go last and say so; free times lead to the restaurant", async () => {
  be.api.pin("saffron-courtyard", TOMORROW, "20:00", "full");
  be.api.pin("sarafa-nights", TOMORROW, "20:00", "free");
  be.api.pin("bamboo-garden", TOMORROW, "20:00", "free");
  const { u } = open(`/indore?date=${TOMORROW}&time=20%3A00&guests=2`);
  await screen.findByRole("link", { name: "Saffron Courtyard" });
  expect(names()).toEqual(["Sarafa Nights", "Bamboo Garden", "Saffron Courtyard"]);
  const full = screen.getByText("Full at 8:00 pm");
  expect(full.closest("li")).toHaveTextContent("Saffron Courtyard");
  const row = within(screen.getByText("Sarafa Nights").closest("li")!);
  const chip = row.getAllByRole("link").find((a) => /pm$/.test(a.textContent ?? "") && a.getAttribute("href")!.includes("time="))!;
  await u.click(chip);
  await waitPath(/^\/indore\/sarafa-nights\?/);
  expect(here()).toContain(`date=${TOMORROW}`);
  await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: "Sarafa Nights" }))); // focus moves to the new heading
});

test("restaurants: filters change the address without adding history, bad values are ignored, and an unknown city is said so", async () => {
  const { u } = open("/indore?date=2020-01-01&guests=99");
  await screen.findByRole("link", { name: "Saffron Courtyard" });
  expect(screen.getByLabelText("Date")).toHaveValue(TODAY); // a past date is ignored
  expect(screen.getByLabelText("Guests")).toHaveValue("2");
  const before = window.history.length;
  await u.selectOptions(screen.getByLabelText("Time"), "20:00");
  await u.selectOptions(screen.getByLabelText("Guests"), "4");
  expect(here()).toContain("time=20%3A00");
  expect(here()).toContain("guests=4");
  expect(window.history.length).toBe(before);
  cleanup();
  open("/kolkata");
  expect(await screen.findByText("We don't have restaurants in Kolkata yet.")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Choose a city" })).toHaveAttribute("href", "/");
});

test("restaurants: no match for a cuisine in the address offers to show all", async () => {
  const { u } = open("/pune?cuisine=italian");
  expect(await screen.findByText("No Italian restaurants in Pune.")).toBeInTheDocument();
  await u.click(screen.getByRole("button", { name: "Show all cuisines" }));
  expect(await screen.findByRole("link", { name: "Koregaon Kitchen" })).toBeInTheDocument();
  expect(here()).not.toContain("cuisine");
});

// ---------- 3. restaurant ----------
test("restaurant: description, hours, facts, a 14-day strip from today in India and time chips", async () => {
  be.api.pin("koregaon-kitchen", TODAY, "20:00", "free");
  be.api.pin("koregaon-kitchen", TODAY, "19:30", "full");
  const { u } = open(KK);
  await heading("Koregaon Kitchen");
  expect(document.title).toBe("Koregaon Kitchen, Pune – vaiu");
  expect(screen.getByText(/Something for every table/)).toBeInTheDocument();
  expect(screen.getByText("Open 12:00 pm to 11:00 pm")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Good to know" })).toBeInTheDocument();
  const days = screen.getAllByRole("button", { name: /^(Today|Tomorrow|Sun|Mon|Tue|Wed|Thu|Fri|Sat), / });
  expect(days).toHaveLength(14);
  expect(days[0]).toHaveAccessibleName("Today, 18 Dec");
  expect(days[0]).toHaveAttribute("aria-pressed", "true");
  expect(days[13]).toHaveAccessibleName(/31 Dec/);
  await screen.findByRole("button", { name: "8:00 pm" });
  expect(screen.getByRole("button", { name: /7:30 pm/ })).toBeDisabled(); // taken
  expect(screen.getByRole("link", { name: "Book a table" })).toHaveAttribute("href", `${KK}/book`);
  await u.click(screen.getByRole("button", { name: "8:00 pm" }));
  const go = screen.getByRole("link", { name: "Book a table" });
  expect(go).toHaveAttribute("href", `${KK}/book?date=${TODAY}&time=20%3A00&guests=2`);
  await u.click(screen.getByRole("button", { name: "One guest more" }));
  expect(within(screen.getByRole("group", { name: "Guests" })).getByText("3 guests")).toBeInTheDocument();
  expect(here()).toContain("guests=3");
});

test("restaurant: a time taken on another day is dropped when that day is chosen; no tables at all says so", async () => {
  be.api.pin("koregaon-kitchen", TODAY, "20:00", "free");
  be.api.pin("koregaon-kitchen", TOMORROW, "20:00", "full");
  const { u } = open(`${KK}?date=${TODAY}&time=20%3A00&guests=2`);
  expect(await screen.findByRole("button", { name: "8:00 pm" })).toHaveAttribute("aria-pressed", "true");
  await u.click(screen.getByRole("button", { name: "Tomorrow, 19 Dec" }));
  await waitFor(() => expect(here()).not.toContain("time="));
  expect(here()).toContain(`date=${TOMORROW}`);
  for (let m = 12 * 60; m <= 22 * 60 + 30; m += 30) be.api.pin("koregaon-kitchen", "2026-12-20", `${String(Math.floor(m / 60)).padStart(2, "0")}:${m % 60 ? "30" : "00"}`, "full");
  await u.click(screen.getByRole("button", { name: /^Sun, 20 Dec/ }));
  expect(await screen.findByText("No tables left on this day. Try another day.")).toBeInTheDocument();
});

test("restaurant: times already past today are not offered, and the day follows India time, not the phone's", async () => {
  vi.setSystemTime(new Date("2026-12-18T15:10:00+05:30"));
  open(KK);
  const noon = await screen.findByRole("button", { name: /^12:00 pm/ });
  expect(noon).toBeDisabled();
  expect(screen.getByRole("button", { name: /^3:00 pm/ })).toBeDisabled();
  cleanup();
  vi.setSystemTime(new Date("2026-12-18T20:00:00Z")); // already 19 December, 1:30 am, in India
  be = backend();
  open(KK);
  expect(await screen.findByRole("button", { name: "Today, 19 Dec" })).toHaveAttribute("aria-pressed", "true");
});

test("restaurant: an unknown restaurant is not found; a link with the wrong city is corrected; slots can fail and retry", async () => {
  open("/pune/nope");
  expect(await screen.findByText("We couldn't find this restaurant.")).toBeInTheDocument();
  expect(document.title).toBe("Page not found – vaiu");
  cleanup();
  open("/mumbai/koregaon-kitchen");
  await waitPath(/^\/pune\/koregaon-kitchen/);
  cleanup();
  clearCache(); // a new visit: otherwise the earlier answers are shown while the page reloads
  be.fail.push({ match: /koregaon-kitchen\?date/, result: "down" });
  const { u } = open(KK);
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Couldn't reach the server");
  await u.click(within(alert).getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("button", { name: /^1:00 pm/ })).toBeInTheDocument();
});

// ---------- 4. the way to the booking page (the page itself: book.test.tsx) ----------
test("restaurant: Book a table is always there and takes only what was picked; the old summary address leads to the booking page", async () => {
  const { u } = open(KK);
  const go = await screen.findByRole("link", { name: "Book a table" });
  expect(go).toHaveAttribute("href", `${KK}/book`); // nothing picked: nothing carried
  expect(screen.getByText("Choose a day and time now, or just say them on the next page.")).toBeInTheDocument();
  await u.click(await screen.findByRole("button", { name: "One guest more" })); // the stepper starts at 2, so this picks 3
  await u.click(await screen.findByRole("button", { name: "8:00 pm" }));
  expect(screen.getByRole("link", { name: "Book a table" })).toHaveAttribute("href", `${KK}/book?date=${TODAY}&time=20%3A00&guests=3`);
  await u.click(screen.getByRole("link", { name: "Book a table" }));
  await waitPath(/\/book\?/);
  expect(await heading("Koregaon Kitchen")).toBeInTheDocument();
  expect(document.getElementById("f-guests")).toHaveTextContent("3 guests");
});

// ---------- 6/7. ticket and lookup ----------
const seed = (o: Record<string, unknown> = {}) => be.api.bookings.set("bk_0123456789ab", {
  booking_id: "bk_0123456789ab", status: "confirmed", restaurant: restaurant("koregaon-kitchen"), date: TOMORROW, time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com", ...o });

test("lookup: a wrong ID and a wrong email get the same answer; the right ones open the ticket", async () => {
  seed();
  const { u } = open("/booking");
  await heading("Find your booking");
  const find = async (id: string, email: string) => {
    await u.clear(screen.getByLabelText("Booking ID")); await u.clear(screen.getByLabelText("Email"));
    await u.type(screen.getByLabelText("Booking ID"), id); await u.type(screen.getByLabelText("Email"), email);
    await u.click(screen.getByRole("button", { name: "Find booking" }));
  };
  await u.click(screen.getByRole("button", { name: "Find booking" }));
  expect(screen.getByText("Enter the booking ID")).toBeInTheDocument();
  await find("bk_0123456789ab", "someone@else.com");
  const wrongEmail = (await screen.findByRole("alert")).textContent;
  await find("bk_nope", "asha@example.com");
  await waitFor(() => expect(be.calls.filter((c) => c.url.endsWith("lookup"))).toHaveLength(2));
  expect((await screen.findByRole("alert")).textContent).toBe(wrongEmail);
  expect(wrongEmail).toBe("We couldn't find a booking with that ID and email.");
  await find("bk_0123456789ab", "ASHA@example.com");
  await waitPath("/booking/bk_0123456789ab");
  expect(await heading("Booked")).toBeInTheDocument();
  expect(screen.getByText("Koregaon Kitchen", { selector: ".ticket-name" })).toBeInTheDocument();
});

test("ticket: a link without the email asks for it with the ID filled in; a refresh keeps the ticket", async () => {
  seed();
  const { u, unmount } = open("/booking/bk_0123456789ab");
  expect(await screen.findByText("Enter the email you booked with to see this booking.")).toBeInTheDocument();
  expect(screen.getByLabelText("Booking ID")).toHaveValue("bk_0123456789ab");
  await u.type(screen.getByLabelText("Email"), "asha@example.com");
  await u.click(screen.getByRole("button", { name: "Find booking" }));
  expect(await heading("Booked")).toBeInTheDocument();
  unmount();
  open("/booking/bk_0123456789ab"); // refresh: the email was kept for this tab
  expect(await heading("Booked")).toBeInTheDocument();
  expect(await screen.findByText("Sat 19 Dec", { exact: false })).toBeInTheDocument();
});

test("ticket: two bookings in one tab each open by their own link; another booking's email is never tried", async () => {
  seed();
  be.api.bookings.set("bk_ffffffffffff", { booking_id: "bk_ffffffffffff", status: "confirmed", restaurant: restaurant("koregaon-kitchen"),
    date: TOMORROW, time: "21:00", party_size: 2, customer_name: "Priya Desai", email: "priya@example.com" });
  const first = open("/booking");
  await heading("Find your booking");
  for (const [id, email] of [["bk_0123456789ab", "asha@example.com"], ["bk_ffffffffffff", "priya@example.com"]] as const) {
    await first.u.clear(screen.getByLabelText("Booking ID")); await first.u.clear(screen.getByLabelText("Email"));
    await first.u.type(screen.getByLabelText("Booking ID"), id); await first.u.type(screen.getByLabelText("Email"), email);
    await first.u.click(screen.getByRole("button", { name: "Find booking" }));
    await waitPath(`/booking/${id}`);
    first.unmount();
    open("/booking"); await heading("Find your booking");
  }
  cleanup();
  open("/booking/bk_0123456789ab"); // the earlier booking's link, after a later one: opens with its own email
  expect(await heading("Booked")).toBeInTheDocument();
  expect(screen.getByText("asha@example.com")).toBeInTheDocument();
  cleanup();
  const before = be.calls.filter((c) => c.url.endsWith("lookup")).length;
  open("/booking/bk_999999999999"); // a booking this tab never saw: ask, do not search with someone else's email
  expect(await screen.findByText("Enter the email you booked with to see this booking.")).toBeInTheDocument();
  expect(screen.queryByText("We couldn't find a booking with that ID and email.")).not.toBeInTheDocument();
  expect(be.calls.filter((c) => c.url.endsWith("lookup"))).toHaveLength(before);
});

test("ticket: copy ID, add to calendar, and a cancelled booking has no cancel button", async () => {
  seed();
  sessionStorage.setItem("vaiu-email", "asha@example.com"); // no name yet: no summary, so the assistant stays beside the page
  sessionStorage.setItem("vaiu-bookings", JSON.stringify({ bk_0123456789ab: "asha@example.com" })); // this tab made the booking
  const make = vi.fn(() => "blob:x");
  Object.assign(URL, { createObjectURL: make, revokeObjectURL: vi.fn() });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  const { u } = open("/booking/bk_0123456789ab");
  await heading("Booked");
  await u.click(await screen.findByRole("button", { name: "Copy ID" }));
  expect(await navigator.clipboard.readText()).toBe("bk_0123456789ab");
  await u.click(screen.getByRole("button", { name: "Add to calendar" }));
  expect(make).toHaveBeenCalled();
  expect((make.mock.calls[0] as unknown as [Blob])[0].type).toContain("text/calendar");
  expect(click).toHaveBeenCalled();
  cleanup();
  be.api.bookings.get("bk_0123456789ab").status = "cancelled";
  open("/booking/bk_0123456789ab");
  expect(await heading("Cancelled")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Cancel booking" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Add to calendar" })).toBeNull();
});

test("calendar file: India time converted to UTC, two hours, escaped text", () => {
  const ics = calendarFile({ booking_id: "bk_1", status: "confirmed", restaurant: restaurant("koregaon-kitchen"), date: "2026-12-19", time: "20:00", party_size: 4, customer_name: "A" }, "Table at Koregaon Kitchen", new Date("2026-12-18T05:00:00Z"));
  expect(ics).toContain("DTSTART:20261219T143000Z");
  expect(ics).toContain("DTEND:20261219T163000Z");
  expect(ics).toContain("LOCATION:Koregaon Kitchen\\, Koregaon Park\\, Pune");
  expect(ics.startsWith("BEGIN:VCALENDAR\r\n")).toBe(true);
  expect(ics.endsWith("END:VCALENDAR\r\n")).toBe(true);
});

test("an address that leads nowhere says so", async () => {
  open("/a/b/c/d");
  expect(await heading("Page not found")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Choose a city" })).toBeInTheDocument();
});

// ---------- the whole tap path, and Back ----------
test("the whole tap path ends in a ticket, by hand only, and Back keeps the choices and the scroll", async () => {
  be.api.pin("koregaon-kitchen", TODAY, "20:00", "free");
  const { u } = open("/");
  await u.click(await screen.findByRole("link", { name: /Pune/ }));
  await heading("Restaurants in Pune");
  await u.click(await screen.findByRole("link", { name: "Koregaon Kitchen" }));
  await heading("Koregaon Kitchen");
  await u.click(await screen.findByRole("button", { name: "8:00 pm" }));
  Object.defineProperty(window, "scrollY", { value: 340, configurable: true });
  const scroll = vi.spyOn(window, "scrollTo");
  await u.click(screen.getByRole("link", { name: "Book a table" }));
  await heading("Koregaon Kitchen");
  await screen.findByRole("form", { name: "Your booking" });
  expect(document.title).toBe("Book a table: Koregaon Kitchen – vaiu");
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1 }));
  expect(screen.getByLabelText("Time")).toHaveValue("20:00");
  Object.defineProperty(window, "scrollY", { value: 0, configurable: true });
  await act(async () => { window.history.back(); await new Promise((r) => setTimeout(r, 20)); });
  await heading("Koregaon Kitchen");
  expect(screen.getByRole("button", { name: "8:00 pm" })).toHaveAttribute("aria-pressed", "true"); // the choice is still there
  await waitFor(() => expect(scroll).toHaveBeenCalledWith(0, 340));
  await act(async () => { window.history.forward(); await new Promise((r) => setTimeout(r, 20)); });
  await u.click(await screen.findByRole("button", { name: "One guest more" }));
  await u.type(screen.getByLabelText("Name"), "Asha Rao");
  await u.type(screen.getByLabelText("Email"), "asha@example.com");
  await u.tab(); // a detail is sent when the person leaves the field
  await u.click(await screen.findByRole("button", { name: "Confirm booking" }));
  expect(await heading("Booked")).toBeInTheDocument();
  expect(screen.getByText(/^bk_/, { selector: ".id" })).toBeInTheDocument();
  expect(be.chatCalls().filter((c) => c.body.text).map((c) => c.body.text)).toEqual(["yes"]); // nothing was said but the one yes
  expect(be.api.bookings.size).toBe(1);
});

// ---------- the assistant and the screens share one booking ----------
const KKR = restaurant("koregaon-kitchen");
const said = { ...NONE, city: "pune", restaurant_id: "r009", date: TOMORROW, time: "20:00", party_size: 4 };

test("assistant: a restaurant chosen by voice opens its screen with what was said", async () => {
  be.chat.push(reply({ reply: "Koregaon Kitchen it is. What name?", asking: "customer_name", slots: said, restaurant: KKR }));
  const { u } = open("/");
  await openAssistant(u);
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "Koregaon Kitchen tomorrow at 8 for four{Enter}");
  await waitPath(`${KK}?date=${TOMORROW}&time=20%3A00&guests=4`);
  expect(await heading("Koregaon Kitchen")).toBeInTheDocument();
  expect((await screen.findAllByText("4 guests")).length).toBeGreaterThan(0);
});

test("assistant: restaurants it offers are tappable choices that send `set`", async () => {
  be.chat.push(reply({ reply: "Which one?", asking: "restaurant", slots: { ...NONE, city: "indore" }, restaurants: [restaurant("saffron-courtyard"), restaurant("sarafa-nights")] }));
  const { u } = open("/");
  const panel = await openAssistant(u);
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "Indore{Enter}");
  await waitPath(/^\/indore/);
  await u.click(await within(panel).findByRole("button", { name: /Sarafa Nights/ }));
  await waitFor(() => expect(be.chatCalls().at(-1)!.body).toMatchObject({ text: "", set: { restaurant_id: "r002" } }));
});

test("assistant: what was tapped is sent before the next message, and a spoken booking opens the ticket", async () => {
  seed();
  sessionStorage.setItem("vaiu-email", "asha@example.com"); // no name yet: no summary, so the assistant stays beside the page
  be.api.pin("koregaon-kitchen", TOMORROW, "20:00", "free");
  const { u } = open(`${KK}?date=${TOMORROW}&time=20%3A00&guests=2`);
  await screen.findByRole("button", { name: "8:00 pm" });
  await u.click(screen.getByRole("button", { name: "One guest more" }));
  be.chat.length = 0;
  const panel = await openAssistant(u);
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "hello, is there a dress code in the evening at this place, and is it fine for children?{Enter}");
  await within(panel).findByText(/./, { selector: ".msg.agent" });
  const [sync, text] = be.chatCalls();
  expect(sync!.body).toMatchObject({ text: "", set: { restaurant_id: "r009", city: "pune", date: TOMORROW, time: "20:00", party_size: 3 } });
  expect(text!.body).toMatchObject({ text: "hello, is there a dress code in the evening at this place, and is it fine for children?" });
  be.chat.push(reply({ reply: "Done.", stage: "done", booking: { booking_id: "bk_0123456789ab", date: TOMORROW, time: "20:00", party_size: 3 } }));
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "book it{Enter}");
  await waitPath("/booking/bk_0123456789ab");
  expect(await heading("Booked")).toBeInTheDocument();
});

test("assistant: a summary it reaches opens the booking page, which shows exactly that summary", async () => {
  person();
  be.api.pin("koregaon-kitchen", TOMORROW, "20:00", "free");
  const full = { ...said, party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" };
  const proposal = { restaurant: "Koregaon Kitchen", restaurant_id: "r009", city: "pune", date: TOMORROW, time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" };
  be.chat.push(reply({ reply: "Shall I book it?", stage: "awaiting_confirm", slots: full, restaurant: KKR, proposal }));
  const { u } = open("/");
  await openAssistant(u);
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "everything{Enter}");
  await waitPath(`${KK}/book?date=${TOMORROW}&time=20%3A00&guests=4`);
  expect(await screen.findByLabelText("Name")).toHaveValue("Asha Rao");
  expect(screen.queryByRole("button", { name: "Assistant" })).toBeNull(); // the page is the assistant
});

test("assistant: starting again from the cities does not bring the earlier restaurant back", async () => {
  const { u } = open("/");
  await openAssistant(u);
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "Indore{Enter}");
  await waitPath(/^\/indore/);
  be.chat.push(reply({ reply: "Saffron.", slots: { ...NONE, city: "indore", restaurant_id: "r001" }, restaurant: restaurant("saffron-courtyard") }));
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "Saffron{Enter}");
  await waitPath(/^\/indore\/saffron-courtyard/);
  await u.click(screen.getByRole("link", { name: "vaiu home" })); // back to the cities
  await heading("Where are you eating?");
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "a table{Enter}");
  await waitFor(() => expect(be.chatCalls().at(-1)!.body.text).toBe("a table"));
  // the server cannot be told to forget a restaurant, so the next message goes to a new session; no null is ever sent for it
  expect(be.chatCalls().at(-1)!.body.session_id).not.toBe(be.chatCalls()[0]!.body.session_id);
  expect(be.chatCalls().some((c) => c.body.set && "restaurant_id" in c.body.set && c.body.set.restaurant_id == null)).toBe(false);
});

test("assistant: the cuisine chosen on the list and the one 'All' brings back are both sent (a null clears it)", async () => {
  const { u } = open("/indore?cuisine=chinese");
  await screen.findByRole("link", { name: "Bamboo Garden" });
  await openAssistant(u);
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "hello{Enter}");
  await waitFor(() => expect(be.chatCalls()).toHaveLength(2));
  expect(be.chatCalls()[0]!.body.set).toMatchObject({ city: "indore", cuisine: "chinese" });
  await u.click(screen.getByRole("button", { name: "All" }));
  await u.type(screen.getByRole("textbox", { name: "Speak or type" }), "again{Enter}");
  await waitFor(() => expect(be.chatCalls()).toHaveLength(4));
  expect(be.chatCalls()[2]!.body).toMatchObject({ text: "", set: { cuisine: null } });
});

// ---------- the three languages ----------
test("every string exists in English, Hindi and Hinglish, and none is empty", () => {
  const walk = (o: unknown, path = ""): string[] => (o && typeof o === "object" ? Object.entries(o).flatMap(([k, v]) => walk(v, `${path}.${k}`)) : [`${path}:${typeof o}`]);
  const en = walk(STRINGS.en);
  expect(walk(STRINGS.hi)).toEqual(en);
  expect(walk(STRINGS.hinglish)).toEqual(en);
  for (const l of ["hi", "hinglish"] as const) {
    const s = STRINGS[l];
    expect(s.guestsN(3)).toContain("3");
    expect(s.fullAt("8:00")).toContain("8:00");
    expect(s.restaurantCount(1)).toBeTruthy();
    for (const [k, v] of Object.entries(s)) if (typeof v === "string") expect(v.trim(), `${l}.${k}`).not.toBe("");
  }
  expect(/[ऀ-ॿ]/.test(STRINGS.hi.cityHeading)).toBe(true);
  expect(/[ऀ-ॿ]/.test(STRINGS.hinglish.cityHeading)).toBe(false);
});

test("Hindi: the restaurant list and strip are in Hindi, with Hindi city and cuisine names", async () => {
  localStorage.setItem("vaiu-lang", "hi");
  open("/indore");
  expect(await screen.findByRole("heading", { level: 1, name: "इंदौर के रेस्टोरेंट" })).toBeInTheDocument();
  expect(await screen.findByRole("button", { name: "उत्तर भारतीय" })).toBeInTheDocument();
  expect(document.title).toBe("इंदौर – vaiu");
});
