"""VAIU_EXTRACTOR picks how the app reads messages, and never silently falls back to something else."""
import builtins
from datetime import date

import pytest

from backend.agent.nlu import RuleExtractor
from backend.api import app as appmod

today = lambda: date(2026, 12, 14)  # noqa: E731


def test_unset_keeps_the_old_default(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert isinstance(appmod.pick_extractor("", today), RuleExtractor)
    monkeypatch.setenv("GROQ_API_KEY", "test-not-a-key")
    from backend.llm.groq_extractor import GroqExtractor
    assert isinstance(appmod.pick_extractor("", today), GroqExtractor)


def test_rules_ignores_a_groq_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-not-a-key")
    assert type(appmod.pick_extractor("rules", today)) is RuleExtractor


def test_unknown_choice_stops_the_start():
    with pytest.raises(ValueError, match="VAIU_EXTRACTOR must be one of"):
        appmod.pick_extractor("gpt5", today)


def test_groq_without_a_key_stops_the_start(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="needs GROQ_API_KEY"):
        appmod.pick_extractor("groq", today)


def test_hybrid_without_the_adapter_stops_the_start(monkeypatch, tmp_path):
    import finetune.qwen_lora as q
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path / "missing"))
    with pytest.raises(RuntimeError, match="needs the fine-tuned adapter"):
        appmod.pick_extractor("hybrid_nodatefill", today)


def test_hybrid_without_the_libraries_stops_the_start(monkeypatch, tmp_path):
    import finetune.qwen_lora as q
    (tmp_path / "adapter_model.safetensors").write_bytes(b"x")
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path))
    real = builtins.__import__

    def no_torch(name, *a, **k):
        if name in ("torch", "peft", "transformers"):
            raise ImportError(name)
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_torch)
    with pytest.raises(RuntimeError, match="requirements-model.txt"):
        appmod.pick_extractor("hybrid_nodatefill", today)


def test_hybrid_is_loaded_at_start_up(monkeypatch, tmp_path):
    import backend.llm.lora_extractor as lx
    import finetune.qwen_lora as q
    (tmp_path / "adapter_model.safetensors").write_bytes(b"x")
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path))
    import sys
    import types
    for name in ("torch", "peft", "transformers"):  # CI has none of them; this test is about start-up, not the model
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    loaded = []
    monkeypatch.setattr(lx, "_model", lambda: loaded.append(True))
    ex = appmod.pick_extractor("hybrid_nodatefill", today)
    assert isinstance(ex, lx.HybridExtractor) and ex.fill_date is False and loaded == [True]
