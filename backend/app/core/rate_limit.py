"""In-process sliding-window rate limiter (ARCHITECTURE.md D10).

Single-instance only; a multi-instance deployment would need a shared store (e.g. Redis).
"""

import math
import threading
import time
from collections import defaultdict, deque

from fastapi import Request, status

from app.core.errors import AppError

# Longer than every window in use, so cleaning up never forgives an attempt.
CLEANUP_SECONDS = 300.0


class RateLimitedError(AppError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "RATE_LIMITED"


class RateLimiter:
    def __init__(self, *, enabled: bool = True) -> None:
        self.enabled = enabled
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._next_cleanup = 0.0

    def hit(self, key: str, *, limit: int, window_seconds: float = 60.0) -> None:
        """Record one attempt for `key`; raise RateLimitedError when over `limit`."""
        if not self.enabled:
            return
        now = time.monotonic()
        with self._lock:
            self._forget_idle(now)
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = max(1, math.ceil(hits[0] + window_seconds - now))
                raise RateLimitedError(
                    "Too many attempts. Please wait a moment and try again.",
                    details={"retry_after_seconds": retry_after},
                )
            hits.append(now)

    def _forget_idle(self, now: float) -> None:
        """Drop keys without recent attempts. Otherwise, anyone could fill the memory by
        trying to sign in with endless made-up email addresses."""
        if now < self._next_cleanup:
            return
        self._next_cleanup = now + CLEANUP_SECONDS
        for key in [k for k, hits in self._hits.items() if hits[-1] <= now - CLEANUP_SECONDS]:
            del self._hits[key]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_ip(request: Request) -> str:
    # Uvicorn's --proxy-headers already resolves X-Forwarded-For from trusted proxies.
    return request.client.host if request.client else "unknown"
