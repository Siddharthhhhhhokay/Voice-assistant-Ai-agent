"""FastAPI app serving the same /api/* routes the React client already calls.

Run (instead of the Node server, same port the client proxies to):
    .venv/bin/uvicorn backend.api.app:create_app --factory --port 4000

Logging: method, path and status only. Request bodies, emails and exception
details are never logged or returned.
"""
import logging
import os
import threading
from collections import OrderedDict
from datetime import date as _date
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.agent.confirm import ConfirmationGate
from backend.agent.graph import BookingAgent
from backend.agent.nlu import RuleExtractor
from backend.agent.schemas import SlotEdits
from backend.agent.tools import BookingTools
from backend.api.weather import WeatherClient, decide_seating
from backend.booking.idempotency import idempotency_key, proposal_hash
from backend.booking.seed import DEFAULT_RESTAURANT_ID
from backend.booking.store import BookingStore

log = logging.getLogger("vaiu")

# client slot names -> agent slot names (for /api/parse's currentSlot)
ASKING = {"customerName": "customer_name", "numberOfGuests": "party_size", "bookingDate": "date",
          "bookingTime": "time", "location": "city", "email": "email"}


def _mask_email(e: str) -> str:
    name, _, dom = e.partition("@")
    return (name[:1] + "***@" + dom) if dom else "***"


def _public(b: dict) -> dict:
    return {"bookingId": b["booking_id"], "restaurantId": b["restaurant_id"], "customerName": b["customer_name"],
            "email": _mask_email(b["email"]), "numberOfGuests": b["party_size"], "bookingDate": b["date"],
            "bookingTime": b["time"], "status": b["status"], "createdAt": b["created_at"]}


class ParseBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str
    currentSlot: Optional[str] = None
    language: Optional[str] = "en-IN"


class AgentBody(BaseModel):
    session_id: str
    text: str
    set: Optional[SlotEdits] = None  # details edited in the booking card
    request_id: Optional[str] = Field(default=None, min_length=8, max_length=80)  # same id on a retry: same answer


class ReplayCache:
    """Remembers the last answered request of each session. If the answer to "yes" is lost on the way, the retry gets
    that same answer (with the booking) instead of starting a new turn. Requests of one session run one at a time."""

    def __init__(self, size=2000):
        self._size, self._guard, self._sessions = size, threading.Lock(), OrderedDict()

    def run(self, session_id, request_id, fn):
        with self._guard:
            entry = self._sessions.setdefault(session_id, {"lock": threading.Lock(), "id": None, "answer": None})
            self._sessions.move_to_end(session_id)
            while len(self._sessions) > self._size:
                self._sessions.popitem(last=False)
        with entry["lock"]:
            if request_id and entry["id"] == request_id:
                return entry["answer"]
            answer = fn()
            entry["id"], entry["answer"] = request_id, answer
            return answer


