import { useEffect, useRef, useState, type ReactNode } from "react";
import type { ApiError } from "./api";
import { STRINGS } from "./i18n";
import { useFlow } from "./flow";
import { Link, useLocation, useRouterFlags } from "./router";

export function useOnline() {
  const [on, setOn] = useState(() => navigator.onLine);
  useEffect(() => {
    const up = () => setOn(true), down = () => setOn(false);
    window.addEventListener("online", up); window.addEventListener("offline", down);
    return () => { window.removeEventListener("online", up); window.removeEventListener("offline", down); };
  }, []);
  return on;
}

export const useT = () => STRINGS[useFlow().lang];

/** One screen: sets the page title and, after Back, puts the page where it was once there is something to scroll. */
export function Screen({ title, ready = true, wide, children }: { title: string; ready?: boolean; wide?: boolean; children: ReactNode }) {
  const { takeScroll } = useRouterFlags();
  const { key } = useLocation();
  useEffect(() => { document.title = `${title} – vaiu`; }, [title]);
  useEffect(() => {
    if (!ready) return;
    const y = takeScroll();
    if (y != null) window.scrollTo(0, y);
  }, [ready, key, takeScroll]);
  return <div className={wide ? "screen broad" : "screen"}>{children}</div>;
}

/** The heading takes focus when a screen opens after a tap or Back, so a screen reader starts at the new page. */
export function Heading({ children, className }: { children: ReactNode; className?: string }) {
  const ref = useRef<HTMLHeadingElement>(null);
  const { takeFocus } = useRouterFlags();
  useEffect(() => { if (takeFocus()) ref.current?.focus({ preventScroll: true }); }, [takeFocus]);
  return <h1 ref={ref} tabIndex={-1} className={className}>{children}</h1>;
}

export function Skeleton({ w, h = "1em", className = "" }: { w?: string; h?: string; className?: string }) {
  return <span className={`skeleton ${className}`} style={{ width: w, height: h }} aria-hidden="true" />;
}

/** Said once for a screen reader while a page loads. */
export function Busy({ children }: { children: ReactNode }) {
  const t = useT();
  return <div aria-busy="true"><p className="sr" role="status">{t.loading}</p>{children}</div>;
}

export function Problem({ error, onRetry }: { error: ApiError; onRetry?(): void }) {
  const t = useT();
  const online = useOnline();
  return (
    <div className="problem" role="alert">
      <p>{!online || error.kind === "network" ? (online ? t.err.network : t.offlineFailed) : t.loadFailed}</p>
      {onRetry && <button type="button" className="secondary" onClick={onRetry}>{t.tryAgain}</button>}
    </div>
  );
}

export function Missing({ text, to, action }: { text: string; to: string; action: string }) {
  return (
    <div className="problem">
      <p>{text}</p>
      <Link to={to} className="button secondary">{action}</Link>
    </div>
  );
}

/** A native picker: the best thumb control on a phone. */
export function Pick({ label, value, onChange, children }: { label: string; value: string; onChange(v: string): void; children: ReactNode }) {
  return (
    <label className="pick">
      <span className="sr">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)}>{children}</select>
    </label>
  );
}

export const priceMarks = (n: number) => "₹".repeat(Math.min(3, Math.max(1, n)));
