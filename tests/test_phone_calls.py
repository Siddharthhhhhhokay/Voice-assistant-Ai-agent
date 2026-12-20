"""Calls through the Twilio webhook, simulated with a signed test client: no network, no real speech."""
import logging
import re

import pytest
from fastapi.testclient import TestClient

from backend.agent.nlu import RuleExtractor
from backend.api.app import create_app
from backend.phone.settings import PhoneSettings
from tests.conftest import today
from tests.phone_util import CALLER, OTHER, SETTINGS, SID, Caller, TOKEN, parse, sign

SID2 = "CA00000000000000000000000000000002"
EN_BOOKING = ["English", "Indore", "the second one", "tomorrow", "7 pm", "four people", "Asha Rao"]
HI_BOOKING = [None, "इंदौर", "दूसरा वाला", "कल", "शाम सात बजे", "चार लोग", "आशा राव"]
ID_SPOKEN = re.compile(r"Your booking ID is: b, k, ((?:[0-9a-f], ){11}[0-9a-f])\.|आपकी बुकिंग ID है: b, k, ((?:[0-9a-f], ){11}[0-9a-f])\.")


@pytest.fixture
def app(store):
    return create_app(store=store, extractor=RuleExtractor(today), today=today, phone=SETTINGS)


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def service(app):
    return app.state.phone


def to_summary(call, lang="en", start=True):
    if start:
        call.start()
    steps = EN_BOOKING if lang == "en" else HI_BOOKING
    out = None
    for i, t in enumerate(steps):
        out = call.say(digits="2") if (lang == "hi" and i == 0) else call.say(t)
    return out


def spoken_id(text):
    m = ID_SPOKEN.search(text)
    return "bk_" + "".join((m.group(1) or m.group(2)).split(", "))


# ---------------------------------------------------------------- a whole booking
def test_a_call_books_in_english_and_reads_the_id_one_character_at_a_time(client, store, service):
    call = Caller(client)
    first = call.start()
    assert "English or Hindi" in first["text"] and "हिंदी" in first["text"] and first["gather"]["input"] == "dtmf speech"
    assert first["gather"]["numDigits"] == "1"
    out = to_summary(call, start=False)
    assert "phone number ending 0, 1, 2, 3" in out["text"] and "Sarafa Nights" in out["text"] and "@" not in out["text"]
    assert "yes or no" in out["text"] and store.count_confirmed() == 0
    c2 = call
    done = c2.say("yes")
    assert store.count_confirmed() == 1
    b = store.list_bookings()[0]
    assert (b["phone"], b["email"], b["customer_name"], b["party_size"], b["time"], b["restaurant_id"]) == (
        CALLER, "", "Asha Rao", 4, "19:00", "r002")
    bid = spoken_id(done["text"])
    assert bid == b["booking_id"]
    assert b["booking_id"] not in done["text"] and "bk_" not in done["text"]  # never "bk_...": always character by character
    assert "Say repeat to hear it again" in done["text"] and not done["hangup"] and done["gather"]
    again = c2.say("repeat")
    assert spoken_id(again["text"]) == bid and not again["hangup"]
    bye = c2.say("goodbye")
    assert bye["hangup"] and "Goodbye" in bye["text"] and store.count_confirmed() == 1
    assert len(service.calls) == 0  # our own hang-up cleaned up
    assert service.agent.graph.checkpointer.get_tuple({"configurable": {"thread_id": "call:" + SID}}) is None


def test_a_call_books_in_hindi_with_the_hindi_voice_and_gather_language(client, store):
    call = Caller(client)
    out = to_summary(call, "hi")
    assert "फ़ोन नंबर के आख़िरी चार अंक 0, 1, 2, 3" in out["text"] and "हाँ या नहीं" in out["text"]
    assert out["gather"]["language"] == "hi-IN" and out["gather"]["speechModel"] == "experimental_conversations"
    assert all(v == ("Polly.Aditi", "hi-IN") for v in out["voices"])
    assert out["gather"]["actionOnEmptyResult"] == "true" and out["gather"]["speechTimeout"] == "2" and out["gather"]["timeout"] == "5"
    assert "Sarafa Nights" in out["gather"]["hints"] and "इंदौर" in out["gather"]["hints"]
    done = call.say("हाँ")
    assert store.count_confirmed() == 1 and store.list_bookings()[0]["phone"] == CALLER
    assert spoken_id(done["text"]) == store.list_bookings()[0]["booking_id"] and "आपकी बुकिंग ID है" in done["text"]
    assert call.say("नमस्ते")["hangup"] and store.count_confirmed() == 1


