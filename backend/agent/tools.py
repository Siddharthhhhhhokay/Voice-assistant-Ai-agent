"""The booking tools (search, check availability, book, cancel, lookup). Every call is validated with Pydantic before it runs.

Tools never raise to the caller: they return a ToolResult with ok/data/error.
"""
from datetime import date as _date, datetime
from typing import Callable, Optional

from pydantic import ValidationError

from backend.agent.confirm import ConfirmationGate
from backend.agent.schemas import (
    BookByPhoneInput, BookInput, BookOutput, CancelByPhoneInput, CancelInput, LookupByPhoneInput, CancelOutput, CheckAvailabilityInput, CheckAvailabilityOutput,
    LookupInput, LookupOutput, RestaurantOut, SearchRestaurantsInput, SearchRestaurantsOutput, ToolError, ToolResult,
)
from backend.booking.idempotency import proposal_hash
from backend.booking.limits import CLIENT, RateLimiter
from backend.booking.seed import CLOSING, OPENING
from backend.booking.store import BookingNotFound, BookingStore, DayFull, RestaurantNotFound, SlotFull


def _err(code, message, **kw) -> ToolResult:
    return ToolResult(ok=False, error=ToolError(code=code, message=message, **kw))


def _ok(model) -> ToolResult:
    return ToolResult(ok=True, data=model.model_dump())


