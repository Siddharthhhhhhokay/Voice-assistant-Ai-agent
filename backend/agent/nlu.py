"""Slot extraction for English, Hindi and Hinglish.

RuleExtractor is deterministic and needs no network. It is the fallback for the
Groq-backed extractor and the extractor used in tests. It resolves relative
dates against an injected `today`.
"""
import re
from datetime import date, timedelta
from typing import Optional

from backend.agent.schemas import Slots
from backend.booking.seed import CITIES, CUISINES

NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6, "chhah": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
}
_NUM = r"(\d{1,2}|" + "|".join(sorted(NUM_WORDS, key=len, reverse=True)) + r")"
WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    "somvar": 0, "mangalvar": 1, "budhvar": 2, "guruvar": 3, "shukravar": 4, "shanivar": 5, "ravivar": 6,
}
HI_WEEKDAYS = {  # matched as substrings: \b does not work with Devanagari vowel signs
    "सोमवार": 0, "मंगलवार": 1, "बुधवार": 2, "गुरुवार": 3, "बृहस्पतिवार": 3, "शुक्रवार": 4, "शनिवार": 5, "रविवार": 6, "इतवार": 6,
    "मंडे": 0, "ट्यूज़डे": 1, "ट्यूसडे": 1, "वेडनेसडे": 2, "थर्सडे": 3, "फ्राइडे": 4, "फ्रायडे": 4, "सैटरडे": 5, "सैटर्डे": 5, "संडे": 6,
    "itwar": 6, "itvar": 6, "shaniwar": 5, "raviwar": 6, "somwar": 0, "budhwar": 2, "shukrawar": 4, "guruwar": 3,
}
MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "april": 4, "june": 6, "july": 7, "august": 8,
    "aug": 8, "september": 9, "sept": 9, "sep": 9, "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
    "जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7, "अगस्त": 8, "सितंबर": 9, "सितम्बर": 9,
    "अक्टूबर": 10, "नवंबर": 11, "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12,
}
DATE_NUMS = {"बीस": 20, "bees": 20, "पच्चीस": 25, "pachchis": 25, "तीस": 30, "tees": 30, "पंद्रह": 15, "pandrah": 15}
DEVANAGARI_CITIES = {
    "इंदौर": "indore", "मुंबई": "mumbai", "दिल्ली": "delhi", "बैंगलोर": "bangalore", "पुणे": "pune",
    "जयपुर": "jaipur", "हैदराबाद": "hyderabad", "चेन्नई": "chennai", "कोलकाता": "kolkata", "अहमदाबाद": "ahmedabad",
}
EMAIL_FIND = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
BOOKING_ID = re.compile(r"\bbk_[0-9a-f]{12}\b")
CANCEL_WORDS = re.compile(r"\bcancel\b|\bradd\b|रद्द", re.I)


def _num(tok: str) -> Optional[int]:
    tok = tok.lower()
    return int(tok) if tok.isdigit() else NUM_WORDS.get(tok)


def extract_email(text: str) -> Optional[str]:
    t = text.lower()
    t = re.sub(r"\s*(at the rate of|at the rate|at rate)\s*", "@", t)
    t = re.sub(r"\s+dot\s+", ".", t)
    t = re.sub(r"\s*@\s*", "@", t)
    t = re.sub(r"\s*\.\s*(?=[a-z]{2,}\b)", ".", t) if "@" in t else t
    m = EMAIL_FIND.search(t)
    return m.group(0) if m else None


def extract_date(text: str, today: date) -> Optional[str]:
    t = text.lower()
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        return m.group(0)
    if re.search(r"day after tomorrow|\bparso\b|परसों", t):
        return (today + timedelta(days=2)).isoformat()
    if re.search(r"\btomorrow\b|\bkal\b|कल", t):
        return (today + timedelta(days=1)).isoformat()
    if re.search(r"\btoday\b|\btonight\b|\baaj\b|आज", t):
        return today.isoformat()
    explicit = _explicit_day(t, today)
    if explicit:
        return explicit
    for name, wd in WEEKDAYS.items():
        if re.search(rf"\b{name}\b", t):
            delta = (wd - today.weekday()) % 7 or 7
            return (today + timedelta(days=delta)).isoformat()
    for name, wd in HI_WEEKDAYS.items():
        if name in t:
            delta = (wd - today.weekday()) % 7 or 7
            return (today + timedelta(days=delta)).isoformat()
    return None


