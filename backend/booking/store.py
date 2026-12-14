"""SQLite booking store. Never touches the production MongoDB database.

Capacity is checked and the row inserted inside one BEGIN IMMEDIATE
transaction, so concurrent requests cannot exceed the limits. A partial unique
index on idempotency_key (confirmed rows only) makes a retry return the
original booking instead of creating a second one.
"""
import sqlite3
import threading
import uuid
from datetime import datetime, timezone

from backend.booking.seed import DAY_CAPACITY, RESTAURANTS, SLOT_CAPACITY, SLOT_GRID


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
    created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_bookings_idem
    ON bookings(idempotency_key) WHERE status = 'confirmed';
CREATE INDEX IF NOT EXISTS ix_bookings_slot ON bookings(restaurant_id, date, time);
"""


class BookingStore:
    def __init__(self, path: str = ":memory:", seed: bool = True):
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=15)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        if seed:
            self.seed()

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
        return dict(row) if row else None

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
            return [dict(r) for r in self._conn.execute(sql, args).fetchall()]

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

    def free_times(self, restaurant_id, date, limit=3, near=None):
        """Free slots that day. With `near` ("HH:MM") the closest ones to that time come first-picked, shown in time order."""
        free = [t for t in SLOT_GRID if self.availability(restaurant_id, date, t)[0]]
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
    def book(self, *, idempotency_key, restaurant_id, customer_name, email, party_size, date, time):
        """Returns (booking, replayed). Raises SlotFull, DayFull, RestaurantNotFound."""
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
                    "party_size, date, time, status, created_at) VALUES (?,?,?,?,?,?,?,?, 'confirmed', ?)",
                    (booking_id, idempotency_key, restaurant_id, customer_name, email, party_size, date, time,
                     datetime.now(timezone.utc).isoformat()),
                )
                self._conn.execute("COMMIT")
                return self.get_booking(booking_id), False
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def cancel(self, booking_id, email):
        """Returns (booking, already_cancelled). The email must match the booking."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                row = self._conn.execute("SELECT * FROM bookings WHERE booking_id=?", (booking_id,)).fetchone()
                if not row or row["email"].strip().lower() != email.strip().lower():
                    # same error for unknown id and wrong email: do not reveal which
                    raise BookingNotFound(booking_id)
                if row["status"] == "cancelled":
                    self._conn.execute("COMMIT")
                    return dict(row), True
                self._conn.execute("UPDATE bookings SET status='cancelled' WHERE booking_id=?", (booking_id,))
                self._conn.execute("COMMIT")
                return self.get_booking(booking_id), False
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
