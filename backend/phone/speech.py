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


# ---------------------------------------------------------------- answers to one question (party size, restaurant, yes / no)
# Questions where the caller may also use the keypad. Only these accept Digits; anywhere else a key press is ignored.
KEYPAD_QUESTIONS = ("party_size", "restaurant", "confirm", "cancel_confirm")

_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                 "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
                 "eighteen": 18, "nineteen": 19, "twenty": 20,
                 "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
                 "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "saat": 7, "aath": 8,
                 "nau": 9, "das": 10}
# What the recogniser writes for a spoken number when it hears an everyday word instead ("four" -> "for"). Used only at a
# question that asks for a number, and only when that word is the whole answer. "fine", "then" and similar are left out on
# purpose: they are real answers too often.
_SOUNDS_LIKE = {"for": 4, "fore": 4, "to": 2, "too": 2, "tree": 3, "free": 3, "ate": 8, "won": 1}
_LEAD = ("a table for", "table for", "a party of", "party of", "we are", "we're", "we will be", "there are", "there will be",
         "it's", "it is", "just", "only", "about", "for", "number", "option", "नंबर", "हम")
_TAIL = ("people", "persons", "person", "guests", "guest", "of us", "pax", "please", "लोग", "लोगों", "व्यक्ति", "जन")
_SPLIT = re.compile(r"[\s,.!?;:।॥\"()-]+")  # not \w: it splits Hindi vowel signs off their letters


def bare_number(text: str):
    """The number in an answer that is only a number, with the usual words around it ("for people", "table for for", "we are
    tree", "दो"). None for anything else, and for any answer that holds more than one number word."""
    words = [w.lower() for w in _SPLIT.split(text or "") if w]
    def strip(ws, phrases, front):
        changed = True
        while changed and len(ws) > 1:
            changed = False
            for p in sorted(phrases, key=len, reverse=True):
                pw = p.split()
                part = ws[:len(pw)] if front else ws[-len(pw):]
                if len(pw) < len(ws) and part == pw:
                    ws = ws[len(pw):] if front else ws[:-len(pw)]
                    changed = True
                    break
        return ws
    words = strip(strip(words, _TAIL, front=False), _LEAD, front=True)
    if len(words) != 1:
        return None
    w = words[0]
    if w.isdigit():
        return int(w)
    return _NUMBER_WORDS.get(w, _SOUNDS_LIKE.get(w))


def spoken_answer(question, speech: str, lang: str) -> str:
    """What the caller said, made plain for the agent when the question asks for a number: "for" at "how many people?" becomes
    "4 people", "two" at "which restaurant?" becomes "number 2". Any other answer, or any other question, is returned as it is."""
    if question not in ("party_size", "restaurant"):
        return speech
    n = bare_number(speech)
    if n is None:
        return speech
    if question == "party_size":
        return f"{n} लोग" if lang == "hi" else f"{n} people"
    return f"नंबर {n}" if lang == "hi" else f"number {n}"


def keypad_answer(question, digits: str, lang: str):
    """A key press at a question that offers the keypad, as the words the agent understands; None when it means nothing there.
    1 is yes and 2 is no only at a yes / no question."""
    d = (digits or "").strip().strip("#*")
    if not d.isdigit() or question not in KEYPAD_QUESTIONS:
        return None
    if question == "party_size":
        return (f"{int(d)} लोग" if lang == "hi" else f"{int(d)} people") if len(d) <= 2 and int(d) > 0 else None
    if question == "restaurant":
        return (f"नंबर {d}" if lang == "hi" else f"number {d}") if len(d) == 1 and d != "0" else None
    if d == "1":
        return "हाँ" if lang == "hi" else "yes"
    if d == "2":
        return "नहीं" if lang == "hi" else "no"
    return None
