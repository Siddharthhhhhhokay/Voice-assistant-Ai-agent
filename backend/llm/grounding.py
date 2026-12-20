"""Is a value from a language model supported by what the user wrote?

A model can invent a date, a time, a head count or a name that is nowhere in the message ("yes" -> name "John Smith",
no date said -> a date). The rules never do that, so a model value is used only when the user's own words back it up.
When a value is not supported it is dropped, the agent asks, and nothing is guessed.

grounded(field, value, text, today, asking) is the one check. It is a little loose on how the user said it (English,
Hindi (also in Roman letters) number words, weekdays, months, "tomorrow") and strict on whether they said it at all:
  * a number only counts for the slot it belongs to: the 4 of "4 log" is not an hour, the 7 of "7 baje" is not a head
    count, and a bare number is never a day of the month;
  * a time needs a time word (baje, pm, half past, ...), a head count needs a people word (log, people, of us, ...),
    unless the agent just asked for that slot;
  * "next week" or "agle hafte" does not support a model-chosen day.
"""
import re
import unicodedata
from datetime import date, timedelta
from itertools import combinations
from typing import Optional

from backend.agent.nlu_who import city_in_text, cuisine_in_text, plausible_name

_ID_OR_EMAIL = re.compile(r"\bbk_[0-9a-f]{12}\b|\S+@\S+", re.I)
_TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_SLASH_DATE = re.compile(r"(?<![\d:])(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?:\s*[/\-.]\s*\d{2,4})?(?![\d:])")
_CLOCK = re.compile(r"\d\s*:\s*\d")
_PLACEHOLDER_NAMES = {"unknown", "customer", "anonymous", "guest", "user", "name", "none", "null", "n/a", "na", "john doe",
                      "jane doe", "your name", "customer name", "not provided", "not given"}


def _words(text: str):
    t = unicodedata.normalize("NFKC", text or "").lower().replace("़", "").replace("ँ", "ं")
    return re.findall(r"[a-z]+|[ऀ-ॣ०-ॿ]+|\d+", t)  # the danda is not part of a word


def _table(spec: str, start: int = 0) -> dict:
    out = {}
    for n, group in enumerate(spec.strip().splitlines(), start):
        for w in group.split():
            out[w] = n
    return out


_NUMBER_WORDS = _table("""
zero shunya शून्य
one ek एक
two do दो
three teen तीन
four char chaar चार
five paanch panch पांच पाँच पाच
six chhe chhah che chhey छह छः छे
seven saat सात
eight aath ath आठ
nine nau नौ
ten das दस
eleven gyarah gyaarah ग्यारह
twelve barah baarah बारह
thirteen terah तेरह
fourteen chaudah चौदह
fifteen pandrah pandra पंद्रह पन्द्रह
sixteen solah सोलह
seventeen satrah सत्रह
eighteen atharah अठारह
nineteen unnis उन्नीस
twenty bees बीस
""")
_NUMBER_WORDS.update({"dedh": 1, "डेढ़": 1, "dhai": 2, "ढाई": 2, "thirty": 30, "tees": 30, "तीस": 30, "forty": 40, "paintalis": 45,
                      "पैंतालीस": 45})
_ALONE = {"solo", "alone", "akela", "akele", "akeli", "अकेला", "अकेले", "अकेली"}
_PAIR = {"couple", "couples", "jodi", "dono", "both", "दोनों", "जोड़ी", "pair"}
_NOON = {"noon", "midday", "dopahar", "दोपहर"}
_MIDNIGHT = {"midnight", "aadhi", "आधी"}
_HALF = {"half", "saade", "sade", "saadhe", "aadha", "adha", "sadhe", "साढ़े", "साढे", "आधा", "dhai", "dedh", "ढाई", "डेढ़"}
_QUARTER = {"quarter", "sawa", "sava", "सवा", "paune", "poune", "pone", "paun", "पौने", "पौन"}
# words that say "this number is a time" / "this number counts people" / "this number is part of a date"
_AFTER_TIME = {"baje", "bajke", "bajkar", "बजे", "बजकर", "am", "pm", "clock", "oclock", "hours", "hrs", "hr", "minute", "minutes",
               "min", "mins", "मिनट"}
_PEOPLE = {"log", "logon", "लोग", "लोगों", "people", "persons", "person", "guests", "guest", "adults", "adult", "kids", "kid",
           "children", "child", "bacche", "bachche", "bachcha", "baccha", "बच्चे", "बच्चा", "bade", "members", "member", "pax",
           "friends", "friend", "aadmi", "aadmiyon", "jane", "जने", "आदमी", "family", "ladies", "men", "women", "us", "we", "hum",
           "humein", "plus", "dozen", "darjan", "couple", "couples", "jodi", "dono", "both", "दोनों", "solo", "alone", "akela", "akele", "akeli"}
