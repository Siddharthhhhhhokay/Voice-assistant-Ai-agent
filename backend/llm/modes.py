"""How the app reads messages: the mode.

VAIU_MODE = cloud | local | rules   (default: cloud)
  cloud  the rules first, Groq (free tier) fills the gaps. Needs GROQ_API_KEY and the groq library.
  local  the rules first, the fine-tuned Qwen2.5-1.5B LoRA fills the gaps (MLX 8-bit when VAIU_MODEL_RUNTIME=mlx, else PyTorch).
         Needs the model files and the libraries in requirements-model.txt.
  rules  the rules only. Always available, and the fallback for the other two.

The old VAIU_EXTRACTOR still works when VAIU_MODE is not set: rules -> rules, groq -> cloud, hybrid_nodatefill -> local.
An explicit VAIU_MODE wins over VAIU_EXTRACTOR.

A mode that cannot start (no key, missing files or libraries, an import error, a model that will not load) never stops the app:
one line is logged (no secrets, no paths) and the rules are used, which is what GET /api/health then shows. With nothing set at
all the default is cloud, and without GROQ_API_KEY that is the rules, as it always was.
"""
import logging
import os

from backend.agent.nlu import RuleExtractor

log = logging.getLogger("vaiu")

MODES = ("cloud", "local", "rules")
LEGACY = {"rules": "rules", "groq": "cloud", "hybrid_nodatefill": "local"}


def info(requested: str, active: str, reason=None) -> dict:
    """ModeInfo: what was asked for, what is running, and why they differ (a short phrase, never a key or a path)."""
    return {"requested": requested, "active": active, "fallback_reason": reason}


def requested_mode(mode_env: str, extractor_env: str):
    """(mode, explicit, problem): the mode asked for, whether anything was set, and what is wrong with the setting, if anything."""
    mode, legacy = (mode_env or "").strip().lower(), (extractor_env or "").strip().lower()
    if mode:
        if mode not in MODES:
            return "rules", True, f"VAIU_MODE must be one of {', '.join(MODES)}"
        return mode, True, None
    if legacy:
        if legacy not in LEGACY:
            return "rules", True, f"VAIU_EXTRACTOR must be one of {', '.join(LEGACY)} (or use VAIU_MODE)"
        return LEGACY[legacy], True, None
    return "cloud", False, None


def _cloud(today):
    if not os.environ.get("GROQ_API_KEY"):
        raise _Cannot("GROQ_API_KEY is not set")
    try:
        import groq  # noqa: F401
    except ImportError as e:
        raise _Cannot("the groq library is not installed") from e
    from backend.llm.groq_extractor import GroqExtractor
    return GroqExtractor(today)


def _local(today):
    from backend.llm.lora_extractor import runtime
    try:
        rt = runtime()
    except ValueError as e:
        raise _Cannot("VAIU_MODEL_RUNTIME must be torch or mlx") from e
    if rt == "mlx":
        from finetune.fast_runtime import DEFAULT_DIR
        try:
            import mlx_lm  # noqa: F401
        except ImportError as e:
            raise _Cannot("mlx-lm is not installed") from e
        if not os.path.isdir(os.environ.get("VAIU_FAST_MODEL") or DEFAULT_DIR):
            raise _Cannot("the 8-bit MLX model is not built")
    else:
        from finetune.qwen_lora import ADAPTER
        if not os.path.isfile(os.path.join(ADAPTER, "adapter_model.safetensors")):
            raise _Cannot("the fine-tuned adapter is not installed")
        try:
            import peft, torch, transformers  # noqa: F401,E401
        except ImportError as e:
            raise _Cannot("the model libraries are not installed (requirements-model.txt)") from e
    from backend.llm.lora_extractor import HybridExtractor, _model
    ex = HybridExtractor(today)
    try:
        _model()  # load the 3 GB model now, not on the first customer's message
    except Exception as e:  # noqa: BLE001
        raise _Cannot(f"the model failed to load ({type(e).__name__})") from e
    return ex


class _Cannot(Exception):
    """The chosen mode cannot start; the message is safe to log and to show (no key, no path)."""


def pick(mode_env: str, extractor_env: str, today):
    """(extractor, ModeInfo). Never raises for a mode that cannot start: the rules are used and the reason is in ModeInfo."""
    mode, explicit, problem = requested_mode(mode_env, extractor_env)
    if problem:
        log.warning("mode: %s; using the rules", problem)
        return RuleExtractor(today), info("rules", "rules", problem)
    if mode == "rules":
        log.info("mode: rules")
        return RuleExtractor(today), info("rules", "rules")
    try:
        ex = _cloud(today) if mode == "cloud" else _local(today)
    except _Cannot as e:
        reason = str(e)
    except Exception as e:  # noqa: BLE001  (an import error or anything else while starting)
        reason = f"it could not start ({type(e).__name__})"
    else:
        log.info("mode: %s", mode)
        return ex, info(mode, mode)
    (log.warning if explicit else log.info)("mode: %s cannot start (%s); using the rules", mode, reason)
    return RuleExtractor(today), info(mode, "rules", reason)


def describe(extractor) -> dict:
    """ModeInfo for an extractor that was handed to create_app directly (tests, scripts)."""
    from backend.llm.groq_extractor import GroqExtractor
    from backend.llm.lora_extractor import LoraExtractor
    if isinstance(extractor, LoraExtractor):
        return info("local", "local")
    if isinstance(extractor, GroqExtractor):
        return info("cloud", "cloud")
    return info("rules", "rules")
