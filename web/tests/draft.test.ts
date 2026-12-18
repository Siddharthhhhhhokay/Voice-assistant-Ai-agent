// The pure rules of the booking page: what is sent, what counts as the summary, what the server cannot be told.
import { expect, test } from "vitest";
import type { Proposal } from "../src/api";
import { EMPTY, askedField, difference, forgotten, fromSlots, isComplete, matches, proposalKey, validEmail, validName } from "../src/draft";

const FULL = { guests: 4, date: "2026-12-19", time: "20:00", name: "Asha Rao", email: "asha@example.com" };
const PROPOSAL: Proposal = { restaurant: "Koregaon Kitchen", restaurant_id: "r009", city: "pune", date: "2026-12-19", time: "20:00", party_size: 4, customer_name: "Asha Rao", email: "asha@example.com" };

test("only what the server lacks is sent, trimmed, under the server's names", () => {
  expect(difference(FULL, null)).toEqual({ party_size: 4, date: "2026-12-19", time: "20:00", customer_name: "Asha Rao", email: "asha@example.com" });
  expect(difference(FULL, FULL)).toEqual({});
  expect(difference({ ...FULL, guests: 5, name: " Asha Rao " }, FULL)).toEqual({ party_size: 5 });
  expect(difference({ ...EMPTY, date: "2026-12-19" }, null)).toEqual({ date: "2026-12-19" }); // empty fields are not sent
});

test("a name or email that cannot be right is not sent, and a refused field is skipped", () => {
  expect(difference({ ...FULL, name: "R2D2" }, null)).not.toHaveProperty("customer_name");
  expect(difference({ ...FULL, email: "asha@" }, null)).not.toHaveProperty("email");
  expect(difference(FULL, null, new Set(["time"]))).not.toHaveProperty("time");
  for (const ok of ["Asha Rao", "Will Smith", "Jo", "राहुल शर्मा", "D'Souza", "Anne-Marie"]) expect(validName(ok), ok).toBe(true);
  for (const bad of ["", "<script>", "a1", "john@x.com", "  "]) expect(validName(bad), bad).toBe(false);
  expect(validEmail("a@b.co")).toBe(true);
  expect(validEmail("a@b")).toBe(false);
});

test("the server cannot forget a detail: emptying one on the page needs a new session", () => {
  expect(forgotten({ ...FULL, name: "" }, FULL)).toBe(true);
  expect(forgotten({ ...FULL, guests: null }, FULL)).toBe(true);
  expect(forgotten({ ...FULL, guests: 5 }, FULL)).toBe(false); // changed, not emptied
  expect(forgotten(EMPTY, null)).toBe(false); // nothing held yet
});

test("the summary is exactly the server's proposal", () => {
  expect(matches(FULL, PROPOSAL)).toBe(true);
  expect(matches({ ...FULL, email: "ASHA@example.com " }, PROPOSAL)).toBe(true);
  for (const change of [{ guests: 5 }, { date: "2026-12-20" }, { time: "20:30" }, { name: "Rohit" }, { email: "other@example.com" }]) expect(matches({ ...FULL, ...change }, PROPOSAL)).toBe(false);
  expect(matches(FULL, null)).toBe(false);
});

test("one request id for one proposal and one sentence", () => {
  expect(proposalKey(PROPOSAL, "Yes ")).toBe(proposalKey(PROPOSAL, "yes"));
  expect(proposalKey(PROPOSAL, "yes")).not.toBe(proposalKey({ ...PROPOSAL, party_size: 5 }, "yes"));
  expect(proposalKey(PROPOSAL, "yes")).not.toBe(proposalKey(PROPOSAL, "no"));
});

test("slots to fields, completeness, and which field a question is about", () => {
  const f = fromSlots({ city: "pune", cuisine: null, date: "2026-12-19", time: null, party_size: 4, customer_name: null, email: "a@b.co" });
  expect(f).toEqual({ guests: 4, date: "2026-12-19", time: null, name: "", email: "a@b.co" });
  expect(isComplete(f)).toBe(false);
  expect(isComplete(FULL)).toBe(true);
  expect(askedField("party_size")).toBe("guests");
  expect(askedField("customer_name")).toBe("name");
  expect(askedField("restaurant")).toBeNull();
  expect(askedField(null)).toBeNull();
});