def test_english_mode_uses_english_settings_and_the_voice_settings_are_used(store):
    s = PhoneSettings(TOKEN, "https://vaiu-test.example.net", voice_en="Polly.Raveena", voice_hi="Polly.Kajal")
    c = TestClient(create_app(store=store, extractor=RuleExtractor(today), today=today, phone=s))
    call = Caller(c)
    call.start()
    out = call.say("English")
    assert out["gather"]["language"] == "en-IN" and all(v == ("Polly.Raveena", "en-IN") for v in out["voices"])
    hi = Caller(c, sid=SID2)
    hi.start()
    assert all(v == ("Polly.Kajal", "hi-IN") for v in hi.say(digits="2")["voices"])


def test_the_agent_never_picks_the_restaurant_and_lists_them_by_number(client, store):
    call = Caller(client)
    call.start()
    call.say("English")
    out = call.say("Indore")
    assert "Number 1, Saffron Courtyard" in out["text"] and "Number 2, Sarafa Nights" in out["text"] and "Say its name or number" in out["text"]
    out = call.say("tomorrow")  # a date does not choose one: it is still asking for the restaurant
    assert "Number 1" in out["text"] and store.count_confirmed() == 0
    named = call.say("Bamboo Garden")
    assert "date" in named["text"].lower() or "time" in named["text"].lower()


def test_spoken_names_numbers_and_the_second_one_all_choose(client):
    for n, (said, rid) in enumerate((("Bamboo Garden", "Bamboo Garden"), ("number three", "Bamboo Garden"), ("the first one", "Saffron Courtyard"))):
        call = Caller(client, sid="CA" + str(n).zfill(30))
        call.start()
        call.say("English")
        call.say("Indore")
        call.say(said)
        call.say("tomorrow")
        call.say("7 pm")
        call.say("two")
        out = call.say("Rahul Verma")
        assert rid in out["text"], said


def test_the_caller_never_hears_web_words_and_is_never_asked_for_an_email(client):
    texts = []
    for lang in ("en", "hi"):
        call = Caller(client, sid=SID if lang == "en" else SID2)
        out = to_summary(call, lang)
        texts.append(out["text"])
    for t in texts:
        assert not re.search(r"\btyp(e|ing)\b|\btap\b|e-?mail|@|\(|\)|टाइप|ईमेल|टैप", t, re.I)


# ---------------------------------------------------------------- retries
def counting(service):
    calls = []
    real = service.agent.chat

    def chat(*a, **k):
        calls.append(a[1])
        return real(*a, **k)
    service.agent.chat = chat
    return calls


def test_a_retried_webhook_with_the_same_token_gets_the_same_answer_and_the_agent_does_not_run_again(client, store, service):
    call = Caller(client)
    to_summary(call)
    calls = counting(service)
    first = call.say("yes", headers={"I-Twilio-Idempotency-Token": "tok-yes-1"})
    assert store.count_confirmed() == 1 and calls == ["yes"]
    retried = call.repost()  # Twilio's retry: identical request, same token
    assert retried["xml"] == first["xml"] and store.count_confirmed() == 1 and calls == ["yes"]
    no_token = Caller(client)
    no_token.sid, no_token.turn = SID, str(int(call.turn) - 1)  # the same turn again but without Twilio's token header
    replay = no_token.say("yes")
    assert replay["xml"] == first["xml"] and store.count_confirmed() == 1 and calls == ["yes"]


