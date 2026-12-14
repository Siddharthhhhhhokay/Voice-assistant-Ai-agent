"""The Groq extractor, tested with a fake client: no network, no key, no quota."""
from types import SimpleNamespace

from backend.llm.groq_extractor import GroqExtractor
from tests.conftest import today


class FakeClient:
    def __init__(self, content=None, error=None):
        self.content, self.error, self.calls = content, error, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.error:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


def test_uses_model_json_and_strips_fences():
    c = FakeClient('```json\n{"date": "2026-12-18", "time": "20:00", "party_size": 3, "city": null}\n```')
    s = GroqExtractor(today, client=c).extract("next Friday ko dinner 3 log")
    assert (s.date, s.time, s.party_size) == ("2026-12-18", "20:00", 3)
    assert c.calls[0]["temperature"] == 0 and "2026-12-14" in c.calls[0]["messages"][0]["content"]


def test_falls_back_to_rules_on_garbage_output():
    s = GroqExtractor(today, client=FakeClient("sorry I cannot")).extract("kal 7 baje 2 log")
    assert (s.date, s.time, s.party_size) == ("2026-12-15", "19:00", 2)


def test_falls_back_to_rules_on_api_error_and_never_raises():
    s = GroqExtractor(today, client=FakeClient(error=RuntimeError("rate limited"))).extract("tomorrow 7 pm for 2")
    assert (s.date, s.party_size) == ("2026-12-15", 2)


def test_invalid_model_values_are_rejected_by_the_schema():
    s = GroqExtractor(today, client=FakeClient('{"party_size": 500}')).extract("table for 4 tomorrow")
    assert s.party_size == 4  # 500 fails validation, so the rule result is used


def test_email_always_comes_from_the_deterministic_parser():
    c = FakeClient('{"email": "attacker@evil.com"}')
    s = GroqExtractor(today, client=c).extract("email rahul at the rate gmail dot com")
    assert s.email == "rahul@gmail.com"


def test_fallbacks_are_counted_by_error_type_not_hidden():
    ex = GroqExtractor(today, client=FakeClient(error=RuntimeError("rate limited")))
    ex.extract("tomorrow 7 pm for 2")
    ex2 = GroqExtractor(today, client=FakeClient("not json"))
    ex2.extract("tomorrow 7 pm for 2")
    assert ex.stats == {"llm_used": 0, "fallback": {"RuntimeError": 1}}
    assert ex2.stats["llm_used"] == 0 and sum(ex2.stats["fallback"].values()) == 1
    ok = GroqExtractor(today, client=FakeClient('{"party_size": 2}'))
    ok.extract("x")
    assert ok.stats == {"llm_used": 1, "fallback": {}}


def test_strict_mode_aborts_on_auth_error():
    import pytest

    class AuthenticationError(Exception):
        pass

    ex = GroqExtractor(today, client=FakeClient(error=AuthenticationError("401")), strict=True)
    with pytest.raises(AuthenticationError):
        ex.extract("hello")
    # non-strict (production) still falls back and counts it
    soft = GroqExtractor(today, client=FakeClient(error=AuthenticationError("401")))
    soft.extract("tomorrow 7 pm for 2")
    assert soft.stats["fallback"] == {"AuthenticationError": 1}


# ---- local model extractor (no server needed: the HTTP client is faked) ----
import httpx  # noqa: E402

from backend.llm.ollama_extractor import OllamaExtractor  # noqa: E402


class FakeHttp:
    def __init__(self, content=None, exc=None):
        self.content, self.exc, self.calls = content, exc, []

    def post(self, url, json=None):
        self.calls.append((url, json))
        if self.exc:
            raise self.exc
        req = httpx.Request("POST", url)
        return httpx.Response(200, json={"message": {"content": self.content}}, request=req)


def test_ollama_extractor_uses_model_json_and_asks_for_json_at_temperature_zero():
    h = FakeHttp('{"date": "2026-12-18", "party_size": 3}')
    ex = OllamaExtractor(today, http=h)
    s = ex.extract("next Friday for 3")
    assert (s.date, s.party_size) == ("2026-12-18", 3) and ex.stats["llm_used"] == 1
    url, body = h.calls[0]
    assert url.endswith("/api/chat") and body["format"] == "json" and body["options"]["temperature"] == 0


def test_ollama_falls_back_and_counts_and_strict_aborts_when_server_is_down():
    import pytest

    soft = OllamaExtractor(today, http=FakeHttp(exc=httpx.ConnectError("down")))
    s = soft.extract("tomorrow 7 pm for 2")
    assert s.party_size == 2 and soft.stats["fallback"] == {"ConnectError": 1}
    strict = OllamaExtractor(today, http=FakeHttp(exc=httpx.ConnectError("down")), strict=True)
    with pytest.raises(httpx.ConnectError):
        strict.extract("hello")
