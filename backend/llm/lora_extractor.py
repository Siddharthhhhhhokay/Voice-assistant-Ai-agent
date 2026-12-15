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
