"""LangGraph booking agent.

One graph invocation handles one user turn; a checkpointer keeps the state
between turns (keyed by session id).

  START -> route
  route -> confirm      when a proposal is waiting for the user's answer
  route -> understand   otherwise
  understand -> cancel | plan | END
  plan -> END           asks for a missing slot, or shows the proposal (stage becomes awaiting_confirm)
  cancel -> END         looks the booking up and reads it back, or cancels after the user's own yes
  confirm -> book       ONLY when the user clearly said yes to the proposal that was shown
  confirm -> plan       when the user changed a detail
  confirm -> END        no / unclear
  book -> END

With choose_restaurant=True (the web app) the agent never picks a restaurant: it lists the ones in the city and the user
chooses by name, number ("the second one") or by tapping. The default keeps the old behaviour, where the agent takes the
first free restaurant (the evals and old tests rely on that).

With phone=True (calls, needs choose_restaurant=True) the contact is the caller's phone number, which the call layer passes
to chat() and which the agent never asks for: there is no email slot, the summary says "phone ending 1234", a cancel is
looked up by booking id plus that same number, and the replies come from the phone templates (nothing to type or tap).
The web path (phone=False) is unchanged.

Unverified values: when a language model (cloud or local mode) fills a slot the rules could not read and the user's words do not
support it, the value is used but its slot name is kept in state["unverified"] until the user states that slot again and the rules
read it, or changes it. The summary then starts with a read-back of each such value ("Please check what I heard: ..."). The
confirm gate, the proposal hash and the idempotent booking are not touched by this: a yes to that summary is the confirmation.

`book` is reachable only through the `confirm` node's yes edge, and the book
tool independently refuses without a confirmation for the same proposal.
"""
import re
from datetime import date as _date
from typing import Callable, Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from backend.agent.choose import match_restaurant, pick_index
from backend.agent.confirm import ConfirmationGate, cancel_intent, classify, leave_intent
from backend.agent.nlu import keep_language
from backend.agent.nlu_who import split_email
from backend.agent.nlu_when import number_kind, number_reading, resolve_option
from backend.agent.prompts.phone_templates import say_phone, spell
from backend.agent.prompts.templates import ack_change, guests, readback, say as _say, spoken_date
from backend.agent.tools import BookingTools
from backend.booking import browse
from backend.booking.seed import SLOT_GRID
from backend.booking.idempotency import idempotency_key, proposal_hash

REQUIRED = ["city", "date", "time", "party_size", "customer_name", "email"]
REQUIRED_CHOOSING = ["city", "restaurant_id", "date", "time", "party_size", "customer_name", "email"]
SLOT_KEYS = ["city", "restaurant_id", "cuisine", "date", "time", "party_size", "customer_name", "email"]
PROPOSAL_SLOTS = SLOT_KEYS
DETAIL_SLOTS = ("city", "date", "time", "party_size", "cuisine", "restaurant_id")  # what a new booking request says
READ_BACK_ORDER = ("city", "cuisine", "date", "time", "party_size", "customer_name")
MAX_BOOK_ATTEMPTS = 3
MAX_CANCEL_MISSES = 2
BOOKING_ID = re.compile(r"\bbk_[0-9a-f]{12}\b", re.I)


class AgentState(TypedDict, total=False):
    session_id: str
    user_text: str
    lang: str
    slots: dict
    asking: Optional[str]
    date_options: Optional[list]  # two ISO dates the user has to choose between
    updates: dict  # details the user edited directly in the UI this turn, already validated
    alternatives: list  # free times offered this turn
    cancelled_booking_id: Optional[str]  # set on the turn that cancelled a booking
    misses: int  # turns in a row that did not answer the question
    stage: str  # collecting | awaiting_confirm | cancelling | done
    proposal: Optional[dict]
    confirmed: bool
    confirmation_id: Optional[str]
    booking: Optional[dict]
    reply: str
    cancel_booking_id: Optional[str]
    cancel_target: Optional[dict]  # the booking read back to the user, waiting for their yes to cancel it
    cancel_confirmed: bool
    cancel_misses: int  # id and email pairs in a row that matched no booking
    phone: Optional[str]  # phone calls: the caller's number (E.164), given by the call layer, never by the user's words
    force_lang: Optional[str]  # phone calls: the language chosen at the start of the call; replies never switch away from it
    refused_city: Optional[str]  # a city without restaurants that the user named this turn
    offered: list  # restaurant ids shown to the user, in the order shown
    offer_time: Optional[str]  # the time that was full, kept while other restaurants are offered for it
    time_options: list  # free times offered, so "the first one" can pick one
    tool_log: list  # (tool name, ok, error code), no argument values
    change_note: Optional[str]  # "Okay, 5 guests.": what the user just changed at the summary, said before the new summary
    number_choice: Optional[dict]  # {"n", "time"}: the user said a bare number at the summary and was asked "guests or that time?"
    unverified: list  # slot names whose value only a language model gave and the user's own words do not support (read back in the summary)


