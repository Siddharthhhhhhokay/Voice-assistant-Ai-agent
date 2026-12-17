import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

/** The last answer for each request, so that Back shows a page at once and then refreshes it. */
const cache = new Map<string, unknown>();

/** Forgets every answer (a new visit, and tests). */
export const clearCache = () => cache.clear();

/** Fills the cache with an answer we already hold, so the next screen opens with it. */
export const prime = (key: string, data: unknown) => { cache.set(key, data); };

export type Query<T> = {
  data: T | undefined;
  error: ApiError | null;
  /** Nothing to show yet: show a skeleton. */
  loading: boolean;
  /** The data shown is from the previous key and is being replaced. */
  stale: boolean;
  reload(): void;
};

/**
 * `key` names the request (null = nothing to load). Cached data for the same key is shown while it reloads.
 * With `keep`, the previous key's data stays until the new answer arrives, as long as the earlier answer had the same `keep` value
 * (a list that is only being filtered keeps its rows; a different day does not).
 */
export function useQuery<T>(key: string | null, load: (signal: AbortSignal) => Promise<T>, keep?: string): Query<T> {
  const [tick, setTick] = useState(0);
  const [answer, setAnswer] = useState<{ key: string; data?: T; error?: ApiError } | null>(null);
  const loadRef = useRef(load);
  loadRef.current = load;
  const previous = useRef<{ keep?: string; data: T } | undefined>(undefined);

  useEffect(() => {
    if (key == null) return;
    const ctl = new AbortController();
    loadRef.current(ctl.signal).then(
      (data) => { if (!ctl.signal.aborted) { cache.set(key, data); setAnswer({ key, data }); } },
      (e: unknown) => { if (!ctl.signal.aborted) setAnswer({ key, error: e instanceof ApiError ? e : new ApiError("server") }); },
    );
    return () => ctl.abort();
  }, [key, tick]);

  const mine = key != null && answer?.key === key ? answer : null;
  const error = mine?.error ?? null;
  // when a reload fails, the cached data is still better than nothing
  const own = (mine?.data ?? (key != null ? (cache.get(key) as T | undefined) : undefined)) as T | undefined;
  if (own !== undefined) previous.current = { keep, data: own };
  const data = own ?? (keep !== undefined && !error && previous.current?.keep === keep ? previous.current.data : undefined);

  // when the connection comes back, a failed page loads again by itself
  useEffect(() => {
    if (!error) return;
    const on = () => { setAnswer(null); setTick((n) => n + 1); };
    window.addEventListener("online", on);
    return () => window.removeEventListener("online", on);
  }, [error]);

  return {
    data, error: own === undefined ? error : null,
    loading: key != null && data === undefined && !error,
    stale: own === undefined && data !== undefined,
    reload: useCallback(() => { setAnswer(null); setTick((n) => n + 1); }, []),
  };
}
