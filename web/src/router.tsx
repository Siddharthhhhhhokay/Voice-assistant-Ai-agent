import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type AnchorHTMLAttributes, type MouseEvent, type ReactNode } from "react";

/** A very small router: History API, one `key` per history entry so that Back restores the scroll position. */
type Loc = { path: string; search: string; key: string };
type Nav = { replace?: boolean };
type Ctx = {
  loc: Loc;
  navigate(to: string, opts?: Nav): void;
  /** Set by Back/Forward and by a push to a new path; the next heading takes focus and the page restores or resets its scroll. */
  takeFocus(): boolean;
  takeScroll(): number | null;
};

const RouterContext = createContext<Ctx | null>(null);
const SCROLL_KEY = "vaiu-scroll";

const newKey = () => Math.random().toString(36).slice(2, 10);
const readLoc = (): Loc => ({
  path: window.location.pathname.replace(/(?<=.)\/+$/, "") || "/",
  search: window.location.search,
  key: (window.history.state as { key?: string } | null)?.key ?? "",
});
const scrolls = (): Record<string, number> => { try { return JSON.parse(sessionStorage.getItem(SCROLL_KEY) ?? "{}"); } catch { return {}; } };
const saveScroll = (key: string) => {
  if (!key) return;
  try { sessionStorage.setItem(SCROLL_KEY, JSON.stringify({ ...scrolls(), [key]: window.scrollY })); } catch { /* private mode */ }
};

export function Router({ children }: { children: ReactNode }) {
  const [loc, setLoc] = useState<Loc>(() => {
    if (!(window.history.state as { key?: string } | null)?.key) window.history.replaceState({ key: newKey() }, "");
    return readLoc();
  });
  const locRef = useRef(loc);
  locRef.current = loc;
  const focus = useRef(false);
  const scroll = useRef<number | null>(null);

  useEffect(() => {
    window.history.scrollRestoration = "manual";
    const onPop = () => {
      saveScroll(locRef.current.key);
      const next = readLoc();
      focus.current = next.path !== locRef.current.path;
      scroll.current = scrolls()[next.key] ?? 0;
      setLoc(next);
    };
    const onHide = () => saveScroll(locRef.current.key);
    window.addEventListener("popstate", onPop);
    window.addEventListener("pagehide", onHide);
    return () => { window.removeEventListener("popstate", onPop); window.removeEventListener("pagehide", onHide); };
  }, []);

  const navigate = useCallback((to: string, opts: Nav = {}) => {
    const from = locRef.current;
    const url = new URL(to, window.location.origin);
    const same = url.pathname === from.path;
    if (!opts.replace) saveScroll(from.key);
    const key = opts.replace ? from.key : newKey();
    window.history[opts.replace ? "replaceState" : "pushState"]({ key }, "", url.pathname + url.search);
    if (!opts.replace) { focus.current = !same; scroll.current = 0; }
    else if (!same) { focus.current = true; scroll.current = 0; }
    setLoc(readLoc());
  }, []);

  const takeFocus = useCallback(() => { const f = focus.current; focus.current = false; return f; }, []);
  const takeScroll = useCallback(() => { const s = scroll.current; scroll.current = null; return s; }, []);
  const value = useMemo<Ctx>(() => ({ loc, navigate, takeFocus, takeScroll }), [loc, navigate, takeFocus, takeScroll]);
  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>;
}

function useRouter() {
  const c = useContext(RouterContext);
  if (!c) throw new Error("Router missing");
  return c;
}
export const useLocation = () => useRouter().loc;
export const useNavigate = () => useRouter().navigate;
export const useRouterFlags = () => { const { takeFocus, takeScroll } = useRouter(); return { takeFocus, takeScroll }; };
export const useSearch = () => { const { search } = useRouter().loc; return useMemo(() => new URLSearchParams(search), [search]); };

/** Builds `/path?a=1&b=2`, leaving out empty values. */
export function href(path: string, params: Record<string, string | number | null | undefined> = {}): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v != null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `${path}?${s}` : path;
}

export function Link({ to, replace, onClick, children, ...rest }: { to: string; replace?: boolean } & Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  const navigate = useNavigate();
  const click = (e: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(e);
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || rest.target === "_blank") return;
    e.preventDefault();
    navigate(to, { replace });
  };
  return <a href={to} onClick={click} {...rest}>{children}</a>;
}

export type Route =
  | { name: "cities" } | { name: "lookup" } | { name: "ticket"; id: string }
  | { name: "restaurants"; city: string } | { name: "restaurant"; city: string; slug: string }
  | { name: "book"; city: string; slug: string } | { name: "confirm"; city: string; slug: string } | { name: "notfound" };

export function matchRoute(path: string): Route {
  const p = path.split("/").filter(Boolean).map(decodeURIComponent);
  if (p.length === 0) return { name: "cities" };
  if (p[0] === "booking") return p.length === 1 ? { name: "lookup" } : p.length === 2 ? { name: "ticket", id: p[1]! } : { name: "notfound" };
  const [city, slug, step] = p as [string, string?, string?];
  if (p.length === 1) return { name: "restaurants", city: city.toLowerCase() };
  if (p.length === 2) return { name: "restaurant", city: city.toLowerCase(), slug: slug! };
  if (p.length === 3 && step === "book") return { name: "book", city: city.toLowerCase(), slug: slug! };
  if (p.length === 3 && step === "confirm") return { name: "confirm", city: city.toLowerCase(), slug: slug! };
  return { name: "notfound" };
}
