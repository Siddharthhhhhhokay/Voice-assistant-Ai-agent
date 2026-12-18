"""Helpers for the phone tests: a signed Twilio-style client and a caller that speaks turn by turn. No network."""
import re
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from backend.phone.signature import compute_signature
from backend.phone.settings import PhoneSettings

TOKEN = "test-auth-token-not-real"
PUBLIC = "https://vaiu-test.example.net"
SETTINGS = PhoneSettings(auth_token=TOKEN, public_url=PUBLIC)
CALLER = "+15550100123"
OTHER = "+15550100999"
SID = "CA00000000000000000000000000000001"


def sign(path, params, *, token=TOKEN, base=PUBLIC, query=""):
    return compute_signature(token, base + path + (("?" + query) if query else ""), params)


class Caller:
    """One simulated call. say() posts what Twilio would post after a Gather and returns the parsed answer."""

    def __init__(self, client, sid=SID, phone=CALLER):
        self.c, self.sid, self.phone = client, sid, phone
        self.turn = None  # the turn number in the last Gather action
        self.last = None
        self.n = 0

    def post(self, path="/twilio/voice", params=None, *, query="", headers=None, token=TOKEN, sig=True):
        params = {"CallSid": self.sid, "From": self.phone, "To": "+15550100000", **(params or {})}
        h = {"content-type": "application/x-www-form-urlencoded", **(headers or {})}
        if sig:
            h["X-Twilio-Signature"] = sign(path, list(params.items()), token=token, query=query)
        url = path + (("?" + query) if query else "")
        self.request = (url, urlencode(params), h)  # kept so a test can send exactly the same request again
        return self.c.post(url, content=urlencode(params), headers=h)

    def repost(self):
        """Twilio's retry: the same request again, byte for byte (same signature, same idempotency token)."""
        url, body, h = self.request
        return self._next(self.c.post(url, content=body, headers=h))

    def _next(self, r):
        assert r.status_code == 200, r.text
        self.last = parse(r.text)
        m = re.search(r"turn=(\d+)", self.last["action"] or "")
        self.turn = m.group(1) if m else None
        return self.last

    def start(self, **kw):
        return self._next(self.post(**kw))

    def say(self, text="", *, digits=None, headers=None, turn=None):
        self.n += 1
        params = {}
        if text:
            params["SpeechResult"] = text
            params["Confidence"] = "0.9"
        if digits:
            params["Digits"] = digits
        t = self.turn if turn is None else turn
        return self._next(self.post(params=params, query=f"turn={t}", headers=headers))


def parse(xml):
    """{"says": [text, ...], "hangup": bool, "gather": {attributes} or None, "action", "text": all spoken text}"""
    root = ET.fromstring(xml)
    assert root.tag == "Response"
    g = root.find("Gather")
    nodes = list(g.iter("Say")) if g is not None else list(root.iter("Say"))
    says = [(n.text or "") for n in nodes]
    return {"says": says, "text": " ".join(says), "hangup": root.find("Hangup") is not None,
            "gather": dict(g.attrib) if g is not None else None, "action": g.get("action") if g is not None else None,
            "voices": [(n.get("voice"), n.get("language")) for n in nodes], "xml": xml}
