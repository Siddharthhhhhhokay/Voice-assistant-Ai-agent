"""The one merge of what the rules read and what a language model read (Groq in cloud mode, the fine-tuned Qwen in local mode).

merge(rules, model, text, today, asking) -> Slots

For every slot (city, cuisine, date, time, party_size, customer_name, booking_id):
  * the rules found a value: the rules win. If the model says something else, the disagreement is logged in stats["disagreements"].
  * the rules found nothing and the model has a value:
      - the user's own words support it (backend/llm/grounding.py): used, as verified;
      - they do not: USED anyway, and the field name goes into Slots.unverified. The agent then reads it back to the user in
        the summary, before anything can be booked (backend/agent/graph.py).
Exceptions, which never change:
  * email and cancel come from the rules only (a model flag alone never cancels, a model never supplies an address);
  * a booking id must still be bk_ and 12 hex digits, or it is dropped;
  * a model value that is not a valid value for the slot (a date that is not a date, a head count of 500, "Yes" as a name,
    a time like "8pm") is dropped: the agent asks instead;
  * an ambiguous date the rules could not settle ("next Friday": Slots.date_options) is not settled by the model either:
    the agent asks which one.
"""
import re
from datetime import date as _date
from typing import Callable, Optional, Union

from backend.agent.nlu_who import plausible_name
from backend.agent.schemas import TIME_RE, Slots
from backend.llm.grounding import _PLACEHOLDER_NAMES, grounded

FIELDS = ("city", "cuisine", "date", "time", "party_size", "customer_name", "booking_id")
_BOOKING_ID = re.compile(r"bk_[0-9a-f]{12}")


def _clean(field: str, value):
    """The model's value as the slot would hold it, or None when it is not a valid value for that slot."""
    if value is None or value is False or isinstance(value, bool):
        return None
    if field == "party_size":
        try:
            return Slots.model_validate({"party_size": value}).party_size
        except Exception:  # noqa: BLE001  (out of 1..20, not a number)
            return None
    if not isinstance(value, str):
        return None
    v = value.strip()
    if not v or len(v) > 80:
        return None
    if field in ("city", "cuisine"):
        return v.lower()
    if field == "date":
        try:
            return _date.fromisoformat(v).isoformat() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else None
        except ValueError:
            return None
    if field == "time":
        return v if TIME_RE.match(v) else None
    if field == "customer_name":
        return v if v.lower() not in _PLACEHOLDER_NAMES and plausible_name(v) else None
    if field == "booking_id":
        v = v.lower()
        return v if _BOOKING_ID.fullmatch(v) else None
    return None


def merge(rules: Slots, model: dict, text: str, today: Union[_date, Callable[[], _date]], asking: Optional[str],
          stats: Optional[dict] = None, fill_date: bool = False) -> Slots:
    """`stats` (the extractor's counters) gets "disagreements" (rules and model both have a value and differ),
    "unverified" ({field: how many times a model value was used without the text supporting it}) and, when the model's date
    is not used, "model_only_dates_dropped". A date only the model found is never used either (user decision 2026-12-21: invented
    dates for "sometime next week" caused every local-mode wrong booking); the agent asks for the date. `fill_date=True` is kept
    only for comparison runs."""
    stats = stats if stats is not None else {}
    today = today() if callable(today) else today
    out = rules.model_dump()
    unverified = []
    for field in FIELDS:
        value = _clean(field, (model or {}).get(field))
        if value is None:
            continue
        found = out.get(field)
        if found is not None:  # the rules found it: they win
            if found != value:
                stats.setdefault("disagreements", []).append({"field": field, "rules": found, "model": value, "text": text})
            continue
        if field == "date" and (not fill_date or rules.date_options):
            stats.setdefault("model_only_dates_dropped", []).append({"model": value, "text": text})
            continue  # the agent asks which day, or (fill_date=False) always asks
        out[field] = value
        if not grounded(field, value, text, today, asking):
            unverified.append(field)
            counts = stats.setdefault("unverified", {})
            counts[field] = counts.get(field, 0) + 1
    out["unverified"] = unverified
    return Slots.model_validate(out)
