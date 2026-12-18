"""Shared loader and prompt for the Qwen2.5-1.5B-Instruct models (base, or base + our LoRA adapter).
The prompt is the same text as in finetune/train_lora.ipynb. Greedy decoding."""
import json
import os
import threading

SYSTEM = ("Extract the intent and booking slots from one user message. The user writes English, Hindi (Devanagari) or Hinglish. "
 "Return ONLY JSON: {\"intent\": one of book|check_availability|answer_slot|change_detail|confirm_yes|confirm_no|cancel|other, "
 "\"slots\": {city, cuisine, date (YYYY-MM-DD), time (HH:MM 24h), party_size (int), customer_name, email, booking_id}} with only the slots the message states. "
 "Today is {today}. The agent last asked about: {asking}.")
BASE = "Qwen/Qwen2.5-1.5B-Instruct"
ADAPTER = os.path.join(os.path.dirname(__file__), "adapter", "vaiu-qwen2.5-1.5b-lora")


def prompt_msgs(today, asking, text):
    return [{"role": "system", "content": SYSTEM.replace("{today}", today).replace("{asking}", str(asking or "nothing"))},
            {"role": "user", "content": text}]


class QwenModel:
    def __init__(self, adapter=None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.tok = AutoTokenizer.from_pretrained(BASE)
        model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.float16 if self.device == "mps" else torch.float32)
        if adapter:
            from peft import PeftModel
            # merged into the base weights: about 20% faster, and the same answers (58/58 Hinglish sentences, 2026-12-18)
            model = PeftModel.from_pretrained(model, adapter).merge_and_unload()
        self.model = model.to(self.device).eval()
        self._lock = threading.Lock()  # the web app answers requests on several threads; one generation at a time

    def generate(self, today, asking, text, max_new_tokens=160):
        prompt = self.tok.apply_chat_template(prompt_msgs(today, asking, text), tokenize=False, add_generation_prompt=True)
        x = self.tok(prompt, return_tensors="pt", add_special_tokens=False).to(self.device)
        with self._lock, self.torch.no_grad():
            out = self.model.generate(**x, max_new_tokens=max_new_tokens, do_sample=False, pad_token_id=self.tok.eos_token_id)
        return self.tok.decode(out[0][x["input_ids"].shape[1]:], skip_special_tokens=True)


def parse(s):
    """Return (dict or None). Strips code fences."""
    import re
    try:
        d = json.loads(re.sub(r"```(?:json)?", "", s).strip())
        return d if isinstance(d, dict) else None
    except Exception:
        return None
