"""A value only a language model gave (and the user's words do not support) is read back before anything can be booked.

The read-back is the first sentence of the summary, in English and in Hindi, on the web and on a phone call. The confirm gate,
the proposal hash and the idempotent booking are not changed by it: a yes to that summary is the confirmation.
No network: the model is a fake client that answers from a script.
"""
import itertools
import json
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.agent.confirm import ConfirmationGate
from backend.agent.graph import READ_BACK_ORDER, BookingAgent, heard_unverified, track
from backend.agent.nlu import RuleExtractor
from backend.agent.prompts.phone_templates import say_phone
from backend.agent.prompts.templates import readback, say
from backend.agent.tools import BookingTools
from backend.api.app import create_app
from backend.booking.store import BookingStore
from backend.llm.groq_extractor import GroqExtractor
from tests.conftest import today
from tests.phone_util import SETTINGS, Caller

# What the model says for the first message. It has no date: since 2026-12-21 a date only the model found is never used (it is
# dropped and the agent asks), so a date is never read back; MODEL_DATE is for the tests about exactly that.
MODEL = {"time": "20:00", "party_size": 4, "customer_name": "Meera Shah", "city": "indore"}
MODEL_DATE = "2026-12-17"
READ_BACK_FIELDS = ["time", "party_size", "customer_name"]  # the slots a model value can still get in as "unverified" in these flows
# the spoken forms the read-back must contain
SPOKEN = {
    "en": {"city": "Indore", "date": "Thursday 17 December", "time": "8:00 pm", "party_size": "4 people", "customer_name": "Meera Shah"},
    "hi": {"city": "इंदौर", "date": "गुरुवार 17 दिसंबर", "time": "रात 8:00 बजे", "party_size": "4 लोगों के लिए", "customer_name": "मीरा शाह"},
}
HI_MODEL = {**MODEL, "customer_name": "मीरा शाह"}
ANSWERS = {  # what the user says to each question the agent asks
    "en": {"first": "table please", "city": "Indore", "restaurant": "the second one", "date": "tomorrow", "time": "7 pm",
           "party_size": "four people", "customer_name": "Asha Rao", "email": "asha@example.com"},
    "hi": {"first": "टेबल चाहिए", "city": "इंदौर", "restaurant": "दूसरा वाला", "date": "कल", "time": "शाम सात बजे",
           "party_size": "चार लोग", "customer_name": "आशा राव", "email": "asha@example.com"},
}
INTRO = {"en": "Please check what I heard: ", "hi": "कृपया जांच लें कि मैंने सही सुना: "}


class ScriptedClient:
    """A fake Groq client: the JSON it answers is looked up by the user's message; anything else gets {}."""

    def __init__(self, script):
        self.script, self.calls = script, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        user = kw["messages"][1]["content"]
        self.calls.append(user)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.script.get(user, {}))))])


def make_agent(script, store=None):
    store = store or BookingStore(":memory:")
    gate = ConfirmationGate()
    tools = BookingTools(store, gate, today)
    ex = GroqExtractor(today, client=ScriptedClient(script))
    return BookingAgent(tools, ex, gate, today, choose_restaurant=True), store, ex


def to_summary(agent, lang, sid="u1"):
    """The user's first message gives the model its chance; then every question is answered with plain words the rules read."""
    a = ANSWERS[lang]
    out = agent.chat(sid, a["first"])
    for _ in range(12):
        if out["stage"] == "awaiting_confirm":
            return out
        out = agent.chat(sid, a[out["asking"]])
    raise AssertionError(out["reply"])


# ---------------------------------------------------------------- the read-back text
@pytest.mark.parametrize("lang", ["en", "hi"])
def test_the_readback_sentence(lang):
    slots = {"city": "indore", "date": "2026-12-17", "time": "20:00", "party_size": 4, "customer_name": "Meera Shah"}
    line = readback(lang, slots, ["date", "time", "party_size"])
    assert line == {"en": "Please check what I heard: Thursday 17 December at 8:00 pm, for 4 people.",
                    "hi": "कृपया जांच लें कि मैंने सही सुना: गुरुवार 17 दिसंबर रात 8:00 बजे, 4 लोगों के लिए।"}[lang]
    assert readback(lang, {**slots, "customer_name": SPOKEN[lang]["customer_name"]}, ["customer_name"]).endswith(
        {"en": "under the name Meera Shah.", "hi": "नाम मीरा शाह।"}[lang])
    assert readback(lang, {**slots, "party_size": 1}, ["party_size"]).startswith(INTRO[lang])


