import type { Lang } from "./api";

const DAYS = { en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"], hi: ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"] };
const MONTHS = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  hi: ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
};
const script = (lang: Lang) => (lang === "hi" ? "hi" : "en");

function parts(iso: string) {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return { y, m, d, wd: new Date(Date.UTC(y, m - 1, d)).getUTCDay() };
}

/** "Sat 19 Dec"; the year is added only when it is not the current one. */
export function formatDate(iso: string, lang: Lang, weekday = true): string {
  const { y, m, d, wd } = parts(iso);
  const s = script(lang);
  const year = y !== Number(todayISO().slice(0, 4)) ? ` ${y}` : "";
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

/** The first time of day in a sentence written the way `formatTime` writes it ("8:00 pm", "रात 8:00 बजे", "raat 8:00 baje"), as HH:MM. */
export function findTime(text: string): string | null {
  const m = /(?:(subah|dopahar|shaam|raat|सुबह|दोपहर|शाम|रात)\s+)?\b(\d{1,2}):([0-5]\d)\s*(am|pm)?/i.exec(text);
  if (!m) return null;
  let h = Number(m[2]);
  if (h > 23) return null;
  const part = m[1]?.toLowerCase();
  if (m[4]) h = (h % 12) + (m[4].toLowerCase() === "pm" ? 12 : 0);
  else if (part === "raat" || part === "रात") h = h === 12 ? 0 : h <= 3 ? h : h + 12;
  else if (part === "shaam" || part === "शाम" || part === "dopahar" || part === "दोपहर") h = h === 12 ? 12 : h + 12;
  return `${String(h).padStart(2, "0")}:${m[3]}`;
}

export const titleCase = (s: string) => s.replace(/(^|[\s-])([a-z])/g, (_, a: string, b: string) => a + b.toUpperCase());

const CITY_HI: Record<string, string> = {
  indore: "इंदौर", mumbai: "मुंबई", delhi: "दिल्ली", bangalore: "बैंगलोर", pune: "पुणे", jaipur: "जयपुर", hyderabad: "हैदराबाद", chennai: "चेन्नई",
};
export const cityName = (city: string, lang: Lang) => (lang === "hi" && CITY_HI[city]) || titleCase(city);

const CUISINE_HI: Record<string, string> = {
  "north indian": "उत्तर भारतीय", "south indian": "दक्षिण भारतीय", "street food": "स्ट्रीट फ़ूड", chinese: "चाइनीज़", seafood: "सीफ़ूड", italian: "इटैलियन",
  continental: "कॉन्टिनेंटल", "multi-cuisine": "मल्टी-क्विज़ीन", rajasthani: "राजस्थानी", hyderabadi: "हैदराबादी",
};
export const cuisineName = (c: string, lang: Lang) => (lang === "hi" && CUISINE_HI[c]) || titleCase(c);

const CITY = /(?<![\w@.])(indore|mumbai|delhi|bangalore|pune|jaipur|hyderabad|chennai|kolkata|ahmedabad)(?![\w@]|\.\w)/g;

/** The agent writes its replies the way they are said ("Saturday 19 December at 8:00 pm", "Indore"): only a city's lower-case name is tidied. */
export const friendly = (reply: string, lang: Lang): string => reply.replace(CITY, (c) => cityName(c, lang));

/** Dates are the restaurants' dates, so "today" is computed in India whatever the phone's clock zone is. */
const IST = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" });
export const todayISO = (): string => IST.format(new Date());

export function addDays(iso: string, n: number): string {
  const { y, m, d } = parts(iso);
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10);
}

export const isISODate = (s: string | null | undefined): s is string => !!s && /^\d{4}-\d{2}-\d{2}$/.test(s) && addDays(s, 0) === s;
export const isTime = (s: string | null | undefined): s is string => !!s && /^([01]\d|2[0-3]):[0-5]\d$/.test(s);

/** "Today", "Tomorrow" or the weekday, for the date strip and filters. */
export function dayName(iso: string, lang: Lang, t: { today: string; tomorrow: string }): string {
  const today = todayISO();
  if (iso === today) return t.today;
  if (iso === addDays(today, 1)) return t.tomorrow;
  return DAYS[script(lang)][parts(iso).wd]!;
}

export const dayNumber = (iso: string) => parts(iso).d;
export const monthName = (iso: string, lang: Lang) => MONTHS[script(lang)][parts(iso).m - 1]!;
