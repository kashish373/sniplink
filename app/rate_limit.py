"""A small in-memory sliding-window rate limiter."""

import math
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, status

from app.config import settings
from app.security import CurrentUser


class RateLimiter:
    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests: dict[int, deque[float]] = defaultdict(deque)
        self.lock = Lock()

    def check(self, user_id: int) -> int:
        """Record a request. Return 0 if allowed, else the seconds to wait."""
        now = time.monotonic()
        with self.lock:
            times = self.requests[user_id]
            while times and times[0] <= now - self.window_seconds:
                times.popleft()
            if len(times) >= self.max_requests:
                return math.ceil(times[0] + self.window_seconds - now)
            times.append(now)
            return 0

    def reset(self) -> None:
        with self.lock:
            self.requests.clear()


link_limiter = RateLimiter(
    settings.rate_limit_requests, settings.rate_limit_window_seconds
)


def limit_link_creation(user: CurrentUser) -> None:
    wait = link_limiter.check(user.id)
    if wait:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many links created. Try again in {wait} seconds",
            headers={"Retry-After": str(wait)},
        )
