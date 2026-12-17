"""Dates, times and party sizes in English, Hindi and Hinglish. Deterministic, no network.

Principle: when a phrase is ambiguous ("next Friday", "the weekend", "7 or 8 baje") return nothing (or
`date_options`) so the agent asks. Every number is claimed once: dates are found first, then times, then people,
each on the text with the earlier claims blanked out.
"""
import re
import unicodedata
from datetime import date, timedelta
from typing import Optional

_nfc = lambda s: unicodedata.normalize("NFC", s)  # noqa: E731
_D = "ऀ-ॿ"
_B, _E = rf"(?<![\w{_D}])", rf"(?![\w{_D}])"  # word edges; \b breaks on Devanagari vowel signs


def _alt(words) -> str:
    return "|".join(re.escape(_nfc(w)) for w in sorted(words, key=len, reverse=True))


def _re(p: str):
    return re.compile(_nfc(p))


# ---- vocabulary ----
_CARD = {}
for _n, _ws in {
    1: "one ek एक", 2: "two do दो", 3: "three teen tin तीन", 4: "four char chaar चार", 5: "five paanch panch paach पांच पाँच पाच",
    6: "six chhe che chhah chah chhai छह छः छे छ", 7: "seven saat सात", 8: "eight aath aat आठ", 9: "nine nau नौ", 10: "ten das दस",
    11: "eleven gyarah gyaarah gyara ग्यारह", 12: "twelve barah baarah baraah bara बारह", 13: "thirteen terah तेरह",
    14: "fourteen chaudah चौदह", 15: "fifteen pandrah pandra पंद्रह पन्द्रह", 16: "sixteen solah सोलह",
    17: "seventeen satrah सत्रह", 18: "eighteen atharah athaarah अठारह", 19: "nineteen unnees unnis उन्नीस", 20: "twenty bees बीस",
    21: "ikkees ikkis इक्कीस", 22: "baees bais baais बाईस बाइस", 23: "teis teyis तेईस तेइस", 24: "chaubees chaubis चौबीस",
    25: "pachees pachis pachchis pachchees पच्चीस", 26: "chhabbees chhabbis chabbis छब्बीस", 27: "sattais sattaees सत्ताईस सत्ताइस",
    28: "atthais athais atthaees अट्ठाईस अट्ठाइस अठाईस", 29: "untees unatis untis उनतीस उन्तीस", 30: "thirty tees तीस", 31: "ikattees ikattis iktees इकतीस इकत्तीस",
}.items():
    for _w in _ws.split():
        _CARD[_nfc(_w)] = _n
