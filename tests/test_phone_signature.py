"""Twilio request signatures, and the feature staying off without settings."""
import logging

import pytest
from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from backend.phone.settings import PhoneSettings
from backend.phone.signature import compute_signature, is_valid
from tests.conftest import today
from tests.phone_util import CALLER, PUBLIC, SETTINGS, SID, TOKEN, Caller, sign

# Twilio's worked example from https://www.twilio.com/docs/usage/security ("Explore the algorithm yourself"), read on 2026-12-19:
# token 12345, this URL and these five parameters give L/OH5YylLD5NRKLltdqwSvS0BnU=.
TWILIO_URL = "https://example.com/myapp.php?foo=1&bar=2"
TWILIO_PARAMS = {"CallSid": "CA1234567890ABCDE", "Caller": "+14158675310", "Digits": "1234", "From": "+14158675310", "To": "+18005551212"}
TWILIO_SIGNATURE = "L/OH5YylLD5NRKLltdqwSvS0BnU="


def test_twilios_published_example_vector():
    assert compute_signature("12345", TWILIO_URL, TWILIO_PARAMS) == TWILIO_SIGNATURE
    assert is_valid("12345", TWILIO_URL, TWILIO_PARAMS, TWILIO_SIGNATURE)
    assert not is_valid("12345", TWILIO_URL.split("?")[0], TWILIO_PARAMS, TWILIO_SIGNATURE)  # the query string is part of the URL


# A second example (different phone numbers, as in the page's code samples), checked against openssl so that the expected value
# does not come from the code under test:
#   printf '<url><name><value>...sorted by name' | openssl dgst -sha1 -hmac 12345 -binary | base64
EXAMPLE_URL = "https://example.com/myapp.php?foo=1&bar=2"
EXAMPLE_PARAMS = {"CallSid": "CA1234567890ABCDE", "Caller": "+12349013030", "Digits": "1234", "From": "+12349013030",
                  "To": "+18005551212"}
EXAMPLE_SIGNATURE = "vNe7KK2kJwCsxc9K3OLkkKB3qqI="


def test_twilios_worked_example_gives_the_signature_openssl_gives():
    assert compute_signature("12345", EXAMPLE_URL, EXAMPLE_PARAMS) == EXAMPLE_SIGNATURE
    assert compute_signature("12345", EXAMPLE_URL, list(EXAMPLE_PARAMS.items())) == EXAMPLE_SIGNATURE  # order does not matter
    assert compute_signature("12345", EXAMPLE_URL, list(reversed(list(EXAMPLE_PARAMS.items())))) == EXAMPLE_SIGNATURE
    assert is_valid("12345", EXAMPLE_URL, EXAMPLE_PARAMS, EXAMPLE_SIGNATURE)
    assert not is_valid("12345", EXAMPLE_URL, EXAMPLE_PARAMS, EXAMPLE_SIGNATURE[:-2] + "A=")
    assert not is_valid("12345", EXAMPLE_URL, EXAMPLE_PARAMS, "")
    assert not is_valid("12345", EXAMPLE_URL, EXAMPLE_PARAMS, None)
    assert not is_valid("other", EXAMPLE_URL, EXAMPLE_PARAMS, EXAMPLE_SIGNATURE)
    assert not is_valid("12345", EXAMPLE_URL, {**EXAMPLE_PARAMS, "Digits": "1235"}, EXAMPLE_SIGNATURE)
    assert not is_valid("12345", EXAMPLE_URL, {**EXAMPLE_PARAMS, "Extra": "x"}, EXAMPLE_SIGNATURE)  # every received parameter counts


def test_a_non_ascii_signature_header_is_refused_not_an_error():
    assert not is_valid("12345", EXAMPLE_URL, EXAMPLE_PARAMS, "vNe7KK2kJwCsxc9K3OLkkKB3qqI=é")


@pytest.fixture
def phone_client(store):
    return TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today, phone=SETTINGS))


def test_a_correctly_signed_request_is_accepted(phone_client):
    r = Caller(phone_client).post()
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/xml") and "<Gather" in r.text


def test_empty_parameters_are_part_of_the_signature(phone_client):
    """Twilio sends empty parameters (an empty SpeechResult) and signs them: dropping blanks would refuse real calls."""
    call = Caller(phone_client)
    call.start()
    r = call.post(params={"SpeechResult": "", "Digits": ""}, query=f"turn={call.turn}")
    assert r.status_code == 200
    params = {"CallSid": SID, "From": CALLER, "To": "+15550100000", "SpeechResult": "", "Digits": ""}
    assert sign("/twilio/voice", params) != sign("/twilio/voice", {k: v for k, v in params.items() if v})


