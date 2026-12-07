"""Failed-attempt limiter: slows guessing of a pairing code or a token."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable

MAX_FAILURES = 10
WINDOW_SECONDS = 60.0
MAX_TRACKED_KEYS = 256


class FailureLimiter:
    def __init__(
        self,
        max_failures: int = MAX_FAILURES,
        window_seconds: float = WINDOW_SECONDS,
        clock: Callable[[], float] | None = None,
    ):
        self._max = max_failures
        self._window = window_seconds
        self._clock = clock if clock is not None else time.monotonic
        self._failures: dict[str, deque[float]] = {}

    def blocked(self, key: str) -> bool:
        recent = self._recent(key)
        return recent is not None and len(recent) >= self._max

    def record_failure(self, key: str) -> None:
        if key not in self._failures and len(self._failures) >= MAX_TRACKED_KEYS:
            # Bounded memory: forget the address that failed least recently.
            oldest = min(self._failures, key=lambda item: self._failures[item][-1])
            del self._failures[oldest]
        self._failures.setdefault(key, deque()).append(self._clock())

    def _recent(self, key: str) -> deque[float] | None:
        recent = self._failures.get(key)
        if recent is None:
            return None
        limit = self._clock() - self._window
        while recent and recent[0] < limit:
            recent.popleft()
        if not recent:
            del self._failures[key]
            return None
        return recent
