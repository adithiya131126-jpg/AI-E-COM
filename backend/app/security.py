"""Small in-process sliding-window limiter for sensitive API operations."""

from collections import defaultdict, deque
from threading import Lock
from time import monotonic


class SlidingWindowRateLimiter:
    def __init__(self):
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int, now: float | None = None) -> tuple[bool, int]:
        current = monotonic() if now is None else now
        cutoff = current - window_seconds
        with self._lock:
            events = self._events[key]
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                retry_after = max(1, int(events[0] + window_seconds - current + 0.999))
                return False, retry_after
            events.append(current)
            if len(self._events) > 4096:
                stale_keys = [name for name, samples in self._events.items() if not samples or samples[-1] <= cutoff]
                for name in stale_keys:
                    self._events.pop(name, None)
            return True, 0
