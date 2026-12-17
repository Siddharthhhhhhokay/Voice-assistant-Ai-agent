"""Pydantic schemas for every tool input and output. Tool calls are validated against these before running."""
import re
from datetime import date as _date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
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

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if not EMAIL_RE.match(v):
            raise ValueError("invalid email format")
        return v


class CancelOutput(BaseModel):
    booking_id: str
    status: Literal["cancelled", "already_cancelled"]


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


class SlotEdits(Strict):
    """Details a user edits directly in the booking card."""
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
        return v if v is None else _check_time(v)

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