def _explicit_day(t: str, today: date) -> Optional[str]:
    """'19 tarikh', '19 तारीख', '19th', '19 december', 'december 19', 'बीस तारीख'. Past dates roll forward."""
    month_alt = "|".join(sorted(MONTHS, key=len, reverse=True))
    day_alt = r"(\d{1,2}|" + "|".join(DATE_NUMS) + ")"
    day = month = None
    m = re.search(rf"{day_alt}\s*(?:st|nd|rd|th)?\s*(?:of\s+)?({month_alt})", t)
    if m:
        day, month = m.group(1), MONTHS[m.group(2)]
    else:
        m = re.search(rf"({month_alt})\s+{day_alt}(?:st|nd|rd|th)?\b", t)
        if m:
            day, month = m.group(2), MONTHS[m.group(1)]
        else:
            m = re.search(rf"{day_alt}\s*(?:tarikh|tareekh|taarikh|तारीख|तारीक|तरीख)|\b(\d{{1,2}})(?:st|nd|rd|th)\b", t)
            if m:
                day = m.group(1) or m.group(2)
    if day is None:
        return None
    d = int(day) if day.isdigit() else DATE_NUMS[day]
    try:
        if month:
            cand = date(today.year, month, d)
            if cand < today:
                cand = date(today.year + 1, month, d)
        else:
            y, mo = today.year, today.month
            while True:
                try:
                    cand = date(y, mo, d)
                except ValueError:
                    cand = None
                if cand and cand >= today:
                    break
                y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        return cand.isoformat()
    except ValueError:
        return None


def _apply_period(h: int, text: str) -> int:
    t = text.lower()
    if re.search(r"subah|सुबह|morning|\bam\b|a\.m", t):
        return 0 if h == 12 else h
    if re.search(r"dopahar|दोपहर|afternoon|noon", t):
        return h if h == 12 else (h + 12 if h < 12 else h)
    if re.search(r"shaam|शाम|evening|raat|रात|night|\bpm\b|p\.m", t):
        return h if h >= 12 else h + 12
    return h


def extract_time(text: str, asking_time: bool = False) -> Optional[str]:
    t = text.lower()
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*(am|pm)?", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
        if m.group(3) == "pm" and h < 12:
            h += 12
        if m.group(3) == "am" and h == 12:
            h = 0
        if not m.group(3):
            h = _apply_period(h, t) if h < 12 else h
        return f"{h:02d}:{mi:02d}"
    m = re.search(rf"(?:saade|साढ़े|साढे)\s+{_NUM}", t)
    if m and _num(m.group(1)):
        return f"{_apply_period(_num(m.group(1)), t):02d}:30"
    m = re.search(rf"(?:sawa|सवा)\s+{_NUM}", t)
    if m and _num(m.group(1)):
        return f"{_apply_period(_num(m.group(1)), t):02d}:15"
    m = re.search(rf"(?:paune|पौने)\s+{_NUM}", t)
    if m and _num(m.group(1)):
        n = _num(m.group(1))
        return f"{_apply_period(n - 1 if n > 1 else 12, t):02d}:45"
    if re.search(r"\b(?:dedh|derh)\b|डेढ़", t):
        return f"{_apply_period(1, t):02d}:30" if re.search(r"shaam|raat|dopahar|pm|evening|शाम|रात|दोपहर", t) else "13:30"
    if re.search(r"\b(?:dhai|dhaai)\b|ढाई", t):
        return "14:30"
    m = re.search(r"\b(\d{1,2})\s*(am|pm|a\.m\.|p\.m\.)", t)
    if m:
        h = int(m.group(1))
        pm = m.group(2).startswith("p")
        if pm and h < 12:
            h += 12
        if not pm and h == 12:
            h = 0
        return f"{h:02d}:00" if 0 <= h <= 23 else None
    m = re.search(rf"{_NUM}\s*(?:baje|बजे|o'clock)", t)
    if m and _num(m.group(1)):
        n = _num(m.group(1))
        h = _apply_period(n, t)
        if h == n and n < 12 and not re.search(r"subah|सुबह|morning", t):
            h = n + 12 if 1 <= n <= 10 else n  # dinner-time default, shown back to the user for confirmation
        return f"{h:02d}:00" if 0 <= h <= 23 else None
    if asking_time:
        m = re.fullmatch(r"\s*(\d{1,2})\s*", t)
        if m:
            n = int(m.group(1))
            return f"{(n + 12 if 1 <= n <= 10 else n):02d}:00" if n <= 23 else None
    return None


def extract_party(text: str, asking_party: bool = False) -> Optional[int]:
    t = text.lower()
    pats = [
        rf"{_NUM}\s*(?:log|logon|logo|people|persons|person|guests|guest|pax|लोग|लोगों)",
        rf"\bfor\s+{_NUM}\b(?!\s*(?:pm|am|:|baje))",
        rf"party of\s+{_NUM}",
        rf"(?:hum|हम)\s+{_NUM}\b",
        rf"table for\s+{_NUM}",
        rf"\btotal\s+{_NUM}\b",
        rf"\b{_NUM}\s+of\s+us\b",
        rf"\bwe(?:'re| are)\s+{_NUM}\b(?!\s*(?:pm|am|:|baje))",
        rf"\bthere(?:'ll| will)? (?:be|are)\s+{_NUM}\b(?!\s*(?:pm|am|:|baje))",
        rf"\b{_NUM}\s+nahi,?\s+{_NUM}\s+log",
    ]
    for p in pats:
        ms = list(re.finditer(p, t))
        if ms:
            n = _num(ms[-1].group(ms[-1].lastindex))  # last mention wins: "6 nahi 8 log"
            if n and 1 <= n <= 20:
                return n
    if asking_party:
        m = re.fullmatch(rf"\s*{_NUM}\s*", t)
        if m and _num(m.group(1)):
            return _num(m.group(1))
    return None


