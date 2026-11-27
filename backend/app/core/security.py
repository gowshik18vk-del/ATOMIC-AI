import hmac
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Optional

from fastapi import status

from app.core.config import Settings
from app.core.errors import AppError


class InMemoryRateLimiter:
    """Sliding-window per-client rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit_rpm: int) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            q = self._buckets[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit_rpm:
                raise AppError(
                    code="rate_limit_exceeded",
                    message="Too many requests. Please wait a moment and try again.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    retryable=True,
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = InMemoryRateLimiter()


def verify_owner_admin(token: Optional[str], settings: Settings) -> None:
    """Verify owner-only admin access using constant-time comparison."""
    configured = (settings.owner_admin_token or "").strip()
    if not configured:
        raise AppError(
            code="owner_admin_disabled",
            message="Owner administration is not enabled on this server.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not token or not hmac.compare_digest(token.strip(), configured):
        raise AppError(
            code="unauthorized_owner",
            message="Owner authorization is required for this endpoint.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