def test_the_readback_says_only_what_is_unverified_and_set():
    slots = {"city": "indore", "date": "2026-12-17", "time": "20:00", "party_size": 4}
    assert readback("en", slots, ["time"]) == "Please check what I heard: at 8:00 pm."
    assert readback("en", slots, ["customer_name", "cuisine"]) == "Please check what I heard: ."  # not set: nothing to say
    assert heard_unverified(["time", "customer_name"], slots) == ["time"]  # a slot that is gone is not read back
    assert heard_unverified(["cuisine"], {"cuisine": "thai", "restaurant_id": "r001"}) == []  # the user chose the restaurant


def test_a_language_without_the_lines_is_read_back_in_english():
    assert readback("hinglish", {"time": "20:00"}, ["time"]) == readback("en", {"time": "20:00"}, ["time"])
    assert say_phone("en", "rb_intro", heard="x") == say("en", "rb_intro", heard="x")


def test_track_adds_what_only_a_model_gave_and_drops_what_the_rules_read():
    assert track([], {"time": "20:00", "unverified": ["time"]}) == ["time"]
    assert track(["time"], {"time": "19:00", "unverified": []}) == []  # the user said it again, the rules read it
    assert track(["time"], {"party_size": 2, "unverified": []}) == ["time"]  # not mentioned: unchanged
    assert track(["time"], {"party_size": 2}) == ["time"] and track(["time"], {"time": "21:00"}) == []  # an edit in the card


# ---------------------------------------------------------------- the summary always carries it: web, English and Hindi
@pytest.mark.parametrize("lang", ["en", "hi"])
def test_an_unverified_value_is_in_the_summary_before_the_booking(lang):
    model = MODEL if lang == "en" else HI_MODEL
    agent, store, _ = make_agent({ANSWERS[lang]["first"]: model})
    out = to_summary(agent, lang)
    spoken = SPOKEN[lang]
    assert out["stage"] == "awaiting_confirm" and out["booking"] is None and store.count_confirmed() == 0
    # the model also gave a city; choosing a restaurant by name settled it, so the city is not read back
    assert out["unverified"] == [k for k in READ_BACK_ORDER if k in out["unverified"]] and set(out["unverified"]) == set(READ_BACK_FIELDS)
    head = out["reply"].split("।" if lang == "hi" else ". ")[0]
    assert out["reply"].startswith(INTRO[lang])
    for k in out["unverified"]:
        assert spoken[k] in head, k
    p = out["proposal"]
    assert (p["date"], p["time"], p["party_size"], p["customer_name"]) == ("2026-12-15", "20:00", 4, spoken["customer_name"])  # the date: the user's "tomorrow"
    done = agent.chat("u1", {"en": "yes", "hi": "हाँ"}[lang])
    assert done["stage"] == "done" and store.count_confirmed() == 1 and done["unverified"] == []
    b = store.list_bookings()[0]
    assert (b["date"], b["time"], b["party_size"], b["customer_name"]) == ("2026-12-15", "20:00", 4, spoken["customer_name"])


