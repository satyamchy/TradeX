"""Failure handling: decide if a provider error is worth retrying, and scrub secrets."""

from __future__ import annotations

import re

_TRANSIENT_NAME_HINTS = (
    "ratelimit", "toomanyrequests", "resourceexhausted", "timeout", "timedout",
    "connection", "unavailable", "overloaded", "internalserver", "serviceunavailable",
    "gatewaytimeout", "badgateway", "apiconnection", "remoteprotocol",
)
_TRANSIENT_STATUS = {408, 409, 425, 429}

_SECRET_RE = re.compile(
    r"(?i)(bearer\s+)[A-Za-z0-9._~+/=\-]+"
    r"|((?:api[_-]?key|access[_-]?token|client[_-]?secret|authorization)[\"']?\s*[:=]\s*[\"']?)[^\s,;\"']+"
    r"|\b(?:sk|gsk|xai|AIza|ghp)[-_]?[A-Za-z0-9_\-]{12,}"
    r"|\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"  # JWTs (Dhan access tokens)
)


def redact(text: str) -> str:
    return _SECRET_RE.sub(lambda m: (m.group(1) or m.group(2) or "") + "[REDACTED]", text)


def _chain(exc: BaseException):
    seen = set()
    while exc is not None and id(exc) not in seen and len(seen) < 6:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__


def is_transient(exc: BaseException) -> bool:
    """True for rate limits, timeouts, dropped connections and 5xx: a retry may succeed.

    Auth errors, bad requests, missing API keys and unknown models are permanent.
    """
    for err in _chain(exc):
        if isinstance(err, (TimeoutError, ConnectionError)):
            return True
        status = getattr(err, "status_code", None)
        if status is None:
            status = getattr(getattr(err, "response", None), "status_code", None)
        if isinstance(status, int) and (status in _TRANSIENT_STATUS or status >= 500):
            return True
        name = type(err).__name__.lower()
        if any(hint in name for hint in _TRANSIENT_NAME_HINTS):
            return True
    return False


def describe(exc: BaseException, limit: int = 500) -> str:
    """``ErrorType: message`` with secrets removed and length capped."""
    message = redact(str(exc).strip()) or "no message"
    text = f"{type(exc).__name__}: {message}"
    return text if len(text) <= limit else text[: limit - 3] + "..."
