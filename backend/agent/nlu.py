"""Slot extraction for English, Hindi and Hinglish.

RuleExtractor is deterministic and needs no network. It is the fallback for the LLM-backed extractors and the extractor
used in tests. Dates, times and party sizes live in nlu_when.py; names, emails, cities and cuisines in nlu_who.py.
When a phrase is unclear it returns nothing, so the agent asks instead of guessing.
"""
import re
from datetime import date
from typing import Optional

from backend.agent.nlu_when import date_options, extract_date, extract_party, extract_time
from backend.agent.nlu_who import extract_city, extract_cuisine, extract_email, extract_name, split_email
from backend.agent.schemas import Slots

__all__ = ["RuleExtractor", "detect_language", "date_options", "extract_city", "extract_cuisine", "extract_date",
           "extract_email", "extract_name", "extract_party", "extract_time"]

BOOKING_ID = re.compile(r"\bbk_[0-9a-f]{12}\b")
CANCEL_WORDS = re.compile(r"\bcancel\b|\bradd\b|रद्द", re.I)


class RuleExtractor:
    """Deterministic extractor. `asking` is the slot the agent last asked about."""

    def __init__(self, today=date.today):
        self.today = today

    def extract(self, text: str, asking: Optional[str] = None) -> Slots:
        today = self.today()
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
            booking_id=bid.group(0) if bid else None,
            cancel=bool(CANCEL_WORDS.search(text)),
        )


def detect_language(text: str) -> str:
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    if re.search(r"\b(kal|parso|aaj|baje|log|logon|haan|nahi|shaam|raat|subah|karo|kar|chahiye|mera|naam|hai|ke liye|saade|sawa|paune)\b", text.lower()):
        return "hinglish"
    return "en"
