"""The state of calls in progress. In memory only: a restart ends every call's state (Twilio then starts the call over).

One Call per CallSid holds the language, the turn counter, the last answer (so a retried request gets it again) and the
miss count. Calls end by the status callback, by our own hang-up, or by the idle sweep.
"""
import threading
import time
from collections import OrderedDict
from typing import Optional

IDLE_TTL_S = 30 * 60  # a call that never reports its end is dropped after this long without a request
TOMBSTONE_TTL_S = 10 * 60  # after our own hang-up, a retry of the last request still gets the same goodbye for this long


class Call:
    def __init__(self, sid: str, phone: str, now: float):
        self.sid, self.phone, self.touched = sid, phone, now
        self.lang: Optional[str] = None  # "en" or "hi", set by the first answer
        self.turn = 1  # the turn number the next request must carry (it is in the Gather action URL, which is signed)
        self.tokens: dict = {}  # I-Twilio-Idempotency-Token -> the answer given to that request (a retry carries the same token)
        self.last_twiml = ""  # the answer to the last request: a retry of it gets this again and runs nothing
        self.prompt = ""  # the last question, said again after silence
        self.snap = None  # (question, slots, proposal) after the last agent answer
        self.misses, self.miss_key = 0, None  # unanswered tries in a row on one question
        self.booking_id: Optional[str] = None  # set once a booking is made: the call is then in its "repeat or goodbye" part
        self.repeats = 0
        self.dead = False
        self.lock = threading.Lock()  # one request of a call at a time


class CallRegistry:
    def __init__(self, ttl=IDLE_TTL_S, tombstone_ttl=TOMBSTONE_TTL_S, clock=time.monotonic):
        self.ttl, self.tombstone_ttl, self.clock = ttl, tombstone_ttl, clock
        self._guard = threading.Lock()
        self._calls: dict[str, Call] = {}
        self._tombs: OrderedDict[str, tuple] = OrderedDict()

    def get_or_create(self, sid: str, phone: str) -> Call:
        with self._guard:
            call = self._calls.get(sid)
            if call is None:
                call = self._calls[sid] = Call(sid, phone, self.clock())
            return call

    def get(self, sid: str) -> Optional[Call]:
        with self._guard:
            return self._calls.get(sid)

    def touch(self, call: Call):
        call.touched = self.clock()

    def end(self, call: Call, goodbye: Optional[str] = None):
        """Removes the call. With `goodbye` (our own hang-up) its TwiML is kept a while for a retried last request."""
        with self._guard:
            call.dead = True
            if self._calls.get(call.sid) is call:
                del self._calls[call.sid]
            if goodbye is not None:
                self._tombs.pop(call.sid, None)
                self._tombs[call.sid] = (goodbye, self.clock())

    def tombstone(self, sid: str) -> Optional[str]:
        with self._guard:
            self._expire_tombs()
            t = self._tombs.get(sid)
            return t[0] if t else None

    def forget_tombstone(self, sid: str):
        with self._guard:
            self._tombs.pop(sid, None)

    def idle(self) -> list:
        """Calls with no request for longer than the TTL."""
        now = self.clock()
        with self._guard:
            self._expire_tombs()
            return [c for c in self._calls.values() if now - c.touched > self.ttl]

    def _expire_tombs(self):
        now = self.clock()
        while self._tombs:
            sid, (_, born) = next(iter(self._tombs.items()))
            if now - born <= self.tombstone_ttl:
                break
            del self._tombs[sid]

    def __len__(self):
        with self._guard:
            return len(self._calls)