@pytest.mark.parametrize("lang", ["en", "hi"])
@pytest.mark.parametrize("fields", [c for n in range(1, 4) for c in itertools.combinations(READ_BACK_FIELDS, n)])
def test_a_summary_with_unverified_fields_always_has_the_readback_line(lang, fields):
    """A yes to a summary without the read-back cannot happen: every proposal with unverified fields is shown with it, for any mix."""
    model = {k: (HI_MODEL if lang == "hi" else MODEL)[k] for k in fields}
    agent, store, _ = make_agent({ANSWERS[lang]["first"]: model})
    out = to_summary(agent, lang)
    assert out["stage"] == "awaiting_confirm" and set(out["unverified"]) == set(fields)
    head = out["reply"].split("।" if lang == "hi" else ". ")[0]
    assert head.startswith(INTRO[lang])
    for k in fields:
        assert SPOKEN[lang][k] in head
    for k in {"date", *READ_BACK_FIELDS} - set(fields):
        assert SPOKEN[lang][k] not in head  # said by the user in words the rules read: verified, not read back
    assert store.count_confirmed() == 0


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_a_model_date_is_never_read_back_because_it_is_never_taken(lang):
    """User decision 2026-12-21: a date only the model found is dropped, so there is no date to read back; the user is asked for it."""
    agent, store, ex = make_agent({ANSWERS[lang]["first"]: {"date": MODEL_DATE, "time": "20:00"}})
    first = agent.chat("u1", ANSWERS[lang]["first"])
    assert first["slots"]["date"] is None and "date" not in first["unverified"]
    assert ex.stats["model_only_dates_dropped"][0]["model"] == MODEL_DATE
    out = to_summary(agent, lang)
    assert out["unverified"] == ["time"] and out["proposal"]["date"] == "2026-12-15"  # the user's own "tomorrow", not the model's date
    assert SPOKEN[lang]["date"] not in out["reply"] and "2026-12-17" not in json.dumps(out["proposal"])
    assert "date" not in READ_BACK_FIELDS and store.count_confirmed() == 0


def test_with_nothing_unverified_the_summary_is_exactly_as_before():
    agent, _, _ = make_agent({})
    out = to_summary(agent, "en")
    assert out["unverified"] == [] and out["reply"].startswith("Please confirm: Sarafa Nights in Indore")
    assert "check what I heard" not in out["reply"]


def test_the_readback_comes_before_the_notes_and_the_change_acknowledgement():
    agent, _, _ = make_agent({"table please": {"time": "20:00", "customer_name": "Meera Shah", "party_size": 4}})
    out = to_summary(agent, "en")
    out = agent.chat("u1", "make it 5 people")
    assert out["stage"] == "awaiting_confirm" and out["reply"].startswith(INTRO["en"])
    assert "Okay, 5 guests. Please confirm" in out["reply"]
    assert out["unverified"] == ["time", "customer_name"]  # the user said the head count: that one is verified now
    assert "for 5 people" not in out["reply"].split("Okay, ")[0]


# ---------------------------------------------------------------- the gate is untouched
def test_a_yes_to_the_summary_books_once_and_a_retry_cannot_book_twice():
    agent, store, _ = make_agent({"table please": MODEL})
    to_summary(agent, "en")
    first = agent.chat("u1", "yes")
    assert first["stage"] == "done" and store.count_confirmed() == 1
    agent.chat("u1", "yes")  # a retried yes starts nothing and books nothing
    assert store.count_confirmed() == 1


def test_nothing_is_booked_without_a_yes_even_when_everything_is_unverified():
    agent, store, _ = make_agent({"table please": MODEL})
    out = agent.chat("u1", "table please")
    for _ in range(8):
        assert out["booking"] is None and store.count_confirmed() == 0
        if out["stage"] == "awaiting_confirm":
            break
        out = agent.chat("u1", ANSWERS["en"][out["asking"]])
    for text in ["hmm", "maybe", "what", "ok whatever"]:
        out = agent.chat("u1", text)
        assert out["booking"] is None and store.count_confirmed() == 0
    assert out["stage"] == "awaiting_confirm"


def test_a_model_value_added_to_a_plain_yes_neither_changes_nor_blocks_the_booking():
    """The model may "hear" a name in a bare yes. That must not void the summary the user just agreed to, and must not be booked."""
    agent, store, ex = make_agent({"table please": MODEL, "yes": {"customer_name": "John Smith", "time": "22:00", "party_size": 9}})
    to_summary(agent, "en")
    done = agent.chat("u1", "yes")
    assert done["stage"] == "done"
    b = store.list_bookings()[0]
    assert (b["customer_name"], b["time"], b["party_size"]) == ("Meera Shah", "20:00", 4)
    assert ex._client.calls[-1] == "yes"  # the model was asked, and its answer was ignored


def test_a_changed_detail_voids_the_summary_and_the_new_one_reads_back_what_is_still_unverified():
    agent, store, _ = make_agent({"table please": MODEL})
    first = to_summary(agent, "en")
    out = agent.chat("u1", "make it 8:30 pm")
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["time"] == "20:30" and out["booking"] is None
    assert "at 8:00 pm" not in out["reply"] and "at 8:30 pm" not in out["reply"].split("Please confirm")[0]  # the user said this time
    assert "for 4 people" in out["reply"].split("Please confirm")[0] and out["unverified"] == ["party_size", "customer_name"]
    assert first["proposal"]["time"] == "20:00" and store.count_confirmed() == 0
    assert agent.chat("u1", "yes")["stage"] == "done"
    assert store.list_bookings()[0]["time"] == "20:30"