_UNITS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
_ORD = dict(zip("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth "
                "fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split(), range(1, 21)))
for _i, _u in enumerate(_UNITS, 1):
    for _sep in (" ", "-"):
        _CARD[f"twenty{_sep}{_u}"] = 20 + _i
        _ORD[f"twenty{_sep}{list(_ORD)[_i - 1]}"] = 20 + _i
_CARD.update({"thirty one": 31, "thirty-one": 31})
_ORD.update({"thirtieth": 30, "thirty first": 31, "thirty-first": 31})
_DAYS = {**_CARD, **_ORD}

_N = rf"{_B}(?:\d{{1,2}}|{_alt(_CARD)}){_E}"
_DAYN = rf"{_B}(?:\d{{1,2}}(?:st|nd|rd|th)?|{_alt(_DAYS)}){_E}"


def _val(tok: str) -> Optional[int]:
    tok = re.sub(r"(?<=\d)(?:st|nd|rd|th)$", "", tok.strip())
    return int(tok) if tok.isdigit() else _DAYS.get(tok)


_MONTHS = {
    "january": 1, "jan": 1, "janvari": 1, "janwari": 1, "february": 2, "feb": 2, "farvari": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sept": 9, "sep": 9, "october": 10,
    "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12, "disambar": 12,
    "जनवरी": 1, "फरवरी": 2, "फ़रवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8, "सितंबर": 9,
    "सितम्बर": 9, "अक्टूबर": 10, "अक्तूबर": 10, "नवंबर": 11, "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12,
}
_MONTHS = {_nfc(k): v for k, v in _MONTHS.items()}
_MON = rf"{_B}(?:{_alt(_MONTHS)}){_E}"

_WD = [
    r"mondays?|som[vw]aa?r|सोमवार|मंडे|मन्डे",
    r"tuesdays?|tues|mangal(?:[vw]aa?r)?|मंगलवार|मंगल|ट्यूज़डे|ट्यूजडे|ट्यूसडे",
    r"wednesdays?|wednsday|wensday|budh(?:[vw]aa?r)?|बुधवार|वेडनेसडे|वेन्सडे",
    r"thursdays?|thurs|gur[uo]o?[vw]aa?r|brihaspati(?:[vw]aa?r)?|veer[vw]aa?r|गुरुवार|गुरूवार|बृहस्पतिवार|वीरवार|थर्सडे",
    r"fridays?|fri|shukra?[vw]aa?r|शुक्रवार|फ्राइडे|फ्रायडे",
    r"saturdays?|saterday|satarday|shani[vw]aa?r|शनिवार|शनिचर|सैटरडे|सैटर्डे|सेटरडे",
    r"sundays?|ravi[vw]aa?r|[ae]?it[vw]aa?r|रविवार|इतवार|संडे|सन्डे",
]
_WD_SHORT = ["mon", "tue", "wed", "thu|thur", "fri", "sat", "sun"]  # only with a cue: "sat" and "sun" are ordinary words
_WDAY = rf"{_B}(?:{'|'.join(_WD)}){_E}"


def _wd(tok: str) -> Optional[int]:
    for i, p in enumerate(_WD):
        if re.fullmatch(_nfc(p), tok) or re.fullmatch(_WD_SHORT[i], tok):
            return i
    return None


_AMPM = rf"(?:[ap]\s?\.?\s?m{_E}\.?(?!\s+i\b)|एएम|पीएम|ए\.?\s?एम|पी\.?\s?एम)"
_BAJE = rf"(?:baje|bajey|baj|बजे|बजें|o'?\s?clock|oclock){_E}"
_PEOPLE = (r"(?:logon?|logo|log|people|peoples|persons?|ppl|guests?|pax|heads?|diners?|folks|members?|adults?|seats?|seaters?|covers?|"
           r"jane|jano|bande|bando|vyakti|lo?gs|लोग|लोगों|लोगो|जन|जने|जनों|बंदे|मेहमान|मेहमानों|व्यक्ति|व्यक्तियों)")
_COMP = (r"(?:friends?|buddies|mates?|colleagues?|coworkers?|others?|more|kids?|child(?:ren)?|bab(?:y|ies)|adults?|men|women|ladies|gents|boys?|girls?|"
         r"cousins?|relatives?|dost|doston|bachch?[eoa]n?|bache|bade|दोस्त|दोस्तों|बच्चे|बच्चों|बच्चा|बड़े)")
_FORUS = r"(?:of\s+us|of\s+them)"
_KELIYE = r"(?:ke\s+li(?:ye|e|y)|k\s+liye|के\s+लिए|के\s+लिये)"
_NAHI = r"(?:nahin?|nahee|nai|नहीं|नही)"
_HALVES = r"(?:half\s+past|quarter\s+(?:past|to|after)|sa+d?dh?e|sa+rhe|sawa|savaa?|paune|pone|साढ़े|साढे|साड़े|सवा|पौने)"

# ---- normalising ----
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_GREET = _re(rf"{_B}(?:(?:good|gud)\s*(?:morning|afternoon|evening|night|noon)|गुड\s*(?:मॉर्निंग|इवनिंग|आफ्टरनून|नाइट)|शुभ\s+(?:संध्या|रात्रि|प्रभात)|shubh\s+\w+){_E}")
_VERB = r"(?:kar|karwa|karva|kara|rakh|bata|bataa|de|likh|laga|lagwa|hata|bana|banwa|dikha|bol|bhej|book|dila|rehne|jaane|jane|daal|dal|badal)"
_VERB_HI = r"(?:कर|करवा|करा|रख|बता|दे|लिख|लगा|लगवा|हटा|बना|दिखा|बोल|भेज|बुक|दिला|रहने|जाने|डाल|बदल)"
_NOT_NUMBERS = [
    _re(rf"{_B}{_VERB}\s+do{_E}(?!\s*(?:{_PEOPLE}|{_BAJE}|din))"),
    _re(rf"{_B}{_VERB_HI}\s+दो{_E}(?!\s*(?:{_PEOPLE}|{_BAJE}|दिन))"),
    _re(rf"{_B}(?:you|we|i|to|can|could|please|pls|they|will|would|don't)\s+do{_E}"),
    _re(rf"{_B}do\s+(?:you|we|i|it|that|this|the|have|not|they|me|let){_E}"),
    _re(rf"{_B}(?:ek|one|1|एक)\s+(?:table|booking|reservation|baar|bar|sec(?:ond)?|min(?:ute)?|moment|more\s+thing|thing|aur|टेबल|बुकिंग|रिज़र्वेशन|बार|मिनट|सेकंड|सेकेंड|और)s?{_E}"),
    _re(rf"{_B}(?:this|that|which|first|second|last|no|any|other|another|the|next)\s+one{_E}"),
    _re(rf"{_B}(?:a|just\s+a|wait\s+a|hold\s+a)\s+(?:second|sec|minute){_E}"),
    _re(rf"{_N}\s*(?:tables|टेबल|minutes?|mins?|मिनट|hours?|hrs?|ghante?|घंटे)(?!\s*(?:to|past|before))(?:\s+for{_E})?{_E}"),
]
_DAYWORD = r"(?:day\s+after\s+tomorrow|tomorrow|today|tonight|kal|parso|parson|aaj|कल|परसों|आज)"
_ITEM = (rf"(?:{_HALVES}\s+)?(?:{_B}\d{{1,2}}:\d\d|{_DAYN}|{_WDAY}|{_B}{_DAYWORD}{_E})"
         rf"(?:\s*(?:{_AMPM}|{_BAJE}|{_PEOPLE}{_E}|tarikh|तारीख))?")
_NEGATED = [
    _re(rf"{_B}(?:instead\s+of|rather\s+than|(?<!why )(?<!if )not)\s+(?:(?:for|at|on|the|next)\s+)*{_ITEM}"),
    _re(rf"{_ITEM}\s*(?:(?:ko|ka|ki|ke|को|का|के|{_KELIYE})\s+)?(?:{_NAHI}|ki\s+jagah|ke\s+badle|ke\s+bajaye?|की\s+जगह|के\s+बदले|के\s+बजाय){_E}"),
]
_FIX = _re(rf";;|{_B}(?:actually|sorry|wait|no|nope|rather|balki|change|make\s+it|{_NAHI}|बल्कि|सॉरी){_E}")


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFC", text or "").translate({0x966 + i: str(i) for i in range(10)})
    t = t.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", " , ").lower()
    t = _EMAIL.sub(" , ", t)
    return re.sub(r"\s+", " ", t).strip()


def _prep(text: str) -> str:
    t = _GREET.sub(" , ", normalize(text))
    for p in _NEGATED:
        t = p.sub(" ;; ", t)  # ";;" also marks "a correction happened here"
    for p in _NOT_NUMBERS:
        t = p.sub(" , ", t)
    return re.sub(r"\s+", " ", t).strip()


def _views(t: str):
    """The text after the last correction word first, then longer tails, then everything: the correction wins."""
    for m in reversed(list(_FIX.finditer(t))):
        yield t[m.end():].strip()
    yield t


def _blank(t: str, spans) -> str:
    for a, b in spans:
        t = t[:a] + "," * (b - a) + t[b:]  # same length, so positions stay valid
    return t


# ---- dates ----
_NEW_YEAR = r"new\s+year'?s?|naya\s+saal|naye\s+saal|नया\s+साल|नए\s+साल|नये\s+साल|न्यू\s+ईयर"
_HOLIDAYS = [
    (_re(rf"{_B}(?:(?:{_NEW_YEAR})\s+(?:eve|ईव))(?:'s)?{_E}"), 12, 31),
    (_re(rf"{_B}(?:christmas|xmas|x-mas|क्रिसमस)\s+(?:eve|ईव){_E}"), 12, 24),
    (_re(rf"{_B}boxing\s+day{_E}"), 12, 26),
    (_re(rf"{_B}(?:christmas|xmas|x-mas|क्रिसमस|bada\s+din|बड़ा\s+दिन|बड़े\s+दिन)(?:\s+day)?{_E}"), 12, 25),
    (_re(rf"{_B}(?:{_NEW_YEAR})(?:\s+day)?{_E}"), 1, 1),
    (_re(rf"{_B}valentine'?s?(?:\s+day)?{_E}"), 2, 14),
    (_re(rf"{_B}republic\s+day{_E}"), 1, 26),
    (_re(rf"{_B}independence\s+day{_E}"), 8, 15),
]
_WEEK = r"(?:hafte|hafta|haftey|week|हफ्ते|हफ़्ते|हफ्ता|सप्ताह)"
_NEXT = r"(?:next|nxt|following|agle|agla|agli|अगले|अगला|अगली)"
_NOT_A_DAY = rf"(?!\s*(?:{_AMPM}|{_BAJE}|{_PEOPLE}{_E}|{_COMP}{_E}|{_FORUS}|:\d|\.\d))"
_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
_SLASH = re.compile(r"(?<![\d/])(?!24/7)(\d{1,2})(?:/(\d{1,2})(?:/(\d{4}|\d{2}))?|[-.](\d{1,2})[-.](\d{4}|\d{2}))(?![\d/])")
_DAY_MONTH = _re(rf"({_DAYN})\s*(?:of\s+|ki\s+)?({_MON})(?!\s+(?:i|we|be|you|have){_E})(?:,?\s+(20\d\d)(?!\d))?")
_MONTH_DAY = _re(rf"({_MON})\s+(?:the\s+|ki\s+)?({_DAYN}){_NOT_A_DAY}(?:,?\s+(20\d\d)(?!\d))?")
_BIG_ORD = _alt([w for w, v in _ORD.items() if v >= 11])
_SMALL_ORD = _alt([w for w, v in _ORD.items() if v <= 10])
_DAY_ONLY = [
    _re(rf"({_DAYN})\s*(?:tarikh|tareekh|taarikh|tareek|tarik|तारीख|तारीख़|तारीक|तरीख){_E}"),
    _re(rf"({_B}\d{{1,2}}(?:st|nd|rd|th)){_E}"),
    _re(rf"({_B}(?:{_BIG_ORD})){_E}"),
    _re(rf"{_B}on\s+the\s+((?:{_SMALL_ORD})){_E}(?!\s+(?:one|floor|table))"),
    _re(rf"{_B}on\s+(?:the\s+)?({_B}\d{{1,2}}){_E}{_NOT_A_DAY}(?!/)"),
    _re(rf"({_B}(?:1[3-9]|2\d|3[01]))\s+(?:ko|को){_E}"),
]
_REL = [
    (_re(rf"{_B}(?:the\s+)?day\s+after\s+(?:tomorrow|tmrw){_E}|{_B}(?:parso|parson|parsoo?n?|परसों|परसो){_E}"), 2),
    (_re(rf"{_B}(?:tomorrow|tomorow|tommorow|tommorrow|tmrw|kal|कल){_E}"), 1),
    (_re(rf"{_B}(?:today|tonight|tonite|aaj|aj|आज){_E}"), 0),
]
_IN_DAYS = _re(rf"{_B}in\s+({_N})\s+(days?|weeks?){_E}|({_N})\s+(days?|weeks?)\s+(?:from\s+(?:now|today)|later){_E}|"
               rf"({_N})\s*(din|दिन|{_WEEK})\s+(?:(?:ke|के)\s+)?(?:baad|bad|बाद|mein|में){_E}")
_A_WEEK = _re(rf"{_B}(?:in\s+a\s+week|a\s+week\s+from\s+(?:now|today)|a\s+week\s+later){_E}")
_WEEK_FROM = _re(rf"{_B}a\s+week\s+from\s+(?:this\s+)?({_WDAY}|tomorrow)")
_CUE = r"(?:on|this|coming|upcoming|for|is|इस|aane\s+wale)"
_SHORT = r"(?:mon|tue|wed|thur?|sat|sun)"
_SHORT_WD = _re(rf"{_B}(?:{_CUE}|{_NEXT})\s+({_SHORT}){_E}|{_B}({_SHORT})(?=\s+(?:ko|night|evening|morning|afternoon|lunch|dinner|noon|\d))")
_WEEKEND = r"(?:week\s?-?end|वीकेंड|वीकएंड)"


def _roll(month: int, day: int, today: date, year: Optional[int] = None) -> Optional[date]:
    try:
        if year:
            return date(year, month, day)
        d = date(today.year, month, day)
        return d if d >= today else date(today.year + 1, month, day)
    except ValueError:
        return None


def _roll_day(day: int, today: date) -> Optional[date]:
    if not 1 <= day <= 31:
        return None
    y, m = today.year, today.month
    while True:
        try:
            if (d := date(y, m, day)) >= today:
                return d
        except ValueError:
            pass
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def _nearest(wd: int, today: date) -> date:
    return today + timedelta(days=(wd - today.weekday()) % 7 or 7)


def _date_hits(t: str, today: date):
    """[(start, end, rank, date | [d1, d2] | None)]. rank 0 = a calendar date, 1 = relative day or weekday, 2 = weekend."""
    hits, work = [], t

    def add(m, rank, value, g=0):
        nonlocal work
        a, b = m.span(g)
        hits.append((a, b, rank, value))
        work = _blank(work, [(a, b)])

    for m in _ISO.finditer(work):
        try:
            add(m, 0, date(*map(int, m.groups())))
        except ValueError:
            add(m, 0, None)
    for m in _SLASH.finditer(work):
        d, mo, y = int(m.group(1)), int(m.group(2) or m.group(4)), m.group(3) or m.group(5)
        if mo > 12 >= d:
            d, mo = mo, d
        val = _roll(mo, d, today, (int(y) + 2000 if len(y) == 2 else int(y)) if y else None)
        if val:
            add(m, 0, val)
    for p, mo, d in _HOLIDAYS:
        for m in p.finditer(work):
            before = re.search(r"(day\s+)?(after|before)\s+(?:the\s+)?$", work[:m.start()])
            val = _roll(mo, d, today)
            if before:
                val = val + timedelta(days=1 if before.group(2) == "after" else -1) if before.group(1) else None
            elif re.match(_nfc(r"\s*(?:ke|के|se|से)\s+(?:baad|pehle|बाद|पहले)"), work[m.end():]):
                val = None
            add(m, 0, val)
    for m in _DAY_MONTH.finditer(work):
        # "table for 2 december 25": the 2 is people, the 25 is the day
        if re.search(r"\b(?:for|of)\s+$", work[:m.start()]) and _re(rf"\s+{_DAYN}{_NOT_A_DAY}").match(work, m.end(2)) and not m.group(3):
            continue
        v = _val(m.group(1))
        add(m, 0, _roll(_MONTHS[m.group(2)], v, today, int(m.group(3)) if m.group(3) else None) if v else None)
    for m in _MONTH_DAY.finditer(work):
        add(m, 0, _roll(_MONTHS[m.group(1)], _val(m.group(2)), today, int(m.group(3)) if m.group(3) else None))
    for m in _IN_DAYS.finditer(work):
        n, unit = [g for g in m.groups() if g]
        add(m, 0, today + timedelta(days=_val(n) * (1 if re.match(_nfc("day|din|दिन"), unit) else 7)))
    for m in _WEEK_FROM.finditer(work):
        wd = _wd(m.group(1))
        add(m, 0, today + timedelta(days=8) if wd is None else _nearest(wd, today) + timedelta(days=7))
    for m in _A_WEEK.finditer(work):
        add(m, 0, today + timedelta(days=7))
    for p in _DAY_ONLY:
        for m in p.finditer(work):
            v = _val(m.group(1))
            if v and 1 <= v <= 31:
                add(m, 0, _roll_day(v, today))

    monday_next = today + timedelta(days=7 - today.weekday())
    link = r"(?:'s)?\s+(?:(?:on|ke|ka|ki|mein|me|wale|के|में|की|का)\s+)*"
    for m in _re(rf"{_B}{_NEXT}\s+(?:{_WEEK}|{_WEEKEND}){link}({_WDAY})").finditer(work):
        add(m, 1, monday_next + timedelta(days=_wd(m.group(1))))
    for m in _re(rf"({_WDAY})\s+(?:(?:of|in|ko|को)\s+)?(?:the\s+)?{_NEXT}\s+{_WEEK}{_E}").finditer(work):
        add(m, 1, monday_next + timedelta(days=_wd(m.group(1))))
    for m in _re(rf"{_WDAY}\s+after\s+next|{_B}next\s+to\s+next\s+{_WDAY}").finditer(work):
        add(m, 1, None)
    for m in _re(rf"{_B}{_NEXT}\s+({_WDAY}|{_B}{_SHORT}{_E})").finditer(work):
        d = _nearest(_wd(m.group(1)), today)
        add(m, 1, d if (d - today).days == 7 else [d, d + timedelta(days=7)])
    for p, n in _REL:
        for m in p.finditer(work):
            add(m, 1, today + timedelta(days=n))
    for m in _re(_WDAY).finditer(work):
        add(m, 1, _nearest(_wd(m.group(0)), today))
    for m in _SHORT_WD.finditer(work):
        g = 1 if m.group(1) else 2
        add(m, 1, _nearest(_wd(m.group(g)), today), g)
    for m in _re(rf"({_B}{_NEXT}\s+)?{_B}{_WEEKEND}{_E}").finditer(work):
        sat = today if today.weekday() == 5 else _nearest(5, today)
        if m.group(1):
            sat = monday_next + timedelta(days=5)
        add(m, 2, [sat, sat + timedelta(days=1)])
    return hits


def _pick_date(text: str, today: date):
    for v in _views(_prep(text)):
        hits = _date_hits(v, today)
        if hits:
            best = min(h[2] for h in hits)
            return max((h for h in hits if h[2] == best), key=lambda h: h[0])[3]
    return None


def extract_date(text: str, today: date, asking_date: bool = False) -> Optional[str]:
    got = _pick_date(text, today)
    if isinstance(got, date):
        return got.isoformat()
    if got is None and asking_date:
        for v in _views(_prep(text)):
            if _date_hits(v, today):
                return None
            for p_short in re.finditer(rf"{_B}{_SHORT}{_E}", v):
                return _nearest(_wd(p_short.group(0)), today).isoformat()
            if _re(rf"{_N}\s*(?:{_PEOPLE}{_E}|{_FORUS})").search(v):
                return None
            n = _lone_number(_blank(v, _time_spans(v)))
            if n and 1 <= n <= 31:
                return _roll_day(n, today).isoformat()
    return None


def date_options(text: str, today: date) -> Optional[list]:
    got = _pick_date(text, today)
    return [d.isoformat() for d in got] if isinstance(got, list) else None


_OPT_FIRST = _re(rf"{_B}(?:first|1st|former|earlier|nearest|sooner|closest|this\s+(?:one|week|coming)|pehl[aei]|pahl[aei]|is\s+(?:wal[aei]|hafte)|isi|पहल[ाेी]|इस\s+(?:वाल[ाेी]|हफ्ते)|इसी){_E}")
_OPT_SECOND = _re(rf"{_B}(?:second|2nd|latter|later|last|the\s+(?:one\s+)?after|(?:the\s+)?week\s+after|following|next\s+(?:one|week)|doosr[aei]|dusr[aei]|"
                  rf"agl[aei](?:\s+(?:wal[aei]|hafte))?|baad\s+wal[aei]|दूसर[ाेी]|अगल[ाेी](?:\s+(?:वाल[ाेी]|हफ्ते))?|बाद\s+वाल[ाेी]){_E}")


def resolve_option(text: str, options) -> Optional[str]:
    """The user's pick between two offered dates, or None when it is not clear."""
    if not options:
        return None
    t = normalize(text)
    days = [int(o[8:10]) for o in options]
    said = {_val(m.group(0)) for m in re.finditer(_DAYN, _re(rf"{_B}(?:first|second|1st|2nd|(?:this|that)\s+one|one){_E}").sub(" ", t))}
    hit = [o for o, d in zip(options, days) if d in said]
    if len(hit) == 1:
        return hit[0]
    a, b = bool(_OPT_FIRST.search(t)), bool(_OPT_SECOND.search(t))
    if a == b or len(options) < 2 or re.search(_nfc(rf"{_B}(?:not|{_NAHI}){_E}"), t) or _re(rf"{_NEXT}\s+{_WDAY}").search(t):
        return None
    return options[0] if a else options[1]


# ---- times ----
_MIN = {"five": 5, "ten": 10, "10": 10, "quarter": 15, "a quarter": 15, "twenty": 20, "20": 20, "twenty five": 25, "twenty-five": 25, "half": 30}
_MM = {"fifteen": 15, "thirty": 30, "forty five": 45, "forty-five": 45, "fortyfive": 45, "15": 15, "30": 30, "45": 45, "tees": 30, "pandrah": 15}
_AMPM_O = rf"(?:\s*({_AMPM}))?"
_T_CLOCK = _re(rf"{_B}([01]?\d|2[0-3]):([0-5]\d)(?!\d){_AMPM_O}")
_T_DOT = _re(rf"{_B}(\d{{1,2}})\.([0-5]\d)\s*(?:({_AMPM})|{_BAJE})|(?:at|around)\s+(\d{{1,2}})\.([0-5]\d)(?!\d)")
_T_PAST = _re(rf"{_B}({_alt(_MIN)})\s*(?:minutes?\s+)?(past|after|to|till|before)\s+({_N})(?!\s*(?:{_PEOPLE}{_E}|{_FORUS}|:)){_AMPM_O}")
_T_HALF = _re(rf"{_B}half\s+({_N}){_AMPM_O}")
_T_SAADE = _re(rf"{_B}(?:(sa+d?dh?ey?|sa+rhe|sade|साढ़े|साढे|साड़े|साड़े)|(sawa|savaa?|सवा)|(paune|pone|पौने|पौन))\s+({_N})")
_T_DEDH = _re(rf"{_B}(?:(dedh|derh|ded|डेढ़|डेढ)|(dhai|dhaai|adhai|ढाई))(?!\s*(?:ghant|घंट|sau|सौ)){_E}(?:\s*{_BAJE})?")
_T_HM = _re(rf"({_N})\s+({_alt(_MM)}){_E}(?!\s*(?:{_PEOPLE}{_E}|{_FORUS}|{_MON}|{_BAJE}|{_KELIYE}|tarikh|तारीख)){_AMPM_O}")
_T_AMPM = _re(rf"({_N}|{_B}\d{{1,2}})\s*({_AMPM})")
_T_BAJE = _re(rf"({_N}|{_B}\d{{1,2}})\s*{_BAJE}(?:\s*(?:kar|ke|कर|के)\s+({_N})(?:\s+(?:minute|मिनट))?(?!\s*{_PEOPLE}))?")
_EN_PERIOD = r"(?:morning|afternoon|evening|night)"
_HI_PERIOD = r"(?:subah|savere|dopahar|dopeher|dupahar|sham|shaam|raat|rat|सुबह|दोपहर|शाम|रात)"
_NOT_PEOPLE = rf"(?!\s*(?:{_PEOPLE}{_E}|{_COMP}{_E}|{_FORUS}|{_KELIYE}|{_MON}|tarikh|तारीख|din{_E}|days?{_E}|[/:-]\s?\d))"
_T_PERIOD = _re(rf"({_N})\s+(?:in\s+the\s+|at\s+){_EN_PERIOD}{_E}|{_B}{_HI_PERIOD}\s+(?:(?:ko|ke|mein|me|को|के|में)\s+)?({_N}){_NOT_PEOPLE}")
_T_NOON = _re(rf"(?:12\s+|twelve\s+)?{_B}(noon|midday|midnight){_E}")
_T_AT = _re(rf"{_B}(at|by|around|about|approx(?:imately)?|@)\s+({_N}){_NOT_PEOPLE}")
_T_ISH = _re(rf"({_N}|{_B}\d{{1,2}})\s*-?\s*(?:ish{_E}|(?:ke|के)\s+(?:aa?s\s*-?paa?s|kari?e?b|around|आसपास|आस-?पास|करीब){_E})")
_T_RANGE = _re(rf"({_N}|{_B}\d{{1,2}})\s*(?:-|{_B}(?:or|ya|to|and|या|se|से){_E})\s*({_N})")
_PERIODS = [
    (_re(rf"{_B}(?:morning|subah|savere|breakfast|सुबह|सवेरे){_E}"), "am"),
    (_re(rf"{_B}(?:afternoon|noon|lunch|dopahar|dopeher|dupahar|दोपहर|लंच){_E}"), "noon"),
    (_re(rf"{_B}(?:evening|tonight|dinner|shaam|sham|शाम|डिनर){_E}"), "eve"),
    (_re(rf"{_B}(?:night|raat|rat|रात){_E}"), "night"),
]


def _clock(h: int, mi: int, t: str, span, ampm: Optional[str] = None) -> Optional[str]:
    if h > 23:
        return None
    if ampm:
        pm = ampm[0] in "pप"
        if h <= 12:
            h = h % 12 + (12 if pm else 0)
    elif 1 <= h <= 12:
        near = [(max(span[0] - m.end(), m.start() - span[1], 0), kind) for p, kind in _PERIODS for m in p.finditer(t)]
        kind = min(near)[1] if near else None
        if kind == "am":
            h %= 12
        elif kind == "night":
            h = 0 if h == 12 else (h + 12 if h >= 5 else h)
        elif kind == "eve":
            h = h if h == 12 else h + 12
        elif h <= 10:  # no period (or afternoon): nobody books a table for 7 in the morning; the summary shows it back
            h += 12
    return f"{h:02d}:{mi:02d}"


def _time_hits(t: str):
    """[(start, end, strong, value)], on text whose dates are already blanked."""
    hits, work = [], t

    def add(m, h, mi, ampm=None, strong=True):
        nonlocal work
        if h is None:
            return
        hits.append((*m.span(), strong, _clock(h, mi, t, m.span(), ampm)))
        work = _blank(work, [m.span()])

    for m in _T_CLOCK.finditer(work):
        h = m.group(1)
        if h.startswith("0") and not m.group(3):  # 08:30 is already 24-hour
            hits.append((*m.span(), True, f"{h}:{m.group(2)}"))
            work = _blank(work, [m.span()])
        else:
            add(m, int(h), int(m.group(2)), m.group(3))
    for m in _T_DOT.finditer(work):
        add(m, int(m.group(1) or m.group(4)), int(m.group(2) or m.group(5)), m.group(3))
    for m in _T_PAST.finditer(work):
        mi, h = _MIN[m.group(1)], _val(m.group(3))
        if m.group(1) == "half" and m.group(2) not in ("past", "after"):
            continue
        if m.group(2) in ("past", "after"):
            add(m, h, mi, m.group(4))
        else:
            add(m, h - 1 or 12, 60 - mi, m.group(4))
    for m in _T_HALF.finditer(work):
        add(m, _val(m.group(1)), 30, m.group(2))
    for m in _T_SAADE.finditer(work):
        h = _val(m.group(4))
        add(m, (h - 1 or 12) if m.group(3) else h, 30 if m.group(1) else 15 if m.group(2) else 45)
    for m in _T_DEDH.finditer(work):
        hits.append((*m.span(), True, "13:30" if m.group(1) else "14:30"))
        work = _blank(work, [m.span()])
    for m in _T_HM.finditer(work):
        h = _val(m.group(1))
        digits = m.group(2).isdigit()
        if not 1 <= h <= 12 or (digits and not m.group(3) and (not m.group(1).isdigit() or re.search(r"\b(?:for|of)\s+$", work[:m.start()]))):
            continue
        add(m, h, _MM[m.group(2)], m.group(3))
    for m in _T_RANGE.finditer(work):  # "7 or 8 baje", "7-8 pm": two times, so ask
        if re.match(_nfc(rf"\s*(?:{_AMPM}|{_BAJE})"), work[m.end():]) or re.search(r"\b(?:at|around|between|about|by)\s+$", work[:m.start()]):
            tail = _re(rf"\s*(?:{_AMPM}|{_BAJE})").match(work, m.end())
            hits.append((m.start(), tail.end() if tail else m.end(), True, None))
            work = _blank(work, [(m.start(), tail.end() if tail else m.end())])
    for m in _T_AMPM.finditer(work):
        add(m, _val(m.group(1)), 0, m.group(2))
    for m in _T_BAJE.finditer(work):
        mi = _val(m.group(2)) if m.group(2) else 0
        add(m, _val(m.group(1)), mi)
    for m in _T_PERIOD.finditer(work):
        add(m, _val(m.group(1) or m.group(2)), 0)
    for m in _T_NOON.finditer(work):
        hits.append((*m.span(), True, "00:00" if m.group(1) == "midnight" else "12:00"))
        work = _blank(work, [m.span()])
    for m in _T_ISH.finditer(work):
        add(m, _val(m.group(1)), 0, strong=False)
    for m in _T_AT.finditer(work):
        if m.group(1) not in ("at", "by", "@") and not re.sub(r"[\W_]+|maybe|like|say|just|probably|we|are|we're", "", work[:m.start()] + work[m.end():]):
            continue  # a bare "around 8" is a time only if a time was asked for
        add(m, _val(m.group(2)), 0, strong=False)
    return hits


_ANY_DAY = date(2000, 1, 3)


def _no_dates(v: str) -> str:
    return _blank(v, [h[:2] for h in _date_hits(v, _ANY_DAY)])


def _time_spans(v: str):
    return [h[:2] for h in _time_hits(_no_dates(v))]


def _lone_number(v: str) -> Optional[int]:
    """The only free-standing number in the text, or None when there are none or several."""
    found = {m.span(): _val(m.group(0)) for m in re.finditer(_N, v)
             if not _re(rf"\s*(?:{_MON}|[-/:]\s?\d)").match(v, m.end())}
    return next(iter(found.values())) if len(found) == 1 else None


def extract_time(text: str, asking_time: bool = False) -> Optional[str]:
    t = _prep(text)
    for v in _views(t):
        hits = _time_hits(_no_dates(v))
        if hits:
            strong = [h for h in hits if h[2]] or hits
            return max(strong, key=lambda h: h[0])[3]
    if asking_time:
        for v in _views(t):
            w = _no_dates(v)
            if re.search(_nfc(rf"{_N}\s*(?:{_PEOPLE}{_E}|{_FORUS})"), w):
                continue
            m = [x for x in re.finditer(_N, w)]
            if len(m) == 1 and not _re(r"\s*[-/:]").match(w, m[0].end()):
                return _clock(_val(m[0].group(0)), 0, w, m[0].span())
    return None


# ---- people ----
_SINGLE = (r"(?:wife|husband|hubby|spouse|partner|girlfriend|boyfriend|gf|bf|fiancee?|mom|mum|mother|dad|father|friend|son|daughter|brother|sister|boss|"
           r"colleague|kid|child|baby|cousin|date|patni|pati|biwi|dost|bhai|behen|behan|beti|beta|mummy|papa|"
           r"पत्नी|पति|बीवी|वाइफ|दोस्त|भाई|बहन|बेटी|बेटा|मम्मी|पापा)")
_SELF = r"(?:me|myself|i|main|mai|मैं|मै)"
_MY = r"(?:my|mere|mera|meri|apne|apni|the|a|ek|मेरे|मेरा|मेरी|एक)"
_AND = r"(?:and|aur|&|plus|with|और|एंड)"
_P_ITEM = rf"(?:{_B}{_SELF}{_E}|{_B}(?:{_MY}\s+)*{_N}\s+{_COMP}{_E}|{_B}(?:{_MY}\s+)+(?:{_SINGLE}|parents){_E}|{_N}\s+{_PEOPLE}{_E})"
_P_SUM = _re(rf"{_P_ITEM}(?:\s*(?:,\s*{_AND}?|{_AND})\s*{_P_ITEM})+")
_P_OPEN = _re(rf"\s*(?:,\s*)?{_AND}\s+(?:{_MY}\s+)*[a-z{_D}]+")  # "... and my friends": how many is unknown
_P_RANGE = _re(rf"{_N}\s*(?:-|{_B}(?:or|to|ya|या|se|से){_E})\s*{_N}(?:\s*{_PEOPLE})?")
_HWORD = _alt([w for w, v in _CARD.items() if v <= 10 and w not in _UNITS + ["ten", "ek", "एक"]])
_P_PAIR = _re(rf"{_B}(?:{_HWORD})\s+(?:{_HWORD})\s+{_PEOPLE}{_E}")  # "teen chaar log" = three or four
_P_FIXED = [
    (_re(rf"{_B}(?:just|only)\s+(?:me|myself|one)(?:\s+{_PEOPLE})?{_E}|{_B}(?:by\s+myself|solo|akel[aei]|अकेल[ाेी]|sirf\s+main|सिर्फ\s+मैं){_E}"), 1),
    (_re(rf"{_B}(?:hum|ham|हम)\s+(?:dono|donon|दोनों|दोनो){_E}|{_B}(?:dono|donon|दोनों|दोनो)\s+(?:{_PEOPLE}|{_KELIYE}|के)|{_B}both\s+of\s+us{_E}|{_B}couple\s+of\s+us{_E}|"
         rf"{_B}(?:for\s+a|we\s+are\s+a|we're\s+a|hum|ham)\s+couple{_E}(?!\s+of)|{_B}couple\s+{_KELIYE}"), 2),
    (_re(rf"{_B}half\s+a\s+dozen{_E}"), 6),
    (_re(rf"{_B}(?:a|one)\s+dozen{_E}"), 12),
]
_P_WITH = _re(rf"{_B}with\s+(?:my\s+)?({_N})\s+(?:friends|colleagues|others|cousins|mates){_E}|({_N})\s+(?:dost|doston|दोस्त|दोस्तों)\s+(?:ke|के)\s+(?:saath|sath|साथ)")
_P_AFTER = rf"(?!\s*(?:days?|nights?|weeks?|din|दिन|hours?|th{_E}|{_MON}(?!\s+(?:i|we|be|you|have){_E})|{_AMPM}|{_BAJE}|[/:]\s?\d|%))"
_P_PATS = [_re(p) for p in (
    rf"({_N})\s*-?\s*(?:{_PEOPLE}|{_COMP}|{_FORUS}){_E}",
    rf"({_B}\d{{1,2}})(?:{_PEOPLE}){_E}",
    rf"{_B}for\s+(?:about\s+|around\s+|the\s+|us\s+)?({_N}){_P_AFTER}",
    rf"{_B}(?:party|group|family|table|total|gang|bunch)\s+(?:of|for)\s+(?:about\s+|around\s+)?({_N}){_P_AFTER}",
    rf"{_B}(?:total|kul|कुल|टोटल)\s+({_N}){_P_AFTER}",
    rf"{_B}(?:hum|ham|हम)\s+(?:(?:log|लोग|total|sab|सब|kul|कुल)\s+)*({_N}){_P_AFTER}",
    rf"{_B}(?:we\s+are|we're|we'll\s+be|we\s+will\s+be|there\s+are|there're|there'll\s+be|there\s+will\s+be|there\s+would\s+be)\s+"
    rf"(?:about\s+|around\s+|just\s+|only\s+|total\s+)*({_N}){_P_AFTER}",
    rf"{_B}(?:number\s+of\s+)?(?:guests|people|log|लोग)\s*(?::|=|are|is|hain|honge|हैं|होंगे)?\s*({_N}){_P_AFTER}(?!\s*{_PEOPLE})",
)]
_P_KELIYE = _re(rf"({_N})\s+{_KELIYE}")


def _sum_items(s: str) -> int:
    total = 0
    for m in re.finditer(_P_ITEM, s):
        x = m.group(0)
        n = re.search(_N, re.sub(rf"^(?:(?:my|mere|meri|mera)\s+)+", "", x))
        total += _val(n.group(0)) if n else 2 if x.endswith("parents") else 1
    return total


def _party_hits(t: str):
    """[(start, value or None)], on text whose dates and times are already blanked."""
    hits, work = [], t

    def add(m, n):
        nonlocal work
        hits.append((m.start(), n))
        work = _blank(work, [m.span()])

    for p in (_P_RANGE, _P_PAIR):
        for m in p.finditer(work):
            add(m, None)
    for m in _P_SUM.finditer(work):
        if not re.search(_nfc(rf"{_B}{_AND}{_E}|&"), m.group(0)):
            continue  # a comma alone does not add people up ("bhai, main ...")
        add(m, None if _P_OPEN.match(work, m.end()) and not _re(rf"\s*,").match(work, m.end()) else _sum_items(m.group(0)))
    for m in _P_WITH.finditer(work):
        add(m, _val(m.group(1) or m.group(2)) + 1)
    for p, n in _P_FIXED:
        for m in p.finditer(work):
            add(m, n)
    for p in _P_PATS:
        for m in p.finditer(work):
            add(m, _val(m.group(1)))
    for m in _P_KELIYE.finditer(work):
        if _val(m.group(1)) <= 12:
            add(m, _val(m.group(1)))
    return hits


def extract_party(text: str, asking_party: bool = False) -> Optional[int]:
    ok = lambda n: n if n and 1 <= n <= 20 else None  # noqa: E731
    cleaned = []
    for v in _views(_prep(text)):
        w = _no_dates(v)
        times = [h for h in _time_hits(w) if h[2] or not (asking_party and re.match(r"around|about|approx", w[h[0]:]))]
        w = _blank(w, [h[:2] for h in times])
        cleaned.append(w)
        hits = _party_hits(w)
        if hits:
            return ok(max(hits, key=lambda h: h[0])[1])
    if asking_party:
        for w in cleaned:
            if re.search(rf"{_B}couple{_E}(?!\s+of)", w):
                return 2
            n = _lone_number(w)
            if n:
                return ok(n)
    return None
