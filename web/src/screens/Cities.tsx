import { useMemo, useState, type FormEvent } from "react";
import { getCities } from "../api";
import { useQuery } from "../data";
import { cityName } from "../format";
import { useFlow } from "../flow";
import { Link, useNavigate } from "../router";
import { Busy, Heading, Problem, Screen, Skeleton, useT } from "../ui";

export const LAST_CITY = "vaiu-last-city";
const lastCity = () => { try { return localStorage.getItem(LAST_CITY); } catch { return null; } };

export function Cities() {
  const t = useT();
  const { lang } = useFlow();
  const navigate = useNavigate();
  const cities = useQuery("cities", (signal) => getCities(signal));
  const [search, setSearch] = useState("");
  const last = lastCity();

  const sorted = useMemo(() => [...(cities.data ?? [])].sort((a, b) => Number(b.id === last) - Number(a.id === last)), [cities.data, last]);
  const q = search.trim().toLowerCase();
  const shown = q ? sorted.filter((c) => [c.id, c.name, cityName(c.id, lang)].some((n) => n.toLowerCase().includes(q))) : sorted;
  const submit = (e: FormEvent) => { e.preventDefault(); if (shown[0]) navigate(`/${shown[0].id}`); };

  return (
    <Screen title={t.pageTitle.cities} ready={!cities.loading}>
      <Heading>{t.cityHeading}</Heading>
      <form className="search" role="search" onSubmit={submit}>
        <input type="search" name="city" value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t.citySearch} aria-label={t.citySearchLabel}
          autoComplete="off" enterKeyHint="go" />
      </form>
      {cities.error && <Problem error={cities.error} onRetry={cities.reload} />}
      {cities.loading && (
        <Busy><ul className="list">{[0, 1, 2, 3].map((i) => <li key={i}><div className="row-skeleton"><Skeleton w="40%" h="1.3em" /><Skeleton w="20%" /></div></li>)}</ul></Busy>
      )}
      {cities.data && q && shown.length === 0 && <p className="note" role="status">{t.noCityFor(search.trim())} {t.weAreIn}</p>}
      {cities.data && (
        <ul className="list" aria-label={t.cityHeading}>
          {(shown.length ? shown : sorted).map((c) => (
            <li key={c.id}>
              <Link to={`/${c.id}`} className="row">
                <span className="row-main">
                  <span className="row-title">{cityName(c.id, lang)}</span>
                  {c.id === last && <span className="tag">{t.lastCity}</span>}
                </span>
                <span className="row-meta">{t.restaurantCount(c.restaurants)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Screen>
  );
}
