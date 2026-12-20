"""
A small per-client rate limiter for the public demo (roadmap F5).

The demo is open to anyone, so uploads and campaign starts are limited per
client IP address to stop one visitor flooding it. The local app has one
trusted user and no limit. Counts live in memory: there is one process
(see the Dockerfile) and a restart forgetting them is harmless.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from app.core.errors import RateLimitedError


class SlidingWindowLimiter:
    """Allows at most `limit` hits per key within any `window_seconds`."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def hit(self, key: str) -> None:
        """Record a hit for `key`, or raise `RateLimitedError` if over the limit."""
        now = self._clock()
        with self._lock:
            self._forget_idle_keys(now)
            hits = self._hits.setdefault(key, deque())
            if len(hits) >= self._limit:
                raise RateLimitedError(max(1, math.ceil(hits[0] + self._window - now)))
            hits.append(now)

    def _forget_idle_keys(self, now: float) -> None:
        """Drop expired hits, and keys with none left, so memory stays bounded."""
        cutoff = now - self._window
        for key in list(self._hits):
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if not hits:
                del self._hits[key]
