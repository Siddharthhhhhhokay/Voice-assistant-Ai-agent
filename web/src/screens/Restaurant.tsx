import { useEffect } from "react";
import { getRestaurant } from "../api";
import { DEFAULT_GUESTS, MAX_GUESTS, listPath, parseChoice, restaurantPath, type Choice } from "../choice";
import { useQuery } from "../data";
import { cityName, cuisineName, dayName, dayNumber, formatDate, formatTime, monthName, todayISO } from "../format";
import { useFlow } from "../flow";
import { Link, useNavigate, useSearch, type Route } from "../router";
import { Busy, Heading, Missing, priceMarks, Problem, Screen, Skeleton, useT } from "../ui";
import { dayOptions } from "./Restaurants";

export function RestaurantScreen({ route }: { route: Extract<Route, { name: "restaurant" }> }) {
  const t = useT();
  const { lang, know } = useFlow();
  const navigate = useNavigate();
  const search = useSearch();
  const c = parseChoice(route, search);
  const date = c.date ?? todayISO();
  const guests = c.guests ?? DEFAULT_GUESTS;
  const at = (change: Partial<Choice>): Choice => ({ ...c, date, guests, ...change });

  const info = useQuery(`restaurant|${route.slug}`, (signal) => getRestaurant(route.slug, {}, signal));
  const day = useQuery(`restaurant|${route.slug}|${date}|${guests}`, (signal) => getRestaurant(route.slug, { date, guests }, signal), date);
  const r = info.data ?? day.data;
  const slots = day.data?.slots;
  const city = cityName(route.city, lang);

  useEffect(() => { if (r) know([r]); }, [r, know]);
  // the link names another city than the restaurant's: go to the right address
  useEffect(() => { if (r && r.city !== route.city) navigate(restaurantPath({ ...c, city: r.city, slug: r.slug }), { replace: true }); }, [r, route.city]); // eslint-disable-line react-hooks/exhaustive-deps
  // a time that is taken on this day is dropped
  useEffect(() => {
    if (c.time && slots?.some((s) => s.time === c.time && !s.available)) navigate(restaurantPath({ ...c, time: null }), { replace: true });
  }, [slots]); // eslint-disable-line react-hooks/exhaustive-deps

  if (info.error?.kind === "notfound" || day.error?.kind === "notfound") {
    return (
      <Screen title={t.pageTitle.notFound}>
        <Heading>{t.notFoundTitle}</Heading>
        <Missing text={t.restaurantMissing} to={`/${route.city}`} action={t.allCities} />
      </Screen>
    );
  }
  const set = (change: Partial<Choice>) => navigate(restaurantPath(at(change)), { replace: true });
  const open = (slots ?? []).filter((s) => s.available).length;

  return (
    <Screen title={r ? `${r.name}, ${city}` : city} ready={!!r}>
      <nav className="crumbs"><Link to={listPath(c)}>{t.inCity(city)}</Link></nav>
      <Heading>{r ? r.name : <Skeleton w="60%" h="1.2em" />}</Heading>
      {!r && !info.error && <Busy><Skeleton w="45%" /><div className="gap" /><Skeleton w="90%" /><Skeleton w="80%" /></Busy>}
      {info.error && !r && <Problem error={info.error} onRetry={() => { info.reload(); day.reload(); }} />}
      {r && (
        <>
          <p className="place-meta">
            {r.area}<span className="dot" aria-hidden="true">·</span>{cuisineName(r.cuisine, lang)}<span className="dot" aria-hidden="true">·</span><span className="price" role="img" aria-label={t.priceLabel(r.price)}>{priceMarks(r.price)}</span>
          </p>
          <p className="description">{r.description}</p>
          <p className="place-hours">{t.hours(formatTime(r.hours.open, lang), formatTime(r.hours.close, lang))}</p>
        </>
      )}

      <section className="pick-block" aria-labelledby="guests-h">
        <h2 id="guests-h" className="label">{t.guests}</h2>
        <div className="stepper" role="group" aria-labelledby="guests-h">
          <button type="button" aria-label={t.minusGuest} disabled={guests <= 1} onClick={() => set({ guests: guests - 1 })}>−</button>
          <output aria-live="polite">{t.guestsN(guests)}</output>
          <button type="button" aria-label={t.plusGuest} disabled={guests >= MAX_GUESTS} onClick={() => set({ guests: guests + 1 })}>+</button>
        </div>
      </section>

      <section className="pick-block" aria-labelledby="date-h">
        <h2 id="date-h" className="label">{t.chooseDay}</h2>
        <ul className="strip">
          {dayOptions().map((d) => (
            <li key={d}>
              <button type="button" aria-pressed={d === date} onClick={() => set({ date: d })}
                aria-label={`${dayName(d, lang, t)}, ${formatDate(d, lang, false)}`}>
                <span className="strip-day">{dayName(d, lang, t)}</span>
                <span className="strip-num">{dayNumber(d)}</span>
                <span className="strip-month">{monthName(d, lang)}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="pick-block" aria-labelledby="time-h">
        <h2 id="time-h" className="label">{t.chooseTime}</h2>
        {day.error && !slots && <Problem error={day.error} onRetry={day.reload} />}
        {day.loading && <Busy><ul className="slots">{Array.from({ length: 10 }, (_, i) => <li key={i}><Skeleton h="44px" className="chip-skeleton" /></li>)}</ul></Busy>}
        {slots && open === 0 && <p className="note" role="status">{t.noSlotsDay}</p>}
        {slots && (["morning", "evening"] as const).map((part) => {
          const group = slots.filter((s) => (part === "morning" ? s.time < "17:00" : s.time >= "17:00"));
          return group.length === 0 ? null : (
            <div key={part} role="group" aria-label={t[part]} data-stale={day.stale || undefined}>
              <p className="label part" aria-hidden="true">{t[part]}</p>
              <ul className="slots">
                {group.map((s) => (
                  <li key={s.time}>
                    <button type="button" className="chip" aria-pressed={c.time === s.time} disabled={!s.available || day.stale} onClick={() => set({ time: s.time })}>
                      {formatTime(s.time, lang)}{!s.available && <span className="sr"> ({t.taken})</span>}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </section>

      {r?.facts && r.facts.length > 0 && (
        <section aria-labelledby="facts-h" className="facts">
          <h2 id="facts-h" className="label">{t.goodToKnow}</h2>
          <ul>{r.facts.map((f) => <li key={f}>{f}</li>)}</ul>
        </section>
      )}

      <div className="bar">
        <p className="bar-text" role="status">
          {c.date || c.time || c.guests
            ? <>{(c.date || c.time) && <span>{[c.date && formatDate(c.date, lang), c.time && formatTime(c.time, lang)].filter(Boolean).join(", ")}</span>}{c.guests && <span>{t.guestsN(c.guests)}</span>}</>
            : t.pickToContinue}
        </p>
        <Link to={restaurantPath(c, "/book")} className="button primary">{t.bookTable}</Link>
      </div>
    </Screen>
  );
}
