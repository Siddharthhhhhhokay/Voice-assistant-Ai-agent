"""Extractor backed by our LoRA-fine-tuned Qwen2.5-1.5B-Instruct (base + adapter via transformers + peft, local, free).

Same merge as GroqExtractor/OllamaExtractor: the model's value overrides the rule value, email comes from the rules,
failures fall back to the rules and are counted. The model answers {"intent", "slots"}; this converts it to the flat
shape the shared extract() expects (cancel = intent is cancel).
"""
import json
import re
from datetime import date

from backend.llm.groq_extractor import GroqExtractor

_MODEL = None  # loaded once per process (about 3 GB)


def _model():
    global _MODEL
    if _MODEL is None:
        from finetune.qwen_lora import ADAPTER, QwenModel
        _MODEL = QwenModel(ADAPTER)
    return _MODEL


class LoraExtractor(GroqExtractor):
    FATAL = ("OSError", "ModuleNotFoundError", "ImportError")  # adapter or libraries missing: abort, do not measure the rules

    def __init__(self, today=date.today, strict=False):
        super().__init__(today, client=object(), strict=strict)

    def _complete(self, system: str, user: str) -> str:
        m = re.search(r"last asked about: (.*?)\.?\s*$", system, re.S)
        asking = m.group(1).strip() if m else None
        raw = _model().generate(self.today().isoformat(), None if asking in (None, "nothing") else asking, user)
        from finetune.qwen_lora import parse
        d = parse(raw)
        if d is None:
            raise ValueError("not JSON")
        flat = dict(d.get("slots") or {})
        flat["cancel"] = d.get("intent") == "cancel"
        return json.dumps(flat)


class HybridExtractor(LoraExtractor):
    """LoRA model for intent (cancel), name, email-less text fields, cuisine, city, booking id; rules for date, time, party size.

    Merge rule (fixed, tested in tests/test_hybrid_merge.py and tests/test_postfix_2026_12_18.py):
      - city, cuisine: the rules value if the rules found one (a different model value is logged in stats["disagreements"],
        as for dates). Only when the rules found none is the model's value used, and only when the user's text supports it
        (the name, or another name of the city, is in the text; for a city also no other city and not negated). An
        unsupported value is dropped and counted in stats["ungrounded"]. "Delhi or Mumbai" and "not Mumbai" give the rules
        nothing on purpose, so the model cannot pick one either.
      - customer_name, booking_id: the LoRA value if it gives one, else the rules value. A name or id that is not in the
        user's text is dropped.
      - cancel: the rules value only (see cancel_intent). A model flag alone never starts a cancel.
      - email: the rules value (as in every other extractor).
      - date, time, party_size: the rules value if the rules found one, else the LoRA value, but only when the user's text
        supports it (see backend/llm/grounding.py); an unsupported value is dropped and counted in stats["ungrounded"].
      - if both found a date, a party size or a city and they differ, the rules value wins and the disagreement is recorded
        in stats["disagreements"].
    """
    FROM_MODEL = ("customer_name", "booking_id")
    FROM_RULES_FIRST = ("city", "cuisine")  # the rules win; the model fills them only when the text supports it
    FROM_RULES = ("date", "time", "party_size")

    def __init__(self, today=date.today, strict=False, fill_date=True):
        super().__init__(today, strict=strict)
        self.fill_date = fill_date  # False: a date only the model found is NOT used, so the agent asks the user
        self.stats["disagreements"] = []
        self.stats["model_only_dates_dropped"] = []

    def extract(self, text, asking=None):
        from backend.agent.nlu import MAX_TEXT, extract_email
        from backend.agent.nlu_who import plausible_name
        from backend.agent.schemas import Slots
        from backend.llm.grounding import grounded
        text = (text or "")[:MAX_TEXT]
        base = self.rules.extract(text, asking)
        llm = {}
        try:
            system = self_prompt(self.today().isoformat(), asking)
            llm = json.loads(self._complete(system, text))
            llm = Slots.model_validate({k: v for k, v in llm.items() if v is not None}).model_dump()
        except Exception as e:  # noqa: BLE001
            name = type(e).__name__
            if self.strict and name in self.FATAL:
                raise
            self.stats["fallback"][name] = self.stats["fallback"].get(name, 0) + 1
            return base
        self.stats["llm_used"] += 1
        merged, rules = base.model_dump(), base.model_dump()
        today = self.today()
        for k in self.FROM_MODEL:
            if llm.get(k) not in (None, False) and (k != "customer_name" or plausible_name(llm[k])):
                if k in ("customer_name", "booking_id") and not grounded(k, llm[k], text, today, asking):
                    self.note_dropped(k)  # a name or id the user never typed
                    continue
                merged[k] = llm[k]
        for k in self.FROM_RULES_FIRST:
            if llm.get(k) in (None, False):
                continue
            if rules.get(k) is not None:
                if llm[k] != rules[k]:  # "Bombay" is Mumbai, whatever the model says
                    self.stats["disagreements"].append({"field": k, "rules": rules[k], "lora": llm[k], "text": text})
            elif grounded(k, llm[k], text, today, asking):
                merged[k] = llm[k]
            else:
                self.note_dropped(k)  # the rules found none and the text does not support the model: ask instead
        # cancel is the rules' call (negated, hypothetical and question forms are not a cancel): a model flag alone never cancels
        for k in self.FROM_RULES:
            if rules.get(k) is None:
                if k == "date" and (not self.fill_date or base.date_options):
                    if llm.get("date") is not None:
                        self.stats["model_only_dates_dropped"].append({"lora": llm["date"], "text": text})
                    continue
                if llm.get(k) is not None and not grounded(k, llm[k], text, today, asking):
                    self.note_dropped(k)  # only the model found it and the user's words do not support it: ask instead
                    continue
                merged[k] = llm.get(k)
            elif k in ("date", "party_size") and llm.get(k) is not None and llm[k] != rules[k]:
                self.stats["disagreements"].append({"field": k, "rules": rules[k], "lora": llm[k], "text": text})
        merged["email"] = extract_email(text) or merged.get("email")
        return Slots.model_validate(merged)


def self_prompt(today, asking):
    from backend.llm.groq_extractor import PROMPT
    return PROMPT.format(today=today, asking=asking or "nothing")
