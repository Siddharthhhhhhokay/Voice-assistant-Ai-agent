"""FastAPI app serving the same /api/* routes the React client already calls.

Run (instead of the Node server, same port the client proxies to):
    .venv/bin/uvicorn backend.api.app:create_app --factory --port 4000

Customer-facing routes (the web app): GET /api/cities, GET /api/restaurants, GET /api/restaurants/{slug},
POST /api/bookings/lookup, PATCH /api/bookings/{id}/cancel and POST /api/agent/chat. GET /api/bookings is staff only.

Logging: method, path and status only. Request bodies, emails and exception
details are never logged or returned.
"""
import hmac
import logging
import os
import threading
from collections import OrderedDict
from datetime import date as _date, datetime
from typing import Callable, Optional
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.agent.confirm import ConfirmationGate
from backend.agent.graph import BookingAgent
from backend.agent.nlu import RuleExtractor
from backend.agent.schemas import SlotEdits, TIME_RE, looks_like_a_name
from backend.agent.tools import BookingTools
from backend.booking import browse
from backend.booking.idempotency import idempotency_key, proposal_hash
from backend.booking.limits import CLIENT, RateLimiter
from backend.booking.seed import DEFAULT_RESTAURANT_ID
from backend.booking.store import BookingStore
from backend.phone import install as install_phone
from backend.phone.settings import PhoneSettings

MAX_TEXT = 500  # characters of one chat or parse message
KOLKATA = ZoneInfo("Asia/Kolkata")
NOT_FOUND = "No booking matches that booking ID and email."

log = logging.getLogger("vaiu")

# client slot names -> agent slot names (for /api/parse's currentSlot)
ASKING = {"customerName": "customer_name", "numberOfGuests": "party_size", "bookingDate": "date",
          "bookingTime": "time", "location": "city", "email": "email"}


def _mask_email(e: str) -> str:
    name, _, dom = e.partition("@")
    return (name[:1] + "***@" + dom) if dom else "***"


def _mask_phone(p: str) -> str:
    return "***" + p[-2:]  # staff see only the last 2 digits


def _public(b: dict) -> dict:
    out = _public_web(b)
    if b.get("phone"):  # a booking made by call: only then does the answer have a phone, and it is masked
        out["phone"] = _mask_phone(b["phone"])
    return out


def _public_web(b: dict) -> dict:
    return {"bookingId": b["booking_id"], "restaurantId": b["restaurant_id"], "customerName": b["customer_name"],
            "email": _mask_email(b["email"]), "numberOfGuests": b["party_size"], "bookingDate": b["date"],
            "bookingTime": b["time"], "status": b["status"], "createdAt": b["created_at"]}


class ParseBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str = Field(max_length=MAX_TEXT)
    currentSlot: Optional[str] = None
    language: Optional[str] = "en-IN"


class LookupBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    booking_id: str = Field(max_length=40)
    email: str = Field(max_length=120)


class AgentBody(BaseModel):
    session_id: str = Field(max_length=120)
    text: str = Field(max_length=MAX_TEXT)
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


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _error(message, status=400, **extra):
    return JSONResponse({"error": message, **extra}, status_code=status)


EXTRACTORS = ("rules", "groq", "hybrid_nodatefill")


def pick_extractor(choice: str, today):
    """How the app reads messages, from VAIU_EXTRACTOR.
      (unset)            Groq + rules when GROQ_API_KEY is set, else rules (the default, as before)
      rules              rules only
      groq               Groq + rules; needs GROQ_API_KEY
      hybrid_nodatefill  the fine-tuned Qwen2.5-1.5B + rules, as scored in evals/results; needs requirements-model.txt and the
                         adapter in finetune/adapter/ (release model-lora-qwen2.5-1.5b-v1). The model is loaded here, at start-up.
    A choice that cannot be honoured stops the start with a message, so the app never silently runs something else."""
    choice = (choice or "").strip().lower()
    if not choice:
        choice = "groq" if os.environ.get("GROQ_API_KEY") else "rules"
    if choice not in EXTRACTORS:
        raise ValueError(f"VAIU_EXTRACTOR must be one of {', '.join(EXTRACTORS)} (or unset), not {choice!r}")
    if choice == "rules":
        ex = RuleExtractor(today)
    elif choice == "groq":
        if not os.environ.get("GROQ_API_KEY"):
            raise RuntimeError("VAIU_EXTRACTOR=groq needs GROQ_API_KEY")
        from backend.llm.groq_extractor import GroqExtractor
        ex = GroqExtractor(today)
    else:
        from backend.llm.lora_extractor import runtime
        if runtime() == "mlx":
            from finetune.fast_runtime import DEFAULT_DIR
            path = os.environ.get("VAIU_FAST_MODEL") or DEFAULT_DIR
            try:
                import mlx_lm  # noqa: F401
            except ImportError as e:
                raise RuntimeError("VAIU_MODEL_RUNTIME=mlx needs mlx-lm (Apple Silicon): pip install mlx-lm") from e
            if not os.path.isdir(path):
                raise RuntimeError(f"VAIU_MODEL_RUNTIME=mlx needs the 8-bit model in {path}: python -m finetune.fast_runtime build")
        else:
            from finetune.qwen_lora import ADAPTER
            if not os.path.isfile(os.path.join(ADAPTER, "adapter_model.safetensors")):
                raise RuntimeError(f"VAIU_EXTRACTOR={choice} needs the fine-tuned adapter in {ADAPTER}: unzip the release "
                                   "model-lora-qwen2.5-1.5b-v1 there")
            try:
                import peft, torch, transformers  # noqa: F401
            except ImportError as e:
                raise RuntimeError(f"VAIU_EXTRACTOR={choice} needs the model libraries: pip install -r requirements-model.txt") from e
        from backend.llm.lora_extractor import HybridExtractor, _model
        ex = HybridExtractor(today, fill_date=False)
        _model()  # load the 3 GB model now, not on the first customer's message
    log.info("message reader: %s", choice)
    return ex


