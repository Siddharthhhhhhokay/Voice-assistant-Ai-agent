import { useEffect, useMemo, useRef, useState } from "react";
import { getHealth, type Health, type Lang } from "./api";
import { Assistant } from "./Assistant";
import { FlowProvider, useFlow } from "./flow";
import { Assist } from "./icons";
import { Link, matchRoute, Router, useLocation, useNavigate } from "./router";
import { Book } from "./screens/Book";
import { Cities } from "./screens/Cities";
import { RestaurantScreen } from "./screens/Restaurant";
import { Restaurants } from "./screens/Restaurants";
import { Lookup, Ticket } from "./screens/Ticket";
import { browserSpeechInput, browserSpeechOutput, type SpeechInput, type SpeechOutput } from "./speech";
import { Heading, Missing, Screen, useOnline, useT } from "./ui";

const LANGS: { id: Lang; label: string; name: string }[] = [
  { id: "en", label: "EN", name: "English" }, { id: "hi", label: "हिं", name: "हिंदी" },
];

const NARROW = "(max-width: 899px)";
function useNarrow() {
  const [narrow, setNarrow] = useState(() => window.matchMedia?.(NARROW).matches ?? false);
  useEffect(() => {
    const q = window.matchMedia?.(NARROW);
    const on = () => setNarrow(q.matches);
    q?.addEventListener("change", on);
    return () => q?.removeEventListener("change", on);
  }, []);
  return narrow;
}

/** How the assistant is running, asked once when the page opens. No answer (an older server, no connection) means nothing is shown. */
function useHealth() {
  const [health, setHealth] = useState<Health | null>(null);
  useEffect(() => {
    const ctl = new AbortController();
    getHealth(ctl.signal).then((h) => { if (!ctl.signal.aborted) setHealth(h); }, () => undefined);
    return () => ctl.abort();
  }, []);
  return health;
}

/** The footer's quiet note on the mode: which one is running, and, only when it is not the one asked for, that and why in a fixed phrase. */
function ModeBadge({ health }: { health: Health }) {
  const t = useT();
  const fell = health.requested !== health.active;
  return (
    <span className="mode" data-mode={health.active} data-fallback={fell || undefined}>
      <span className="mode-name">{t.modeName[health.active]}</span>
      {fell && <span className="mode-note">{t.modeUnavailable[health.requested]}, {t.modeUsing[health.active]}</span>}
    </span>
  );
}

/** The summary is part of the booking page now: an old link to it opens the page with the same choices. */
function ToBook({ to }: { to: string }) {
  const navigate = useNavigate();
  useEffect(() => navigate(to, { replace: true }), [to, navigate]);
  return null;
}

function Routes({ input, output }: { input: SpeechInput; output: SpeechOutput }) {
  const { path, search } = useLocation();
  const t = useT();
  const route = matchRoute(path);
  switch (route.name) {
    case "cities": return <Cities key={path} />;
    case "lookup": return <Lookup key={path} />;
    case "ticket": return <Ticket key={path} id={route.id} />;
    case "restaurants": return <Restaurants key={path} route={route} />;
    case "restaurant": return <RestaurantScreen key={path} route={route} />;
    case "book": return <Book key={path} route={route} input={input} output={output} />;
    case "confirm": return <ToBook key={path} to={`${path.replace(/\/confirm$/, "/book")}${search}`} />;
    default: return (
      <Screen key={path} title={t.pageTitle.notFound}>
        <Heading>{t.notFoundTitle}</Heading>
        <Missing text={t.pageMissing} to="/" action={t.startOver} />
      </Screen>
    );
  }
}

function Shell({ input, output }: { input: SpeechInput; output: SpeechOutput }) {
  const t = useT();
  const { lang, setLang, last } = useFlow();
  const { path } = useLocation();
  const onBook = matchRoute(path).name === "book"; // the booking page is the assistant: no panel beside it
  const online = useOnline();
  const health = useHealth();
  const narrow = useNarrow();
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const modal = open && narrow && !onBook; // on a wide screen the assistant is a column beside the page, on a phone it is a sheet over it
  const close = () => { setOpen(false); toggle.current?.focus(); };
  // on a phone the sheet covers the page: when a booking is made by voice, show the ticket
  const booked = last?.booking?.booking_id;
  useEffect(() => { if (booked && narrow) setOpen(false); }, [booked, narrow]);

  return (
    <div className="shell" data-assistant={(open && !onBook) || undefined}>
      <div className="page" inert={modal}>
        <header className="top">
          <Link to="/" className="brand" aria-label={t.home}>vaiu</Link>
          <nav className="tools" aria-label="vaiu">
            <Link to="/booking" className="top-link">{t.myBooking}</Link>
            <div className="langs" role="group" aria-label={t.language}>
              {LANGS.map((l) => <button key={l.id} type="button" aria-pressed={lang === l.id} aria-label={l.name} onClick={() => setLang(l.id)}>{l.label}</button>)}
            </div>
            {!onBook && <button ref={toggle} type="button" className="assist" aria-expanded={open} onClick={() => (open ? close() : setOpen(true))}>
              <Assist /><span>{t.assistant}</span>
            </button>}
          </nav>
        </header>
        {!online && <p className="offline" role="status">{t.offline}</p>}
        <main id="main"><Routes input={input} output={output} /></main>
        <footer className="foot"><Link to="/booking">{t.myBooking}</Link><span className="foot-note"><span>{t.demo}</span>{health && <ModeBadge health={health} />}</span></footer>
      </div>
      <Assistant input={input} output={output} open={open && !onBook} onClose={close} />
    </div>
  );
}

export default function App({ input, output }: { input?: SpeechInput; output?: SpeechOutput }) {
  const ear = useMemo(() => input ?? browserSpeechInput(), [input]);
  const mouth = useMemo(() => output ?? browserSpeechOutput(), [output]);
  return (
    <Router>
      <FlowProvider>
        <Shell input={ear} output={mouth} />
      </FlowProvider>
    </Router>
  );
}
