import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { getRestaurant, type Restaurant } from "../api";
import { useBooking } from "../booking";
import { restaurantPath } from "../choice";
import { useQuery } from "../data";
import type { FieldKey } from "../draft";
import { cuisineName, dayName, formatDate, formatTime } from "../format";
import { useFlow } from "../flow";
import type { Turn } from "../handsfree";
import { Check, Bars, Keyboard, Mic, Sound, Stop } from "../icons";
import { Link, useNavigate, type Route } from "../router";
import type { SpeechInput, SpeechOutput } from "../speech";
import { Heading, Missing, priceMarks, Screen, Skeleton, useT } from "../ui";
import { useVoice } from "../useVoice";
import { dayOptions } from "./Restaurants";

const mins = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));
const hhmm = (m: number) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

/** Half-hour times in the opening hours: the last table is half an hour before closing. */
const grid = (r: Restaurant | undefined) => {
  const out: string[] = [];
  for (let m = mins(r?.hours.open ?? "12:00"); m <= mins(r?.hours.close ?? "23:00") - 30; m += 30) out.push(hhmm(m));
  return out;
};

function Field({ k, label, id, asking, flash, bad, check, error, example, ask, wide, children, below }: {
  k: FieldKey; label: string; id: string; asking: boolean; flash: boolean; bad: boolean; check: boolean; error: string; example: string; ask: string; wide?: boolean; children: ReactNode; below?: ReactNode;
}) {
  const t = useT();
  return (
    <div className="vfield" data-field={k} data-wide={wide || undefined} data-asking={asking || undefined} data-flash={flash || undefined} data-bad={bad || undefined} data-check={check || undefined}>
      <div className="vlabel">
        <label htmlFor={id} id={`${id}-l`}>{label}</label>
        {check && <span className="vcheck" id={`${id}-check`} title={t.checkThisWhy}><span className="vdot" aria-hidden="true" />{t.checkThis}<span className="sr">. {t.checkThisWhy}</span></span>}
      </div>
      {children}
      {asking && <p className="vask" id={`${id}-ask`}><span className="sr">{ask} </span>{example}</p>}
      {bad && <p className="error" id={`${id}-err`} role="alert">{error}</p>}
      {below}
    </div>
  );
}

