"""The phone side of Vaiu: one Twilio webhook turn at a time, through the same agent, confirm gate and store as the web app.

A call goes: greeting and language question -> the agent's questions, one per turn -> (after a booking) the booking id read
slowly, "say repeat" -> goodbye. Twilio listens (<Gather input="speech">) and speaks (<Say>); we only see text.

Nothing here logs a phone number, a transcript or a CallSid: log lines hold fixed words only.
"""
import hashlib
import logging
import re
from typing import Callable

from backend.agent.graph import BookingAgent
from backend.agent.prompts.phone_templates import say_phone, spell
from backend.agent.prompts.templates import city_name
from backend.agent.schemas import PHONE_RE
from backend.booking.limits import CLIENT
from backend.phone import twiml
from backend.phone.calls import CallRegistry
from backend.phone.settings import PhoneSettings
from backend.phone.speech import (KEYPAD_QUESTIONS, clean_speech, keypad_answer, language_choice, normalize_spoken_id,
                                  spoken_answer, wants_repeat)

log = logging.getLogger("vaiu.phone")

MAX_MISSES = 3  # tries on one question before the call ends politely
MAX_REPEATS = 3  # times the booking id is read again on request
MAX_TEXT = 500
OPENER = "book a table"  # starts the agent's first question; it holds no booking details
TERMINAL = {"completed", "busy", "failed", "no-answer", "canceled"}  # CallStatus values that mean the call is over
SID_RE = re.compile(r"^[A-Za-z0-9]{8,64}$")
SAY_LANG = {"en": "en-IN", "hi": "hi-IN"}  # <Say language> and <Gather language>
MAX_HINTS = 480  # characters; Twilio caps the hints it uses

LINES = {
    "en": {
        "not_heard": "Sorry, I didn't hear anything.",
        "give_up": "I'm sorry, I'm having trouble understanding. Please call again. Goodbye.",
        "goodbye": "Thank you for calling Vaiu. Goodbye.",
        "id_intro": "Your booking ID is:",
        "repeat_offer": "Say repeat to hear it again, or say goodbye to finish.",
        "problem": "Sorry, something went wrong. Nothing was booked. Please call again. Goodbye.",
    },
    "hi": {
        "not_heard": "माफ़ करें, मुझे कुछ सुनाई नहीं दिया।",
        "give_up": "माफ़ कीजिए, मुझे समझने में परेशानी हो रही है। कृपया दोबारा कॉल करें। नमस्ते।",
        "goodbye": "वाइयू को कॉल करने के लिए धन्यवाद। नमस्ते।",
        "id_intro": "आपकी बुकिंग ID है:",
        "repeat_offer": "फिर से सुनने के लिए दोहराएं कहें, या खत्म करने के लिए नमस्ते कहें।",
        "problem": "माफ़ करें, कुछ गड़बड़ हो गई। कोई बुकिंग नहीं हुई। कृपया दोबारा कॉल करें। नमस्ते।",
    },
}
YES_NO_HINTS = {"en": ["yes", "no", "repeat", "goodbye", "cancel"], "hi": ["हाँ", "नहीं", "दोहराएं", "रद्द", "नमस्ते"]}
NUMBER_HINTS = {"en": ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "people"],
                "hi": ["एक", "दो", "तीन", "चार", "पांच", "छह", "सात", "आठ", "नौ", "दस", "लोग"]}
# Said after the agent's question wherever the keypad also works (the real call on 2026-12-20 ended after "how many people?"
# failed three times; the recogniser most likely wrote "four" as "for").
KEYPAD_LINES = {
    "en": {"party_size": "You can also type the number on your keypad, then press hash.",
           "restaurant": "Or press its number on your keypad.",
           "confirm": "Or press 1 for yes, or 2 for no."},
    "hi": {"party_size": "आप कीपैड पर संख्या दबाकर हैश भी दबा सकते हैं।",
           "restaurant": "या कीपैड पर उसका नंबर दबाएं।",
           "confirm": "या हाँ के लिए 1, नहीं के लिए 2 दबाएं।"},
}
KEYPAD_LINES["en"]["cancel_confirm"], KEYPAD_LINES["hi"]["cancel_confirm"] = KEYPAD_LINES["en"]["confirm"], KEYPAD_LINES["hi"]["confirm"]
LANG_PROMPT = [
    ("Welcome to Vaiu. English or Hindi? Say English or Hindi, or press 1 for English or 2 for Hindi.", "en"),
    ("वाइयू में आपका स्वागत है। अंग्रेज़ी या हिंदी? अंग्रेज़ी या हिंदी बोलें, या अंग्रेज़ी के लिए 1, हिंदी के लिए 2 दबाएं।", "hi"),
]
NO_CALLER_ID = [
    ("Sorry, I can't take a booking from a hidden number. Please call again with your number showing. Goodbye.", "en"),
    ("माफ़ कीजिए, छुपे हुए नंबर से बुकिंग नहीं हो सकती। कृपया अपना नंबर दिखाकर दोबारा कॉल करें। नमस्ते।", "hi"),
]
# Numbers Twilio is believed to report in place of a hidden caller ID. They look like E.164 numbers but belong to nobody, so every
# hidden caller would share one identity. From memory of Twilio's pages, NOT checked against the documentation: please verify.
WITHHELD = {"+266696687", "+7378742833", "+2562533", "+8656696", "+86282452253"}
LANG_GIVE_UP = [(LINES["en"]["give_up"], "en"), (LINES["hi"]["give_up"], "hi")]