def _log(state, name, res):
    return state.get("tool_log", []) + [(name, res.ok, res.error.code if res.error else None)]


def track(previous, extracted: dict) -> list:
    """The unverified slot names after a turn: a slot the user states this turn leaves the set when the rules (or the user's own
    edit) gave it, and joins it when only a model did. Slots not mentioned this turn keep their state."""
    flagged, out = set(extracted.get("unverified") or []), set(previous or [])
    for k in SLOT_KEYS:
        if extracted.get(k) is not None:
            out.add(k) if k in flagged else out.discard(k)
    return sorted(out)


def plain_answer(text: str) -> bool:
    """A bare yes, or a short no with no number in it: it carries no detail for the booking."""
    verdict = classify(text)
    return verdict == "yes" or (verdict == "no" and len(text.split()) <= 3 and not re.search(r"\d", text))


def heard_unverified(unverified, slots: dict) -> list:
    """The slots to read back: unverified, still set, and part of what is being booked (a cuisine does not matter once the user has
    chosen the restaurant). In the order the summary reads them."""
    return [k for k in READ_BACK_ORDER if k in (unverified or []) and slots.get(k) and not (k == "cuisine" and slots.get("restaurant_id"))]


def build_graph(tools: BookingTools, extractor, gate: ConfirmationGate, today: Callable[[], _date] = _date.today,
                choose_restaurant: bool = False, phone: bool = False):
    if phone and not choose_restaurant:
        raise ValueError("phone mode needs choose_restaurant=True: on a call the caller names the restaurant")
    required = REQUIRED_CHOOSING if choose_restaurant else REQUIRED
    if phone:
        required = [k for k in required if k != "email"]  # the caller's number is the contact
    say = say_phone if phone else _say  # phone replies never ask to type or tap

    def served():
        return [c["id"] for c in tools.store.cities()]

    def city_restaurants(city, cuisine=None):
        res = tools.call("search_restaurants", {"city": city, "cuisine": cuisine, "limit": 20})
        return res.data["restaurants"] if res.ok else []

    def is_free(r, slots):
        """True or False for that restaurant at the date and time asked, None when it cannot be checked."""
        res = tools.call("check_availability", {"restaurant_id": r["id"], "date": slots["date"], "time": slots["time"],
                                                "party_size": slots.get("party_size") or 1})
        return res.data["available"] if res.ok else None
    def note_for(lang, old, new):
        """"Okay, 5 guests." for what differs between the slots before and after a correction, in the user's language."""
        changes = {k: new[k] for k in ("city", "cuisine", "date", "time", "party_size", "customer_name", "email")
                   if new.get(k) is not None and new.get(k) != old.get(k)}
        r = tools.store.get_restaurant(new["restaurant_id"]) if new.get("restaurant_id") and new.get("restaurant_id") != old.get("restaurant_id") else None
        if r:
            changes.pop("city", None)
            changes["restaurant"] = r["name"]
        return ack_change(lang, changes)

    def on_grid_of(restaurant_id):
        """Is "HH:MM" a time that restaurant takes bookings for? (the slot grid, inside its opening hours)"""
        r = tools.store.get_restaurant(restaurant_id) if restaurant_id else None
        open_, close = (r["hours"]["open"], r["hours"]["close"]) if r else ("00:00", "24:00")
        return lambda t: t in SLOT_GRID and open_ <= t < close

    def number_question(lang, pending):
        return say(lang, "ask_number_kind", guests=guests(lang, pending["n"]), time=pending["time"])

    def bare_number_turn(state, slots, restaurant_id):
        """A reply at the summary that is only a number ("no, make it five", "make it 6", "5"). Guests or time? When it can only
        be one, the slot changes; when it can be both, the user is asked, and the summary is withdrawn so that no "yes" can book
        what was shown before. Returns the update for the graph, {"same": True} when it names what is already there, or None."""
        lang = state["lang"]
        reading = number_reading(state["user_text"], on_grid_of(restaurant_id))
        if reading is None:
            return None
        if reading[0] == "ask":
            pending = {"n": reading[1], "time": reading[2], "restaurant_id": restaurant_id}
            return {"reply": number_question(lang, pending), "stage": "collecting", "proposal": None, "confirmed": False,
                    "number_choice": pending, "asking": None, "misses": 0}
        if reading[0] == "range":
            return {"reply": say(lang, "again_party_size"), "stage": "collecting", "proposal": None, "confirmed": False,
                    "number_choice": None, "asking": "party_size", "misses": 0}
        key = "party_size" if reading[0] == "party" else "time"
        if slots.get(key) == reading[1]:
            return {"same": True}
        new = {**slots, key: reading[1]}
        return {"slots": new, "stage": "collecting", "proposal": None, "confirmed": False, "number_choice": None, "misses": 0,
                "change_note": note_for(lang, slots, new), "unverified": without(state, key)}

    def without(state, *keys):
        """The unverified slots of this conversation, minus the ones the user has just settled."""
        return [k for k in state.get("unverified") or [] if k not in keys]

    def route(state):
        # a fresh turn: nothing is confirmed yet
        prev = state.get("lang")
        words, _email = split_email(state["user_text"])  # "karan at the rate gmail dot com" says nothing about the language
        detected = keep_language(words, prev) if words.strip() else prev or "en"
        if state.get("force_lang"):
            detected = state["force_lang"]  # a call keeps the language the caller chose
        return {"confirmed": False, "reply": "", "booking": None, "tool_log": [], "alternatives": [], "cancelled_booking_id": None, "lang": detected,
                "slots": state.get("slots") or {}, "refused_city": None, "cancel_confirmed": False, "change_note": None}

    def named_restaurant(state, text, extracted, asking):
        """The restaurant the user chose this turn: one of the offered ones by number or part of its name, or any by full name."""
        if not choose_restaurant or asking in ("customer_name", "email", "booking_id", "cancel_confirm"):
            return None
        everyone = city_restaurants(None)
        offered = [r for i in state.get("offered") or [] for r in everyone if r["id"] == i]
        found = None
        if asking == "restaurant" and offered:
            i = pick_index(text, len(offered))
            found = offered[i] if i is not None else None
        if not found and offered and asking in ("restaurant", "time"):
            found = match_restaurant(text, offered, partial=True)
        found = found or match_restaurant(text, everyone)
        if not found or (extracted.get("city") and extracted["city"] != found["city"]):
            return None
        taken = set((extracted.get("customer_name") or "").lower().split())
        if taken & set(found["name"].lower().split()):
            return None  # "Chandni Rao" is a name, not Chandni Tandoor
        return found

    def read(state, asking):
        """What this turn says: details edited in the UI are taken as they are, anything else is extracted from the text."""
        if state.get("updates"):
            return dict(state["updates"])
        text = BOOKING_ID.sub(lambda m: m.group(0).lower(), state["user_text"])  # a spoken or typed id may be in capitals
        out = extractor.extract(text, asking=None if asking in ("restaurant", "cancel_confirm") else asking).model_dump()
        if plain_answer(text):
            # a bare "yes" or short "no" says no detail, in any node (the summary, the cancel read-back, a question): whatever a
            # model added to it is not the user's. Values the rules read stay.
            flagged = set(out.get("unverified") or [])
            out = {k: (None if k in flagged else v) for k, v in out.items()}
            out["unverified"] = []
        if phone:
            out["email"] = None  # an email heard on a call is not used: the contact is the caller's number
        r = named_restaurant(state, text, out, asking)
        if r:
            out["restaurant_id"], out["city"] = r["id"], r["city"]  # named by the user: the city is not a model's guess
            out["unverified"] = [k for k in out.get("unverified") or [] if k != "city"]
        options = state.get("time_options") or []
        if asking == "time" and out.get("time") is None and options:
            i = pick_index(text, len(options), digits=False)
            out["time"] = options[i] if i is not None else None  # picked from the times offered: not a model's guess
        return out

    def merge(slots, extracted):
        """Puts what the user said into slots. Naming a restaurant sets its city; naming another city clears the
        restaurant; a city without restaurants is not kept, and is returned so the agent can say so."""
        flagged = set(extracted.get("unverified") or [])
        for k in SLOT_KEYS:
            if extracted.get(k) is not None:
                if k in flagged and slots.get(k) is not None:
                    # a value only the model heard fills gaps; it never replaces what the user already gave (user decision 2026-12-21).
                    # It is removed from this turn entirely, so the model repeating a guess can never count as the user stating it.
                    extracted[k] = None
                    continue
                slots[k] = extracted[k]
        if "unverified" in extracted:
            extracted["unverified"] = [k for k in extracted.get("unverified") or [] if extracted.get(k) is not None]
        rid = extracted.get("restaurant_id")
        r = tools.store.get_restaurant(rid) if rid else None
        if r:
            slots["city"] = r["city"]
        elif rid:
            slots.pop("restaurant_id", None)
        elif extracted.get("city") and slots.get("restaurant_id"):
            kept = tools.store.get_restaurant(slots["restaurant_id"])
            if not kept or kept["city"] != slots["city"]:
                slots.pop("restaurant_id")
        if slots.get("city") and slots["city"] not in served():
            slots.pop("restaurant_id", None)
            return slots.pop("city")
        return None

    def clears_cuisine(state):
        """The card can set cuisine back to "Any", the one detail that may be emptied."""
        edits = state.get("updates") or {}
        return "cuisine" in edits and edits["cuisine"] is None

    def after_route(state):
        return "confirm" if state.get("stage") == "awaiting_confirm" and state.get("proposal") else "understand"

    def understand_turn(state):
        lang, text, slots = state["lang"], state["user_text"], dict(state["slots"])
        cancelling, target = state.get("stage") == "cancelling", state.get("cancel_target")
        intent = None if state.get("updates") else cancel_intent(text)
        extracted = read(state, state.get("asking"))
        bid = extracted.get("booking_id")
        details = any(extracted.get(k) for k in DETAIL_SLOTS) or bool(extracted.get("date_options"))
        update = {}
        if intent == "keep" and not cancelling:  # "don't cancel": nothing happens
            return {"reply": say(lang, "cancel_left"), "asking": None}
        if cancelling:
            leaving = leave_intent(text) or intent == "keep" or (details and intent != "cancel" and not bid)
            new_target = bool(bid and bid != state.get("cancel_booking_id")) or bool(
                extracted.get("email") and extracted["email"] != slots.get("email"))
            if target and not leaving and not new_target:
                verdict = classify(text)
                if verdict == "no" and intent == "cancel":
                    verdict = "unclear"  # "cancel it" is not a clear yes
                if verdict == "yes":
                    return {"cancel_confirmed": True}
                if verdict == "no":
                    return {"reply": say(lang, "cancel_kept", booking_id=target["booking_id"]), "stage": "collecting",
                            "asking": None, "cancel_booking_id": None, "cancel_target": None, "cancel_misses": 0,
                            "slots": drop_email(slots)}
                return {"reply": say(lang, "cancel_reconfirm", booking_id=target["booking_id"]), "asking": "cancel_confirm"}
            if leaving:
                slots = drop_email(slots)
                update.update(stage="collecting", cancel_booking_id=None, cancel_target=None, cancel_misses=0, asking=None, slots=slots)
                if not details:
                    return {**update, "reply": say(lang, "cancel_left")}
                cancelling = False
            elif new_target:
                update["cancel_target"] = None
        elif intent == "cancel" and not (details and not bid):
            cancelling = True
            update["cancel_misses"] = 0
        refused = merge(slots, extracted)
        options = extracted.get("date_options")
        picked = None
        if extracted.get("date") is None:
            if options:
                slots.pop("date", None)
            elif state.get("date_options") and not slots.get("date"):
                picked = resolve_option(text, state["date_options"]) if state.get("asking") == "date" else None
                options = None if picked else state["date_options"]  # still undecided: ask again when the date is next
                if picked:
                    slots["date"] = picked
        if clears_cuisine(state):
            slots.pop("cuisine", None)
        if extracted.get("restaurant_id") and not slots.get("time") and state.get("offer_time"):
            slots["time"] = state["offer_time"]  # the user took another restaurant for the time that was full
        misses = state.get("misses", 0) + 1 if state.get("asking") and slots == state["slots"] else 0
        unverified = track(state.get("unverified"), extracted)
        if picked:
            unverified = [k for k in unverified if k != "date"]  # the user chose it from the two days offered
        update.update(slots=slots, date_options=options, misses=misses, refused_city=refused, unverified=unverified)
        if cancelling:
            update["stage"] = "cancelling"
            if bid:
                update["cancel_booking_id"] = bid
        return update

    def understand(state):
        pending = state.get("number_choice")
        if not pending:
            return understand_turn(state)
        # the user was asked "5 guests or 5:00 pm?": their answer is read first, and nothing here can book
        lang, text, old = state["lang"], state["user_text"], dict(state["slots"])
        if not state.get("updates") and not cancel_intent(text) and not leave_intent(text):
            said = read(state, None)
            if not any(said.get(k) is not None for k in SLOT_KEYS) and not said.get("date_options"):
                kind = number_kind(text)
                if kind:
                    new = {**old, "party_size": pending["n"]} if kind == "party" else {**old, "time": pending["time"]}
                    return {"slots": new, "number_choice": None, "misses": 0, "change_note": note_for(lang, old, new),
                            "unverified": without(state, "party_size" if kind == "party" else "time")}
                turn = bare_number_turn(state, old, pending.get("restaurant_id"))
                if turn and not turn.get("same"):
                    return turn
                if not turn and classify(text) == "no":
                    return {"reply": say(lang, "declined"), "stage": "collecting", "proposal": None, "asking": None,
                            "number_choice": None}
                return {"reply": number_question(lang, pending), "number_choice": pending, "asking": None}  # "yes" is not an answer
        out = {**understand_turn(state), "number_choice": None}
        if not out.get("reply") and out.get("slots") is not None and not state.get("updates"):
            out["change_note"] = note_for(lang, old, out["slots"])
        return out

    def drop_email(slots):
        """An email given only to cancel is not the start of a new booking."""
        return {} if set(k for k, v in slots.items() if v) <= {"email"} else slots

    def after_understand(state):
        if state.get("stage") == "cancelling" and not state.get("reply"):
            return "cancel"
        return END if state.get("reply") else "plan"

    def cancel(state):
        lang, slots = state["lang"], state["slots"]
        bid, target = state.get("cancel_booking_id"), state.get("cancel_target")
        # what has to match the booking besides its id: the email on the web, the number the call comes from on a call
        email = state.get("phone") if phone else slots.get("email")
        who = {"phone": email} if phone else {"email": email}
        suffix = "_by_phone" if phone else ""
        if not bid:
            return {"reply": say(lang, "cancel_need_id"), "asking": "booking_id"}
        if not email:
            if phone:
                return {"reply": say(lang, "error"), "stage": "done", "asking": None, "cancel_booking_id": None, "cancel_target": None}
            return {"reply": say(lang, "cancel_need_email"), "asking": "email"}
        finished = {"stage": "done", "cancel_booking_id": None, "cancel_target": None, "asking": None, "cancel_misses": 0,
                    "slots": drop_email(slots)}
        if state.get("cancel_confirmed") and target and (target["booking_id"], target["email"]) == (bid, email):
            res = tools.call("cancel" + suffix, {"booking_id": bid, **who})  # only what the user said yes to
            log = _log(state, "cancel", res)
            if res.ok:
                key = "already_cancelled" if res.data["status"] == "already_cancelled" else "cancelled"
                return {"reply": say(lang, key, booking_id=bid), **finished, "tool_log": log, "cancelled_booking_id": bid}
            return {"reply": say(lang, "cancel_limit" if res.error.code == "rate_limited" else "cancel_not_found"),
                    **finished, "tool_log": log}
        res = tools.call("lookup" + suffix, {"booking_id": bid, **who})
        log = _log(state, "lookup", res)
        if not res.ok:
            if res.error.code == "booking_not_found":
                misses = state.get("cancel_misses", 0) + 1
                if misses >= MAX_CANCEL_MISSES:
                    return {"reply": say(lang, "cancel_not_found"), **finished, "tool_log": log}
                if phone:  # the number is fixed, so the id was misheard or is not this caller's: ask for the id again
                    return {"reply": say(lang, "cancel_not_found") + " " + say(lang, "cancel_need_id"), "asking": "booking_id",
                            "cancel_booking_id": None, "cancel_target": None, "tool_log": log, "cancel_misses": misses}
                return {"reply": say(lang, "cancel_not_found") + " " + say(lang, "cancel_need_email"), "asking": "email",  # keep the id: the email may be mistyped
                        "slots": {k: v for k, v in slots.items() if k != "email"}, "cancel_target": None, "tool_log": log,
                        "cancel_misses": misses}
            return {"reply": say(lang, "cancel_limit" if res.error.code == "rate_limited" else "bad_input"), **finished, "tool_log": log}
        d = res.data
        if d["status"] == "cancelled":
            return {"reply": say(lang, "already_cancelled", booking_id=bid), **finished, "tool_log": log}
        return {"reply": say(lang, "cancel_confirm", booking_id=bid, restaurant=d["restaurant"], date=d["date"], time=d["time"],
                             party_size=d["party_size"]),
                "cancel_target": {"booking_id": bid, "email": email}, "asking": "cancel_confirm", "tool_log": log}  # "email": the number on a call

    def plan(state):
        lang, slots, log = state["lang"], dict(state["slots"]), state.get("tool_log", [])
        cities = served()

        def out(reply, asking=None, stage="collecting", **kw):
            return {"reply": reply, "asking": asking, "stage": stage, "proposal": None, "slots": slots, "tool_log": log,
                    "offered": [], "time_options": [], "offer_time": None, "change_note": None, "number_choice": None, **kw}

        if state.get("refused_city"):
            return out(say(lang, "no_city", city=state["refused_city"], cities=cities), "city")
        missing = [k for k in required if not slots.get(k)]
        if missing:
            slot = missing[0]
            asked = "restaurant" if slot == "restaurant_id" else slot
            misses = state.get("misses", 0) if state.get("asking") == asked else 0
            if slot == "restaurant_id":
                return ask_restaurant(state, slots, log, misses, out)
            if slot == "date" and state.get("date_options"):
                reply = say(lang, "which_date", **dict(zip("ab", (spoken_date(lang, d) for d in state["date_options"]))))
            elif slot == "time" and state.get("time_options"):
                options = state["time_options"]
                reply = say(lang, "again_time_options", alternatives=options)
                return out(reply, slot, alternatives=options, time_options=options, offered=state.get("offered") or [],
                           offer_time=state.get("offer_time"))
            else:
                reply = say(lang, f"again_{asked}" if misses else f"ask_{asked}", cities=cities)
            if misses >= 3:
                reply = say(lang, "type_it") + " " + reply
            return out(reply, asked)
        chosen = slots.get("restaurant_id")
        if chosen:
            found = tools.call("search_restaurants", {"city": slots["city"], "limit": 20})
            restaurants = [r for r in found.data["restaurants"] if r["id"] == chosen] if found.ok else []
        else:
            found = tools.call("search_restaurants", {"city": slots["city"], "cuisine": slots.get("cuisine"),
                                                       "party_size": slots["party_size"], "limit": 5})
            restaurants = found.data["restaurants"] if found.ok else []
        log = log + [("search_restaurants", found.ok, found.error.code if found.error else None)]
        dropped_cuisine = None
        if not restaurants and slots.get("cuisine"):
            dropped_cuisine = slots.pop("cuisine")  # nothing for that cuisine: fall back to any restaurant in the city
            found = tools.call("search_restaurants", {"city": slots["city"], "party_size": slots["party_size"]})
            restaurants = found.data["restaurants"] if found.ok else []
        if not restaurants:
            slots.pop("city", None)
            slots.pop("restaurant_id", None)
            return out(say(lang, "no_restaurants"), "city")
        first_alternatives, day_full = None, False
        for r in restaurants:
            res = tools.call("check_availability", {"restaurant_id": r["id"], "date": slots["date"],
                                                    "time": slots["time"], "party_size": slots["party_size"]})
            log = log + [("check_availability", res.ok, res.error.code if res.error else res.data["reason"])]
            if not res.ok:
                code = res.error.code
                if code == "date_in_past":
                    slots.pop("date")
                    return out(say(lang, "past_date"), "date")
                if code == "time_in_past":
                    slots.pop("time")
                    return out(say(lang, "past_time"), "time")
                if code == "outside_hours":
                    slots.pop("time")
                    hours = r.get("hours") or {"open": "12:00", "close": "23:00"}
                    return out(say(lang, "bad_time", restaurant=r["name"], open=hours["open"], close=hours["close"]), "time")
                return out(say(lang, "bad_input"))
            if res.data["available"]:
                proposal = {"restaurant_id": r["id"], "restaurant": r["name"], "city": r["city"],
                            "date": slots["date"], "time": slots["time"], "party_size": slots["party_size"],
                            "customer_name": slots["customer_name"], "email": slots.get("email") or ""}
                if phone:
                    proposal["phone"] = state["phone"]
                h = proposal_hash(proposal["restaurant_id"], proposal["date"], proposal["time"],
                                  proposal["party_size"], proposal["customer_name"], proposal["email"], proposal.get("phone"))
                proposal["hash"] = h
                gate.register(h)
                summary = say(lang, "summary", restaurant=r["name"], city=r["city"], date=slots["date"], time=slots["time"],
                              party_size=slots["party_size"], name=slots["customer_name"], email=slots.get("email") or "",
                              tail=spell(state["phone"][-4:]) if phone else "")
                if dropped_cuisine:
                    summary = say(lang, "no_cuisine", cuisine=dropped_cuisine, city=r["city"]) + " " + summary
                if state.get("change_note"):
                    summary = state["change_note"] + " " + summary  # what the user just changed, before the new summary
                heard = heard_unverified(state.get("unverified"), slots)
                if heard:  # values only a model gave: said first, so the user's yes to this summary covers them
                    summary = readback(lang, slots, heard, say) + " " + summary
                return out(summary, None, "awaiting_confirm", proposal=proposal)
            if first_alternatives is None:
                first_alternatives = res.data["alternative_times"]
                day_full = res.data["reason"] == "day_full"
        full_time = slots.pop("time")
        if day_full or not first_alternatives:
            slots.pop("date")
            return out(say(lang, "full_day"), "date")
        if not chosen:
            return out(say(lang, "full", date=slots["date"], time=full_time, alternatives=first_alternatives), "time",
                       alternatives=first_alternatives, time_options=first_alternatives)
        name, others = restaurants[0]["name"], []
        for r in city_restaurants(slots["city"]):
            if r["id"] != chosen and is_free(r, {**slots, "time": full_time}):
                others.append(r)
        kw = dict(restaurant=name, date=slots["date"], time=full_time, alternatives=first_alternatives)
        if not others:
            return out(say(lang, "full_at", **kw), "time", alternatives=first_alternatives, time_options=first_alternatives)
        names = [say(lang, "item_plain", name=r["name"], area=r["area"]) for r in others]
        return out(say(lang, "full_at_more", list=", ".join(names) + ("।" if lang == "hi" else "."), **kw), "time",
                   alternatives=first_alternatives, time_options=first_alternatives, offered=[r["id"] for r in others],
                   offer_time=full_time)

    def ask_restaurant(state, slots, log, misses, out):
        """Shows the restaurants of the city, free ones first when the date and time are known. Never picks one."""
        lang, city, cuisine, note = state["lang"], slots["city"], slots.get("cuisine"), ""
        rows = city_restaurants(city, cuisine)
        if not rows and cuisine:
            slots.pop("cuisine")
            rows, note = city_restaurants(city), say(lang, "no_cuisine_list", cuisine=cuisine, city=city) + " "
        if not rows:
            slots.pop("city")
            return out(say(lang, "no_restaurants"), "city")
        full = set()
        if slots.get("date") and slots.get("time"):
            full = {r["id"] for r in rows if is_free(r, slots) is False}
            rows = [r for r in rows if r["id"] not in full] + [r for r in rows if r["id"] in full]
        items = [say(lang, "item_full" if r["id"] in full else "item", n=i, name=r["name"], area=r["area"], cuisine=r["cuisine"],
                     time=slots.get("time", "")) for i, r in enumerate(rows, 1)]
        listing = "; ".join(items) + ("।" if lang == "hi" else ".")
        reply = note + say(lang, "again_restaurant" if misses else "ask_restaurant", city=city, list=listing)
        if misses >= 3:
            reply = say(lang, "type_it") + " " + reply
        return out(reply, "restaurant", offered=[r["id"] for r in rows])

    def confirm(state):
        lang, p = state["lang"], state["proposal"]
        # 1) did the user change a detail? Then the old proposal is void.
        extracted = read(state, None)
        slots = dict(state["slots"])
        refused = merge(slots, extracted)  # first: it drops model-only values that would replace what the user already said
        unverified = track(state.get("unverified"), extracted)
        changed = slots != state["slots"] or bool(refused)
        if clears_cuisine(state) and slots.pop("cuisine", None):
            changed = True
        options = extracted.get("date_options") if extracted.get("date") is None else None
        if options:
            slots.pop("date", None)
            changed = True
        if changed:  # a leading "no" with a change in it ("no, make it 5 people") is a change, not a decline
            note = "" if state.get("updates") else note_for(lang, state["slots"], slots)
            return {"slots": slots, "date_options": options, "misses": 0, "stage": "collecting", "proposal": None,
                    "confirmed": False, "refused_city": refused, "change_note": note, "number_choice": None,
                    "unverified": unverified}
        verdict = classify(state["user_text"])
        if verdict == "yes":
            return {"confirmed": True}
        if not state.get("updates"):
            turn = bare_number_turn(state, slots, p["restaurant_id"])  # "no, make it five": guests or a time? never a decline
            if turn and not turn.get("same"):
                return turn
            if turn:
                verdict = "unclear"  # it names what is already there
        if verdict == "no":
            return {"confirmed": False, "stage": "collecting", "proposal": None, "reply": say(lang, "declined")}
        reply = say(lang, "reconfirm", restaurant=p["restaurant"], date=p["date"], time=p["time"], party_size=p["party_size"])
        heard = heard_unverified(unverified, slots)
        if heard:
            reply = readback(lang, slots, heard, say) + " " + reply  # the read-back said again: the yes is for it too
        return {"confirmed": False, "reply": reply, "unverified": unverified}

    def after_confirm(state):
        if state.get("confirmed") is True:
            return "book"
        if state.get("stage") == "collecting" and not state.get("reply"):
            return "plan"
        return END

    def book(state):
        lang, p = state["lang"], state.get("proposal")
        if not state.get("confirmed") or not p:  # belt and braces: never book without a yes
            return {"reply": say(lang, "error")}
        cid = gate.confirm(p["hash"])
        key = idempotency_key(state["session_id"], p["hash"])
        args = {"restaurant_id": p["restaurant_id"], "date": p["date"], "time": p["time"],
                "party_size": p["party_size"], "customer_name": p["customer_name"], "email": p["email"],
                "idempotency_key": key, "confirmation_id": cid}
        if phone:  # a call: the number replaces the email, and is part of what the caller said yes to
            args = {k: v for k, v in args.items() if k != "email"} | {"phone": p["phone"]}
        log, res = state.get("tool_log", []), None
        for _attempt in range(MAX_BOOK_ATTEMPTS):
            try:
                res = tools.call("book_by_phone" if phone else "book", args)  # same key every attempt: a retry cannot double-book
                break
            except (ConnectionError, TimeoutError, OSError):
                log = log + [("book", False, "transient_error")]
        if res is None:
            return {"reply": say(lang, "error"), "stage": "collecting", "tool_log": log}
        log = log + [("book", res.ok, res.error.code if res.error else None)]
        if res.ok:
            d = res.data
            return {"reply": say(lang, "booked", booking_id=d["booking_id"], restaurant=p["restaurant"],
                                 date=d["date"], time=d["time"], party_size=d["party_size"]),
                    "stage": "done", "booking": d, "proposal": None, "slots": {}, "asking": None,
                    "confirmation_id": cid, "tool_log": log, "unverified": []}
        slots = dict(state["slots"])
        if res.error.code in ("slot_full", "day_full"):  # someone took the slot while we were talking
            slots.pop("time", None)
            alts = res.error.alternative_times
            if not alts:
                return {"reply": say(lang, "full_day"), "stage": "collecting", "proposal": None, "slots": slots,
                        "asking": "time", "tool_log": log, "alternatives": []}
            key = "full_at" if choose_restaurant else "full"
            return {"reply": say(lang, key, restaurant=p["restaurant"], date=p["date"], time=p["time"], alternatives=alts),
                    "stage": "collecting", "proposal": None, "slots": slots, "asking": "time", "tool_log": log,
                    "alternatives": alts, "time_options": alts}
        if res.error.code == "time_in_past":  # the time passed while the summary was on screen
            slots.pop("time", None)
            return {"reply": say(lang, "past_time"), "stage": "collecting", "proposal": None, "slots": slots,
                    "asking": "time", "tool_log": log}
        return {"reply": say(lang, "error"), "stage": "collecting", "proposal": None, "tool_log": log}

    g = StateGraph(AgentState)
    for name, fn in [("route", route), ("understand", understand), ("cancel", cancel), ("plan", plan),
                     ("confirm", confirm), ("book", book)]:
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route, {"confirm": "confirm", "understand": "understand"})
    g.add_conditional_edges("understand", after_understand, {"cancel": "cancel", "plan": "plan", END: END})
    g.add_conditional_edges("confirm", after_confirm, {"book": "book", "plan": "plan", END: END})
    g.add_edge("plan", END)
    g.add_edge("cancel", END)
    g.add_edge("book", END)
    return g.compile(checkpointer=MemorySaver())


