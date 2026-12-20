"""Pydantic schemas for every tool input and output. Tool calls are validated against these before running."""
import re
import unicodedata
from datetime import date as _date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.booking.seed import RESTAURANTS, SLOT_GRID

SERVED = {r[2] for r in RESTAURANTS}
NOT_NAMES = {"unknown", "customer", "anonymous", "guest", "user", "none", "null", "test", "name", "john doe", "jane doe",
             "yes", "no", "ok", "okay", "yeah", "yep", "nope", "sure", "haan", "han", "nahi", "nahin", "hello", "hi", "hey",
             "cancel", "confirm"}


def looks_like_a_name(v: str) -> bool:
    """For a name typed into a form: only letters (any script), spaces and . ' - , and not a word like "yes" or "unknown".
    Stricter checks on names heard in speech live in nlu_who; a form should not refuse "Will Smith" or "Jo"."""
    v = v.strip()
    kinds = [unicodedata.category(c)[0] for c in v]
    return (0 < len(v) <= 80 and v.lower() not in NOT_NAMES and "L" in kinds
            and all(k in "LM" or c in " .'’-" for k, c in zip(kinds, v)))
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")  # E.164: the caller's number as Twilio gives it
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _check_date(v: str) -> str:
    try:
        _date.fromisoformat(v)
    except ValueError as e:
        raise ValueError("date must be YYYY-MM-DD") from e
    return v


def _check_time(v: str) -> str:
    if not TIME_RE.match(v):
        raise ValueError("time must be HH:MM (24-hour)")
    return v


# ---- search_restaurants ----
class SearchRestaurantsInput(Strict):
    city: Optional[str] = Field(default=None, max_length=40)
    cuisine: Optional[str] = Field(default=None, max_length=40)
    party_size: Optional[int] = Field(default=None, ge=1, le=20)
    limit: int = Field(default=5, ge=1, le=20)

    @field_validator("city", "cuisine")
    @classmethod
    def _lower(cls, v):
        return v.lower() if v else v


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    slug: str = ""
    area: str = ""
    price: int = 2
    hours: dict = {}


class SearchRestaurantsOutput(BaseModel):
    restaurants: list[RestaurantOut]


# ---- check_availability ----
class CheckAvailabilityInput(Strict):
    restaurant_id: str = Field(min_length=1, max_length=20)
    date: str
    time: str
    party_size: int = Field(ge=1, le=20)

    @field_validator("date")
    @classmethod
    def _d(cls, v):
        return _check_date(v)

    @field_validator("time")
    @classmethod
    def _t(cls, v):
        return _check_time(v)


class CheckAvailabilityOutput(BaseModel):
    available: bool
    reason: Literal["ok", "slot_full", "day_full"]
    slot_bookings: int
    slot_capacity: int
    alternative_times: list[str] = []


# ---- book ----
class BookInput(Strict):
    restaurant_id: str = Field(min_length=1, max_length=20)
    date: str
    time: str
    party_size: int = Field(ge=1, le=20)
    customer_name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=80)
    confirmation_id: str = Field(min_length=8, max_length=80)

    @field_validator("date")
    @classmethod
    def _d(cls, v):
        return _check_date(v)

    @field_validator("time")
    @classmethod
    def _t(cls, v):
        return _check_time(v)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if not EMAIL_RE.match(v):
            raise ValueError("invalid email format")
        return v


class BookByPhoneInput(BookInput):
    """A booking made on a phone call: the caller's number is the contact, there is no email."""
    email: str = Field(default="", max_length=0)
    phone: str = Field(pattern=PHONE_RE.pattern)


class BookOutput(BaseModel):
    booking_id: str
    status: Literal["confirmed"]
    replayed: bool
    restaurant_id: str
    date: str
    time: str
    party_size: int


# ---- cancel ----
class CancelInput(Strict):
    booking_id: str = Field(pattern=r"^bk_[0-9a-f]{12}$")
    email: str = Field(max_length=120)

    @field_validator("booking_id", mode="before")
    @classmethod
    def _id(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if not EMAIL_RE.match(v):
            raise ValueError("invalid email format")
        return v


class CancelOutput(BaseModel):
    booking_id: str
    status: Literal["cancelled", "already_cancelled"]


class CancelByPhoneInput(Strict):
    booking_id: str = Field(pattern=r"^bk_[0-9a-f]{12}$")
    phone: str = Field(pattern=PHONE_RE.pattern)

    @field_validator("booking_id", mode="before")
    @classmethod
    def _id(cls, v):
        return v.strip().lower() if isinstance(v, str) else v


class LookupByPhoneInput(CancelByPhoneInput):
    pass


# ---- lookup: what a booking is, for the person who holds its id and email ----
class LookupInput(CancelInput):
    pass


class LookupOutput(BaseModel):
    booking_id: str
    status: Literal["confirmed", "cancelled"]
    restaurant_id: str
    restaurant: str
    date: str
    time: str
    party_size: int
    customer_name: str


# ---- tool result envelope ----
class ToolError(BaseModel):
    code: str
    message: str
    details: list[dict] = []
    alternative_times: list[str] = []


class ToolResult(BaseModel):
    ok: bool
    data: Optional[dict] = None
    error: Optional[ToolError] = None


# ---- slots the language layer extracts (all optional) ----
class Slots(BaseModel):
    model_config = ConfigDict(extra="ignore")
    city: Optional[str] = None
    cuisine: Optional[str] = None
    date: Optional[str] = None
    date_options: Optional[list[str]] = None  # an ambiguous day such as "next Friday": the agent asks which one
    time: Optional[str] = None
    party_size: Optional[int] = Field(default=None, ge=1, le=20)
    customer_name: Optional[str] = None
    email: Optional[str] = None
    booking_id: Optional[str] = None
    cancel: bool = False
    # names of the slots above whose value came only from a language model and is not supported by the user's own words
    # (backend/llm/merge.py). The agent reads them back before anything can be booked.
    unverified: list[str] = []


class SlotEdits(Strict):
    """Details a user edits directly in the booking card. They are checked like the same details typed in the chat."""
    restaurant_id: Optional[str] = Field(default=None, min_length=1, max_length=20)
    city: Optional[str] = Field(default=None, min_length=1, max_length=60)
    cuisine: Optional[str] = Field(default=None, min_length=1, max_length=60)
    date: Optional[str] = None
    time: Optional[str] = None
    party_size: Optional[int] = Field(default=None, ge=1, le=20)
    customer_name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    email: Optional[str] = None

    @field_validator("date")
    @classmethod
    def _d(cls, v):
        return v if v is None else _check_date(v)

    @field_validator("time")
    @classmethod
    def _t(cls, v):
        if v is not None and _check_time(v) not in SLOT_GRID:
            raise ValueError("time must be on the half hour, 12:00 to 22:30")
        return v

    @field_validator("customer_name")
    @classmethod
    def _n(cls, v):
        if v is not None and not looks_like_a_name(v):
            raise ValueError("that does not look like a name")
        return v if v is None else v.strip()

    @field_validator("email")
    @classmethod
    def _e(cls, v):
        if v is not None and not EMAIL_RE.match(v.strip()):
            raise ValueError("email is not valid")
        return v if v is None else v.strip().lower()

    @field_validator("city", "cuisine")
    @classmethod
    def _l(cls, v):
        return v if v is None else v.strip().lower()

    @field_validator("city")
    @classmethod
    def _served(cls, v):
        if v is not None and v not in SERVED:
            raise ValueError("no restaurants in that city")
        return v
