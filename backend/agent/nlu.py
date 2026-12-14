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
    for name, wd in WEEKDAYS.items():
        if re.search(rf"\b{name}\b", t):
            delta = (wd - today.weekday()) % 7 or 7
            return (today + timedelta(days=delta)).isoformat()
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


def extract_cuisine(text: str) -> Optional[str]:
    t = text.lower()
    for c in CUISINES:
        if c in t:
            return c
    return None


def extract_name(text: str, asking_name: bool = False) -> Optional[str]:
    pats = [
        r"(?:my name is|name is|this is|i am|i'm)\s+([A-Za-zऀ-ॿ]+(?:\s+[A-Za-zऀ-ॿ]+)?)",
        r"(?:mera naam|मेरा नाम|naam)\s+([A-Za-zऀ-ॿ]+(?:\s+[A-Za-zऀ-ॿ]+)?)",
    ]
    stop = {"and", "aur", "hai", "he", "है", "email", "my", "for"}
    for p in pats:
        m = re.search(p, text, re.I)
        if m:
            words = [w for w in m.group(1).split() if w.lower() not in stop]
            if words:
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
