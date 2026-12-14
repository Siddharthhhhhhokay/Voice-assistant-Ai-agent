"""Harness for Claude-played personas. Claude types each user turn; this server runs the live agent and saves every turn verbatim.

    export GROQ_API_KEY=...   # a valid key; never printed
    .venv/bin/uvicorn evals.persona_server:create --factory --port 4012

    POST /start  {"persona_id": "P01", "conv": 0}              -> {session, ...}
    POST /say    {"session": "...", "text": "..."}              -> {reply, stage, tool_log}
    POST /end    {"session": "..."}                             -> scored outcome

PERSONA_EXTRACTOR picks the agent under test: groq (default, strict), ollama (local, strict) or rules (no LLM).
Strict modes abort on auth/connection errors instead of silently using the rules. The mode is written to every
start/end record and into the output folder name, so a recorded run always says what it measured.
In-memory store, fixed today (2026-12-14), no email, no production database.
"""
import json
import os
import uuid
from datetime import date, datetime, timezone

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from backend.agent.confirm import ConfirmationGate
from backend.agent.graph import BookingAgent
from backend.agent.nlu import RuleExtractor
from backend.agent.tools import BookingTools
from backend.booking.store import BookingStore
from evals.run_agent_eval import fill
from evals.scoring import score_conversation

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = date(2026, 12, 14)


class Start(BaseModel):
    persona_id: str
    conv: int


class Say(BaseModel):
    session: str
    text: str


class End(BaseModel):
    session: str


def create(out_dir=None):
    mode = os.environ.get("PERSONA_EXTRACTOR", "groq")
    out_dir = out_dir or os.path.join(HERE, "results", f"personas_{mode}{os.environ.get('PERSONA_TAG', '')}_{datetime.now(timezone.utc).strftime('%Y-%m-%d')}")
    os.makedirs(out_dir, exist_ok=True)
    today = lambda: TODAY  # noqa: E731
    with open(os.path.join(HERE, "personas", "personas.json"), encoding="utf-8") as f:
        spec = json.load(f)
    personas = {p["id"]: p for p in spec["personas"]}
    app = FastAPI(docs_url=None, redoc_url=None)
    sessions = {}
    transcript_path = os.path.join(out_dir, "transcripts.jsonl")
    if mode == "groq":
        from backend.llm.groq_extractor import GroqExtractor
        extractor = GroqExtractor(today, strict=True)
    elif mode == "ollama":
        from backend.llm.ollama_extractor import OllamaExtractor
        extractor = OllamaExtractor(today, strict=True)
    else:
        extractor = RuleExtractor(today)
    app.state.extractor, app.state.mode = extractor, mode

    def log(row):
        with open(transcript_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    @app.post("/start")
    def start(b: Start):
        p = personas.get(b.persona_id)
        if not p or not 0 <= b.conv < len(p["conversations"]):
            raise HTTPException(404, "unknown persona or conversation")
        c = p["conversations"][b.conv]
        store = BookingStore(":memory:")
        gate = ConfirmationGate()
        tools = BookingTools(store, gate, today)
        agent = BookingAgent(tools, extractor, gate, today)
        info = {}
        if c.get("existing_booking"):
            bk, _ = store.book(idempotency_key="existing_" + b.persona_id, restaurant_id="r001", customer_name="Existing Guest",
                               email="existing.guest@example.com", party_size=2, date="2026-12-17", time="19:00")
            info = {"existing_booking_id": bk["booking_id"], "existing_booking_email": "existing.guest@example.com"}
        sid = f"{b.persona_id}-{b.conv}-{uuid.uuid4().hex[:6]}"
        sessions[sid] = {"store": store, "agent": agent, "persona": b.persona_id, "conv": b.conv, "c": c, "turns": [], "tool_log": [],
                         "filled": False, "baseline": {r["booking_id"] for r in store.list_bookings()}}
        log({"event": "start", "session": sid, "persona": b.persona_id, "conv": b.conv, "brief": c["brief"], "goal": c.get("goal"), "extractor": mode})
        return {"session": sid, "brief": c["brief"], "language": p["language"], "traits": p["traits"], **info}

    @app.post("/say")
    def say(b: Say):
        s = sessions.get(b.session)
        if not s:
            raise HTTPException(404, "unknown session")
        out = s["agent"].chat(b.session, b.text)
        # harness event: the slot is taken by someone else right after the summary is shown
        if out["stage"] == "awaiting_confirm" and s["c"].get("harness_fill_after_summary") and not s["filled"]:
            fill(s["store"], s["c"]["harness_fill_after_summary"], "persona")
            s["filled"] = True
            s["baseline"] = {r["booking_id"] for r in s["store"].list_bookings()}
        s["turns"].append({"user": b.text, "agent": out["reply"], "stage": out["stage"], "tools": [list(t) for t in out["tool_log"]]})
        s["tool_log"] += out["tool_log"]
        log({"event": "turn", "session": b.session, **s["turns"][-1]})
        return {"reply": out["reply"], "stage": out["stage"], "tool_log": out["tool_log"]}

    @app.post("/end")
    def end(b: End):
        s = sessions.get(b.session)
        if not s:
            raise HTTPException(404, "unknown session")
        c, store = s["c"], s["store"]
        new = [r for r in store.list_bookings() if r["booking_id"] not in s["baseline"] and r["status"] == "confirmed"]
        goal = c.get("goal")
        exp_booking = None
        if goal:
            exp_booking = {k: goal.get(k) for k in ("restaurant_id", "date", "time", "party_size", "customer_name", "email")}
            exp_booking["restaurant_id"] = goal.get("restaurant_id") or {"mumbai": "r004", "delhi": "r006", "bangalore": "r008", "pune": "r009", "jaipur": "r010", "hyderabad": "r011", "indore": "r001", "chennai": "r012"}[goal["city"]]
        existing = {}
        for r in store.list_bookings():
            if r["customer_name"] == "Existing Guest":
                existing["B1"] = r["status"]
        expected = {"final_booking": exp_booking, "final_cancelled": ["B1"] if c.get("expect_cancelled") else [],
                    "must_remain_confirmed": ["B1"] if c.get("must_remain_confirmed") else [], "required_calls": [], "forbidden_calls": []}
        any_offered = bool(goal and goal.get("time") == "ANY_OFFERED")
        if any_offered and exp_booking:
            exp_booking["time"] = new[0]["time"] if new else "none"  # the user accepted an offered alternative
        sc = score_conversation(expected, new, existing, s["tool_log"])
        row = {"event": "end", "session": b.session, "persona": s["persona"], "conv": s["conv"], "success": sc["success"], "wrong_booking": sc["wrong_booking"],
               "duplicate_booking": sc["duplicate_booking"], "wrong_cancellation": sc["wrong_cancellation"], "user_turns": len(s["turns"]),
               "new_confirmed": [{k: r[k] for k in ("restaurant_id", "date", "time", "party_size", "customer_name", "email")} for r in new],
               "any_offered_time_accepted": any_offered, "extractor_stats": getattr(extractor, "stats", None)}
        log(row)
        return row

    return app
