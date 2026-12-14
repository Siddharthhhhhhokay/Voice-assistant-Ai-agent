"""Groq-backed slot extractor (free tier). Falls back to the rule extractor on any failure.

The API key is read from the GROQ_API_KEY environment variable. It is never logged.
Only the model's JSON output is parsed, then validated with the Slots schema.
"""
import json
import os
import re
from datetime import date
from typing import Optional

from pydantic import ValidationError

from backend.agent.nlu import RuleExtractor, extract_email
from backend.agent.schemas import Slots

MODEL = "llama-3.3-70b-versatile"

PROMPT = """You extract restaurant-booking details from one user message. The user may write English, Hindi
(Devanagari) or Hinglish (Hindi in Roman letters). Today's date is {today}.
Return ONLY a JSON object with these keys, using null when the message does not say:
city (lowercase), cuisine (lowercase), date (YYYY-MM-DD, resolve words like tomorrow, kal, parso, next Friday),
time (HH:MM, 24-hour), party_size (integer), customer_name, email, booking_id (like bk_ followed by 12 hex chars),
cancel (true only if the user wants to cancel a booking).
The agent last asked about: {asking}."""


class GroqExtractor:
    def __init__(self, today=date.today, client=None):
        self.today = today
        self.rules = RuleExtractor(today)
        self._client = client

    def _get_client(self):
        if self._client is None:
            from groq import Groq

            self._client = Groq(api_key=os.environ["GROQ_API_KEY"])
        return self._client

    def extract(self, text: str, asking: Optional[str] = None) -> Slots:
        base = self.rules.extract(text, asking)
        try:
            resp = self._get_client().chat.completions.create(
                model=MODEL, temperature=0,
                messages=[{"role": "system", "content": PROMPT.format(today=self.today().isoformat(), asking=asking or "nothing")},
                          {"role": "user", "content": text}],
            )
            raw = resp.choices[0].message.content or ""
            raw = re.sub(r"```(?:json)?", "", raw).strip()
            data = json.loads(raw)
            llm = Slots.model_validate({k: v for k, v in data.items() if v is not None})
        except (ValidationError, ValueError, KeyError, Exception):  # any failure: use the rules, never crash a turn
            return base
        merged = base.model_dump()
        for k, v in llm.model_dump().items():
            if v not in (None, False) and k != "email":
                merged[k] = v
        merged["email"] = extract_email(text) or merged.get("email")
        return Slots.model_validate(merged)
