# SPDX-License-Identifier: AGPL-3.0-only
"""Thread-safe token buckets keyed by a string (used by the gateway and llm-gateway)."""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

MAX_KEYS = 20_000


@dataclass
class _Bucket:
    tokens: float
    at: float


class TokenBucket:
    def __init__(
        self, per_minute: float, burst: int | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.rate = per_minute / 60.0
        self.capacity = float(burst if burst is not None else per_minute)
        self.clock = clock
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def take(self, key: str, n: float = 1.0) -> int | None:
        """Consume n tokens (one by default). Returns None if allowed, else seconds to wait (for Retry-After).
        A request bigger than the whole bucket can never pass."""
        now = self.clock()
        with self._lock:
            b = self._buckets.get(key)
            if b is None:
                if len(self._buckets) >= MAX_KEYS:
                    self._prune(now)
                b = self._buckets[key] = _Bucket(self.capacity, now)
            b.tokens = min(self.capacity, b.tokens + (now - b.at) * self.rate)
            b.at = now
            if b.tokens >= n:
                b.tokens -= n
                return None
            return max(1, math.ceil((min(n, self.capacity) - b.tokens) / self.rate))

    def _prune(self, now: float) -> None:
        full = [k for k, b in self._buckets.items() if b.tokens + (now - b.at) * self.rate >= self.capacity]
        for k in full:
            del self._buckets[k]
        if len(self._buckets) >= MAX_KEYS:  # still full: drop the oldest half
            for k in sorted(self._buckets, key=lambda k: self._buckets[k].at)[: MAX_KEYS // 2]:
                del self._buckets[k]
