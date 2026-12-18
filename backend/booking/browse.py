"""The restaurant views the web screens read: a list for a city, one restaurant with its time slots.

`after` is a function from a date to the latest time of that day that is already past ("HH:MM"), or None.
"""
from typing import Callable, Optional

from backend.booking.store import BookingStore

PUBLIC = ("id", "name", "city", "cuisine", "slug", "area", "price", "hours", "description")
NEXT_TIMES = 3


def view(r: dict) -> dict:
    return {k: r[k] for k in PUBLIC}


def row_for(store: BookingStore, after_for: Callable[[str], Optional[str]], r: dict, date=None, time=None) -> dict:
    """One restaurant. With a date: `next_times`. With a date and a time: `available` too."""
    row = view(r)
    if date:
        after = after_for(date)
        row["next_times"] = store.free_times(r["id"], date, limit=NEXT_TIMES, near=time, after=after)
        if time:
            row["available"] = any(s["time"] == time and s["available"] for s in store.slot_map(r["id"], date, after))
    return row


def list_restaurants(store: BookingStore, after_for: Callable[[str], Optional[str]], city=None, cuisine=None,
                     date=None, time=None) -> list:
    """Restaurants in seed order. With a date: each has `next_times`. With a date and a time: `available`, and the free ones come first."""
    out = [row_for(store, after_for, r, date, time) for r in store.search_restaurants(city=city, cuisine=cuisine, limit=1000)]
    if date and time:
        out.sort(key=lambda row: not row["available"])  # stable: seed order inside each group
    return out


def restaurant_detail(store: BookingStore, after_for: Callable[[str], Optional[str]], slug: str, date=None) -> Optional[dict]:
    r = store.get_restaurant_by_slug(slug)
    if not r:
        return None
    out = {**view(r), "facts": r["facts"]}
    if date:
        out["slots"] = store.slot_map(r["id"], date, after_for(date))
    return out
