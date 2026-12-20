"""create_app with VAIU_MODE: a mode that cannot start falls back to the rules (one log line, no exception), GET /api/health says
what runs, and a phone call still works in the fallback. The mode logic itself is in tests/test_extractor_choice.py."""
import logging
import sys
import types

import pytest
from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from backend.booking.store import BookingStore
from backend.llm import modes
from backend.llm.groq_extractor import GroqExtractor
from tests.conftest import today
from tests.phone_util import CALLER, SETTINGS, Caller


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("VAIU_MODE", "VAIU_EXTRACTOR", "GROQ_API_KEY", "VAIU_MODEL_RUNTIME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(sys.modules, "groq", sys.modules.get("groq") or types.ModuleType("groq"))


def health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    return r.json()


def test_the_code_default_with_nothing_set_is_the_rules_as_before(store):
    app = create_app(store=store, today=today)
    assert health(TestClient(app)) == {
        "status": "ok", "phone": False,
        "mode": {"requested": "cloud", "active": "rules", "fallback_reason": "GROQ_API_KEY is not set"}}


@pytest.mark.parametrize("env,reason_part", [
    ({"VAIU_MODE": "cloud"}, "GROQ_API_KEY"),
    ({"VAIU_EXTRACTOR": "groq"}, "GROQ_API_KEY"),
    ({"VAIU_MODE": "local"}, "fine-tuned adapter"),
    ({"VAIU_EXTRACTOR": "hybrid_nodatefill"}, "fine-tuned adapter"),
    ({"VAIU_MODE": "nonsense"}, "VAIU_MODE must be one of"),
])
def test_a_mode_that_cannot_start_does_not_stop_the_app(env, reason_part, monkeypatch, tmp_path, store, caplog):
    import finetune.qwen_lora as q
    monkeypatch.setattr(q, "ADAPTER", str(tmp_path / "missing"))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    with caplog.at_level(logging.INFO, logger="vaiu"):
        app = create_app(store=store, today=today)  # no RuntimeError
    j = health(TestClient(app))
    assert j["mode"]["active"] == "rules" and reason_part in j["mode"]["fallback_reason"]
    assert len([r for r in caplog.records if r.name == "vaiu" and "mode" in r.getMessage()]) == 1
    assert str(tmp_path) not in caplog.text and str(tmp_path) not in str(j)
    out = TestClient(app).post("/api/agent/chat", json={"session_id": "s", "text": "table for 2 in Pune tomorrow at 8 pm"}).json()
    assert out["slots"]["city"] == "pune" and out["unverified"] == []  # the rules still read messages


def test_cloud_with_a_key_runs_groq_and_health_shows_it_without_the_key(monkeypatch, store):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_not_a_real_key")
    app = create_app(store=store, today=today)
    assert isinstance(app.state.mode, dict) and app.state.mode["active"] == "cloud"
    r = TestClient(app).get("/api/health")
    assert r.json()["mode"] == {"requested": "cloud", "active": "cloud", "fallback_reason": None}
    assert "gsk_test" not in r.text


def test_an_explicit_rules_mode_ignores_a_key(monkeypatch, store):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_not_a_real_key")
    monkeypatch.setenv("VAIU_MODE", "rules")
    assert health(TestClient(create_app(store=store, today=today)))["mode"] == {
        "requested": "rules", "active": "rules", "fallback_reason": None}


def test_an_extractor_handed_to_create_app_is_described(store):
    assert health(TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today)))["mode"]["active"] == "rules"
    ex = GroqExtractor(today, client=object())
    assert TestClient(create_app(store=BookingStore(":memory:"), extractor=ex, today=today)).get("/api/health").json()["mode"] == {
        "requested": "cloud", "active": "cloud", "fallback_reason": None}


def test_health_says_whether_phone_calls_are_on(store):
    on = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today, phone=SETTINGS))
    assert health(on)["phone"] is True
    assert health(TestClient(create_app(store=BookingStore(":memory:"), extractor=RuleExtractor(today), today=today)))["phone"] is False


def test_health_needs_no_login_and_adds_nothing_else(store):
    j = health(TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today)))
    assert set(j) == {"status", "mode", "phone"} and set(j["mode"]) == {"requested", "active", "fallback_reason"}


def test_a_phone_call_still_books_when_the_mode_fell_back_to_the_rules(monkeypatch, store):
    monkeypatch.setenv("VAIU_MODE", "cloud")  # asked for, but there is no key
    app = create_app(store=store, today=today, phone=SETTINGS)
    client = TestClient(app)
    assert health(client)["mode"]["active"] == "rules" and health(client)["phone"] is True
    assert app.state.phone.agent.graph is not None
    call = Caller(client)
    call.start()
    out = None
    for t in ["English", "Indore", "the second one", "tomorrow", "7 pm", "four people", "Asha Rao"]:
        out = call.say(t)
    assert "phone number ending" in out["text"] and "check what I heard" not in out["text"]  # the rules verify everything
    call.say("yes")
    assert store.count_confirmed() == 1 and store.list_bookings()[0]["phone"] == CALLER


def test_a_phone_call_in_cloud_mode_uses_the_same_extractor_as_the_web(monkeypatch, store):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_not_a_real_key")
    app = create_app(store=store, today=today, phone=SETTINGS)
    web = app.state.agent.graph
    assert web is not app.state.phone.agent.graph  # one graph per channel (phone replies differ) ...
    seen = []
    monkeypatch.setattr(GroqExtractor, "_complete", lambda self, system, user: seen.append(self) or "{}")
    client = TestClient(app)
    call = Caller(client)
    call.start()
    call.say("English")
    call.say("Indore")
    client.post("/api/agent/chat", json={"session_id": "w", "text": "table in Pune"})
    assert len(seen) >= 2 and len({id(x) for x in seen}) == 1  # ... but the one extractor behind both


def test_the_logged_line_is_one_line_without_secrets(monkeypatch, caplog):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_value_123")
    monkeypatch.setitem(sys.modules, "groq", None)
    with caplog.at_level(logging.DEBUG, logger="vaiu"):
        modes.pick("cloud", "", today)
    lines = [r for r in caplog.records if r.name == "vaiu"]
    assert len(lines) == 1 and "gsk_secret" not in lines[0].getMessage()