def extract_city(text: str) -> Optional[str]:
    t = text.lower()
    for c in CITIES:
        if re.search(rf"\b{c}\b", t):
            return c
    for dv, c in DEVANAGARI_CITIES.items():
        if dv in text:
            return c
    return None


# cuisines people ask for that no seed restaurant serves: recognised so the agent can say so instead of ignoring them
ASKABLE_CUISINES = ["sushi", "pizza", "italian", "thai", "mexican", "japanese", "korean", "burger", "seafood", "vegan", "steak", "french"]


def extract_cuisine(text: str) -> Optional[str]:
    t = EMAIL_FIND.sub(" ", text.lower())  # an address like sushila@... must not count as a cuisine
    for c in CUISINES + ASKABLE_CUISINES:
        if re.search(rf"\b{re.escape(c)}\b", t):
            return c
    return None


NOT_NAMES = {"looking", "trying", "going", "just", "not", "so", "here", "fine", "good", "calling", "wondering", "hoping",
             "planning", "from", "in", "at", "a", "an", "the", "for", "with", "booking", "want", "wanting", "also", "sorry",
             "sure", "happy", "ok", "okay", "thinking", "interested", "ready", "free", "available", "coming", "bringing"}
_W = r"[A-Za-zऀ-ॿ]+"


def extract_name(text: str, asking_name: bool = False) -> Optional[str]:
    stop = {"and", "aur", "hai", "he", "है", "email", "my", "for", "se", "ke", "ka", "ki", "mein", "me"}
    # "Zoya Khan ke naam se": a capitalised (or Devanagari) name right before "ke naam se"
    m = re.search(rf"((?:[A-Z][a-z]+|[ऀ-ॿ]+)(?:\s+(?:[A-Z][a-z]+|[ऀ-ॿ]+))?)\s+(?:ke|के)\s+(?:naam|नाम)\s+(?:se|से)", text)
    if not m:
        m = re.search(rf"({_W})\s+ke\s+naam\s+se", text, re.I)
        if m and m.group(1).lower() in stop | NOT_NAMES:
            m = None
    if m:
        return " ".join(w.capitalize() for w in m.group(1).split())
    # "Name Dev Patel", "name: Sam Roy"
    m = re.search(r"\b[Nn]ame\s*:?\s+((?:[A-Z][a-z]+)(?:\s+[A-Z][a-z]+)?)", text)
    if m and m.group(1).split()[0].lower() not in stop | NOT_NAMES | {"is", "under"}:
        return m.group(1)
    # a correction such as "that's not my name, it's Sam Roy"
    if re.search(r"\bname\b|\bnaam\b", text, re.I):
        m = re.search(rf"\b(?:it's|its|it is|call me)\s+({_W}(?:\s+{_W})?)", text, re.I)
        if m and m.group(1).split()[0].lower() not in stop | NOT_NAMES:
            return " ".join(w.capitalize() for w in m.group(1).split())
    pats = [
        r"(?:my name is|name is|this is|i am|i'm)\s+([A-Za-zऀ-ॿ]+(?:\s+[A-Za-zऀ-ॿ]+)?)",
        r"(?:mera naam|मेरा नाम|naam)\s+([A-Za-zऀ-ॿ]+(?:\s+[A-Za-zऀ-ॿ]+)?)",
    ]
    for p in pats:
        m = re.search(p, text, re.I)
        if m:
            words = [w for w in m.group(1).split() if w.lower() not in stop]
            if words and words[0].lower() not in NOT_NAMES and not (p.startswith("(?:my") and words[0].lower().endswith("ing")):
                return " ".join(w.capitalize() for w in words)
    if asking_name and re.fullmatch(r"[A-Za-zऀ-ॿ]+(?:\s+[A-Za-zऀ-ॿ]+){0,2}", text.strip()):
        return " ".join(w.capitalize() for w in text.split())
    return None


class RuleExtractor:
    """Deterministic extractor. `asking` is the slot the agent last asked about."""

    def __init__(self, today=date.today):
        self.today = today

    def extract(self, text: str, asking: Optional[str] = None) -> Slots:
        today = self.today()
        bid = BOOKING_ID.search(text)
        return Slots(
            city=extract_city(text),
            cuisine=extract_cuisine(text),
            date=extract_date(text, today),
            time=extract_time(text, asking_time=(asking == "time")),
            party_size=extract_party(text, asking_party=(asking == "party_size")),
            customer_name=extract_name(text, asking_name=(asking == "customer_name")),
            email=extract_email(text),
            booking_id=bid.group(0) if bid else None,
            cancel=bool(CANCEL_WORDS.search(text)),
        )


def detect_language(text: str) -> str:
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    if re.search(r"\b(kal|parso|aaj|baje|log|logon|haan|nahi|shaam|raat|subah|karo|kar|chahiye|mera|naam|hai|ke liye|saade|sawa|paune)\b", text.lower()):
        return "hinglish"
    return "en"