def test_unsigned_wrongly_signed_and_wrong_url_requests_get_403(phone_client, store):
    call = Caller(phone_client)
    assert call.post(sig=False).status_code == 403  # no signature
    assert call.post(token="not-the-token").status_code == 403  # wrong token
    assert call.post(headers={"X-Twilio-Signature": "AAAA"}, sig=False).status_code == 403  # garbage signature
    params = {"CallSid": SID, "From": CALLER, "To": "+15550100000"}
    from urllib.parse import urlencode
    h = {"content-type": "application/x-www-form-urlencoded"}
    other_host = compute_signature(TOKEN, "https://evil.example.net/twilio/voice", params)
    assert phone_client.post("/twilio/voice", content=urlencode(params), headers={**h, "X-Twilio-Signature": other_host}).status_code == 403
    other_path = sign("/twilio/status", params)  # signed for another route
    assert phone_client.post("/twilio/voice", content=urlencode(params), headers={**h, "X-Twilio-Signature": other_path}).status_code == 403
    no_query = sign("/twilio/voice", params)  # signed without the query string it was sent with
    assert phone_client.post("/twilio/voice?turn=1", content=urlencode(params), headers={**h, "X-Twilio-Signature": no_query}).status_code == 403
    good = sign("/twilio/voice", params)
    tampered = urlencode({**params, "From": "+15550100777"})
    assert phone_client.post("/twilio/voice", content=tampered, headers={**h, "X-Twilio-Signature": good}).status_code == 403
    assert phone_client.post("/twilio/voice", content="x" * 70000, headers={**h, "X-Twilio-Signature": good}).status_code == 403
    assert len(phone_client.app.state.phone.calls) == 0  # nothing was started by any refused request
    assert store.count_confirmed() == 0


def test_the_status_route_checks_the_signature_too(phone_client):
    params = {"CallSid": SID, "CallStatus": "completed"}
    from urllib.parse import urlencode
    h = {"content-type": "application/x-www-form-urlencoded"}
    assert phone_client.post("/twilio/status", content=urlencode(params), headers=h).status_code == 403
    assert phone_client.post("/twilio/status", content=urlencode(params),
                             headers={**h, "X-Twilio-Signature": sign("/twilio/status", params)}).status_code == 204


def test_the_signed_address_is_the_configured_public_url_not_the_one_the_app_sees(store):
    """Behind a tunnel the app is reached on a different host; only the configured public URL counts."""
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today,
                              phone=PhoneSettings(TOKEN, "https://other-tunnel.example.org/")), base_url="http://127.0.0.1:4000")
    call = Caller(c)
    assert call.post().status_code == 403  # signed for PUBLIC
    params = {"CallSid": SID, "From": CALLER, "To": "+15550100000"}
    from urllib.parse import urlencode
    sig = compute_signature(TOKEN, "https://other-tunnel.example.org/twilio/voice", params)
    r = c.post("/twilio/voice", content=urlencode(params), headers={"content-type": "application/x-www-form-urlencoded", "X-Twilio-Signature": sig})
    assert r.status_code == 200


# ---------------------------------------------------------------- off without settings
def test_the_feature_is_off_without_settings(store, monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("TWILIO_PUBLIC_URL", raising=False)
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today))
    assert c.post("/twilio/voice", content="CallSid=x").status_code == 404
    assert c.post("/twilio/status", content="CallSid=x").status_code == 404
    assert not hasattr(c.app.state, "phone")
    r = c.post("/api/agent/chat", json={"session_id": "web-session-1", "text": "book a table in Indore"})
    assert r.status_code == 200 and r.json()["asking"]


@pytest.mark.parametrize("env", [{"TWILIO_AUTH_TOKEN": TOKEN}, {"TWILIO_PUBLIC_URL": PUBLIC}, {"TWILIO_AUTH_TOKEN": "  ", "TWILIO_PUBLIC_URL": PUBLIC},
                                 {"TWILIO_AUTH_TOKEN": TOKEN, "TWILIO_PUBLIC_URL": ""}, {}])
def test_either_setting_missing_keeps_it_off(env, store, monkeypatch):
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("TWILIO_PUBLIC_URL", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert PhoneSettings.from_env() is None
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today))
    assert c.post("/twilio/voice", content="CallSid=x").status_code == 404


def test_both_settings_turn_it_on_and_the_token_is_never_shown(store, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("TWILIO_PUBLIC_URL", PUBLIC + "/")
    monkeypatch.setenv("TWILIO_VOICE_HI", "Polly.Kajal")
    s = PhoneSettings.from_env()
    assert s.public_url == PUBLIC and s.voice_en == "Polly.Aditi" and s.voice_hi == "Polly.Kajal"
    assert TOKEN not in repr(s)
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today))
    assert Caller(c).post().status_code == 200


def test_a_public_url_without_a_scheme_stops_the_start_without_printing_the_token(store, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("TWILIO_PUBLIC_URL", "xxxx.ngrok-free.app")
    with pytest.raises(ValueError) as e:
        create_app(store=store, extractor=RuleExtractor(today), today=today)
    assert TOKEN not in str(e.value)
