import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

from app.core.config import get_settings

_SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
    re.compile(r"(x-goog-api-key[\"':=\s]+)[A-Za-z0-9._\-]{8,}", re.IGNORECASE),
    re.compile(r"(x-owner-token[\"':=\s]+)[A-Za-z0-9._\-]{6,}", re.IGNORECASE),
    re.compile(r"(sk-or-v1-[A-Za-z0-9]{8,})", re.IGNORECASE),
    re.compile(r"(nvapi-[A-Za-z0-9._\-]{8,})", re.IGNORECASE),
    re.compile(r"(gsk_[A-Za-z0-9]{8,})", re.IGNORECASE),
    re.compile(r"(csk-[A-Za-z0-9]{8,})", re.IGNORECASE),
    re.compile(r"(r8_[A-Za-z0-9]{8,})", re.IGNORECASE),
    re.compile(r"(AIza[0-9A-Za-z\-_]{12,})"),
]


def redact_secrets(text: str) -> str:
    """Redact API keys, tokens, and authorization headers from log strings."""
    if not text:
        return text
    sanitized = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups >= 1 and pattern.pattern.startswith("(") and not pattern.pattern.endswith(")"):
            sanitized = pattern.sub(r"\1[REDACTED]", sanitized)
        else:
            sanitized = pattern.sub("[REDACTED]", sanitized)

    settings = get_settings()
    for secret in settings.configured_secrets():
        if secret in sanitized:
            sanitized = sanitized.replace(secret, "[REDACTED]")
    return sanitized


class SecretRedactionFilter(logging.Filter):
    """Logging filter that strips secrets from log messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: (redact_secrets(v) if isinstance(v, str) else v)
                    for k, v in record.args.items()
                }
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Structured JSON formatter for clean observability."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = record.request_id
        if hasattr(record, "provider_id"):
            payload["provider_id"] = record.provider_id
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(debug: bool = False) -> None:
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())
    handler.addFilter(SecretRedactionFilter())
    root.handlers = [handler]
    # Reduce noisy HTTPX header logging
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
