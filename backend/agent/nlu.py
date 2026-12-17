"""Slot extraction for English, Hindi and Hinglish.

RuleExtractor is deterministic and needs no network. It is the fallback for the LLM-backed extractors and the extractor
used in tests. Dates, times and party sizes live in nlu_when.py; names, emails, cities and cuisines in nlu_who.py.
When a phrase is unclear it returns nothing, so the agent asks instead of guessing.
"""
import re
from datetime import date
from typing import Optional

from backend.agent.confirm import cancel_intent, leave_intent
from backend.agent.nlu_when import date_options, extract_date, extract_party, extract_time
from backend.agent.nlu_who import extract_city, extract_cuisine, extract_email, extract_name, split_email
from backend.agent.schemas import Slots

__all__ = ["RuleExtractor", "detect_language", "keep_language", "cancel_intent", "leave_intent", "date_options", "extract_city", "extract_cuisine", "extract_date",
           "extract_email", "extract_name", "extract_party", "extract_time"]

BOOKING_ID = re.compile(r"\bbk_[0-9a-f]{12}\b", re.I)
MAX_TEXT = 800  # characters read from one message: a booking message is short, and long input must not stall the server


class RuleExtractor:
    """Deterministic extractor. `asking` is the slot the agent last asked about."""

    def __init__(self, today=date.today):
        self.today = today

    def extract(self, text: str, asking: Optional[str] = None) -> Slots:
        today = self.today()
        text = (text or "")[:MAX_TEXT].replace("।", ". ").replace("॥", ". ")  # the danda is a full stop, not a letter
        bid = BOOKING_ID.search(text)
        rest, email = split_email(BOOKING_ID.sub(" ", text))  # digits and words in an address are not booking details
        day = extract_date(rest, today, asking_date=(asking == "date"))
        return Slots(
            city=extract_city(rest),
            cuisine=extract_cuisine(rest),
            date=day,
            date_options=None if day else date_options(rest, today),
            time=extract_time(rest, asking_time=(asking == "time")),
            party_size=extract_party(rest, asking_party=(asking == "party_size")),
            customer_name=extract_name(rest, asking_name=(asking == "customer_name")),
            email=email,
            booking_id=bid.group(0).lower() if bid else None,
            cancel=cancel_intent(text) == "cancel",
        )


# Hinglish words that are not English words and not names: one is enough. Words that are also English (main, do, to, me,
# he, the, ya, mere) or common names (Abhi, Rahi, Shakti) are left out of this list.
_HINGLISH = re.compile(
    r"\b(kal|parso|parson|aaj|baje|bajke|log|logon|haan|haanji|nahi|nahin|shaam|raat|subah|dopahar|karo|kardo|karna|karni|"
    r"karte|karenge|chahiye|chahta|chahti|mera|meri|mujhe|hamara|humein|aapka|aap|naam|hai|hain|hoon|saade|sawa|paune|poune|"
    r"mein|kya|kyun|kaise|kitne|kitna|raha|rahe|sakte|sakta|jagah|wala|wale|wali|aane|bacche|bachcha|honge|hoga|theek|thik|"
    r"bilkul|accha|achha|phir|toh|sirf|saath|shanivar|ravivar|somvar|mangalvar|budhvar|guruvar|shukravar|bhai|yaar|pakka|"
    r"chalega|rehne|rahne|batao|dikhao|dijiye|kijiye|liye|aur|bhi)\b")
# Hinglish words that are also names or short English words: two of them together count
_HINGLISH_WEAK = re.compile(r"\b(abhi|rahi|sakti|mere|bade|bol|bolo|ki|ka|ke|pe|tha|thi|ko|kar|se|par|ji|dena)\b")
_ENGLISH = re.compile(
    r"\b(the|is|are|was|i|i'm|im|we|you|my|our|your|please|would|could|can|want|need|like|for|with|and|or|of|at|on|in|"
    r"table|book|booking|reservation|people|persons|tomorrow|tonight|today|what|which|how|name|email|thanks|thank|hello|"
    r"hi|yes|no|that|this|it|do|does|have|has|will|me)\b")


def detect_language(text: str) -> str:
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    t = text.lower()
    if _HINGLISH.search(t) or len(set(_HINGLISH_WEAK.findall(t))) >= 2:
        return "hinglish"
    return "en"


def keep_language(text: str, previous: Optional[str]) -> str:
    """The language to answer in. Once the chat is Hindi or Hinglish it stays so, unless the user clearly writes English
    (three words or more, with at least two plain English function words). A name, an email, "yes" or a number does
    not switch it."""
    now = detect_language(text or "")
    if now != "en" or previous not in ("hi", "hinglish"):
        return now
    if len((text or "").split()) >= 3 and len(set(_ENGLISH.findall(text.lower()))) >= 2:
        return "en"
    return previous