def test_an_unclear_answer_repeats_the_readback_with_the_reconfirm_question():
    agent, store, _ = make_agent({"table please": MODEL})
    to_summary(agent, "en")
    out = agent.chat("u1", "hmm not sure")
    assert out["reply"].startswith(INTRO["en"]) and "Say yes to confirm" in out["reply"] and out["booking"] is None
    assert set(out["unverified"]) == set(READ_BACK_FIELDS)


def test_the_user_stating_a_slot_again_clears_it_from_the_set():
    agent, _, _ = make_agent({"table please": MODEL})
    to_summary(agent, "en")
    out = agent.chat("u1", "8 pm")  # the same time, now read by the rules
    assert "time" not in out["unverified"] and out["stage"] == "awaiting_confirm"
    out = agent.chat("u1", "4 people")
    assert out["unverified"] == ["customer_name"]


def test_an_edit_in_the_card_is_the_users_own_value():
    agent, store, _ = make_agent({"table please": MODEL})
    to_summary(agent, "en")
    out = agent.chat("u1", "", {"party_size": 6})
    assert out["stage"] == "awaiting_confirm" and out["proposal"]["party_size"] == 6 and "party_size" not in out["unverified"]
    assert out["booking"] is None and store.count_confirmed() == 0


# ---------------------------------------------------------------- the chat reply
def test_the_chat_reply_carries_the_unverified_names_for_the_card():
    store = BookingStore(":memory:")
    ex = GroqExtractor(today, client=ScriptedClient({"table please": MODEL}))
    client = TestClient(create_app(store=store, extractor=ex, today=today))
    j = client.post("/api/agent/chat", json={"session_id": "w1", "text": "table please"}).json()
    assert j["unverified"] == ["city", "time", "party_size", "customer_name"] and "tool_log" not in j  # the card marks them
    j = client.post("/api/agent/chat", json={"session_id": "w1", "text": "the second one"}).json()
    assert j["unverified"] == ["time", "party_size", "customer_name"]  # naming the restaurant settled the city
    rules = TestClient(create_app(store=BookingStore(":memory:"), extractor=RuleExtractor(today), today=today))
    j = rules.post("/api/agent/chat", json={"session_id": "w2", "text": "table for 2 in Pune tomorrow at 8 pm"}).json()
    assert j["unverified"] == []


# ---------------------------------------------------------------- a phone call
def phone_app(script, store):
    ex = GroqExtractor(today, client=ScriptedClient(script))
    return TestClient(create_app(store=store, extractor=ex, today=today, phone=SETTINGS))


# the caller gives the date herself ("tomorrow"): the model's date is never used, so the agent asks for it
PHONE_SAYS = {"en": ["English", "Indore", "the second one", "tomorrow", "Asha Rao"], "hi": [None, "इंदौर", "दूसरा वाला", "कल", "आशा राव"]}
PHONE_READBACK = {
    "en": "Please check what I heard: at 8:00 pm, for 4 people.",
    "hi": "कृपया जांच लें कि मैंने सही सुना: रात 8:00 बजे, 4 लोगों के लिए।",
}


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_on_a_call_the_readback_is_said_before_the_summary_and_nothing_is_booked_before_the_yes(lang):
    store = BookingStore(":memory:")
    city = PHONE_SAYS[lang][1]
    client = phone_app({city: {"date": MODEL_DATE, "time": "20:00", "party_size": 4}}, store)
    call = Caller(client)
    call.start()
    out = None
    for i, t in enumerate(PHONE_SAYS[lang]):
        out = call.say(digits="2") if (lang == "hi" and i == 0) else call.say(t)
    text = out["text"]
    assert text.startswith(PHONE_READBACK[lang]), text
    assert ("phone number ending 0, 1, 2, 3" if lang == "en" else "फ़ोन नंबर के आख़िरी चार अंक 0, 1, 2, 3") in text
    assert store.count_confirmed() == 0 and "@" not in text
    unclear = call.say("hmm" if lang == "en" else "शायद")
    assert unclear["text"].startswith(PHONE_READBACK[lang].split(":")[0]) and store.count_confirmed() == 0
    call.say("yes" if lang == "en" else "हाँ")
    assert store.count_confirmed() == 1
    b = store.list_bookings()[0]
    assert (b["date"], b["time"], b["party_size"], b["phone"]) == ("2026-12-15", "20:00", 4, "+15550100123")  # the date is the caller's "tomorrow"


