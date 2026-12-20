"""Groq-backed slot extractor (free tier). Falls back to the rule extractor on any failure.

The rules read each message first and the model fills the gaps; both are combined by backend/llm/merge.py.
A rate-limit or quota error is never retried outside strict (eval) mode: that turn is read by the rules, so a live app stays in the free limit.

The API key is read from the GROQ_API_KEY environment variable. It is never logged.
Only the model's JSON output is parsed; each value is checked by merge() before it is used.
"""
import json
import os
import re
from datetime import date
from typing import Optional

from backend.agent.nlu import MAX_TEXT, RuleExtractor
from backend.agent.schemas import Slots
from backend.llm.merge import merge

# llama-3.3-70b-versatile is no longer offered on Groq (checked 2026-12-14). Free-tier model, override with GROQ_MODEL.
MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")

PROMPT = """You extract restaurant-booking details from one user message. The user may write English, Hindi
(Devanagari) or Hindi written in Roman letters. Today's date is {today}.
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
        self.fill_date = False  # a date only the model found is never used; the agent asks (user decision 2026-12-21)
        self.strict = strict  # evals set this: abort on auth errors instead of silently using the rules
        self.stats = {"llm_used": 0, "fallback": {}}  # fallback reasons are error type names only

    def _get_client(self):
        if self._client is None:
            from groq import Groq

            # no hidden SDK retries: a 429 is not sent again, so a live app stays inside the free limit (this turn uses the rules)
            self._client = Groq(api_key=os.environ["GROQ_API_KEY"], max_retries=0, timeout=15)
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
        """The rules read the message first; the model fills what they could not. The merge is backend/llm/merge.py: the rules
        win, a model value the user's words do not support is used but marked in Slots.unverified (the agent reads it back)."""
        text = (text or "")[:MAX_TEXT]
        base = self.rules.extract(text, asking)
        try:
            system = PROMPT.format(today=self.today().isoformat(), asking=asking or "nothing")
            raw = re.sub(r"```(?:json)?", "", self._complete(system, text)).strip()
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except Exception as e:  # any failure: use the rules, never crash a turn (but count it)
            name = type(e).__name__
            if self.strict and name in self.FATAL:
                raise
            self.stats["fallback"][name] = self.stats["fallback"].get(name, 0) + 1
            return base
        self.stats["llm_used"] += 1
        return merge(base, data, text, self.today(), asking, self.stats, fill_date=self.fill_date)
