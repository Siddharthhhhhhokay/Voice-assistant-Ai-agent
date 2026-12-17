import { isISODate, isTime, todayISO } from "./format";
import { href, matchRoute, type Route } from "./router";

/** What the person has picked so far. On the tap screens this lives in the address, so a shared link or a refresh keeps it. */
export type Choice = { city: string | null; slug: string | null; date: string | null; time: string | null; guests: number | null; cuisine: string | null };

export const MAX_GUESTS = 20;
export const DEFAULT_GUESTS = 2;

export function parseChoice(route: Route, search: URLSearchParams): Choice {
  const date = search.get("date");
  const time = search.get("time");
  const guests = Number(search.get("guests"));
  return {
    city: "city" in route ? route.city : null,
    slug: "slug" in route ? route.slug : null,
    date: isISODate(date) && date >= todayISO() ? date : null,
    time: isTime(time) ? time : null,
    guests: Number.isInteger(guests) && guests >= 1 && guests <= MAX_GUESTS ? guests : null,
    cuisine: "name" in route && route.name === "restaurants" ? search.get("cuisine")?.toLowerCase() || null : null,
  };
}

export const choiceQuery = (c: Choice) => ({ date: c.date, time: c.time, guests: c.guests });

/** The path for a screen of the booking path, with the choices in the query. */
export const restaurantPath = (c: Choice, step: "" | "/book" = "") => href(`/${c.city}/${c.slug}${step}`, choiceQuery(c));
export const listPath = (c: Choice) => href(`/${c.city}`, { ...choiceQuery(c), cuisine: c.cuisine });

/** The screens where the choice is complete enough to book. */
export const complete = (c: Choice): c is Choice & { city: string; slug: string; date: string; time: string; guests: number } =>
  !!(c.city && c.slug && c.date && c.time && c.guests);

export const parsePath = (path: string, search: string) => parseChoice(matchRoute(path), new URLSearchParams(search));