_TIME_CUES = _AFTER_TIME | _HALF | _QUARTER | _NOON | _MIDNIGHT | {"at", "shaam", "raat", "subah", "morning", "evening", "night",
                                                                   "afternoon", "lunch", "dinner", "शाम", "रात", "सुबह"}
_AFTER_DATE = {"th", "st", "nd", "rd", "tarikh", "taarikh", "तारीख", "din", "days", "day", "hafte", "weeks", "week", "mahine",
               "months", "month", "दिन", "हफ्ते", "महीने"}
_BEFORE_PARTY = {"for", "party", "table", "plus", "with", "of", "me"}
_WITH_ME = {"me", "myself", "plus", "mere", "mujhe", "saath", "with"}
_BEFORE_TIME = {"at", "by", "around", "till", "until", "before", "after", "tak"}

# number words that are also ordinary words: a number only next to a people, time or date word, or after "for", "plus", "at"
_AMBIGUOUS = {"do", "दो", "ek", "एक", "one"}
_WEEKDAYS = _table("""
monday somvar somwar सोमवार सोम
tuesday tue tues mangalvar mangalwar mangal मंगलवार मंगल
wednesday budhvar budhwar बुधवार बुध
thursday thu thur thurs guruvar guruwar brihaspativar veervar गुरुवार बृहस्पतिवार गुरु
friday fri shukravar shukrawar शुक्रवार शुक्र
saturday shanivar shaniwar शनिवार शनि
sunday ravivar raviwar itwar रविवार
""")
_MONTHS = _table("""
january jan janwari जनवरी
february feb farwari फरवरी
march mrch मार्च
april apr aprail अप्रैल
मई
june jun joon जून
july jul julai जुलाई
august aug agast अगस्त
september sep sept sitambar सितंबर सितम्बर
october oct aktubar अक्टूबर अक्तूबर
november nov navambar नवंबर नवम्बर
december dec disambar दिसंबर दिसम्बर
""", 1)
_TODAY = {"today", "tonight", "aaj", "आज", "tonite"}
_TOMORROW = {"tomorrow", "tmrw", "tmr", "kal", "कल", "tomorow"}
_DAY_AFTER = {"parso", "parson", "परसों", "parsoon"}
_DAYS_LATER = {"days", "day", "din", "दिन"}


def _numbers(words):
    """Each number in the text with the words around it: (value, previous word, next word, is_part_of_a_compact_time)."""
    out = []
    for i, w in enumerate(words):
        prev = words[i - 1] if i else ""
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if w.isdigit() and len(w) <= 4:
            out.append((int(w), prev, nxt, False))
            if len(w) >= 3:  # 730pm, 1930
                out += [(int(w[:-2]), prev, nxt, True), (int(w[-2:]), prev, nxt, True)]
        elif w in _NUMBER_WORDS:
            if w in _AMBIGUOUS and not (nxt in _PEOPLE or nxt in _AFTER_TIME or nxt in _AFTER_DATE or nxt in _MONTHS
                                        or prev in _BEFORE_PARTY or prev in _BEFORE_TIME):
                continue  # "do it", "ek sawal", "one moment"
            out.append((_NUMBER_WORDS[w], prev, nxt, False))
    return out


def _clean(text: str):
    return _words(_ID_OR_EMAIL.sub(" ", text or ""))


def numbers_in(text: str) -> set:
    """Every number the text says, as digits or as English or Hindi words, in Devanagari or Roman letters. "730" also gives 7 and 30."""
    return {n[0] for n in _numbers(_clean(text))}


def _relative_day(words, today: date) -> Optional[date]:
    """The one day that "today", "tomorrow", "parso", "day after tomorrow", "in 3 days" names, or None."""
    wset = set(words)
    if "after" in wset and wset & _TOMORROW and "day" in wset:
        return today + timedelta(days=2)
    if wset & _TOMORROW:
        return today + timedelta(days=1)
    if wset & _DAY_AFTER:
        return today + timedelta(days=2)
    if wset & _TODAY:
        return today
    for i, w in enumerate(words):
        if w in _DAYS_LATER and i and (words[i - 1].isdigit() or words[i - 1] in _NUMBER_WORDS):
            n = int(words[i - 1]) if words[i - 1].isdigit() else _NUMBER_WORDS[words[i - 1]]
            if 0 < n <= 60 and ({"in", "after", "baad", "later", "बाद"} & wset):
                return today + timedelta(days=n)
    return None


