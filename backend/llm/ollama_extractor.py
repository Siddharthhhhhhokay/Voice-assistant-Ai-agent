"""Local-model slot extractor (Ollama, runs on this machine: free, no quota, no key).

Same behaviour as GroqExtractor: the model's JSON is validated with the Slots schema, merged with the rule
extractor, failures fall back to the rules and are counted. In strict mode (evals) a server that is not
reachable aborts the run instead of silently measuring the rules.
"""
import os
from datetime import date

import httpx

from backend.llm.groq_extractor import GroqExtractor

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")


class OllamaExtractor(GroqExtractor):
    FATAL = ("ConnectError", "ConnectTimeout", "ReadTimeout", "HTTPStatusError")

    def __init__(self, today=date.today, model=None, strict=False, http=None):
        super().__init__(today, client=object(), strict=strict)
        self.model = model or OLLAMA_MODEL
        self._http = http or httpx.Client(timeout=120)

    def _complete(self, system: str, user: str) -> str:
        r = self._http.post(f"{OLLAMA_URL}/api/chat", json={
            "model": self.model, "stream": False, "format": "json",
            "options": {"temperature": 0, "num_predict": 300},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        r.raise_for_status()
        return r.json()["message"]["content"]
