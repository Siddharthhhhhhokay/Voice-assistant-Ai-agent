"""LangGraph booking agent.

One graph invocation handles one user turn; a checkpointer keeps the state
between turns (keyed by session id).

  START -> route
  route -> confirm      when a proposal is waiting for the user's answer
  route -> understand   otherwise
  understand -> cancel | plan
  plan -> END           asks for a missing slot, or shows the proposal (stage becomes awaiting_confirm)
  confirm -> book       ONLY when the user clearly said yes to the proposal that was shown
  confirm -> plan       when the user changed a detail
  confirm -> END        no / unclear
  book -> END

`book` is reachable only through the `confirm` node's yes edge, and the book
tool independently refuses without a confirmation for the same proposal.
"""
from datetime import date as _date
from typing import Callable, Optional, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from backend.agent.confirm import ConfirmationGate, classify
from backend.agent.nlu import detect_language, extract_email
from backend.agent.nlu_when import resolve_option
from backend.agent.prompts.templates import say, spoken_date, weekday
from backend.agent.tools import BookingTools
from backend.booking.idempotency import idempotency_key, proposal_hash
from backend.booking.seed import RESTAURANTS

REQUIRED = ["city", "date", "time", "party_size", "customer_name", "email"]
SLOT_KEYS = ["city", "cuisine", "date", "time", "party_size", "customer_name", "email"]
PROPOSAL_SLOTS = ["city", "cuisine", "date", "time", "party_size", "customer_name", "email"]
MAX_BOOK_ATTEMPTS = 3
SERVED_CITIES = ", ".join(sorted({r[2].title() for r in RESTAURANTS}))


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
    tool_log: list  # (tool name, ok, error code), no argument values


def _log(state, name, res):
    return state.get("tool_log", []) + [(name, res.ok, res.error.code if res.error else None)]