class BadRequest(Exception):
    pass


class PhoneService:
    def __init__(self, settings: PhoneSettings, tools, extractor, gate, today, *, clock=None, ttl=None):
        self.settings, self.tools = settings, tools
        self.agent = BookingAgent(tools, extractor, gate, today, choose_restaurant=True, phone=True)
        kw = {k: v for k, v in (("clock", clock), ("ttl", ttl)) if v is not None}
        self.calls = CallRegistry(**kw)

    # ---------------------------------------------------------------- entry points
    def handle_voice(self, params: dict, turn: str, token: str) -> str:
        """The TwiML answer to one signed request to /twilio/voice. `turn` is the number in the action URL ("" for a new call)."""
        self._sweep()
        sid = params.get("CallSid", "")
        if not SID_RE.match(sid):
            raise BadRequest("CallSid")
        for _ in range(3):
            gone = self.calls.tombstone(sid)  # our own hang-up, retried: the same goodbye
            if gone:
                return gone
            call = self.calls.get_or_create(sid, params.get("From", ""))
            with call.lock:
                if call.dead:  # ended while this request waited: look again (the goodbye may be waiting for it)
                    continue
                if token and token in call.tokens:  # Twilio's own retry of a request we already answered
                    return call.tokens[token]
                answer = self._answer(call, params, turn)
                if token:  # kept on the call, so it goes when the call's state goes
                    call.tokens[token] = answer
                return answer
        raise BadRequest("call state")

    def handle_status(self, params: dict) -> bool:
        """A signed status callback. When the call is over, everything held for it goes. True if the request was understood."""
        self._sweep()
        sid = params.get("CallSid", "")
        if not SID_RE.match(sid):
            raise BadRequest("CallSid")
        if params.get("CallStatus", "") not in TERMINAL:
            return False
        self.calls.forget_tombstone(sid)
        call = self.calls.get(sid)
        if call:
            with call.lock:
                self._drop(call)
            log.info("phone: call ended (status callback)")
        return True

    # ---------------------------------------------------------------- one request
    def _answer(self, call, params, turn) -> str:
        if not call.last_twiml:  # the first request of a call
            answer, ended = self._start(call)
        elif turn != str(call.turn):  # a retry or a replay of an earlier request: the same answer, nothing runs again
            return call.last_twiml
        else:
            self.calls.touch(call)
            try:
                answer, ended = self._turn(call, params)
            except Exception as e:  # never show a trace to the caller; nothing was booked unless the store says so
                log.error("phone: turn failed (%s)", type(e).__name__)
                answer, ended = twiml.hangup(self._says(call.lang or "en", LINES[call.lang or "en"]["problem"])), True
        call.last_twiml = answer
        if ended:
            self._drop(call, goodbye=answer)
        return answer

    def _drop(self, call, goodbye=None):
        self.calls.end(call, goodbye)
        self.agent.forget("call:" + call.sid)

    def _sweep(self):
        for call in self.calls.idle():
            if call.lock.acquire(blocking=False):  # a call in the middle of a request is not idle
                try:
                    self._drop(call)
                    log.info("phone: idle call removed")
                finally:
                    call.lock.release()

    def _start(self, call):
        if not PHONE_RE.match(call.phone or "") or call.phone in WITHHELD:  # withheld or odd caller id: there is no number to book under
            return twiml.hangup([self._say(t, lang) for t, lang in NO_CALLER_ID]), True
        call.prompt = ""
        return self._ask_language(call), False

    def _turn(self, call, params):
        speech = clean_speech(params.get("SpeechResult") or "")[:MAX_TEXT]
        digits = (params.get("Digits") or "").strip()
        call.turn += 1  # the next Gather posts to turn+1
        if call.lang is None:
            return self._language_turn(call, speech, digits)
        if call.booking_id:
            return self._after_booking(call, speech)
        question = call.snap[0] if call.snap else "start"
        if digits and question in KEYPAD_QUESTIONS:  # a key press at a question that offers the keypad
            text = keypad_answer(question, digits, call.lang)
            if text is None:
                return self._miss(call, question, silence=False)
            return self._agent_turn(call, text, first=False)
        if not speech:
            return self._miss(call, question, silence=True)
        return self._agent_turn(call, spoken_answer(question, normalize_spoken_id(speech), call.lang), first=False)

    # ---------------------------------------------------------------- the parts of a call
    def _language_turn(self, call, speech, digits):
        choice = language_choice(speech, digits)
        if not choice:
            return self._miss(call, "language", silence=not (speech or digits))
        call.lang, call.misses, call.miss_key = choice, 0, None
        return self._agent_turn(call, OPENER, first=True)

    def _agent_turn(self, call, text, first):
        lang = call.lang
        CLIENT.set("phone:" + hashlib.sha256(call.phone.encode()).hexdigest()[:16])  # the attempt limiter counts per caller
        out = self.agent.chat("call:" + call.sid, text, phone=call.phone, lang=lang)
        reply = out["reply"]
        if first:
            reply = say_phone(lang, "greeting") + " " + reply
        if out.get("booking") and out["stage"] == "done":
            call.booking_id = out["booking"]["booking_id"]
            call.prompt = self._id_speech(lang, call.booking_id)
            return self._gather(call, reply + " " + call.prompt), False
        if out["stage"] == "done":  # a cancel finished (or ended without one): say so and hang up
            return twiml.hangup(self._says(lang, reply + " " + LINES[lang]["goodbye"])), True
        key = out["asking"] or ("confirm" if out["stage"] == "awaiting_confirm" else "start")
        snap = (key, tuple(sorted((out.get("slots") or {}).items())), repr(out.get("proposal")))
        stuck = call.snap == snap and not first  # the same question again, nothing new understood
        call.snap = snap
        if key in KEYPAD_LINES[lang]:
            reply = reply + " " + KEYPAD_LINES[lang][key]
        call.prompt = reply
        if stuck:
            return self._miss(call, key, silence=False)
        call.misses, call.miss_key = 0, key
        return self._gather(call, reply), False

    def _after_booking(self, call, speech):
        lang = call.lang
        if speech and wants_repeat(speech) and call.repeats < MAX_REPEATS:
            call.repeats += 1
            call.prompt = self._id_speech(lang, call.booking_id)
            return self._gather(call, call.prompt), False
        return twiml.hangup(self._says(lang, LINES[lang]["goodbye"])), True

    def _miss(self, call, key, silence):
        """One more try gone on this question. After MAX_MISSES the call ends politely."""
        call.misses = call.misses + 1 if call.miss_key == key else 1
        call.miss_key = key
        if call.misses >= MAX_MISSES:
            if call.lang is None:
                return twiml.hangup([self._say(t, lang) for t, lang in LANG_GIVE_UP]), True
            return twiml.hangup(self._says(call.lang, LINES[call.lang]["give_up"])), True
        if call.lang is None:
            return self._ask_language(call, "Sorry, I didn't catch that. माफ़ करें, समझ नहीं आया।"), False
        if silence:
            return self._gather(call, LINES[call.lang]["not_heard"] + " " + call.prompt), False
        return self._gather(call, call.prompt), False

    # ---------------------------------------------------------------- TwiML
    def _say(self, text, lang):
        voice = self.settings.voice_hi if lang == "hi" else self.settings.voice_en
        return text, voice, SAY_LANG[lang]

    def _says(self, lang, text):
        return [self._say(text, lang)]

    def _action(self, call) -> str:
        return f"{self.settings.public_url}/twilio/voice?turn={call.turn}"

    def _ask_language(self, call, prefix="") -> str:
        says = [self._say(t, lang) for t, lang in LANG_PROMPT]
        if prefix:
            says = [self._say(prefix, "en")] + says
        return twiml.gather(says, action=self._action(call), language=SAY_LANG["en"], hints="English, Hindi", dtmf=True,
                            num_digits=1)

    def _gather(self, call, text):
        question = call.snap[0] if call.snap and not call.booking_id else None
        keys = {}
        if question in KEYPAD_QUESTIONS:  # party size takes 1-2 digits and #; a restaurant (3 at most per city) or yes / no takes one
            keys = {"dtmf": True, "num_digits": None if question == "party_size" else 1}
        return twiml.gather(self._says(call.lang, text), action=self._action(call), language=SAY_LANG[call.lang],
                            hints=self._hints(call.lang, question), **keys)

    def _id_speech(self, lang, booking_id) -> str:
        return f"{LINES[lang]['id_intro']} {spell(booking_id)}. {LINES[lang]['repeat_offer']}"

    def _hints(self, lang, question=None) -> str:
        """Words the recogniser should expect: the served cities, the restaurant names and the yes / no words. The words for the
        question being asked come first, since the list is cut at MAX_HINTS."""
        first = {"party_size": NUMBER_HINTS[lang], "restaurant": NUMBER_HINTS[lang][:4], "confirm": YES_NO_HINTS[lang],
                 "cancel_confirm": YES_NO_HINTS[lang]}.get(question, [])
        words = list(first)
        words += [city_name(lang, c["id"]) for c in self.tools.store.cities()]
        words += [r["name"] for r in self.tools.store.search_restaurants(limit=100)]
        words += YES_NO_HINTS[lang]
        out, size = [], 0
        for w in dict.fromkeys(words):
            if size + len(w) + 2 > MAX_HINTS:
                break
            out.append(w)
            size += len(w) + 2
        return ", ".join(out)
