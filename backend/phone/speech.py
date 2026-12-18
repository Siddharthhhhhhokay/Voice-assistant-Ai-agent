"""Small readers for what a caller says. Twilio gives plain text; these handle only what the agent's readers do not."""
import re

_ENGLISH = ("english", "अंग्रेज", "इंग्लिश", "अँग्रेज")
_HINDI = ("hindi", "हिंदी", "हिन्दी", "हिंदि")
_ONE, _TWO = {"1", "one", "एक"}, {"2", "two", "दो"}

_DIGIT_WORDS = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
                "seven": "7", "eight": "8", "nine": "9", "शून्य": "0", "जीरो": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4",
                "पांच": "5", "पाँच": "5", "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9"}
_TOKEN = r"(?:" + "|".join(sorted(_DIGIT_WORDS, key=len, reverse=True)) + r"|[0-9a-f])"  # words first: "four" is not "f"
# "b k 4 0 7 a ..." / "bk407a..." / "b, k, four, zero ..." : "bk" followed by exactly 12 hex characters
_SPOKEN_ID = re.compile(r"(?<![0-9a-z])b[\W_]{0,3}k[\W_]*(" + _TOKEN + r"(?:[\W_]*" + _TOKEN + r"){11})"
                        r"(?![0-9a-f]|[\W_]+[0-9a-f](?![0-9a-z]))", re.I)
_REPEAT = re.compile(r"repeat|again|once more|say that|रिपीट|दोहरा|दोबारा|फिर से|फिरसे|एक बार और|वापस बोल", re.I)


def language_choice(speech: str, digits: str = "") -> str:
    """"en" or "hi" from the language question (a key press or words), "" when it is not clear."""
    d = (digits or "").strip()
    if d in _ONE:
        return "en"
    if d in _TWO:
        return "hi"
    t = (speech or "").lower().strip(" .,!।")
    if t in _ONE:
        return "en"
    if t in _TWO:
        return "hi"
    en, hi = any(w in t for w in _ENGLISH), any(w in t for w in _HINDI)
    return "en" if en and not hi else "hi" if hi and not en else ""


def normalize_spoken_id(text: str) -> str:
    """A booking id spoken or transcribed one character at a time ("b k 4 0 7 a ...") becomes "bk_407a...". Text without one is
    returned as it is."""
    def join(m):
        chars = re.findall(_TOKEN, m.group(1).lower())
        return "bk_" + "".join(_DIGIT_WORDS.get(c, c) for c in chars)
    return _SPOKEN_ID.sub(join, text or "")


def clean_speech(text: str) -> str:
    """What the recogniser wrote, ready for the agent: a Devanagari full stop (danda) is not part of the answer."""
    return " ".join((text or "").replace("।", " ").replace("॥", " ").split())


def wants_repeat(speech: str) -> bool:
    return bool(_REPEAT.search(speech or ""))