def test_a_second_yes_later_in_the_call_does_not_book_again(client, store):
    call = Caller(client)
    to_summary(call)
    call.say("yes")
    assert call.say("yes")["hangup"]  # "yes" after the booking is not a repeat: goodbye
    assert store.count_confirmed() == 1


def test_a_retried_first_request_does_not_start_a_second_greeting_state(client, service):
    call = Caller(client)
    first = call.start()
    again = call.repost()
    assert again["xml"] == first["xml"] and len(service.calls) == 1


def test_three_identical_silences_are_not_taken_for_retries(client):
    call = Caller(client)
    call.start()
    call.say("English")
    a = call.say("")
    b = call.say("")
    assert a["xml"] != b["xml"]  # different turn numbers: each silence counts


def test_the_confirm_gate_stays_in_force_a_changed_detail_needs_a_new_yes(client, store):
    call = Caller(client)
    to_summary(call)
    changed = call.say("no, make it five people")
    assert store.count_confirmed() == 0 and "5 people" in changed["text"] and "Shall I book it" in changed["text"]
    maybe = call.say("hmm maybe")
    assert store.count_confirmed() == 0 and "yes" in maybe["text"].lower()
    call.say("yes")
    assert store.count_confirmed() == 1 and store.list_bookings()[0]["party_size"] == 5


# ---------------------------------------------------------------- silence and not understood
def test_three_empty_results_on_one_question_end_the_call_politely_and_book_nothing(client, store, service):
    call = Caller(client)
    call.start()
    call.say("English")
    call.say("Indore")  # now asking which restaurant
    one = call.say("")
    assert not one["hangup"] and "didn't hear" in one["text"] and "Number 1" in one["text"]  # asks again
    two = call.say("")
    assert not two["hangup"]
    three = call.say("")
    assert three["hangup"] and "Goodbye" in three["text"] and "call again" in three["text"]
    assert store.count_confirmed() == 0 and len(service.calls) == 0


def test_hindi_gives_up_in_hindi(client, store):
    call = Caller(client)
    call.start()
    call.say(digits="2")
    call.say("")
    call.say("")
    out = call.say("")
    assert out["hangup"] and "नमस्ते" in out["text"] and out["voices"][0][1] == "hi-IN" and store.count_confirmed() == 0


def test_a_silence_then_an_answer_starts_the_count_again(client):
    call = Caller(client)
    call.start()
    call.say("English")
    flags = [call.say("")["hangup"], call.say("")["hangup"]]  # two misses on the city question
    flags.append(call.say("Indore")["hangup"])  # answered: the next question starts with a clean count
    flags += [call.say("")["hangup"], call.say("")["hangup"], call.say("")["hangup"]]
    assert flags == [False, False, False, False, False, True]


def test_three_answers_that_do_not_help_on_the_same_question_end_the_call(client, store):
    call = Caller(client)
    call.start()
    call.say("English")
    call.say("Indore")
    outs = [call.say("blah blah"), call.say("mumble mumble"), call.say("banana")]
    assert [o["hangup"] for o in outs] == [False, False, True]
    assert store.count_confirmed() == 0


def test_the_language_question_gives_up_after_three_tries_in_both_languages(client):
    call = Caller(client)
    call.start()
    assert not call.say("mumble")["hangup"]
    assert not call.say("")["hangup"]
    out = call.say("French")
    assert out["hangup"] and "Goodbye" in out["text"] and "नमस्ते" in out["text"]


@pytest.mark.parametrize("speech,digits,lang", [("English", None, "en"), ("hindi", None, "hi"), ("हिंदी", None, "hi"), ("इंग्लिश", None, "en"),
                                                ("", "1", "en"), ("", "2", "hi"), ("one", None, "en"), ("two", None, "hi")])
def test_the_language_can_be_said_or_pressed(client, speech, digits, lang):
    call = Caller(client)
    call.start()
    out = call.say(speech, digits=digits)
    assert out["gather"]["language"] == {"en": "en-IN", "hi": "hi-IN"}[lang]


