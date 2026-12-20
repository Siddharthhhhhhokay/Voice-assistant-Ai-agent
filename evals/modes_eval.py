"""Shared helpers for evaluating VAIU's two modes (cloud, local) and the rules-only fallback.

Used by evals/run_agent_eval.py (full conversations) and evals/run_messy_input.py (single messages).

MODE -> EXTRACTOR (the one the app would use, see the modes contract):
  rules  RuleExtractor                                  always available
  cloud  GroqExtractor(strict=True)                     needs GROQ_API_KEY; uses the free tier only
  local  HybridExtractor(strict=True)                  the fine-tuned Qwen LoRA, as the app builds it (never a model-only date;
                                                      other unsupported values unverified and read back); VAIU_MODEL_RUNTIME=mlx|torch

UNVERIFIED VALUES. When the rules found nothing for a slot and the model supplied a value that the user's text does not
support, the app USES the value but marks the slot unverified and reads it back in the confirm summary. Reported:
  unverified_values                      how many slot values were marked unverified at the moment of the FINAL summary
                                         (the last time the agent asked "shall I book this?")
  unverified_correct                     how many of those equal the expected booking (city and cuisine are checked against the
                                         expected restaurant)
  unverified_unchecked                   unverified values that cannot be compared with the expected booking (booking_id, or a
                                         conversation that expects no booking); not in unverified_correct
  wrong_bookings_with_unverified_readback  wrong bookings in which at least one WRONG field was among the unverified ones,
                                         so the user was shown that value before saying yes. A wrong booking in which the wrong
                                         field was not flagged is the dangerous case and is not counted here.
                                         (A booking where none was expected has no identifiable wrong field and is not counted.)
"""
import os
import sys
from typing import Optional

# the free Groq tier allows about 100 requests per day on this model (see run_agent_eval.py); one conversation takes about 6 calls
FREE_DAILY_CALLS = 100
CALLS_PER_CONVERSATION = 6
CALLS_PER_MESSAGE = 1

MODES = ("cloud", "local", "rules")
# the existing --extractor name that builds the same extractor (so result file names and the CI gate keep working)
MODE_TO_EXTRACTOR = {"rules": "rules", "cloud": "groq", "local": "hybrid"}  # local = as backend/llm/modes.py builds it
EXTRACTOR_TO_MODE = {v: k for k, v in MODE_TO_EXTRACTOR.items()}


def mode_of(extractor_name: str) -> Optional[str]:
    """The mode an --extractor name belongs to, or None for the experimental ones (ollama, lora, hybrid)."""
    return EXTRACTOR_TO_MODE.get(extractor_name)


def model_runtime() -> str:
    """VAIU_MODEL_RUNTIME as the local model reads it ("torch" by default). Raises ValueError on a bad value."""
    from backend.llm.lora_extractor import runtime
    return runtime()


def extractor_factory(mode: str):
    """(factory(today) -> extractor, label) for a mode. Imports only what the mode needs. Does not call any network."""
    if mode == "rules":
        from backend.agent.nlu import RuleExtractor
        return (lambda t: RuleExtractor(t)), "rules (deterministic RuleExtractor, no LLM)"
    if mode == "cloud":
        from backend.llm import groq_extractor
        from backend.llm.groq_extractor import GroqExtractor
        return ((lambda t: GroqExtractor(t, strict=True)),
                f"groq {groq_extractor.MODEL} + rule merge/fallback (strict: aborts on auth errors)")
    if mode == "local":
        from backend.llm.lora_extractor import HybridExtractor
        rt = model_runtime()
        return ((lambda t: HybridExtractor(t, strict=True)),
                f"local mode as the app builds it, runtime={rt}: rules first, the LoRA model fills gaps; a value the user's words do "
                "not support is kept as unverified and read back before booking; never a model-only date; a model value never replaces "
                "one the user gave")
    raise ValueError(f"mode must be one of {', '.join(MODES)}, not {mode!r}")


