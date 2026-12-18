"""A simple in-memory limit on how often one client may try a booking id and email (lookup or cancel).

Attempts are guesses at somebody's booking, so they are counted whether or not they succeed. The count lives in this
process only: it resets on restart and is not shared between processes.
"""
import threading
import time
from collections import OrderedDict, deque
from contextvars import ContextVar

CLIENT: ContextVar[str] = ContextVar("client", default="local")  # set by the web layer for each request


class RateLimiter:
    def __init__(self, max_attempts=10, window_s=600.0, clock=time.monotonic, max_clients=10000):
        self.max_attempts, self.window_s, self.clock, self.max_clients = max_attempts, window_s, clock, max_clients
        self._lock, self._hits = threading.Lock(), OrderedDict()

    def allow(self, client: str) -> bool:
        """Counts one attempt. False means this client has used up its attempts for now."""
        now = self.clock()
        with self._lock:
            hits = self._hits.setdefault(client, deque())
            self._hits.move_to_end(client)
            while hits and now - hits[0] >= self.window_s:
                hits.popleft()
            if len(hits) >= self.max_attempts:
                return False
            hits.append(now)
            while len(self._hits) > self.max_clients:
                self._hits.popitem(last=False)
            return True
