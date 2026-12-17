import { useEffect } from "react";
import { getRestaurants, type Restaurant } from "../api";
import { DEFAULT_GUESTS, MAX_GUESTS, listPath, parseChoice, restaurantPath, type Choice } from "../choice";
import { useQuery } from "../data";
import { addDays, cityName, cuisineName, dayName, formatDate, formatTime, todayISO } from "../format";
import { useFlow } from "../flow";
import { Link, useNavigate, useSearch, type Route } from "../router";
import { Busy, Heading, Missing, Pick, priceMarks, Problem, Screen, Skeleton, useT } from "../ui";
import { LAST_CITY } from "./Cities";

export const TIMES = Array.from({ length: 22 }, (_, i) => `${12 + Math.floor(i / 2)}:${i % 2 ? "30" : "00"}`);
export const dayOptions = () => Array.from({ length: 14 }, (_, i) => addDays(todayISO(), i));

export function Restaurants({ route }: { route: Extract<Route, { name: "restaurants" }> }) {
  const t = useT();
  const { lang, know } = useFlow();
  const navigate = useNavigate();
  const search = useSearch();
  const c = parseChoice(route, search);
  const city = cityName(route.city, lang);
  const date = c.date ?? todayISO();
  const guests = c.guests ?? DEFAULT_GUESTS;

  const list = useQuery(`restaurants|${route.city}|${date}|${c.time}|${guests}`,
    (signal) => getRestaurants({ city: route.city, date, time: c.time, guests }, signal), route.city);
  const all = list.data;
  useEffect(() => { if (all) know(all); if (all?.length) try { localStorage.setItem(LAST_CITY, route.city); } catch { /* private mode */ } }, [all, know, route.city]);

  const cuisines = [...new Set((all ?? []).map((r) => r.cuisine))].sort((a, b) => cuisineName(a, lang).localeCompare(cuisineName(b, lang), lang === "hi" ? "hi" : "en"));
  const shown = (all ?? []).filter((r) => !c.cuisine || r.cuisine === c.cuisine);
  const set = (change: Partial<Choice>) => navigate(listPath({ ...c, ...change }), { replace: true });

  return (
    <Screen title={city} ready={!list.loading}>
      <nav className="crumbs"><Link to="/">{t.allCities}</Link></nav>
      <Heading>{t.inCity(city)}</Heading>
      {all && all.length === 1 && <p className="lede">{t.oneRestaurant(city)}</p>}
      {all && all.length > 1 && <p className="lede">{t.restaurantCount(all.length)}</p>}

      <div className="filters" role="group" aria-label={t.filters}>
        <Pick label={t.date} value={date} onChange={(v) => set({ date: v })}>
          {dayOptions().map((d) => <option key={d} value={d}>{dayName(d, lang, t)}, {formatDate(d, lang, false)}</option>)}
        </Pick>
        <Pick label={t.time} value={c.time ?? ""} onChange={(v) => set({ time: v || null })}>
          <option value="">{t.anyTime}</option>
          {TIMES.map((x) => <option key={x} value={x}>{formatTime(x, lang)}</option>)}
        </Pick>
        <Pick label={t.guests} value={String(guests)} onChange={(v) => set({ guests: Number(v) })}>
          {Array.from({ length: MAX_GUESTS }, (_, i) => <option key={i} value={i + 1}>{t.guestsN(i + 1)}</option>)}
        </Pick>
      </div>
      {cuisines.length > 1 && (
        <div className="chips" role="group" aria-label={t.cuisineFilter}>
          <button type="button" aria-pressed={!c.cuisine} onClick={() => set({ cuisine: null })}>{t.allCuisines}</button>
          {cuisines.map((x) => <button key={x} type="button" aria-pressed={c.cuisine === x} onClick={() => set({ cuisine: x })}>{cuisineName(x, lang)}</button>)}
        </div>
      )}

      {list.error && <Problem error={list.error} onRetry={list.reload} />}
      {list.loading && <Busy><ul className="places">{[0, 1, 2].map((i) => <li key={i} className="place"><Skeleton w="55%" h="1.5em" /><Skeleton w="35%" /><Skeleton w="70%" h="44px" /></li>)}</ul></Busy>}
      {all && all.length === 0 && <Missing text={t.noRestaurantsIn(city)} to="/" action={t.startOver} />}
      {all && all.length > 0 && shown.length === 0 && (
        <div className="problem" role="status">
          <p>{t.noMatch(cuisineName(c.cuisine ?? "", lang), city)}</p>
          <button type="button" className="secondary" onClick={() => set({ cuisine: null })}>{t.showAllCuisines}</button>
        </div>
      )}
      {shown.length > 0 && (
        <ul className="places" data-stale={list.stale || undefined}>
          {shown.map((r) => <Place key={r.id} r={r} c={{ ...c, date, guests }} single={all?.length === 1} />)}
        </ul>
      )}
    </Screen>
  );
}

function Place({ r, c, single }: { r: Restaurant; c: Choice; single: boolean }) {
  const t = useT();
  const { lang } = useFlow();
  const at = { ...c, city: r.city, slug: r.slug };
  const full = c.time != null && r.available === false;
  return (
    <li className="place" data-full={full || undefined}>
      <h2 className="place-name"><Link to={restaurantPath(at)}>{r.name}</Link></h2>
      <p className="place-meta">
        {r.area}<span className="dot" aria-hidden="true">·</span>{cuisineName(r.cuisine, lang)}<span className="dot" aria-hidden="true">·</span>
        <span className="price" role="img" aria-label={t.priceLabel(r.price)}>{priceMarks(r.price)}</span>
      </p>
      {single && <p className="place-about">{r.description}</p>}
      {single && <p className="place-hours">{t.hours(formatTime(r.hours.open, lang), formatTime(r.hours.close, lang))}</p>}
      {full && <p className="full">{t.fullAt(formatTime(c.time!, lang))}</p>}
      {r.next_times && (
        r.next_times.length ? (
          <div className="times">
            <span className="label">{t.freeTimes}</span>
            <ul>{r.next_times.map((x) => <li key={x}><Link to={restaurantPath({ ...at, time: x })} className="chip">{formatTime(x, lang)}</Link></li>)}</ul>
          </div>
        ) : <p className="note">{t.noFreeTimes}</p>
      )}
    </li>
  );
}