def build_graph(tools: BookingTools, extractor, gate: ConfirmationGate, today: Callable[[], _date] = _date.today):
    def route(state):
        # a fresh turn: nothing is confirmed yet
        detected, prev = detect_language(state["user_text"]), state.get("lang")
        if not state["user_text"].strip() and prev:
            detected = prev
        if detected == "en" and prev in ("hi", "hinglish") and (len(state["user_text"].split()) <= 3 or extract_email(state["user_text"])):
            detected = prev  # short replies ("yes", "Rahul") keep the conversation's language
        return {"confirmed": False, "reply": "", "booking": None, "tool_log": [], "alternatives": [], "cancelled_booking_id": None, "lang": detected,
                "slots": state.get("slots") or {}}

    def read(state, asking):
        """What this turn says: details edited in the UI are taken as they are, anything else is extracted from the text."""
        if state.get("updates"):
            return dict(state["updates"])
        return extractor.extract(state["user_text"], asking=asking).model_dump()

    def clears_cuisine(state):
        """The card can set cuisine back to "Any", the one detail that may be emptied."""
        edits = state.get("updates") or {}
        return "cuisine" in edits and edits["cuisine"] is None

    def after_route(state):
        return "confirm" if state.get("stage") == "awaiting_confirm" and state.get("proposal") else "understand"

    def understand(state):
        extracted = read(state, state.get("asking"))
        slots = dict(state["slots"])
        for k in SLOT_KEYS:
            if extracted.get(k) is not None:
                slots[k] = extracted[k]
        if clears_cuisine(state):
            slots.pop("cuisine", None)
        options = extracted.get("date_options")
        if extracted.get("date") is None:
            if options:
                slots.pop("date", None)
            elif state.get("date_options") and state.get("asking") == "date":
                picked = resolve_option(state["user_text"], state["date_options"])
                options = None if picked else state["date_options"]
                if picked:
                    slots["date"] = picked
        misses = state.get("misses", 0) + 1 if state.get("asking") and slots == state["slots"] else 0
        update = {"slots": slots, "date_options": options, "misses": misses}
        if extracted.get("cancel") or state.get("stage") == "cancelling":
            update["stage"] = "cancelling"
            if extracted.get("booking_id"):
                update["cancel_booking_id"] = extracted["booking_id"]
        return update

    def after_understand(state):
        return "cancel" if state.get("stage") == "cancelling" else "plan"

    def cancel(state):
        lang = state["lang"]
        bid, email = state.get("cancel_booking_id"), state["slots"].get("email")
        if not bid:
            return {"reply": say(lang, "cancel_need_id"), "asking": "booking_id"}
        if not email:
            return {"reply": say(lang, "cancel_need_email"), "asking": "email"}
        res = tools.call("cancel", {"booking_id": bid, "email": email})
        log = _log(state, "cancel", res)
        # an email given only to cancel is not the start of a new booking
        left = {} if set(k for k, v in state["slots"].items() if v) <= {"email"} else state["slots"]
        finished = {"stage": "done", "cancel_booking_id": None, "tool_log": log, "asking": None, "slots": left}
        if res.ok:
            key = "already_cancelled" if res.data["status"] == "already_cancelled" else "cancelled"
            return {"reply": say(lang, key, booking_id=bid), **finished, "cancelled_booking_id": bid}
        key = "cancel_not_found" if res.error.code == "booking_not_found" else "bad_input"
        return {"reply": say(lang, key), **finished}

    def plan(state):
        lang, slots = state["lang"], dict(state["slots"])
        log = state.get("tool_log", [])
        missing = [k for k in REQUIRED if not slots.get(k)]
        if missing:
            misses = state.get("misses", 0) if state.get("asking") == missing[0] else 0
            if missing[0] == "date" and state.get("date_options"):
                reply = say(lang, "which_date", **dict(zip("ab", (spoken_date(lang, d) for d in state["date_options"]))))
            else:
                reply = say(lang, f"again_{missing[0]}" if misses else f"ask_{missing[0]}", cities=SERVED_CITIES)
            if misses >= 3:
                reply = say(lang, "type_it") + " " + reply
            return {"reply": reply, "asking": missing[0], "stage": "collecting",
                    "proposal": None, "slots": slots}
        found = tools.call("search_restaurants", {"city": slots["city"], "cuisine": slots.get("cuisine"),
                                                   "party_size": slots["party_size"], "limit": 5})
        log = log + [("search_restaurants", found.ok, found.error.code if found.error else None)]
        restaurants = found.data["restaurants"] if found.ok else []
        dropped_cuisine = None
        if not restaurants and slots.get("cuisine"):
            dropped_cuisine = slots.pop("cuisine")  # nothing for that cuisine: fall back to any restaurant in the city
            found = tools.call("search_restaurants", {"city": slots["city"], "party_size": slots["party_size"]})
            restaurants = found.data["restaurants"] if found.ok else []
        if not restaurants:
            slots.pop("city", None)
            return {"reply": say(lang, "no_restaurants"), "asking": "city", "stage": "collecting",
                    "proposal": None, "slots": slots, "tool_log": log}
        first_alternatives, day_full = None, False
        for r in restaurants:
            res = tools.call("check_availability", {"restaurant_id": r["id"], "date": slots["date"],
                                                    "time": slots["time"], "party_size": slots["party_size"]})
            log = log + [("check_availability", res.ok, res.error.code if res.error else res.data["reason"])]
            if not res.ok:
                code = res.error.code
                if code == "date_in_past":
                    slots.pop("date")
                    return {"reply": say(lang, "past_date"), "asking": "date", "stage": "collecting",
                            "proposal": None, "slots": slots, "tool_log": log}
                if code == "outside_hours":
                    slots.pop("time")
                    return {"reply": say(lang, "bad_time"), "asking": "time", "stage": "collecting",
                            "proposal": None, "slots": slots, "tool_log": log}
                return {"reply": say(lang, "bad_input"), "stage": "collecting", "proposal": None,
                        "slots": slots, "tool_log": log}
            if res.data["available"]:
                proposal = {"restaurant_id": r["id"], "restaurant": r["name"], "city": r["city"],
                            "date": slots["date"], "time": slots["time"], "party_size": slots["party_size"],
                            "customer_name": slots["customer_name"], "email": slots["email"]}
                h = proposal_hash(proposal["restaurant_id"], proposal["date"], proposal["time"],
                                  proposal["party_size"], proposal["customer_name"], proposal["email"])
                proposal["hash"] = h
                gate.register(h)
                summary = say(lang, "summary", restaurant=r["name"], city=r["city"], date=slots["date"], day=weekday(lang, slots["date"]),
                              time=slots["time"], party_size=slots["party_size"], name=slots["customer_name"], email=slots["email"])
                if dropped_cuisine:
                    summary = say(lang, "no_cuisine", cuisine=dropped_cuisine, city=r["city"]) + " " + summary
                return {"reply": summary,
                        "stage": "awaiting_confirm", "proposal": proposal, "asking": None, "slots": slots,
                        "tool_log": log}
            if first_alternatives is None:
                first_alternatives = res.data["alternative_times"]
                day_full = res.data["reason"] == "day_full"
        slots.pop("time")
        if day_full or not first_alternatives:
            slots.pop("date")
            return {"reply": say(lang, "full_day"), "asking": "date", "stage": "collecting", "proposal": None,
                    "slots": slots, "tool_log": log}
        return {"reply": say(lang, "full", date=slots["date"], time=state["slots"]["time"],
                             alternatives=", ".join(first_alternatives)),
                "asking": "time", "stage": "collecting", "proposal": None, "slots": slots, "tool_log": log,
                "alternatives": first_alternatives}

    def confirm(state):
        lang, p = state["lang"], state["proposal"]
        # 1) did the user change a detail? Then the old proposal is void.
        extracted = read(state, None)
        slots, changed = dict(state["slots"]), False
        for k in PROPOSAL_SLOTS:
            if extracted.get(k) is not None and extracted[k] != slots.get(k):
                slots[k], changed = extracted[k], True
        if clears_cuisine(state) and slots.pop("cuisine", None):
            changed = True
        options = extracted.get("date_options") if extracted.get("date") is None else None
        if options:
            slots.pop("date", None)
            changed = True
        if changed:
            return {"slots": slots, "date_options": options, "misses": 0, "stage": "collecting", "proposal": None, "confirmed": False}
        verdict = classify(state["user_text"])
        if verdict == "yes":
            return {"confirmed": True}
        if verdict == "no":
            return {"confirmed": False, "stage": "collecting", "proposal": None, "reply": say(lang, "declined")}
        return {"confirmed": False,
                "reply": say(lang, "reconfirm", restaurant=p["restaurant"], date=p["date"], time=p["time"],
                             party_size=p["party_size"])}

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
        log, res = state.get("tool_log", []), None
        for _attempt in range(MAX_BOOK_ATTEMPTS):
            try:
                res = tools.call("book", args)  # same key every attempt: a retry cannot double-book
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
                    "confirmation_id": cid, "tool_log": log}
        slots = dict(state["slots"])
        if res.error.code in ("slot_full", "day_full"):  # someone took the slot while we were talking
            slots.pop("time", None)
            alts = res.error.alternative_times
            reply = say(lang, "full", date=p["date"], time=p["time"], alternatives=", ".join(alts)) if alts \
                else say(lang, "full_day")
            return {"reply": reply, "stage": "collecting", "proposal": None, "slots": slots, "asking": "time",
                    "tool_log": log, "alternatives": alts}
        return {"reply": say(lang, "error"), "stage": "collecting", "proposal": None, "tool_log": log}

    g = StateGraph(AgentState)
    for name, fn in [("route", route), ("understand", understand), ("cancel", cancel), ("plan", plan),
                     ("confirm", confirm), ("book", book)]:
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route, {"confirm": "confirm", "understand": "understand"})
    g.add_conditional_edges("understand", after_understand, {"cancel": "cancel", "plan": "plan"})
    g.add_conditional_edges("confirm", after_confirm, {"book": "book", "plan": "plan", END: END})
    g.add_edge("plan", END)
    g.add_edge("cancel", END)
    g.add_edge("book", END)
    return g.compile(checkpointer=MemorySaver())


class BookingAgent:
    def __init__(self, tools: BookingTools, extractor, gate: Optional[ConfirmationGate] = None,
                 today: Callable[[], _date] = _date.today):
        self.gate = gate or tools.gate
        self.graph = build_graph(tools, extractor, self.gate, today)

    def chat(self, session_id: str, text: str, updates: Optional[dict] = None) -> dict:
        out = self.graph.invoke({"session_id": session_id, "user_text": text, "updates": updates or {}},
                                config={"configurable": {"thread_id": session_id}})
        slots, p = out.get("slots") or {}, out.get("proposal")
        return {"reply": out["reply"], "stage": out.get("stage", "collecting"), "booking": out.get("booking"),
                "asking": out.get("asking"), "tool_log": out.get("tool_log", []), "lang": out.get("lang", "en"),
                "slots": {k: slots.get(k) for k in SLOT_KEYS},
                "proposal": {k: v for k, v in p.items() if k != "hash"} if p else None,
                "alternatives": out.get("alternatives") or [],
                "cancelled_booking_id": out.get("cancelled_booking_id"),
                "date_options": (out.get("date_options") or []) if out.get("asking") == "date" else []}
