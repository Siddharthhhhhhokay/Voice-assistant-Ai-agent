"""Extractor backed by our LoRA-fine-tuned Qwen2.5-1.5B-Instruct (base + adapter via transformers + peft, local, free).

Same merge as GroqExtractor/OllamaExtractor (backend/llm/merge.py): the rules win, the model fills gaps, a model value the
text does not support is marked unverified, email and cancel come from the rules, failures fall back to the rules and are
counted. The model answers {"intent", "slots"}; this converts it to the flat shape the shared extract() expects (cancel =
intent is cancel).
"""
import json
import os
import re
from datetime import date

from backend.llm.groq_extractor import GroqExtractor

_MODEL = None  # loaded once per process (about 3 GB)


RUNTIMES = ("torch", "mlx")


def runtime() -> str:
    """VAIU_MODEL_RUNTIME: "torch" (default: PyTorch with the LoRA merged in) or "mlx" (Apple Silicon: the same merged model,
    8-bit, about twice as fast; built with `python -m finetune.fast_runtime build`). On the synthetic test set the two give the
    same slots on 100 of 100 inputs; two intent labels differ, and the hybrid takes no intent from the model."""
    r = (os.environ.get("VAIU_MODEL_RUNTIME") or "torch").strip().lower()
    if r not in RUNTIMES:
        raise ValueError(f"VAIU_MODEL_RUNTIME must be one of {', '.join(RUNTIMES)}, not {r!r}")
    return r


def _model():
    global _MODEL
    if _MODEL is None:
        if runtime() == "mlx":
            from finetune.fast_runtime import FastModel
            _MODEL = FastModel()
        else:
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
    """The local mode's reader: the rules first, the fine-tuned model fills the gaps, through the same merge as Groq
    (backend/llm/merge.py, rule in that file's docstring; tested in tests/test_hybrid_merge.py and tests/test_merge.py).

    The only addition here is the shortcut: when the message cannot give the merge anything (model_cannot_add), the model is not
    called and the rules' answer is returned at once. A date only the model found is never used (the default, fill_date=False);
    fill_date=True exists only for comparison runs."""

    def __init__(self, today=date.today, strict=False, fill_date=False):
        super().__init__(today, strict=strict)
        self.fill_date = fill_date
        self.stats["disagreements"] = []
        self.stats["model_only_dates_dropped"] = []

    def extract(self, text, asking=None):
        from backend.agent.nlu import MAX_TEXT
        text = (text or "")[:MAX_TEXT]
        base = self.rules.extract(text, asking)
        if model_cannot_add(text, asking, base):
            self.stats["skipped"] = self.stats.get("skipped", 0) + 1
            return base  # a plain yes or no, an email alone, a bare answer the rules already read: nothing to ask the model
        return super().extract(text, asking)


_BARE = re.compile(r"^\s*(\d{1,2}([:.]\d{2})?|\d{1,2}\s*(am|pm|baje|बजे|log|logon|लोग|people|guests|persons))\s*[.!।]?\s*$", re.I)
_EMAIL_FILLER = {"my", "email", "e-mail", "mail", "id", "is", "it", "its", "it's", "the", "address", "mera", "meri", "hai", "ye",
                 "yeh", "मेरा", "मेरी", "ईमेल", "है", "यह", "ok", "okay", "sure", "here", "and", "please"}


def model_cannot_add(text: str, asking, base) -> bool:
    """True only when the model has nothing worth adding, so calling it would only cost time (and could only add values the user
    never said, which the merge would then have to mark unverified). The merge takes from the model only what the rules did
    not read: a name, a booking id, a city, a cuisine, a date, a time or a party size. Email never.
      * a plain yes or no ("yes", "haan", "हाँ", "no thanks"): no name, number or place is in it;
      * an email address alone, with filler ("my email is ..."): grounding ignores the address, so nothing is supported;
      * a bare answer to the question just asked ("6", "8 pm", "6 log") that the rules already read.
    (Before the unverified read-back existed this was measured on the 102 conversations: the same replies and bookings with and
    without the shortcut. That check has not been repeated with the new merge.)"""
    from backend.agent.confirm import classify
    from backend.agent.nlu_who import split_email
    if not text.strip():
        return True
    if classify(text) == "yes" or (classify(text) == "no" and len(text.split()) <= 3 and not re.search(r"\d", text)):
        return True
    rest, email = split_email(text)
    if email and all(w in _EMAIL_FILLER for w in re.findall(r"[^\s,.:;!?।]+", rest.lower())):
        return True
    if asking in ("time", "party_size") and getattr(base, asking) is not None and _BARE.match(text):
        return True
    return False


def self_prompt(today, asking):
    from backend.llm.groq_extractor import PROMPT
    return PROMPT.format(today=today, asking=asking or "nothing")
