"""VAIU_MODE (and the old VAIU_EXTRACTOR) pick how the app reads messages. A mode that cannot start never stops the app:
it logs one line and uses the rules (changed 2026-12-21; before, a bad choice raised at start-up)."""
import builtins
import logging
import sys
import types
from datetime import date

import pytest

from backend.agent.nlu import RuleExtractor
from backend.llm import modes

today = lambda: date(2026, 12, 14)  # noqa: E731


@pytest.fixture(autouse=True)
def fake_groq_library(monkeypatch):
    """CI may not have the groq library; the start-up check only needs it to import."""
    monkeypatch.setitem(sys.modules, "groq", sys.modules.get("groq") or types.ModuleType("groq"))


def test_unset_defaults_to_cloud_which_without_a_key_is_the_rules(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    ex, info = modes.pick("", "", today)
    assert type(ex) is RuleExtractor  # today's default with no key
    assert info == {"requested": "cloud", "active": "rules", "fallback_reason": "GROQ_API_KEY is not set"}
    monkeypatch.setenv("GROQ_API_KEY", "test-not-a-key")
    from backend.llm.groq_extractor import GroqExtractor
    ex, info = modes.pick("", "", today)
    assert isinstance(ex, GroqExtractor) and info == {"requested": "cloud", "active": "cloud", "fallback_reason": None}


def test_rules_ignores_a_groq_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-not-a-key")
    ex, info = modes.pick("rules", "", today)
    assert type(ex) is RuleExtractor and info == {"requested": "rules", "active": "rules", "fallback_reason": None}


def test_the_old_extractor_names_still_work(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-not-a-key")
    from backend.llm.groq_extractor import GroqExtractor
    assert type(modes.pick("", "rules", today)[0]) is RuleExtractor
    assert isinstance(modes.pick("", "groq", today)[0], GroqExtractor)
    assert modes.pick("", "groq", today)[1]["requested"] == "cloud"
    monkeypatch.setattr(modes, "_local", lambda t: "local-extractor")
    ex, info = modes.pick("", "hybrid_nodatefill", today)
    assert ex == "local-extractor" and info == {"requested": "local", "active": "local", "fallback_reason": None}


def test_an_explicit_mode_wins_over_the_old_extractor_name(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-not-a-key")
    ex, info = modes.pick("rules", "groq", today)
    assert type(ex) is RuleExtractor and info["requested"] == "rules"
    from backend.llm.groq_extractor import GroqExtractor
    assert isinstance(modes.pick("cloud", "rules", today)[0], GroqExtractor)


@pytest.mark.parametrize("mode,legacy", [("gpt5", ""), ("", "gpt5")])
def test_an_unknown_setting_falls_back_to_the_rules_and_says_so(mode, legacy, caplog):
    with caplog.at_level(logging.INFO, logger="vaiu"):
        ex, info = modes.pick(mode, legacy, today)
    assert type(ex) is RuleExtractor and info["active"] == "rules" and "must be one of" in info["fallback_reason"]
    assert len([r for r in caplog.records if r.name == "vaiu"]) == 1


def test_cloud_without_a_key_logs_one_line_without_the_key_and_falls_back(monkeypatch, caplog):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with caplog.at_level(logging.INFO, logger="vaiu"):
        ex, info = modes.pick("cloud", "", today)
    assert type(ex) is RuleExtractor and info == {"requested": "cloud", "active": "rules", "fallback_reason": "GROQ_API_KEY is not set"}
    lines = [r for r in caplog.records if r.name == "vaiu"]
    assert len(lines) == 1 and lines[0].levelno == logging.WARNING  # explicit choice: a warning
    assert "cannot start" in lines[0].getMessage()


def test_the_key_never_reaches_the_log_or_the_mode_info(monkeypatch, caplog):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_value_123")
    monkeypatch.setitem(sys.modules, "groq", None)  # "import groq" fails
    with caplog.at_level(logging.DEBUG, logger="vaiu"):
        ex, info = modes.pick("cloud", "", today)
    assert type(ex) is RuleExtractor and "groq library" in info["fallback_reason"]
    assert "gsk_secret_value_123" not in caplog.text and "gsk_secret_value_123" not in str(info)


def test_local_without_the_adapter_falls_back(monkeypatch, tmp_path):
    import finetune.qwen_lora as q
    monkeypatch.delenv("VAIU_MODEL_RUNTIME", raising=False)
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path / "missing"))
    ex, info = modes.pick("local", "", today)
    assert type(ex) is RuleExtractor
    assert info == {"requested": "local", "active": "rules", "fallback_reason": "the fine-tuned adapter is not installed"}
    assert str(tmp_path) not in str(info)  # no paths


def test_local_without_the_libraries_falls_back(monkeypatch, tmp_path):
    import finetune.qwen_lora as q
    monkeypatch.delenv("VAIU_MODEL_RUNTIME", raising=False)
    (tmp_path / "adapter_model.safetensors").write_bytes(b"x")
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path))
    real = builtins.__import__

    def no_torch(name, *a, **k):
        if name in ("torch", "peft", "transformers"):
            raise ImportError(name)
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_torch)
    ex, info = modes.pick("local", "", today)
    assert type(ex) is RuleExtractor and "requirements-model.txt" in info["fallback_reason"]