# ---------------------------------------------------------------- the end of a call
def test_a_call_that_ends_mid_booking_leaves_nothing_and_a_new_request_starts_fresh(client, store, service):
    call = Caller(client)
    to_summary(call)  # waiting for the yes
    assert len(service.calls) == 1
    status = {"CallSid": SID, "CallStatus": "completed"}
    r = call.post("/twilio/status", status)
    assert r.status_code == 204
    assert len(service.calls) == 0 and store.count_confirmed() == 0
    assert service.agent.graph.checkpointer.get_tuple({"configurable": {"thread_id": "call:" + SID}}) is None
    fresh = Caller(client)  # Twilio would not, but a stray request with that CallSid starts over: it is no "yes"
    out = fresh.say("yes", turn=7)
    assert "English or Hindi" in out["text"] and store.count_confirmed() == 0


@pytest.mark.parametrize("status", ["completed", "busy", "failed", "no-answer", "canceled"])
def test_every_final_call_status_removes_the_state(client, service, status):
    call = Caller(client)
    call.start()
    call.say("English")
    assert len(service.calls) == 1
    assert call.post("/twilio/status", {"CallSid": SID, "CallStatus": status}).status_code == 204
    assert len(service.calls) == 0


def test_a_status_that_is_not_final_keeps_the_call(client, service):
    call = Caller(client)
    call.start()
    for s in ("ringing", "in-progress", "queued"):
        assert call.post("/twilio/status", {"CallSid": SID, "CallStatus": s}).status_code == 204
    assert len(service.calls) == 1


def test_idle_calls_are_swept_after_the_ttl(store):
    now = [0.0]
    app = create_app(store=store, extractor=RuleExtractor(today), today=today, phone=SETTINGS)
    from backend.phone.service import PhoneService  # same service, with a clock we move
    svc = PhoneService(SETTINGS, app.state.tools, RuleExtractor(today), app.state.gate, today, clock=lambda: now[0])
    from backend.phone.routes import install
    app2 = create_app(store=store, extractor=RuleExtractor(today), today=today)
    install(app2, svc)
    c = TestClient(app2)
    a, b = Caller(c, sid=SID), Caller(c, sid=SID2)
    a.start()
    now[0] = 20 * 60
    b.start()
    now[0] = 35 * 60  # a is idle for 35 minutes, b for 15
    b.say("English")
    assert svc.calls.get(SID) is None and svc.calls.get(SID2) is not None
    assert svc.agent.graph.checkpointer.get_tuple({"configurable": {"thread_id": "call:" + SID}}) is None


def test_a_hangup_replays_the_same_goodbye_if_twilio_retries_the_last_request(client, store):
    call = Caller(client)
    to_summary(call)
    call.say("yes")
    bye = call.say("goodbye")
    assert bye["hangup"]
    retried = call.repost()
    assert retried["xml"] == bye["xml"] and store.count_confirmed() == 1
    assert call.post("/twilio/status", {"CallSid": SID, "CallStatus": "completed"}).status_code == 204
    assert "English or Hindi" in Caller(client).start()["text"]  # after the status callback the id is free again


@pytest.mark.parametrize("hidden", ["anonymous", "", "+266696687", "+86282452253", "15550100123", "+1"])
def test_a_hidden_caller_id_gets_a_polite_goodbye_and_no_booking(client, store, service, hidden):
    call = Caller(client, phone=hidden)
    out = call.start()
    assert out["hangup"] and "hidden number" in out["text"] and len(service.calls) == 0
    assert store.count_confirmed() == 0


def test_an_unexpected_error_in_a_turn_says_sorry_and_ends_without_booking(client, store, service, caplog):
    call = Caller(client)
    call.start()
    service.agent.chat = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom +15550100123 Asha"))
    with caplog.at_level(logging.DEBUG):
        out = call.say("English")
    assert out["hangup"] and "Nothing was booked" in out["text"] and store.count_confirmed() == 0
    assert "15550100123" not in caplog.text and "Asha" not in caplog.text and "RuntimeError" in caplog.text


