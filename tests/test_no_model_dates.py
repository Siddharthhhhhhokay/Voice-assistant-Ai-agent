"""User decision 2026-12-21: a date only the language model found is never used. The agent asks the user for the date.

"sometime next week" gives the rules no date. A model that answers 2026-12-16 (invented) must change nothing: the date slot stays
empty, the agent asks which date, and nothing is booked with the model's date. Cloud (Groq, fake client) and local (the hybrid
extractor, fake model); English and Hindi. No network, no model files.
"""
import json
from datetime import date
from types import SimpleNamespace

import pytest

from backend.agent.confirm import ConfirmationGate
from backend.agent.graph import BookingAgent
from backend.agent.tools import BookingTools
from backend.booking.store import BookingStore
from backend.llm import lora_extractor
from backend.llm.groq_extractor import GroqExtractor
from backend.llm.lora_extractor import HybridExtractor
from tests.conftest import today

MODEL_DATE = "2026-12-16"
ASK = {"en": "Which date would you like?", "hi": "किस तारीख के लिए बुकिंग करनी है?"}
TEXT = {"en": "table for 2 in Indore sometime next week at 8 pm", "hi": "अगले हफ्ते किसी दिन इंदौर में रात 8 बजे 2 लोगों के लिए टेबल"}
ANSWER = {"en": "20 december", "hi": "20 दिसंबर"}


def cloud_extractor(model):
    create = lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(model)))])  # noqa: E731
    return GroqExtractor(today, client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))


def local_extractor(model, monkeypatch):
    class Fake:
        def generate(self, today_, asking, text):
            return json.dumps({"intent": "book", "slots": model})
    monkeypatch.setattr(lora_extractor, "_MODEL", Fake())
    monkeypatch.setattr(lora_extractor, "model_cannot_add", lambda *a, **k: False)  # ask the model even where the shortcut would skip it
    return HybridExtractor(lambda: date(2026, 12, 14))


@pytest.fixture(params=["cloud", "local"])
def extractor(request, monkeypatch):
    model = {"date": MODEL_DATE}
    return cloud_extractor(model) if request.param == "cloud" else local_extractor(model, monkeypatch)


def make_agent(extractor):
    store, gate = BookingStore(":memory:"), ConfirmationGate()
    return BookingAgent(BookingTools(store, gate, today), extractor, gate, today), store


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_a_date_only_the_model_found_is_not_used_and_the_agent_asks_for_it(extractor, lang):
    agent, store = make_agent(extractor)
    out = agent.chat("s1", TEXT[lang])
    assert out["slots"]["date"] is None and out["asking"] == "date" and out["stage"] == "collecting"
    assert ASK[lang] in out["reply"] and out["unverified"] == [] and out["lang"] == lang
    assert MODEL_DATE not in json.dumps(out["slots"]) and "16" not in out["reply"]
    assert [d["model"] for d in extractor.stats["model_only_dates_dropped"]] == [MODEL_DATE]
    assert "date" not in extractor.stats.get("unverified", {}) and out["booking"] is None and store.count_confirmed() == 0


def test_the_model_repeating_its_date_on_every_turn_never_fills_it_and_nothing_is_booked_with_it(extractor):
    agent, store = make_agent(extractor)
    out = agent.chat("s2", TEXT["en"])
    for text in ["hmm", "whatever works", "yes"]:  # the model keeps saying 2026-12-16; none of these is a date
        out = agent.chat("s2", text)
        assert out["slots"]["date"] is None and out["asking"] == "date" and out["booking"] is None
    assert store.count_confirmed() == 0 and len(extractor.stats["model_only_dates_dropped"]) >= 4


def test_only_the_date_the_user_says_is_booked(extractor):
    agent, store = make_agent(extractor)
    agent.chat("s3", TEXT["en"])
    out = agent.chat("s3", ANSWER["en"])
    assert out["slots"]["date"] == "2026-12-20" and out["unverified"] == [] and "date" not in extractor.stats.get("unverified", {})
    for text in ["Asha Rao", "asha@example.com"]:
        out = agent.chat("s3", text)
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["date"] == "2026-12-20" and store.count_confirmed() == 0
    assert agent.chat("s3", "yes")["stage"] == "done"
    assert [b["date"] for b in store.list_bookings()] == ["2026-12-20"]  # never 2026-12-16