export function Book({ route, input, output }: { route: Extract<Route, { name: "book" }>; input: SpeechInput; output: SpeechOutput }) {
  const t = useT();
  const { lang, know } = useFlow();
  const navigate = useNavigate();
  const info = useQuery(`restaurant|${route.slug}`, (signal) => getRestaurant(route.slug, {}, signal));
  const r = info.data;
  useEffect(() => { if (r) know([r]); }, [r, know]);

  // the form and the voice loop need each other: a tap is an answer while the loop runs, and what is heard fills the form
  const feed = useRef<(task: () => Promise<Turn>) => boolean>(() => false);
  const book = useBooking(route, r, { feed: (task) => feed.current(task) });
  const voice = useVoice(input, output, book.utter);
  feed.current = (task) => voice.hf.feed(task);

  // the question is about a field: bring it into view (the dock hides the foot of the page on a phone), but not before the first words:
  // until then the help at the top is what the person needs to see
  const helping = !voice.talked && !voice.heard;
  useEffect(() => {
    if (book.asking && !helping) document.querySelector(`[data-field="${book.asking}"]`)?.scrollIntoView?.({ block: "nearest", behavior: matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [book.asking, helping]);

  // the summary: the whole form is brought into view, to be read before it is confirmed
  const summarised = !!book.summary;
  useEffect(() => {
    if (summarised) document.querySelector(".vp-form")?.scrollIntoView?.({ block: "start", behavior: matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [summarised]);

  const [typed, setTyped] = useState("");
  const [typeOpen, setTypeOpen] = useState(false);
  const { draft } = book;
  const day = useQuery(draft.date ? `restaurant|${route.slug}|${draft.date}|${draft.guests}` : null,
    (signal) => getRestaurant(route.slug, { date: draft.date, guests: draft.guests }, signal), route.slug);
  // the restaurant's page says it is in another city: go to the right address
  useEffect(() => { if (r && r.city !== route.city) navigate(restaurantPath({ city: r.city, slug: r.slug, date: draft.date, time: draft.time, guests: draft.guests, cuisine: null }, "/book"), { replace: true }); }, [r]); // eslint-disable-line react-hooks/exhaustive-deps

  if (info.error?.kind === "notfound") {
    return <Screen title={t.pageTitle.notFound}><Heading>{t.notFoundTitle}</Heading><Missing text={t.restaurantMissing} to={`/${route.city}`} action={t.allCities} /></Screen>;
  }

  const slots = day.data?.slots;
  const timeOptions = slots ?? grid(r).map((time) => ({ time, available: true }));
  const withCurrent = (list: { time: string; available: boolean }[]) => (draft.time && !list.some((s) => s.time === draft.time) ? [...list, { time: draft.time, available: true }].sort((a, b) => a.time.localeCompare(b.time)) : list);
  // the day's tables say the time is taken before the server is asked: the nearest free times are offered at once
  const taken = !!draft.time && !!slots?.some((x) => x.time === draft.time && !x.available);
  const near = taken ? slots!.filter((x) => x.available).sort((a, b) => Math.abs(mins(a.time) - mins(draft.time!)) - Math.abs(mins(b.time) - mins(draft.time!))).slice(0, 3).map((x) => x.time).sort() : [];
  const offered = book.times.length ? book.times : near;
  const days = dayOptions();
  const dateList = draft.date && !days.includes(draft.date) ? [...days, draft.date].sort() : days;
  const back = restaurantPath({ city: route.city, slug: route.slug, date: draft.date, time: draft.time, guests: draft.guests, cuisine: null });

  const state = voice.state === "idle" && book.busy ? "thinking" : voice.state;
  const typing = typeOpen || !input.supported || !!voice.error;
  const asking = (k: FieldKey) => book.asking === k;
  const mark = (k: FieldKey) => ({
    asking: asking(k), flash: book.flashing.has(k), bad: book.errors.has(k), check: book.unverified.has(k), ask: t.ask[k], example: t.askExample[k],
    error: k === "name" ? t.badName : k === "email" ? t.emailInvalid : t.fieldRejected, k,
  });
  const checking = (k: FieldKey) => book.unverified.has(k) && `f-${k}-check`; // the id of the "check this" mark that describes the field
  const text = (k: "name" | "email") => ({
    value: draft[k],
    onChange: (e: { target: { value: string } }) => { voice.typing(); book.edit({ [k]: e.target.value }, { send: false }); },
    onBlur: () => book.commit(),
    "aria-invalid": book.errors.has(k) || undefined,
    "aria-describedby": [asking(k) && `f-${k}-ask`, book.errors.has(k) && `f-${k}-err`, checking(k)].filter(Boolean).join(" ") || undefined,
  });
  const sendTyped = (e: FormEvent) => {
    e.preventDefault();
    const said = typed.trim();
    if (!said) return;
    voice.typing();
    voice.markTalked();
    setTyped("");
    void book.utter(said);
  };

  // what the person sees while the app is in each state
  // the help (languages, an example) stays until the first words are heard, whatever else is on the screen
  const intro = helping;
  const reminding = state === "listening" && !voice.heard && !voice.talked && !!book.say; // nothing heard yet: the question that is waiting for an answer
  const words = state === "listening" ? voice.heard || (voice.talked ? `${t.status.listening}…` : book.say)
    : state === "thinking" ? voice.heard || t.status.thinking
    : book.summary ? t.shallI : book.say; // the details are in the form: the read-out is spoken, and on the screen it is the question
  const note = voice.error ? t.err[voice.error] : voice.stopped === "silence" ? t.heardStopped : !input.supported ? t.unsupported : "";
  const micLabel = state === "idle" ? t.micStart : state === "listening" ? t.mic.listening : t.micStop;

  return (
    <Screen title={r ? `${t.pageTitle.book}: ${r.name}` : t.pageTitle.book} ready={!!r} wide>
      <div className="vp" data-state={state} data-summary={!!book.summary || undefined}>
        <header className="vp-head">
          <nav className="crumbs"><Link to={back}>{r ? t.backTo(r.name) : t.back}</Link></nav>
          <p className="label">{t.bookTable}</p>
          <Heading>{r ? r.name : <Skeleton w="60%" h="1.2em" />}</Heading>
          {r && (
            <p className="place-meta">
              {r.area}<span className="dot" aria-hidden="true">·</span>{cuisineName(r.cuisine, lang)}<span className="dot" aria-hidden="true">·</span>
              <span className="price" role="img" aria-label={t.priceLabel(r.price)}>{priceMarks(r.price)}</span>
            </p>
          )}
        </header>

        <section className="voice" data-intro={intro || undefined} aria-label={t.assistant}>
          {intro && (
            <>
              <p className="vp-lang">{t.voiceLanguages}</p>
              <p className="label">{t.voiceExampleLabel}</p>
              <p className="words example">“{t.voiceExample}”</p>
              {!note && state === "idle" && !book.say && <p className="note">{t.voiceHint}</p>}
            </>
          )}
          {(state !== "idle" || words) && <p className="label vp-status" role="status">{state === "idle" ? "" : t.status[state]}</p>}
          {words && <p className="words" data-long={words.length > 90 || undefined} data-live={((state === "listening" && !reminding) || state === "thinking") || undefined} aria-live={state === "listening" ? "off" : "polite"}>{words}</p>}
          {note && <p className="note vp-note" role="status">{note}</p>}
          {book.failure && (
            <div className="failure" role="alert">
              <p>{book.failure.kind === "network" ? t.err.network : t.err.server}</p>
              <button type="button" className="secondary" onClick={book.retry}>{t.retry}</button>
            </div>
          )}
          {typing && (
            <form className="sentence" onSubmit={sendTyped}>
              <label htmlFor="sentence" className="sr">{t.typeSentence}</label>
              <input id="sentence" value={typed} autoComplete="off" placeholder={t.voiceExample} enterKeyHint="send"
                onChange={(e) => { voice.typing(); setTyped(e.target.value); }} />
              <button type="submit" className="secondary" disabled={!typed.trim() || book.busy}>{t.typeSend}</button>
              {input.supported && !voice.error ? null : <p className="note">{t.typeLine}</p>}
            </form>
          )}
        </section>

        <div className="dock">
          {book.summary && (
            <button type="button" className="button primary dock-confirm" disabled={book.busy} onClick={book.confirm}>{book.busy ? t.confirming : t.confirmBooking}</button>
          )}
          <div className="dock-row">
            {voice.canSpeak ? (
              <button type="button" className="side" aria-pressed={voice.muted} aria-label={voice.muted ? t.unmute : t.mute} title={voice.muted ? t.unmute : t.mute} onClick={() => voice.setMuted(!voice.muted)}>
                <Sound off={voice.muted} />
              </button>
            ) : <span />}
            <button type="button" className="orb" data-state={state} aria-label={micLabel} disabled={!input.supported || !r} onClick={voice.toggle}>
              <span className="orb-ring" aria-hidden="true" />
              {state === "listening" ? <Stop /> : state === "speaking" ? <Bars /> : state === "thinking" ? <span className="orb-spin" aria-hidden="true" /> : <Mic />}
            </button>
            <button type="button" className="side" aria-pressed={typeOpen} aria-label={t.typeInstead} title={t.typeInstead} onClick={() => setTypeOpen(!typeOpen)}>
              <Keyboard />
            </button>
          </div>
          <p className="dock-label" aria-hidden="true">{state === "idle" ? t.micStart : t.status[state]}</p>
        </div>

        <form className="vp-form" aria-labelledby="form-h" onSubmit={(e) => { e.preventDefault(); book.commit(); }} noValidate>
          <h2 id="form-h" className="label form-head">{book.summary ? <><Check /> {t.checkConfirm}</> : t.formHeading}</h2>
          {book.changedAfterSummary && <p className="note" role="status">{t.detailsChanged}</p>}
          <div className="vgrid">
            <Field {...mark("guests")} id="f-guests" label={t.guests}>
              <div className="stepper" role="group" aria-labelledby="f-guests-l" aria-describedby={checking("guests") || undefined}>
                <button type="button" aria-label={t.minusGuest} disabled={!draft.guests || draft.guests <= 1} onClick={() => book.edit({ guests: (draft.guests ?? 2) - 1 })}>−</button>
                <output id="f-guests" aria-live="polite">{draft.guests ? <><b>{draft.guests}</b>{" "}<span>{t.guestsN(draft.guests).replace(String(draft.guests), "").trim()}</span></> : "—"}</output>
                <button type="button" aria-label={t.plusGuest} disabled={(draft.guests ?? 0) >= 20} onClick={() => book.edit({ guests: draft.guests ? draft.guests + 1 : 2 })}>+</button>
              </div>
            </Field>
            <Field {...mark("date")} id="f-date" label={t.date} wide={book.dateOptions.length > 0}
              below={book.dateOptions.length > 0 && (
                <div className="chips" role="group" aria-label={t.whichDay}>
                  {book.dateOptions.map((d) => <button key={d} type="button" onClick={() => book.edit({ date: d })}>{formatDate(d, lang)}</button>)}
                </div>
              )}>
              <select id="f-date" value={draft.date ?? ""} aria-describedby={[asking("date") && "f-date-ask", checking("date")].filter(Boolean).join(" ") || undefined} onChange={(e) => book.edit({ date: e.target.value })}>
                <option value="" disabled>{t.chooseDayOption}</option>
                {dateList.map((d) => <option key={d} value={d}>{dayName(d, lang, t)} {formatDate(d, lang, false)}</option>)}
              </select>
            </Field>
            <Field {...mark("time")} bad={mark("time").bad || taken} error={taken ? t.fullAt(formatTime(draft.time!, lang)) : mark("time").error} id="f-time" label={t.time} wide
              below={<>
                {offered.length > 0 && (
                  <div className="chips" role="group" aria-label={t.freeHere}>
                    {offered.map((x) => <button key={x} type="button" onClick={() => book.edit({ time: x })}>{formatTime(x, lang)}</button>)}
                  </div>
                )}
                {book.elsewhere.length > 0 && (
                  <div className="elsewhere">
                    <p className="label">{t.otherPlaces}</p>
                    <ul>{book.elsewhere.map((x) => (
                      <li key={x.id}><Link to={restaurantPath({ city: x.city, slug: x.slug, date: draft.date, time: book.refused ?? draft.time, guests: draft.guests, cuisine: null }, "/book")}>{x.name}<span className="muted">, {x.area}</span></Link></li>
                    ))}</ul>
                  </div>
                )}
              </>}>
              <select id="f-time" value={draft.time ?? ""} aria-describedby={[asking("time") && "f-time-ask", checking("time")].filter(Boolean).join(" ") || undefined} onChange={(e) => book.edit({ time: e.target.value })}>
                <option value="" disabled>{t.chooseTimeOption}</option>
                {withCurrent(timeOptions).map((s) => <option key={s.time} value={s.time} disabled={!s.available}>{formatTime(s.time, lang)}{s.available ? "" : ` (${t.taken})`}</option>)}
              </select>
            </Field>
            <Field {...mark("name")} id="f-name" label={t.name} wide>
              <input id="f-name" name="name" autoComplete="name" autoCapitalize="words" maxLength={80} {...text("name")} />
            </Field>
            <Field {...mark("email")} id="f-email" label={t.email} wide>
              <input id="f-email" name="email" type="email" inputMode="email" autoComplete="email" autoCapitalize="none" {...text("email")} />
            </Field>
          </div>
          <p className="note">{book.summary ? t.nothingYet : t.privacy}</p>
          <button type="submit" className="sr" tabIndex={-1} aria-hidden="true" />
        </form>
      </div>
    </Screen>
  );
}