def create_app(store: Optional[BookingStore] = None, extractor=None, weather=None,
               today: Callable[[], _date] = _date.today) -> FastAPI:
    store = store or BookingStore(os.environ.get("VAIU_DB", ":memory:"))
    gate = ConfirmationGate()
    tools = BookingTools(store, gate, today)
    if extractor is None:
        if os.environ.get("GROQ_API_KEY"):
            from backend.llm.groq_extractor import GroqExtractor

            extractor = GroqExtractor(today)
        else:
            extractor = RuleExtractor(today)
    agent = BookingAgent(tools, extractor, gate, today)
    weather = weather or WeatherClient()
    replay = ReplayCache()
    app = FastAPI(title="VAIU backend", docs_url=None, redoc_url=None)
    app.state.store, app.state.tools, app.state.agent, app.state.gate = store, tools, agent, gate

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        response = await call_next(request)
        log.info("%s %s %s", request.method, request.url.path, response.status_code)
        return response

    @app.exception_handler(RequestValidationError)
    async def bad_request(_req, exc: RequestValidationError):
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse({"error": "Invalid request", "details": details}, status_code=400)

    @app.exception_handler(Exception)
    async def server_error(_req, _exc):
        return JSONResponse({"error": "Internal error"}, status_code=500)  # no trace, no message

    # ---- agent ----
    @app.post("/api/agent/chat")
    def agent_chat(body: AgentBody):
        # only cuisine may be emptied ("Any"); any other null means "not edited"
        edits = {k: v for k, v in body.set.model_dump(exclude_unset=True).items() if v is not None or k == "cuisine"} if body.set else None
        out = replay.run(body.session_id, body.request_id, lambda: agent.chat(body.session_id, body.text, edits))
        return {k: v for k, v in out.items() if k != "tool_log"}

    # ---- parse (replaces server/routes/parse.js) ----
    @app.post("/api/parse")
    def parse(body: ParseBody):
        try:
            s = extractor.extract(body.text, asking=ASKING.get(body.currentSlot or ""))
        except Exception:
            return JSONResponse({"parsed": None, "error": "Failed to parse input"}, status_code=500)
        parsed = {"customerName": s.customer_name, "numberOfGuests": s.party_size, "bookingDate": s.date,
                  "bookingTime": s.time, "cuisinePreference": s.cuisine, "city": s.city}
        return {"parsed": {k: v for k, v in parsed.items() if v is not None}}

    # ---- restaurants ----
    @app.get("/api/restaurants")
    def restaurants(city: Optional[str] = None, cuisine: Optional[str] = None):
        res = tools.call("search_restaurants", {"city": city, "cuisine": cuisine})
        return res.data if res.ok else JSONResponse({"error": res.error.message}, status_code=400)

    # ---- weather ----
    @app.post("/api/weather")
    def weather_route(body: dict):
        d, lat, lon = body.get("date"), body.get("lat"), body.get("lon")
        if not d or lat is None or lon is None:
            return JSONResponse({"error": "Missing required fields: date, lat, lon"}, status_code=400)
        w = weather.forecast(d, lat, lon)
        decision = decide_seating(w)
        return {"weather": w, "seating": decision["seating"], "reason": decision["seating"]}

    # ---- bookings (same shapes the client expects) ----
    def _restaurant_for_city(city: Optional[str], date_s: str, time_s: str) -> str:
        rows = store.search_restaurants(city=(city or "").lower() or None, limit=20)
        if not rows:  # unknown city: the old app accepted any city, so fall back to the default restaurant
            return DEFAULT_RESTAURANT_ID
        for r in rows:
            if store.availability(r["id"], date_s, time_s)[0]:
                return r["id"]
        return rows[0]["id"]

    @app.get("/api/bookings")
    def list_bookings():
        return [_public(b) for b in store.list_bookings()]

    @app.get("/api/bookings/availability/{year}/{month}")
    def month_availability(year: int, month: int, restaurant_id: str = DEFAULT_RESTAURANT_ID):
        if not 1 <= month <= 12:
            return JSONResponse({"error": "month must be 1-12"}, status_code=400)
        return {"year": year, "month": month, "availability": store.month_availability(restaurant_id, year, month)}

    @app.post("/api/bookings/check-availability")
    def check_availability(body: dict):
        d, t = body.get("bookingDate"), body.get("bookingTime")
        if not d or not t:
            return JSONResponse({"error": "bookingDate and bookingTime are required"}, status_code=400)
        rid = _restaurant_for_city((body.get("location") or {}).get("city"), d, t)
        res = tools.call("check_availability", {"restaurant_id": rid, "date": d, "time": t, "party_size": 1})
        if not res.ok:
            return JSONResponse({"error": res.error.message, "details": res.error.details}, status_code=400)
        out = res.data
        return {"available": out["available"], "currentBookings": out["slot_bookings"],
                "maxBookings": out["slot_capacity"], "alternativeTimes": out["alternative_times"]}

    @app.post("/api/bookings")
    def create_booking(body: dict):
        # The form's Send button is an explicit user action, so it counts as the confirmation here.
        # The idempotency key comes from the payload, so a double click books once.
        city = (body.get("location") or {}).get("city")
        name = body.get("customerName") or body.get("name")
        email = body.get("email")
        guests = body.get("numberOfGuests") or body.get("guests") or 1
        d = body.get("bookingDate") or body.get("date")
        t = body.get("bookingTime") or body.get("time")
        if not (name and email and d and t):
            return JSONResponse({"error": "customerName, email, bookingDate and bookingTime are required"}, status_code=400)
        rid = _restaurant_for_city(city, str(d), str(t))
        try:
            h = proposal_hash(rid, d, t, guests, name, email)
        except (TypeError, ValueError):
            return JSONResponse({"error": "Invalid request"}, status_code=400)
        gate.register(h)
        cid = gate.confirm(h)
        key = idempotency_key("http", h)
        res = tools.call("book", {"restaurant_id": rid, "date": d, "time": t, "party_size": guests,
                                  "customer_name": name, "email": email, "idempotency_key": key, "confirmation_id": cid})
        if not res.ok:
            e = res.error
            if e.code in ("slot_full", "day_full"):
                return JSONResponse({"error": "Time slot is fully booked", "available": False,
                                     "alternativeTimes": e.alternative_times,
                                     "message": "Please choose another time or date."}, status_code=409)
            return JSONResponse({"error": e.message, "details": e.details}, status_code=400)
        b = store.get_booking(res.data["booking_id"])
        w = weather.forecast(str(d), (body.get("location") or {}).get("lat"), (body.get("location") or {}).get("lon"))
        return {"message": "Booking confirmed", "seating": decide_seating(w)["seating"], "booking": _public(b),
                "replayed": res.data["replayed"], "emailSent": False, "ownerNotified": False}

    @app.patch("/api/bookings/{booking_id}/cancel")
    def cancel_booking(booking_id: str, body: dict):
        res = tools.call("cancel", {"booking_id": booking_id, "email": body.get("email", "")})
        if not res.ok:
            code = 404 if res.error.code == "booking_not_found" else 400
            return JSONResponse({"error": res.error.message}, status_code=code)
        return {"message": "Booking cancelled successfully", **res.data}

    return app
