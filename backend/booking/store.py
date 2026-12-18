"""SQLite booking store. Never touches the production MongoDB database.

Capacity is checked and the row inserted inside one BEGIN IMMEDIATE
transaction, so concurrent requests cannot exceed the limits. A partial unique
index on idempotency_key (confirmed rows only) makes a retry return the
original booking instead of creating a second one.
"""
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone

from backend.booking.seed import DAY_CAPACITY, DETAILS, RESTAURANTS, SLOT_CAPACITY, SLOT_GRID


class StoreError(Exception):
    pass


class RestaurantNotFound(StoreError):
    pass


class SlotFull(StoreError):
    pass


class DayFull(StoreError):
    pass


class BookingNotFound(StoreError):
    pass


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def with_details(row: dict) -> dict:
    """A restaurant row plus what its page shows (slug, area, price, hours, description, facts)."""
    d = DETAILS.get(row["id"], {})
    open_, close = d.get("hours", ("12:00", "23:00"))
    return {**row, "slug": slugify(row["name"]), "area": d.get("area", ""), "price": d.get("price", 2),
            "hours": {"open": open_, "close": close}, "description": d.get("description", ""),
            "facts": list(d.get("facts", []))}


SCHEMA = """
CREATE TABLE IF NOT EXISTS restaurants (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL,
    slot_capacity INTEGER NOT NULL, day_capacity INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    booking_id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
    customer_name TEXT NOT NULL,
    email TEXT NOT NULL,
    party_size INTEGER NOT NULL,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed',
    created_at TEXT NOT NULL,
    phone TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_bookings_idem
    ON bookings(idempotency_key) WHERE status = 'confirmed';
CREATE INDEX IF NOT EXISTS ix_bookings_slot ON bookings(restaurant_id, date, time);
"""


def _same_email(row: dict, email: str) -> bool:
    """An empty email matches nothing (a phone booking has an empty email)."""
    given = (email or "").strip().lower()
    return bool(given) and (row["email"] or "").strip().lower() == given


def _same_phone(row: dict, phone: str) -> bool:
    given = (phone or "").strip()
    return bool(given) and (row.get("phone") or "") == given