class BookingAgent:
    def __init__(self, tools: BookingTools, extractor, gate: Optional[ConfirmationGate] = None,
                 today: Callable[[], _date] = _date.today, *, choose_restaurant: bool = False, phone: bool = False):
        self.tools = tools
        self.gate = gate or tools.gate
        self.phone = phone
        self.graph = build_graph(tools, extractor, self.gate, today, choose_restaurant, phone)

    def forget(self, session_id: str):
        """Drops everything the agent remembers of one conversation (a call that has ended)."""
        self.graph.checkpointer.delete_thread(session_id)

    def _restaurants(self, ids, slots):
        """The restaurants shown to the user, in the order shown, with free times when the date is known."""
        store, rows = self.tools.store, []
        for i in ids:
            r = store.get_restaurant(i)
            if r:
                rows.append(browse.row_for(store, self.tools.past_until, r, slots.get("date"), slots.get("time")))
        return rows

    def chat(self, session_id: str, text: str, updates: Optional[dict] = None, *, phone: Optional[str] = None,
             lang: Optional[str] = None) -> dict:
        """`phone` (the caller's E.164 number) and `lang` ("en" or "hi") are given by the call layer in phone mode only."""
        turn = {"session_id": session_id, "user_text": text, "updates": updates or {}}
        if self.phone:
            if not phone:
                raise ValueError("phone mode needs the caller's number")
            turn["phone"] = phone
            if lang:
                turn["force_lang"] = lang
        out = self.graph.invoke(turn, config={"configurable": {"thread_id": session_id}})
        slots, p = out.get("slots") or {}, out.get("proposal")
        chosen = self.tools.store.get_restaurant(slots["restaurant_id"]) if slots.get("restaurant_id") else None
        return {"reply": out["reply"], "stage": out.get("stage", "collecting"), "booking": out.get("booking"),
                "asking": out.get("asking"), "tool_log": out.get("tool_log", []), "lang": out.get("lang", "en"),
                "slots": {k: slots.get(k) for k in SLOT_KEYS},
                "proposal": {k: v for k, v in p.items() if k != "hash"} if p else None,
                "restaurant": browse.view(chosen) if chosen else None,
                "restaurants": self._restaurants(out.get("offered") or [], slots),
                "alternatives": out.get("alternatives") or [],
                "cancelled_booking_id": out.get("cancelled_booking_id"),
                "unverified": heard_unverified(out.get("unverified"), slots),
                "date_options": (out.get("date_options") or []) if out.get("asking") == "date" else []}