class BookingTools:
    """`clock` returns the current local date and time. Left out, times already past today can still be booked
    (the evals and old tests rely on that); the web app passes a clock. `limiter` caps lookup and cancel attempts."""

    def __init__(self, store: BookingStore, gate: ConfirmationGate, today: Callable[[], _date] = _date.today, *,
                 clock: Optional[Callable[[], datetime]] = None, limiter: Optional[RateLimiter] = None):
        self.store, self.gate, self.today, self.clock, self.limiter = store, gate, today, clock, limiter
        self._dispatch = {
            "search_restaurants": self.search_restaurants,
            "check_availability": self.check_availability,
            "book": self.book,
            "cancel": self.cancel,
            "lookup": self.lookup,
            "book_by_phone": self.book_by_phone,  # phone calls: the caller's number is the contact
            "lookup_by_phone": self.lookup_by_phone,
            "cancel_by_phone": self.cancel_by_phone,
        }

    # -- entry point used by the agent --
    def call(self, name: str, args) -> ToolResult:
        fn = self._dispatch.get(name)
        if fn is None:
            return _err("unknown_tool", f"no tool named {name!r}")
        return fn(args)

    @staticmethod
    def _validate(model, args):
        try:
            return model.model_validate(args), None
        except ValidationError as e:
            # field names and messages only: never echo the input values
            details = [{"field": ".".join(str(p) for p in x["loc"]), "message": x["msg"]} for x in e.errors()]
            return None, _err("invalid_arguments", "tool arguments failed validation", details=details)

    def past_until(self, date_s: str) -> Optional[str]:
        """The latest time ("HH:MM") of that day that is already past, or None when the whole day is still ahead."""
        if self.clock is None:
            return None
        now = self.clock()
        if date_s == now.date().isoformat() == self.today().isoformat():
            return now.strftime("%H:%M")
        return None

    def _date_time_problem(self, date_s, time_s, restaurant=None):
        if _date.fromisoformat(date_s) < self.today():
            return _err("date_in_past", "that date is in the past")
        open_, close = (restaurant["hours"]["open"], restaurant["hours"]["close"]) if restaurant else (OPENING, CLOSING)
        if not (OPENING <= time_s < CLOSING) or not (open_ <= time_s < close):
            return _err("outside_hours", f"bookings are between {open_} and {close}")
        past = self.past_until(date_s)
        if past and time_s <= past:
            return _err("time_in_past", "that time has already passed today")
        return None

    def _attempt_allowed(self) -> bool:
        return self.limiter is None or self.limiter.allow(CLIENT.get())

    # -- tools --
    def search_restaurants(self, args) -> ToolResult:
        inp, bad = self._validate(SearchRestaurantsInput, args)
        if bad:
            return bad
        rows = self.store.search_restaurants(inp.city, inp.cuisine, inp.limit)
        keys = ("id", "name", "city", "cuisine", "slug", "area", "price", "hours")
        return _ok(SearchRestaurantsOutput(restaurants=[RestaurantOut(**{k: r[k] for k in keys}) for r in rows]))

    def check_availability(self, args) -> ToolResult:
        inp, bad = self._validate(CheckAvailabilityInput, args)
        if bad:
            return bad
        problem = self._date_time_problem(inp.date, inp.time, self.store.get_restaurant(inp.restaurant_id))
        if problem:
            return problem
        try:
            ok, reason, slot, _day, r = self.store.availability(inp.restaurant_id, inp.date, inp.time)
        except RestaurantNotFound:
            return _err("unknown_restaurant", "no such restaurant")
        alts = [] if ok else self.store.free_times(inp.restaurant_id, inp.date, near=inp.time, after=self.past_until(inp.date))
        return _ok(CheckAvailabilityOutput(available=ok, reason=reason, slot_bookings=slot,
                                           slot_capacity=r["slot_capacity"], alternative_times=alts))

    def book(self, args) -> ToolResult:
        return self._book(BookInput, args)

    def book_by_phone(self, args) -> ToolResult:
        return self._book(BookByPhoneInput, args)

    def _book(self, model, args) -> ToolResult:
        inp, bad = self._validate(model, args)
        if bad:
            return bad
        problem = self._date_time_problem(inp.date, inp.time, self.store.get_restaurant(inp.restaurant_id))
        if problem:
            return problem
        phone = getattr(inp, "phone", None)
        h = proposal_hash(inp.restaurant_id, inp.date, inp.time, inp.party_size, inp.customer_name, inp.email, phone)
        if not self.gate.verify(inp.confirmation_id, h):
            return _err("not_confirmed", "the user has not confirmed exactly this booking")
        try:
            booking, replayed = self.store.book(
                idempotency_key=inp.idempotency_key, restaurant_id=inp.restaurant_id,
                customer_name=inp.customer_name, email=inp.email, party_size=inp.party_size,
                date=inp.date, time=inp.time, phone=phone,
            )
        except RestaurantNotFound:
            return _err("unknown_restaurant", "no such restaurant")
        except (SlotFull, DayFull) as e:
            code = "slot_full" if isinstance(e, SlotFull) else "day_full"
            return _err(code, "no capacity left", alternative_times=self.store.free_times(inp.restaurant_id, inp.date, near=inp.time,
                                                                                         after=self.past_until(inp.date)))
        return _ok(BookOutput(booking_id=booking["booking_id"], status="confirmed", replayed=replayed,
                              restaurant_id=booking["restaurant_id"], date=booking["date"],
                              time=booking["time"], party_size=booking["party_size"]))

    def cancel(self, args) -> ToolResult:
        inp, bad = self._validate(CancelInput, args)
        if bad:
            return bad
        if not self._attempt_allowed():
            return _err("rate_limited", "too many attempts, try again later")
        try:
            booking, already = self.store.cancel(inp.booking_id, inp.email)
        except BookingNotFound:
            return _err("booking_not_found", "no booking matches that id and email")
        return _ok(CancelOutput(booking_id=booking["booking_id"],
                                status="already_cancelled" if already else "cancelled"))

    def cancel_by_phone(self, args) -> ToolResult:
        inp, bad = self._validate(CancelByPhoneInput, args)
        if bad:
            return bad
        if not self._attempt_allowed():
            return _err("rate_limited", "too many attempts, try again later")
        try:
            booking, already = self.store.cancel_by_phone(inp.booking_id, inp.phone)
        except BookingNotFound:
            return _err("booking_not_found", "no booking matches that id and phone number")
        return _ok(CancelOutput(booking_id=booking["booking_id"],
                                status="already_cancelled" if already else "cancelled"))

    def lookup_by_phone(self, args) -> ToolResult:
        inp, bad = self._validate(LookupByPhoneInput, args)
        if bad:
            return bad
        if not self._attempt_allowed():
            return _err("rate_limited", "too many attempts, try again later")
        try:
            b = self.store.lookup_by_phone(inp.booking_id, inp.phone)
        except BookingNotFound:
            return _err("booking_not_found", "no booking matches that id and phone number")
        return self._lookup_out(b)

    def lookup(self, args) -> ToolResult:
        inp, bad = self._validate(LookupInput, args)
        if bad:
            return bad
        if not self._attempt_allowed():
            return _err("rate_limited", "too many attempts, try again later")
        try:
            b = self.store.lookup(inp.booking_id, inp.email)
        except BookingNotFound:
            return _err("booking_not_found", "no booking matches that id and email")
        return self._lookup_out(b)

    def _lookup_out(self, b) -> ToolResult:
        return _ok(LookupOutput(booking_id=b["booking_id"], status=b["status"], restaurant_id=b["restaurant_id"],
                                restaurant=(self.store.get_restaurant(b["restaurant_id"]) or {}).get("name", ""),
                                date=b["date"], time=b["time"], party_size=b["party_size"], customer_name=b["customer_name"]))
