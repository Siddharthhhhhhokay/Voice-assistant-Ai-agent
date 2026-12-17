"""Groq-backed slot extractor (free tier). Falls back to the rule extractor on any failure.

The API key is read from the GROQ_API_KEY environment variable. It is never logged.
Only the model's JSON output is parsed, then validated with the Slots schema.
"""
import json
import os
import re
from datetime import date
from typing import Optional

from backend.agent.nlu import RuleExtractor, extract_email
from backend.agent.nlu_who import plausible_name
from backend.agent.schemas import Slots

# llama-3.3-70b-versatile is no longer offered on Groq (checked 2026-12-14). Free-tier model, override with GROQ_MODEL.
MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")

PROMPT = """You extract restaurant-booking details from one user message. The user may write English, Hindi
(Devanagari) or Hinglish (Hindi in Roman letters). Today's date is {today}.
Return ONLY a JSON object with these keys, using null when the message does not say:
city (lowercase), cuisine (lowercase), date (YYYY-MM-DD, resolve words like tomorrow, kal, parso, next Friday),
time (HH:MM, 24-hour), party_size (integer), customer_name, email, booking_id (like bk_ followed by 12 hex chars),
cancel (true only if the user wants to cancel a booking).
The agent last asked about: {asking}."""


class DailyLimitReached(Exception):
    """Raised in strict mode when the free-tier quota is used up; the eval stops and records finished ids."""


class GroqExtractor:
    # errors that mean the run is not measuring Groq at all
    FATAL = ("AuthenticationError", "PermissionDeniedError", "DailyLimitReached")  # also a dead local server, see OllamaExtractor

    def __init__(self, today=date.today, client=None, strict=False):
        self.today = today
        self.rules = RuleExtractor(today)
        self._client = client
        self.strict = strict  # evals set this: abort on auth errors instead of silently using the rules
        self.stats = {"llm_used": 0, "fallback": {}}  # fallback reasons are error type names only

    def _get_client(self):
        if self._client is None:
            from groq import Groq

            self._client = Groq(api_key=os.environ["GROQ_API_KEY"])
        return self._client

    def _complete(self, system: str, user: str) -> str:
        import time
        for attempt in range(4):
            try:
                return self._complete_once(system, user)
            except Exception as e:  # noqa: BLE001
                if type(e).__name__ != "RateLimitError" or not self.strict:
                    raise
                msg = str(e).lower()
                if "per day" in msg or "tokens per day" in msg or attempt == 3:
                    raise DailyLimitReached(type(e).__name__) from None  # stop the run cleanly
                time.sleep(20 * (attempt + 1))  # per-minute limit: wait and retry the same call
        raise DailyLimitReached("RateLimitError")

    def _complete_once(self, system: str, user: str) -> str:
        resp = self._get_client().chat.completions.create(
            model=MODEL, temperature=0, max_tokens=1200, reasoning_effort="low",
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return resp.choices[0].message.content or ""

    def extract(self, text: str, asking: Optional[str] = None) -> Slots:
        base = self.rules.extract(text, asking)
        try:
            system = PROMPT.format(today=self.today().isoformat(), asking=asking or "nothing")
            raw = re.sub(r"```(?:json)?", "", self._complete(system, text)).strip()
            data = json.loads(raw)
            llm = Slots.model_validate({k: v for k, v in data.items() if v is not None})
        except Exception as e:  # any failure: use the rules, never crash a turn (but count it)
            name = type(e).__name__
            if self.strict and name in self.FATAL:
                raise
            self.stats["fallback"][name] = self.stats["fallback"].get(name, 0) + 1
            return base
        self.stats["llm_used"] += 1
        merged = base.model_dump()
        for k, v in llm.model_dump().items():
            if v in (None, False) or k in ("email", "date_options"):
                continue
            if k == "customer_name" and not plausible_name(v):
                continue  # "Yes" or "Haan Kar Do" is never a name, whatever the model says
            if k == "date" and base.date_options:
                continue  # "next Friday" is ambiguous: let the agent ask instead of taking the model's guess
            merged[k] = v
        merged["email"] = extract_email(text) or merged.get("email")
        return Slots.model_validate(merged)
