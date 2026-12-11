"""In-memory sliding-window rate limiter for API hardening."""

import time
from collections import defaultdict, deque

from fastapi import Request, status

from app.core.config import get_settings
from app.core.exceptions import OpsPilotError


class SlidingWindowRateLimiter:
    """Simple per-client sliding-window rate limiter (60-second window)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int | None = None) -> None:
        effective_limit = limit if limit is not None else get_settings().rate_limit_per_minute
        if effective_limit <= 0:
            return
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= effective_limit:
            raise OpsPilotError(
                message="Rate limit exceeded. Please retry shortly.",
                code="rate_limit_exceeded",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        bucket.append(now)

    def reset(self) -> None:
        self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing per-IP rate limiting."""
    client_host = request.client.host if request.client else "unknown"
    rate_limiter.check(client_host)