def create_app(store: Optional[BookingStore] = None, extractor=None,
               today: Optional[Callable[[], _date]] = None, now: Optional[Callable[[], datetime]] = None,
               limiter: Optional[RateLimiter] = None, phone: Optional[PhoneSettings] = None) -> FastAPI:
    """`now` is the clock (default: real time in Asia/Kolkata); times already past today cannot be booked.
    `today` defaults to the date on that clock. `limiter` caps lookup and cancel attempts per client.
    `phone` turns on calls through Twilio (default: from TWILIO_AUTH_TOKEN and TWILIO_PUBLIC_URL; off when they are not both set)."""
    store = store or BookingStore(os.environ.get("VAIU_DB", ":memory:"))
    gate = ConfirmationGate()
    now = now or (lambda: datetime.now(KOLKATA))
    today = today or (lambda: now().date())
    limiter = limiter or RateLimiter()
    tools = BookingTools(store, gate, today, clock=now, limiter=limiter)
    if extractor is None:
        extractor = pick_extractor(os.environ.get("VAIU_EXTRACTOR", ""), today)
    agent = BookingAgent(tools, extractor, gate, today, choose_restaurant=True)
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

    phone = phone or PhoneSettings.from_env()
    if phone:  # /twilio/voice and /twilio/status share this store, tools, confirm gate and extractor
        install_phone(app, phone, tools, extractor, gate, today)

    # ---- agent ----
    @app.post("/api/agent/chat")
    def agent_chat(body: AgentBody, request: Request):
        # only cuisine may be emptied ("Any"); any other null means "not edited"
        edits = {k: v for k, v in body.set.model_dump(exclude_unset=True).items() if v is not None or k == "cuisine"} if body.set else None
        if edits and edits.get("restaurant_id") and not store.get_restaurant(edits["restaurant_id"]):
            return _error("Unknown restaurant")
        CLIENT.set(_client(request))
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

    # ---- cities and restaurants ----
    def _query_problem(date=None, time=None, guests=None):
        if date is not None:
            try:
                _date.fromisoformat(date)
            except ValueError:
                return "date must be YYYY-MM-DD"
        if time is not None and not TIME_RE.match(time):
            return "time must be HH:MM"
        if guests is not None and not (guests.isdigit() and 1 <= int(guests) <= 20):
            return "guests must be a number from 1 to 20"
        return None

    @app.get("/api/cities")
    def cities():
        return store.cities()

    @app.get("/api/restaurants")
    def restaurants(city: Optional[str] = None, cuisine: Optional[str] = None, date: Optional[str] = None,
                    time: Optional[str] = None, guests: Optional[str] = None):
        problem = _query_problem(date, time, guests)
        if problem:
            return _error(problem)
        return browse.list_restaurants(store, tools.past_until, city and city.strip().lower(), cuisine and cuisine.strip().lower(),
                                       date, time if date else None)

    @app.get("/api/restaurants/{slug}")
    def restaurant(slug: str, date: Optional[str] = None, guests: Optional[str] = None):
        problem = _query_problem(date, None, guests)
        if problem:
            return _error(problem)
        found = browse.restaurant_detail(store, tools.past_until, slug, date)
        return found or _error("No such restaurant", 404)

    # ---- bookings (same shapes the client expects) ----
    def _restaurant_for(body: dict):
        """The restaurant a direct booking is for: the one named by restaurantId, else the first one of the city.
        Never another one when it is full. Returns (restaurant, error response)."""
        loc = body.get("location")
        if loc is not None and not isinstance(loc, dict):
            return None, _error("location must be an object")
        city = (loc or {}).get("city")
        rid = body.get("restaurantId", body.get("restaurant_id"))
        if (city is not None and not isinstance(city, str)) or (rid is not None and not isinstance(rid, str)):
            return None, _error("city and restaurantId must be text")
        if rid:
            r = store.get_restaurant(rid)
            if not r:
                return None, _error("Unknown restaurant")
            if city and city.strip().lower() != r["city"]:
                return None, _error("That restaurant is not in that city")
            return r, None
        rows = store.search_restaurants(city=(city or "").strip().lower() or None, limit=1) if city else []
        if not rows:
            return None, _error("Give restaurantId, or a city that has restaurants")
        return rows[0], None

    @app.get("/api/bookings")
    def list_bookings(x_staff_token: Optional[str] = Header(default=None)):
        token = os.environ.get("VAIU_STAFF_TOKEN")  # read per request: staff only, and closed when no token is set
        if not token or not x_staff_token or not hmac.compare_digest(x_staff_token.encode(), token.encode()):
            return _error("Forbidden", 403)
        return [_public(b) for b in store.list_bookings()]

    @app.get("/api/bookings/availability/{year}/{month}")
    def month_availability(year: int, month: int, restaurant_id: str = DEFAULT_RESTAURANT_ID):
        if not 1 <= month <= 12 or not 2000 <= year <= 2100:
            return _error("year or month out of range")
        if not store.get_restaurant(restaurant_id):
            return _error("Unknown restaurant", 404)
        return {"year": year, "month": month, "availability": store.month_availability(restaurant_id, year, month)}

    @app.post("/api/bookings/check-availability")
    def check_availability(body: dict):
        d, t = body.get("bookingDate"), body.get("bookingTime")
        if not d or not t:
            return _error("bookingDate and bookingTime are required")
        r, bad = _restaurant_for(body)
        if bad:
            return bad
        res = tools.call("check_availability", {"restaurant_id": r["id"], "date": d, "time": t, "party_size": 1})
        if not res.ok:
            return _error(res.error.message, details=res.error.details)
        out = res.data
        return {"available": out["available"], "currentBookings": out["slot_bookings"],
                "maxBookings": out["slot_capacity"], "alternativeTimes": out["alternative_times"]}

    @app.post("/api/bookings/lookup")
    def lookup_booking(body: LookupBody, request: Request):
        CLIENT.set(_client(request))
        res = tools.call("lookup", {"booking_id": body.booking_id, "email": body.email})
        if not res.ok:
            if res.error.code == "rate_limited":
                return _error(res.error.message, 429)
            return _error(NOT_FOUND, 404)  # the same answer for a wrong id, a wrong email and a badly written id
        d = res.data
        return {"booking_id": d["booking_id"], "status": d["status"], "restaurant": browse.view(store.get_restaurant(d["restaurant_id"])),
                "date": d["date"], "time": d["time"], "party_size": d["party_size"], "customer_name": d["customer_name"]}

    @app.post("/api/bookings")
    def create_booking(body: dict):
        # The form's Send button is an explicit user action, so it counts as the confirmation here.
        # The idempotency key comes from the payload, so a double click books once.
        name = body.get("customerName") or body.get("name")
        email = body.get("email")
        guests = body.get("numberOfGuests", body.get("guests"))
        d = body.get("bookingDate") or body.get("date")
        t = body.get("bookingTime") or body.get("time")
        if not (name and email and d and t):
            return _error("customerName, email, bookingDate and bookingTime are required")
        if not all(isinstance(v, str) for v in (name, email, d, t)):
            return _error("customerName, email, bookingDate and bookingTime must be text")
        if isinstance(guests, bool) or not isinstance(guests, int) or not 1 <= guests <= 20:
            return _error("numberOfGuests must be a whole number from 1 to 20")
        if not looks_like_a_name(name):
            return _error("customerName does not look like a name")
        r, bad = _restaurant_for(body)
        if bad:
            return bad
        h = proposal_hash(r["id"], d, t, guests, name, email)
        gate.register(h)
        cid = gate.confirm(h)
        key = idempotency_key("http", h)
        CLIENT.set("http")
        res = tools.call("book", {"restaurant_id": r["id"], "date": d, "time": t, "party_size": guests,
                                  "customer_name": name, "email": email, "idempotency_key": key, "confirmation_id": cid})
        if not res.ok:
            e = res.error
            if e.code in ("slot_full", "day_full"):
                return JSONResponse({"error": "Time slot is fully booked", "available": False,
                                     "alternativeTimes": e.alternative_times,
                                     "message": "Please choose another time or date."}, status_code=409)
            return _error(e.message, details=e.details)
        b = store.get_booking(res.data["booking_id"])
        return {"message": "Booking confirmed", "booking": _public(b),
                "restaurant": r["name"], "replayed": res.data["replayed"]}

    @app.patch("/api/bookings/{booking_id}/cancel")
    def cancel_booking(booking_id: str, body: dict, request: Request):
        CLIENT.set(_client(request))
        res = tools.call("cancel", {"booking_id": booking_id, "email": body.get("email", "")})
        if not res.ok:
            code = {"booking_not_found": 404, "rate_limited": 429}.get(res.error.code, 400)
            return _error(res.error.message, code)
        return {"message": "Booking cancelled successfully", **res.data}

    return app
