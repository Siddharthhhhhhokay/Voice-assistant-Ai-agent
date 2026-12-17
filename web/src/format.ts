import type { Lang } from "./api";

const DAYS = { en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"], hi: ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"] };
const MONTHS = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  hi: ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
};
const script = (lang: Lang) => (lang === "hi" ? "hi" : "en");

function parts(iso: string) {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return { y, m, d, wd: new Date(y, m - 1, d).getDay() };
}

/** "Sat 19 Dec"; the year is added only when it is not the current one. */
export function formatDate(iso: string, lang: Lang, weekday = true): string {
  const { y, m, d, wd } = parts(iso);
  const s = script(lang);
  const year = y !== new Date().getFullYear() ? ` ${y}` : "";
  return `${weekday ? DAYS[s][wd] + " " : ""}${d} ${MONTHS[s][m - 1]}${year}`;
}

/** "8:00 pm", "रात 8:00 बजे", "raat 8:00 baje". */
export function formatTime(hhmm: string, lang: Lang): string {
  const [h, m] = hhmm.split(":").map(Number) as [number, number];
  const clock = `${h % 12 || 12}:${String(m).padStart(2, "0")}`;
  if (lang === "en") return `${clock} ${h < 12 ? "am" : "pm"}`;
  const i = h < 4 ? 3 : h < 12 ? 0 : h < 16 ? 1 : h < 20 ? 2 : 3;
  return lang === "hi"
    ? `${["सुबह", "दोपहर", "शाम", "रात"][i]} ${clock} बजे`
    : `${["subah", "dopahar", "shaam", "raat"][i]} ${clock} baje`;
}

export const titleCase = (s: string) => s.replace(/(^|[\s-])([a-z])/g, (_, a: string, b: string) => a + b.toUpperCase());

const CITY_HI: Record<string, string> = {
  indore: "इंदौर", mumbai: "मुंबई", delhi: "दिल्ली", bangalore: "बैंगलोर", pune: "पुणे", jaipur: "जयपुर", hyderabad: "हैदराबाद", chennai: "चेन्नई",
};
export const cityName = (city: string, lang: Lang) => (lang === "hi" && CITY_HI[city]) || titleCase(city);

const CITY = /(?<![\w@.])(indore|mumbai|delhi|bangalore|pune|jaipur|hyderabad|chennai|kolkata|ahmedabad)(?![\w@]|\.\w)/g;

/** The agent answers with ISO dates and 24-hour times; show and speak them the way people say them. */
export function friendly(reply: string, lang: Lang): string {
  return reply
    .replace(/\b\d{4}-\d{2}-\d{2}\b/g, (d) => formatDate(d, lang, false))
    .replace(/\b([01]\d|2[0-3]):([0-5]\d)\b(?: (?:बजे|baje))?/g, (_, h: string, m: string) => formatTime(`${h}:${m}`, lang))
    .replace(CITY, (c) => cityName(c, lang));
}

export function todayISO(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