# ---------------------------------------------------------------- cancel by call
def book_by_call(client, sid=SID, phone=CALLER):
    call = Caller(client, sid=sid, phone=phone)
    to_summary(call)
    done = call.say("yes")
    call.say("goodbye")
    return spoken_id(done["text"])


def test_a_call_cancels_a_booking_made_from_the_same_number_after_a_yes(client, store):
    bid = book_by_call(client)
    call = Caller(client, sid=SID2)
    call.start()
    call.say("English")
    ask = call.say("I want to cancel my booking")
    assert "booking ID" in ask["text"] and "one character at a time" in ask["text"] and not re.search(r"e-?mail", ask["text"], re.I)
    spelled = " ".join(bid[3:])
    found = call.say(f"b k {spelled}")  # speech comes in as separate characters
    assert "I found booking b, k, " in found["text"] and "Do you want to cancel it? Say yes or no." in found["text"]
    assert store.get_booking(bid)["status"] == "confirmed"
    unclear = call.say("hmm")
    assert store.get_booking(bid)["status"] == "confirmed" and "cancel" in unclear["text"]
    done = call.say("yes")
    assert store.get_booking(bid)["status"] == "cancelled" and "is cancelled" in done["text"] and done["hangup"]


def test_another_number_cannot_cancel_and_the_booking_stays(client, store):
    bid = book_by_call(client)
    call = Caller(client, sid=SID2, phone=OTHER)
    call.start()
    call.say("English")
    call.say("cancel my booking")
    first = call.say(f"bk_{bid[3:]}")
    assert "couldn't find a booking with that ID for this phone number" in first["text"] and "booking ID" in first["text"]
    assert store.get_booking(bid)["status"] == "confirmed"
    assert call.say(f"bk_{bid[3:]}")["hangup"]  # the second miss ends the cancel
    assert store.get_booking(bid)["status"] == "confirmed" and store.get_booking(bid)["phone"] == CALLER


def test_a_cancel_needs_the_yes_to_the_booking_that_was_read_out(client, store):
    bid = book_by_call(client)
    call = Caller(client, sid=SID2)
    call.start()
    call.say("English")
    call.say("cancel my booking")
    call.say(bid)
    refused = call.say("no")
    assert store.get_booking(bid)["status"] == "confirmed" and "stays as it is" in refused["text"]


# ---------------------------------------------------------------- privacy
def test_no_phone_number_speech_or_call_id_is_logged(client, caplog):
    with caplog.at_level(logging.DEBUG):
        call = Caller(client)
        to_summary(call)
        call.say("yes")
        call.say("repeat")
        call.say("goodbye")
        call.post("/twilio/voice", sig=False)  # a refused request is logged too
        other = Caller(client, sid=SID2, phone="anonymous")
        other.start()
        silent = Caller(client, sid="CA00000000000000000000000000000003")
        silent.start()
        silent.say("English")
        silent.say("")
        silent.post("/twilio/status", {"CallSid": silent.sid, "CallStatus": "completed"})
    text = caplog.text
    assert text  # something was logged
    for secret in ("15550100123", "5550100", "Asha", "Rao", "Sarafa", "four people", "7 pm", "yes", SID, SID2, TOKEN, "anonymous"):
        assert secret not in text, secret


# ---------------------------------------------------------------- spoken ids and small readers
def test_spoken_ids_are_joined_and_other_text_is_left_alone():
    from backend.phone.speech import normalize_spoken_id as n
    assert n("b k 4 3 4 3 1 4 7 a 8 5 2 3") == "bk_43431 47a8523".replace(" ", "")
    assert n("BK 4343147A8523 please") == "bk_4343147a8523 please"
    assert n("b, k, four, three, four, three, one, four, seven, a, eight, five, two, three") == "bk_4343147a8523"
    assert n("my id is bk_4343147a8523") == "my id is bk_4343147a8523"
    for plain in ("book a table for 4 people", "back 4 3 4", "b k 1 2 3", "cancel booking please", ""):
        assert n(plain) == plain
    assert n("b k 4 3 4 3 1 4 7 a 8 5 2 3 4") == "b k 4 3 4 3 1 4 7 a 8 5 2 3 4"  # a 13th character is not an id


