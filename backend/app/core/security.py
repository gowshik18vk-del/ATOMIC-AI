import base64
import hashlib
import hmac
import json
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


def create_session_token(user_id: str, secret: str, ttl_seconds: int = 86400 * 30) -> str:
    payload = {"sub": user_id, "exp": int(time.time()) + ttl_seconds}
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session_token(token: str, secret: str) -> Optional[str]:
    if not token or "." not in token:
        return None
    try:
        raw, sig = token.rsplit(".", 1)
        expected = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        sub = payload.get("sub")
        return str(sub) if sub else None
    except Exception:
        return None