def test_on_a_call_a_model_value_in_a_plain_yes_is_ignored():
    store = BookingStore(":memory:")
    client = phone_app({"Indore": {"date": MODEL_DATE, "time": "20:00", "party_size": 4}, "yes": {"customer_name": "John Smith"}}, store)
    call = Caller(client)
    call.start()
    for t in PHONE_SAYS["en"]:
        call.say(t)
    call.say("yes")
    assert [b["customer_name"] for b in store.list_bookings()] == ["Asha Rao"]


# ---------------------------------------------------------------- a plain yes is never given details by the model, in any node
BOOKED = ["table for four in Indore tomorrow at 7 pm", "the second one", "Asha Rao", "asha@example.com", "yes"]


def book_one(agent, sid="b1"):
    out = None
    for t in BOOKED:
        out = agent.chat(sid, t)
    assert out["stage"] == "done"
    return out["booking"]["booking_id"]


def test_a_yes_to_the_cancel_read_back_cancels_even_if_the_model_adds_details_to_it():
    junk = {"party_size": 4, "date": "2026-12-20", "city": "pune", "time": "20:00", "booking_id": "bk_aaaaaaaaaaaa", "customer_name": "John Smith"}
    agent, store, _ = make_agent({"yes": junk})
    bid = book_one(agent)
    assert store.count_confirmed() == 1
    out = agent.chat("c1", "cancel my booking")
    out = agent.chat("c1", bid)
    out = agent.chat("c1", "asha@example.com")
    assert out["asking"] == "cancel_confirm" and "Do you want to cancel it" in out["reply"]
    out = agent.chat("c1", "yes")  # the model "hears" a head count, a date, a city and another booking id in it
    assert out["cancelled_booking_id"] == bid and store.count_confirmed() == 0


def test_a_model_booking_id_alone_never_cancels_without_the_read_back_and_a_yes():
    agent, store, _ = make_agent({"cancel my booking": {"booking_id": "bk_aaaaaaaaaaaa"}})
    bid = book_one(agent)
    out = agent.chat("c2", "cancel my booking")  # the rules read the cancel; the model adds an id the user never said
    assert out["cancelled_booking_id"] is None and store.count_confirmed() == 1
    agent.chat("c2", bid)
    out = agent.chat("c2", "asha@example.com")
    assert out["asking"] == "cancel_confirm" and store.count_confirmed() == 1  # the booking is read back and waits for a yes
    assert agent.chat("c2", "no")["cancelled_booking_id"] is None and store.count_confirmed() == 1


def test_the_default_agent_reads_back_a_model_only_city_and_cuisine():
    """The agent the evals drive picks the restaurant itself (choose_restaurant=False): the city and cuisine then matter.
    The model's date is dropped (2026-12-21), so the agent asks for the date and the user's own is not read back."""
    script = {"book something nice": {"city": "indore", "cuisine": "chinese", "date": MODEL_DATE, "time": "20:00", "party_size": 4}}
    store = BookingStore(":memory:")
    gate = ConfirmationGate()
    agent = BookingAgent(BookingTools(store, gate, today), GroqExtractor(today, client=ScriptedClient(script)), gate, today)
    out = agent.chat("d1", "book something nice")
    assert out["asking"] == "date" and out["slots"]["date"] is None  # the model's date was not taken
    out = agent.chat("d1", "tomorrow")
    out = agent.chat("d1", "Asha Rao")
    out = agent.chat("d1", "asha@example.com")
    assert out["stage"] == "awaiting_confirm" and out["unverified"] == ["city", "cuisine", "time", "party_size"]
    head = out["reply"].split(". ")[0]
    assert head.startswith(INTRO["en"]) and "in Indore" in head and "Chinese food" in head and "at 8:00 pm" in head
    assert "December" not in head and out["proposal"]["date"] == "2026-12-15"
    assert store.count_confirmed() == 0
    assert agent.chat("d1", "yes")["stage"] == "done"