def test_local_mlx_without_the_built_model_falls_back(monkeypatch, tmp_path):
    monkeypatch.setenv("VAIU_MODEL_RUNTIME", "mlx")
    monkeypatch.setenv("VAIU_FAST_MODEL", str(tmp_path / "nothing"))
    monkeypatch.setitem(sys.modules, "mlx_lm", types.ModuleType("mlx_lm"))
    ex, info = modes.pick("local", "", today)
    assert type(ex) is RuleExtractor and info["fallback_reason"] == "the 8-bit MLX model is not built"
    monkeypatch.setitem(sys.modules, "mlx_lm", None)
    assert modes.pick("local", "", today)[1]["fallback_reason"] == "mlx-lm is not installed"


def test_a_bad_runtime_name_falls_back_too(monkeypatch):
    monkeypatch.setenv("VAIU_MODEL_RUNTIME", "tpu")
    ex, info = modes.pick("local", "", today)
    assert type(ex) is RuleExtractor and "VAIU_MODEL_RUNTIME" in info["fallback_reason"]


def test_local_is_loaded_at_start_up(monkeypatch, tmp_path):
    import backend.llm.lora_extractor as lx
    import finetune.qwen_lora as q
    monkeypatch.delenv("VAIU_MODEL_RUNTIME", raising=False)
    (tmp_path / "adapter_model.safetensors").write_bytes(b"x")
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path))
    for name in ("torch", "peft", "transformers"):  # CI has none of them; this test is about start-up, not the model
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))
    loaded = []
    monkeypatch.setattr(lx, "_model", lambda: loaded.append(True))
    ex, info = modes.pick("local", "", today)
    assert isinstance(ex, lx.HybridExtractor) and loaded == [True]
    assert info == {"requested": "local", "active": "local", "fallback_reason": None}


def test_a_model_that_will_not_load_falls_back(monkeypatch, tmp_path):
    import backend.llm.lora_extractor as lx
    import finetune.qwen_lora as q
    monkeypatch.delenv("VAIU_MODEL_RUNTIME", raising=False)
    (tmp_path / "adapter_model.safetensors").write_bytes(b"x")
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path))
    for name in ("torch", "peft", "transformers"):
        monkeypatch.setitem(sys.modules, name, sys.modules.get(name) or types.ModuleType(name))

    def boom():
        raise OSError(f"cannot read {tmp_path}")
    monkeypatch.setattr(lx, "_model", boom)
    ex, info = modes.pick("local", "", today)
    assert type(ex) is RuleExtractor and info["fallback_reason"] == "the model failed to load (OSError)"
    assert str(tmp_path) not in str(info)


def test_an_unexpected_error_while_starting_still_falls_back(monkeypatch):
    def boom(t):
        raise ZeroDivisionError("x")
    monkeypatch.setattr(modes, "_cloud", boom)
    ex, info = modes.pick("cloud", "", today)
    assert type(ex) is RuleExtractor and info["fallback_reason"] == "it could not start (ZeroDivisionError)"
