"""TwiML for calls, built as XML elements so every text and attribute is escaped (&, <, >, quotes)."""
import re
import xml.etree.ElementTree as ET

_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")  # characters XML cannot hold


def _clean(text: str) -> str:
    return _BAD.sub("", text)


def _render(root) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>' + ET.tostring(root, encoding="unicode")


def _say(parent, text, voice, language):
    el = ET.SubElement(parent, "Say", {"voice": voice, "language": language})
    el.text = _clean(text)
    return el


def gather(says, *, action, language, hints="", dtmf=False, num_digits=None):
    """Says each (text, voice, say_language) in `says`, listening while it speaks, then posts what it heard to `action`.
    Silence still posts (actionOnEmptyResult). `dtmf=True` also takes key presses: `num_digits` of them, or (without it) until
    the caller presses # or stops for `timeout` seconds; Twilio leaves the # out of Digits."""
    root = ET.Element("Response")
    keys = {}
    if dtmf:
        keys = {"numDigits": str(num_digits)} if num_digits else {"finishOnKey": "#"}
    g = ET.SubElement(root, "Gather", {
        "input": "dtmf speech" if dtmf else "speech", "action": action, "method": "POST", "language": language,
        "speechModel": "experimental_conversations", "speechTimeout": "2", "timeout": "5", "actionOnEmptyResult": "true",
        **keys, **({"hints": _clean(hints)} if hints else {})})
    for text, voice, lang in says:
        _say(g, text, voice, lang)
    return _render(root)


def hangup(says):
    """Says each (text, voice, say_language), then ends the call."""
    root = ET.Element("Response")
    for text, voice, lang in says:
        _say(root, text, voice, lang)
    ET.SubElement(root, "Hangup")
    return _render(root)