def test_twiml_escapes_everything():
    from backend.phone import twiml
    xml = twiml.gather([("Tom & Jerry <b>\"x\"</b>", "Polly.Aditi", "en-IN")], action="https://x.example/twilio/voice?turn=1&b=2",
                       language="en-IN", hints='A & B, "C"')
    p = parse(xml)
    assert p["says"] == ['Tom & Jerry <b>"x"</b>'] and p["gather"]["hints"] == 'A & B, "C"' and p["action"].endswith("turn=1&b=2")
    assert twiml.hangup([("bye\x00", "v", "en-IN")]).count("<Hangup") == 1


def test_phone_templates_have_no_web_words():
    from backend.agent.prompts.phone_templates import TABLE
    unreachable = {"ask_email", "again_email", "chg_email", "cancel_need_email"}  # the agent never asks for an email on a call
    for lang, table in TABLE.items():
        for key, text in table.items():
            if key in unreachable:
                continue
            assert not re.search(r"\btyp(e|ing)\b|\btap\b|e-?mail|\(|\)|/|टाइप|ईमेल|टैप", text, re.I), (lang, key, text)


# ---------------------------------------------------------------- what a recogniser really writes
@pytest.mark.parametrize("lang,script", [
    ("en", ["English.", "Indore.", "The second one.", "Tomorrow.", "7 p.m.", "4 people.", "Asha Rao.", "Yes."]),
    ("en", ["English", "Indore", "Sarafa Nights.", "Tomorrow", "7:00 PM", "Four.", "My name is Asha Rao.", "Yes, please."]),
    ("hi", [None, "इंदौर।", "दूसरा वाला।", "कल।", "शाम 7 बजे।", "4 लोग।", "आशा राव।", "हाँ।"]),
    ("hi", [None, "इंदौर", "दूसरा", "कल", "शाम 7 बजे", "4 लोग", "आशा राव", "हां"]),
])
def test_capitals_full_stops_and_the_devanagari_danda_do_not_get_in_the_way(client, store, lang, script):
    call = Caller(client)
    call.start()
    for i, said in enumerate(script):
        out = call.say(digits="2") if (lang == "hi" and i == 0) else call.say(said)
    assert not out["hangup"] and store.count_confirmed() == 1
    b = store.list_bookings()[0]
    assert (b["time"], b["party_size"], b["restaurant_id"], b["phone"]) == ("19:00", 4, "r002", CALLER)


# ---------------------------------------------------------------- races and leftovers
def test_a_retry_that_waited_while_the_call_ended_gets_the_goodbye_not_a_new_greeting(client, service):
    import threading
    call = Caller(client)
    to_summary(call)
    c = service.calls.get(SID)
    got = []
    c.lock.acquire()  # the first request is still running...
    try:
        t = threading.Thread(target=lambda: got.append(service.handle_voice({"CallSid": SID, "From": CALLER}, call.turn, "")),
                             daemon=True)
        t.start()  # ...and its retry waits for it
        service._drop(c, goodbye='<Response><Say>bye</Say><Hangup/></Response>')  # the first request ended the call
    finally:
        c.lock.release()
    t.join(5)
    assert got == ['<Response><Say>bye</Say><Hangup/></Response>']


def test_nothing_said_on_a_call_is_kept_after_it_ends_not_even_for_a_retry(client, service):
    call = Caller(client)
    to_summary(call)
    answer = call.say("yes", headers={"I-Twilio-Idempotency-Token": "tok-after-1"})
    assert "Your booking ID" in answer["text"]
    the_request = call.request
    call.post("/twilio/status", {"CallSid": SID, "CallStatus": "completed"})
    call.request = the_request
    again = call.repost()  # the same request and token after the call state went: a new call, not the old answer
    assert "English or Hindi" in again["text"] and "Your booking ID" not in again["text"]