def test_parse_leaves_a_model_only_value_out_of_the_form():
    """The booking form's Send button is a confirmation and reads nothing back, so the form never gets a value only a model gave."""
    script = {"Delhi please, name Rahul Sharma": {"date": "2026-12-20", "time": "20:00", "party_size": 4, "customer_name": "Rahul Sharma"}}
    ex = GroqExtractor(today, client=ScriptedClient(script))
    client = TestClient(create_app(store=BookingStore(":memory:"), extractor=ex, today=today))
    parsed = client.post("/api/parse", json={"text": "Delhi please, name Rahul Sharma"}).json()["parsed"]
    assert parsed == {"customerName": "Rahul Sharma", "city": "delhi"}  # the name and city are in the words: kept; the rest was a guess


# ---- user decision 2026-12-21: a value only the model heard fills gaps, it never replaces what the user already said ----
def _fake_agent(model_answers):
    """An agent whose model 'hears' the given slots on every turn; the rules still run as usual."""
    from datetime import date as _d
    from backend.agent.confirm import ConfirmationGate
    from backend.agent.graph import BookingAgent
    from backend.agent.tools import BookingTools
    from backend.booking.store import BookingStore
    from backend.llm.groq_extractor import GroqExtractor
    import json as _json

    class Fake(GroqExtractor):
        def __init__(self, today):
            super().__init__(today, client=object())

        def _complete(self, system, user):
            return _json.dumps(model_answers)

    today = lambda: _d(2026, 12, 14)  # noqa: E731
    store, gate = BookingStore(":memory:"), ConfirmationGate()
    return BookingAgent(BookingTools(store, gate, today), Fake(today), gate, today), store


def test_a_model_only_value_never_replaces_what_the_user_said():
    agent, store = _fake_agent({"party_size": 6})  # the model keeps 'hearing' 6
    agent.chat("u1", "table for 4 in Pune tomorrow at 8 pm")
    agent.chat("u1", "Asha Rao")  # the model says 6 here; the user said 4 before
    out = agent.chat("u1", "asha@example.com")
    assert out["stage"] == "awaiting_confirm" and out["slots"]["party_size"] == 4
    assert "party_size" not in (out.get("unverified") or [])  # the user's own 4 is not flagged as uncertain
    assert agent.chat("u1", "yes")["stage"] == "done"
    assert [b["party_size"] for b in store.list_bookings()] == [4]


def test_a_model_only_value_still_fills_an_empty_slot_and_is_read_back():
    agent, store = _fake_agent({"party_size": 6})
    agent.chat("u2", "table in Pune tomorrow at 8 pm")  # no party size from the user
    agent.chat("u2", "Asha Rao")
    out = agent.chat("u2", "asha@example.com")
    assert out["slots"]["party_size"] == 6 and "party_size" in out["unverified"]
    assert out["reply"].startswith("Please check what I heard") and "6 people" in out["reply"]
    assert store.count_confirmed() == 0  # nothing booked before the yes


def test_the_model_repeating_its_own_guess_never_makes_it_verified():
    agent, store = _fake_agent({"party_size": 6})  # the model says 6 on every turn; the user never gives a number
    for t in ["table in Pune tomorrow at 8 pm", "Asha Rao", "asha@example.com"]:
        out = agent.chat("u4", t)
    assert out["slots"]["party_size"] == 6 and "party_size" in out["unverified"]
    assert out["reply"].startswith("Please check what I heard")


def test_at_the_summary_a_model_only_value_does_not_void_or_change_the_booking():
    answers = {}
    agent, store = _fake_agent(answers)
    agent.chat("u3", "table for 4 in Pune tomorrow at 8 pm")
    agent.chat("u3", "Asha Rao")
    assert agent.chat("u3", "asha@example.com")["stage"] == "awaiting_confirm"
    answers["party_size"] = 6  # from now on the model 'hears' 6
    out = agent.chat("u3", "hmm let me think")  # not a yes, and the rules read no change
    assert out["stage"] == "awaiting_confirm" and out["slots"]["party_size"] == 4
    assert agent.chat("u3", "yes")["stage"] == "done" and [b["party_size"] for b in store.list_bookings()] == [4]