class BookingStore:
    def __init__(self, path: str = ":memory:", seed: bool = True):
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=15)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._add_phone_column()
        if seed:
            self.seed()

    def _add_phone_column(self):
        """Database files made before phone bookings have no phone column: add it in place (existing rows keep NULL)."""
        with self._lock:
            cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(bookings)")}
            if "phone" not in cols:
                try:
                    self._conn.execute("ALTER TABLE bookings ADD COLUMN phone TEXT")
                except sqlite3.OperationalError:  # another process added it first
                    pass

    def seed(self):
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            for rid, name, city, cuisine in RESTAURANTS:
                self._conn.execute(
                    "INSERT OR IGNORE INTO restaurants VALUES (?,?,?,?,?,?)",
                    (rid, name, city, cuisine, SLOT_CAPACITY, DAY_CAPACITY),
                )
            self._conn.execute("COMMIT")

    def close(self):
        self._conn.close()

    # ---- reads ----
    def get_restaurant(self, restaurant_id):
        with self._lock:
            row = self._conn.execute("SELECT * FROM restaurants WHERE id=?", (restaurant_id,)).fetchone()
        return with_details(dict(row)) if row else None

    def get_restaurant_by_slug(self, slug):
        return next((r for r in self.search_restaurants(limit=1000) if r["slug"] == slug), None)

    def cities(self):
        """Only cities that have a restaurant, by name: [{"id", "name", "restaurants"}]."""
        with self._lock:
            rows = self._conn.execute("SELECT city, COUNT(*) n FROM restaurants GROUP BY city ORDER BY city").fetchall()
        return [{"id": r["city"], "name": r["city"].title(), "restaurants": r["n"]} for r in rows]

    def search_restaurants(self, city=None, cuisine=None, limit=5):
        sql, args = "SELECT * FROM restaurants WHERE 1=1", []
        if city:
            sql += " AND city=?"
            args.append(city.strip().lower())
        if cuisine:
            sql += " AND cuisine LIKE ?"
            args.append(f"%{cuisine.strip().lower()}%")
        sql += " ORDER BY id LIMIT ?"
        args.append(limit)
        with self._lock:
            return [with_details(dict(r)) for r in self._conn.execute(sql, args).fetchall()]

    def _counts(self, restaurant_id, date, time):
        slot = self._conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE restaurant_id=? AND date=? AND time=? AND status='confirmed'",
            (restaurant_id, date, time),
        ).fetchone()[0]
        day = self._conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE restaurant_id=? AND date=? AND status='confirmed'",
            (restaurant_id, date),
        ).fetchone()[0]
        return slot, day

    def availability(self, restaurant_id, date, time):
        """Returns (available, reason, slot_bookings, day_bookings, restaurant)."""
        with self._lock:
            r = self.get_restaurant(restaurant_id)
            if not r:
                raise RestaurantNotFound(restaurant_id)
            slot, day = self._counts(restaurant_id, date, time)
        if slot >= r["slot_capacity"]:
            return False, "slot_full", slot, day, r
        if day >= r["day_capacity"]:
            return False, "day_full", slot, day, r
        return True, "ok", slot, day, r

    def slot_map(self, restaurant_id, date, after=None):
        """Every bookable time of that day as [{"time", "available"}]. Times up to `after` ("HH:MM") are not available."""
        with self._lock:
            r = self.get_restaurant(restaurant_id)
            if not r:
                raise RestaurantNotFound(restaurant_id)
            rows = self._conn.execute(
                "SELECT time, COUNT(*) c FROM bookings WHERE restaurant_id=? AND date=? AND status='confirmed' GROUP BY time",
                (restaurant_id, date),
            ).fetchall()
        per_slot, day = {row["time"]: row["c"] for row in rows}, sum(row["c"] for row in rows)
        open_, close = r["hours"]["open"], r["hours"]["close"]
        return [{"time": t, "available": day < r["day_capacity"] and per_slot.get(t, 0) < r["slot_capacity"]
                 and not (after and t <= after)}
                for t in SLOT_GRID if open_ <= t < close]

    def free_times(self, restaurant_id, date, limit=3, near=None, after=None):
        """Free slots that day. With `near` ("HH:MM") the closest ones to that time come first-picked, shown in time order."""
        free = [s["time"] for s in self.slot_map(restaurant_id, date, after) if s["available"]]
        if near:
            mins = lambda t: int(t[:2]) * 60 + int(t[3:5])  # noqa: E731
            free = sorted(free, key=lambda t: abs(mins(t) - mins(near)))[:limit]
            return sorted(free)
        return free[:limit]

    def get_booking(self, booking_id):
        with self._lock:
            row = self._conn.execute("SELECT * FROM bookings WHERE booking_id=?", (booking_id,)).fetchone()
        return dict(row) if row else None

    def list_bookings(self):
        with self._lock:
            return [dict(r) for r in self._conn.execute("SELECT * FROM bookings ORDER BY created_at DESC")]

    def count_confirmed(self, restaurant_id=None):
        sql, args = "SELECT COUNT(*) FROM bookings WHERE status='confirmed'", []
        if restaurant_id:
            sql += " AND restaurant_id=?"
            args.append(restaurant_id)
        with self._lock:
            return self._conn.execute(sql, args).fetchone()[0]

    def month_availability(self, restaurant_id, year, month):
        import calendar

        with self._lock:
            r = self.get_restaurant(restaurant_id)
            if not r:
                raise RestaurantNotFound(restaurant_id)
            prefix = f"{year:04d}-{month:02d}-"
            rows = self._conn.execute(
                "SELECT date, time, COUNT(*) c FROM bookings WHERE restaurant_id=? AND date LIKE ? "
                "AND status='confirmed' GROUP BY date, time",
                (restaurant_id, prefix + "%"),
            ).fetchall()
        per_day = {}
        for row in rows:
            d = per_day.setdefault(row["date"], {"slots": {}, "total": 0})
            d["slots"][row["time"]] = row["c"]
            d["total"] += row["c"]
        out = []
        for day in range(1, calendar.monthrange(year, month)[1] + 1):
            ds = f"{year:04d}-{month:02d}-{day:02d}"
            d = per_day.get(ds, {"slots": {}, "total": 0})
            full = any(c >= r["slot_capacity"] for c in d["slots"].values()) or d["total"] >= r["day_capacity"]
            out.append({"date": ds, "available": not full, "totalBookings": d["total"], "slots": d["slots"]})
        return out

    # ---- writes ----
    def book(self, *, idempotency_key, restaurant_id, customer_name, email, party_size, date, time, phone=None):
        """Returns (booking, replayed). Raises SlotFull, DayFull, RestaurantNotFound.
        A booking made by phone call has the caller's number in `phone` (E.164) and an empty email; a web booking has an email."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute(
                    "SELECT * FROM bookings WHERE idempotency_key=? AND status='confirmed'",
                    (idempotency_key,),
                ).fetchone()
                if row:
                    self._conn.execute("COMMIT")
                    return dict(row), True
                r = self.get_restaurant(restaurant_id)
                if not r:
                    raise RestaurantNotFound(restaurant_id)
                slot, day = self._counts(restaurant_id, date, time)
                if slot >= r["slot_capacity"]:
                    raise SlotFull(f"{restaurant_id} {date} {time}")
                if day >= r["day_capacity"]:
                    raise DayFull(f"{restaurant_id} {date}")
                booking_id = "bk_" + uuid.uuid4().hex[:12]
                self._conn.execute(
                    "INSERT INTO bookings (booking_id, idempotency_key, restaurant_id, customer_name, email, "
                    "party_size, date, time, status, created_at, phone) VALUES (?,?,?,?,?,?,?,?, 'confirmed', ?, ?)",
                    (booking_id, idempotency_key, restaurant_id, customer_name, email, party_size, date, time,
                     datetime.now(timezone.utc).isoformat(), phone),
                )
                self._conn.execute("COMMIT")
                return self.get_booking(booking_id), False
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def lookup(self, booking_id, email):
        """The booking, when the email matches. The same error for an unknown id and a wrong email."""
        row = self.get_booking(booking_id)
        if not row or not _same_email(row, email):
            raise BookingNotFound(booking_id)
        return row

    def lookup_by_phone(self, booking_id, phone):
        """The booking, when it was made by a call from exactly this number. Web bookings (no phone) never match."""
        row = self.get_booking(booking_id)
        if not row or not _same_phone(row, phone):
            raise BookingNotFound(booking_id)
        return row

    def cancel(self, booking_id, email):
        """Returns (booking, already_cancelled). The email must match the booking."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute("SELECT * FROM bookings WHERE booking_id=?", (booking_id,)).fetchone()
                if not row or not _same_email(dict(row), email):
                    # same error for unknown id and wrong email: do not reveal which
                    raise BookingNotFound(booking_id)
                return self._cancel_row(booking_id, row)
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def cancel_by_phone(self, booking_id, phone):
        """Like cancel(), for a booking made by call: the caller's number must be the one on the booking."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute("SELECT * FROM bookings WHERE booking_id=?", (booking_id,)).fetchone()
                if not row or not _same_phone(dict(row), phone):
                    raise BookingNotFound(booking_id)
                return self._cancel_row(booking_id, row)
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def _cancel_row(self, booking_id, row):
        """Inside the open transaction of cancel() / cancel_by_phone(): marks the booking cancelled and commits."""
        if row["status"] == "cancelled":
            self._conn.execute("COMMIT")
            return dict(row), True
        self._conn.execute("UPDATE bookings SET status='cancelled' WHERE booking_id=?", (booking_id,))
        self._conn.execute("COMMIT")
        return self.get_booking(booking_id), False