def _date_ok(value, text: str, today: date) -> bool:
    try:
        d = date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    if not today <= d <= today + timedelta(days=400):
        return False
    words = _clean(text)
    wset = set(words)
    days = {_WEEKDAYS[w] for w in wset if w in _WEEKDAYS}
    months = {_MONTHS[w] for w in wset if w in _MONTHS}
    # a number is a day of the month only next to a month, an ordinal ending (20th) or "tarikh", never on its own
    day_numbers = {v for v, prev, nxt, _ in _numbers(words) if nxt in _MONTHS or prev in _MONTHS or nxt in ("th", "st", "nd", "rd", "tarikh", "taarikh", "तारीख")}
    slash = {(int(a), int(b)) for a, b in _SLASH_DATE.findall(unicodedata.normalize("NFKC", _ID_OR_EMAIL.sub(" ", text or "")))}
    ok = False
    if days:  # "Friday" in the text means a Friday, whatever else the model says
        if d.weekday() not in days:
            return False
        ok = True
    if months:
        if d.month not in months or d.day not in day_numbers:
            return False
        ok = True
    elif d.day in day_numbers:
        ok = True
    if slash:
        if (d.day, d.month) not in slash and (d.month, d.day) not in slash:
            return False
        ok = True
    rel = _relative_day(words, today)
    if rel is not None:
        return d == rel
    return ok


def _time_ok(value, text: str, asking: Optional[str] = None) -> bool:
    m = _TIME.match(value) if isinstance(value, str) else None
    if not m:
        return False
    h, mi = int(m.group(1)), int(m.group(2))
    words = _clean(text)
    wset = set(words)
    if not (wset & _TIME_CUES or _CLOCK.search(text or "") or asking == "time"):
        return False
    hours, minutes = set(), set()
    for v, prev, nxt, compact in _numbers(words):
        if not compact and (nxt in _PEOPLE or nxt in _AFTER_DATE or prev in _MONTHS or nxt in _MONTHS):
            continue  # "4 log", "20th", "20 december" are not a time
        if prev in _BEFORE_PARTY and nxt not in _AFTER_TIME:
            continue  # "for 4", "table for 4"
        if v <= 24:
            hours.add(v)
        if v <= 59:
            minutes.add(v)
    hour_ok = (h in hours or any(n % 12 == h % 12 for n in hours) or (h == 12 and wset & _NOON)
               or (h in (0, 12) and wset & _MIDNIGHT))
    if not hour_ok:
        return False
    if "pm" in wset and "am" not in wset and 0 < h < 12 or "am" in wset and "pm" not in wset and h >= 13:
        return False  # "8 pm" is not 08:00
    if mi == 0 or mi in minutes:
        return True
    return (mi == 30 and bool(wset & _HALF)) or (mi in (15, 45) and bool(wset & _QUARTER))


def _party_ok(value, text: str, asking: Optional[str] = None) -> bool:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return False
    words = _clean(text)
    wset = set(words)
    if not (wset & _PEOPLE or asking == "party_size"):
        return False
    vals = []
    for v, prev, nxt, compact in _numbers(words):
        if compact or nxt in _AFTER_TIME or nxt in _AFTER_DATE or nxt in _MONTHS or prev in _MONTHS or prev in _BEFORE_TIME:
            continue  # "8 baje", "20th", "at 8" are not a head count
        if 0 < v <= 20:
            vals.append(v)
    nums = set(vals)
    ok = set(nums)
    if wset & _WITH_ME:
        ok |= {n + 1 for n in nums}  # "me and 3 friends", "me plus 3"
    ok |= {a + b for a, b in combinations(vals, 2)}  # "2 adults 2 kids", "4 adults and 1 child"
    if 2 < len(vals) <= 4:
        ok.add(sum(vals))
    if wset & _ALONE:
        ok.add(1)
    if wset & _PAIR:
        ok |= {2, 2 * max(nums, default=1)}
    if "dozen" in wset or "darjan" in wset:
        ok.add(12)
    return value in ok


def _name_ok(value, text: str) -> bool:
    if not isinstance(value, str) or value.strip().lower() in _PLACEHOLDER_NAMES or not plausible_name(value):
        return False
    seen = set(_clean(text))
    parts = _words(value)
    return bool(parts) and all(p in seen for p in parts)


def grounded(field: str, value, text: str, today: Optional[date] = None, asking: Optional[str] = None) -> bool:
    """True when the user's text supports this model value for the slot. Fields it does not know are not checked.
    `asking` is the slot the agent just asked about: a bare "8" then supports a time, a bare "four" a head count."""
    if field == "date":
        return _date_ok(value, text, today or date.today())
    if field == "time":
        return _time_ok(value, text, asking)
    if field == "party_size":
        return _party_ok(value, text, asking)
    if field == "customer_name":
        return _name_ok(value, text)
    if field == "booking_id":  # a real id (bk_ and 12 hex digits) that the user typed; a name in that field is not an id
        return isinstance(value, str) and bool(re.fullmatch(r"bk_[0-9a-f]{12}", value.strip(), re.I)) and \
            value.strip().lower() in (text or "").lower()
    if field == "city":  # the city, or one of its other names, is in the text and no other city is
        return isinstance(value, str) and city_in_text(text, value)
    if field == "cuisine":
        return isinstance(value, str) and cuisine_in_text(text, value)
    return True