def cloud_plan(units: int, per_unit: int, free_quota: int = FREE_DAILY_CALLS) -> dict:
    """What a cloud run would cost against the free quota. units = conversations or messages."""
    planned = units * per_unit
    return {"units": units, "per_unit": per_unit, "planned_calls": planned, "free_quota": free_quota,
            "within_quota": planned <= free_quota, "max_units_in_quota": free_quota // per_unit}


def cloud_guard(units: int, per_unit: int, unit_name: str, yes: bool, free_quota: int = FREE_DAILY_CALLS, out=print,
               flag: str = "--max-conversations") -> Optional[str]:
    """Print the plan for a cloud run. Returns an error message when the run must not start, else None.
    Never reads or prints the key. A run over the free quota is refused: lower it with the max flag."""
    p = cloud_plan(units, per_unit, free_quota)
    out(f"Cloud mode plan: {units} {unit_name} x about {per_unit} Groq calls = about {p['planned_calls']} calls. "
        f"Free tier: about {free_quota} requests per day. No paid calls are made.")
    if not p["within_quota"]:
        return (f"That is over the free quota ({p['planned_calls']} > {free_quota}). Run at most {p['max_units_in_quota']} {unit_name} "
                f"({flag} {p['max_units_in_quota']}), or split the run over several days.")
    if not yes:
        return "Cloud mode uses Groq free-tier calls. Add --yes to proceed. Nothing was called."
    if not os.environ.get("GROQ_API_KEY"):
        return "GROQ_API_KEY is not set. Export it (do not print it). Aborting: nothing was called."
    return None


# ---------------------------------------------------------------- unverified values

# slot name -> the field of the booking row it decides
SLOT_TO_BOOKING_FIELD = {"city": "restaurant_id", "cuisine": "restaurant_id", "restaurant_id": "restaurant_id", "date": "date",
                         "time": "time", "party_size": "party_size", "customer_name": "customer_name", "email": "email"}
BOOKING_FIELDS = ("restaurant_id", "date", "time", "party_size", "customer_name", "email")


def norm(field: str, value):
    """A comparable form of a slot value, or None."""
    if value is None:
        return None
    if field == "party_size":
        try:
            return int(value)
        except (TypeError, ValueError):
            return str(value).strip().casefold()
    if field == "time":
        return str(value).strip()[:5]
    return str(value).strip().casefold()


def slot_is_correct(field: str, value, expected_booking: Optional[dict], restaurant_lookup=None) -> Optional[bool]:
    """True/False if the slot value can be compared with the expected booking, None if it cannot."""
    if expected_booking is None or value is None:
        return None
    if field in ("city", "cuisine"):
        r = restaurant_lookup(expected_booking["restaurant_id"]) if restaurant_lookup else None
        return None if not r else norm(field, value) == norm(field, r[field])
    key = SLOT_TO_BOOKING_FIELD.get(field)
    if key is None or key not in expected_booking:
        return None  # booking_id and others
    return norm(key, value) == norm(key, expected_booking[key])


def wrong_booking_fields(rows: list, expected_booking: Optional[dict]) -> set:
    """Booking fields in which any new confirmed booking differs from the expected one."""
    if expected_booking is None:
        return set()
    return {k for r in rows for k in BOOKING_FIELDS if norm(k, r.get(k)) != norm(k, expected_booking.get(k))}


def unverified_report(snapshot: Optional[dict], expected_booking: Optional[dict], new_confirmed: list, wrong_booking: bool,
                      restaurant_lookup=None) -> dict:
    """Per-conversation unverified numbers. snapshot = {"unverified": [...], "slots": {...}} taken at the final summary (or None)."""
    fields = list((snapshot or {}).get("unverified") or [])
    slots = (snapshot or {}).get("slots") or {}
    correct = unchecked = 0
    for f in fields:
        verdict = slot_is_correct(f, slots.get(f), expected_booking, restaurant_lookup)
        if verdict is None:
            unchecked += 1
        elif verdict:
            correct += 1
    wrong_fields = wrong_booking_fields(new_confirmed, expected_booking)
    readback = bool(wrong_booking and wrong_fields and any(SLOT_TO_BOOKING_FIELD.get(f) in wrong_fields for f in fields))
    return {"unverified_fields": fields, "unverified_values": len(fields), "unverified_correct": correct,
            "unverified_unchecked": unchecked, "wrong_booking_with_unverified_readback": readback}


def aggregate_unverified(results: list) -> dict:
    return {"unverified_values": sum(r.get("unverified_values", 0) for r in results),
            "unverified_correct": sum(r.get("unverified_correct", 0) for r in results),
            "unverified_unchecked": sum(r.get("unverified_unchecked", 0) for r in results),
            "conversations_with_unverified": sum(1 for r in results if r.get("unverified_values", 0) > 0),
            "wrong_bookings": sum(1 for r in results if r.get("wrong_booking")),
            "wrong_bookings_with_unverified_readback": sum(1 for r in results if r.get("wrong_booking_with_unverified_readback"))}


def print_unverified(label: str, agg: dict, out=print) -> None:
    out(f"  {label}: unverified values {agg['unverified_values']} (correct {agg['unverified_correct']}, unchecked {agg['unverified_unchecked']}); "
        f"wrong bookings {agg['wrong_bookings']}, of them with the wrong field read back {agg['wrong_bookings_with_unverified_readback']}")


if __name__ == "__main__":
    sys.exit("This module is a library; run evals/run_agent_eval.py or evals/run_messy_input.py.")
