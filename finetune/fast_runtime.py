"""Fast local runtime for the fine-tuned Qwen2.5-1.5B (MLX, quantized). Same generate() as finetune.qwen_lora.QwenModel.

Install:   pip install mlx-lm            (Apple Silicon only; brings in mlx, numpy, transformers)
Build the model files once (merges the LoRA into the base, then quantizes; ~1 min, needs torch+peft, which the project venv has):
    python -m finetune.fast_runtime build            # 8-bit  -> finetune/adapter/vaiu-qwen2.5-1.5b-mlx-q8   (1.6 GB)
    python -m finetune.fast_runtime build --bits 6   # 6-bit  -> ...-mlx-q6
    python -m finetune.fast_runtime build --bits 4   # 4-bit  -> ...-mlx-q4  (smaller, but it changes many answers; see the report)
Use:
    from finetune.fast_runtime import FastModel
    m = FastModel()            # or FastModel("path/to/model_dir"); env VAIU_FAST_MODEL also works
    raw = m.generate("2026-12-14", None, "table for 4 tomorrow 8pm in pune")
"""
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DIR = os.path.join(HERE, "adapter", "vaiu-qwen2.5-1.5b-mlx-q8")


class FastModel:
    def __init__(self, path=None):
        from mlx_lm import load
        self.path = path or os.environ.get("VAIU_FAST_MODEL") or DEFAULT_DIR
        if not os.path.isdir(self.path):
            raise FileNotFoundError(f"{self.path} not found; build it with: python -m finetune.fast_runtime build")
        self.model, self.tok = load(self.path)
        self._lock = threading.Lock()  # one generation at a time (the web app calls this from several threads)
        self.generate("2000-01-01", None, "hello", max_new_tokens=4)  # warm up the Metal kernels

    def generate(self, today, asking, text, max_new_tokens=160):
        from mlx_lm import stream_generate
        from finetune.qwen_lora import prompt_msgs
        prompt = self.tok.apply_chat_template(prompt_msgs(today, asking, text), tokenize=False, add_generation_prompt=True)
        ids = self.tok.encode(prompt, add_special_tokens=False)  # the template already contains every special token
        parts = []
        with self._lock:
            # default sampler is greedy (argmax); stream_generate stops at <|im_end|>, which is not included in the text
            for r in stream_generate(self.model, self.tok, ids, max_tokens=max_new_tokens):
                parts.append(r.text)
        return "".join(parts)


def build(out_dir=None, bits=8, group_size=64):
    """Merge the PEFT adapter into the fp16 base, then quantize to MLX format."""
    import torch
    from mlx_lm import convert
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from finetune.qwen_lora import ADAPTER, BASE
    out_dir = out_dir or os.path.join(HERE, "adapter", f"vaiu-qwen2.5-1.5b-mlx-q{bits}")
    with tempfile.TemporaryDirectory() as tmp:
        m = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float16)
        m = PeftModel.from_pretrained(m, ADAPTER).merge_and_unload()
        m.save_pretrained(tmp, safe_serialization=True)
        AutoTokenizer.from_pretrained(BASE).save_pretrained(tmp)
        convert(tmp, mlx_path=out_dir, quantize=True, q_bits=bits, q_group_size=group_size, dtype="float16")
    print("built", out_dir)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("cmd")
        ap.add_argument("--bits", type=int, default=8)
        ap.add_argument("--group-size", type=int, default=64)
        ap.add_argument("--out")
        a = ap.parse_args()
        sys.path.insert(0, os.path.dirname(HERE))
        build(a.out, a.bits, a.group_size)
    else:
        print(__doc__)
