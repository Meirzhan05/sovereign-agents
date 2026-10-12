"""Safe provider failure classification and bounded retry timing."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Protocol

from .contracts import FailureCategory

MAX_AUTOMATIC_WAIT_SECONDS = 10.0


@dataclass(frozen=True)
class ProviderFailureInfo:
    category: FailureCategory
    retryable: bool
    retry_after_seconds: float | None = None


class RetryPolicy(Protocol):
    retryable: bool
    retry_after_seconds: float | None


def _status_code(exc: BaseException) -> int | None:
    value = getattr(exc, "status_code", None)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _error_code(exc: BaseException) -> str | None:
    direct = getattr(exc, "code", None)
    if isinstance(direct, str):
        return direct.lower()
    body = getattr(exc, "body", None)
    if not isinstance(body, dict):
        return None
    error = body.get("error")
    if isinstance(error, dict):
        for key in ("code", "type"):
            value = error.get(key)
            if isinstance(value, str):
                return value.lower()
    for key in ("code", "type"):
        value = body.get(key)
        if isinstance(value, str):
            return value.lower()
    return None


def _retry_after_seconds(exc: BaseException) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    value: Any = None
    try:
        value = headers.get("retry-after") or headers.get("Retry-After")
    except Exception:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = float(value)
        return max(0.0, value) if math.isfinite(value) else None
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        seconds = float(text)
        return max(0.0, seconds) if math.isfinite(seconds) else None
    except ValueError:
        pass
    try:
        target = parsedate_to_datetime(text)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        return max(0.0, (target - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def classify_provider_exception(exc: BaseException) -> ProviderFailureInfo:
    """Classify using exception types and structured fields, never messages."""
    name = type(exc).__name__
    status = _status_code(exc)
    code = _error_code(exc)
    if code in {
        "insufficient_quota",
        "quota_exceeded",
        "billing_hard_limit_reached",
        "billing_not_active",
        "billing_not_enabled",
    }:
        return ProviderFailureInfo("quota", False)
    if status in {401} or name in {"AuthenticationError"}:
        return ProviderFailureInfo("authentication", False)
    if status in {403} or name in {"PermissionDeniedError"}:
        return ProviderFailureInfo("permission", False)
    if status in {400, 422} or name in {"BadRequestError", "UnprocessableEntityError"}:
        return ProviderFailureInfo("invalid_request", False)
    if status == 408 or name in {"APITimeoutError"}:
        return ProviderFailureInfo("timeout", True, _retry_after_seconds(exc))
    if status == 409 or name in {"ConflictError"}:
        return ProviderFailureInfo("conflict", True, _retry_after_seconds(exc))
    if status == 429 or name in {"RateLimitError"}:
        return ProviderFailureInfo("rate_limit", True, _retry_after_seconds(exc))
    if status is not None and 500 <= status <= 599:
        return ProviderFailureInfo("server", True, _retry_after_seconds(exc))
    if name in {"APIConnectionError", "APIConnectionTimeoutError", "ConnectionError"}:
        return ProviderFailureInfo("connection", True, _retry_after_seconds(exc))
    return ProviderFailureInfo("unknown", False)


def automatic_retry_delay(
    info: RetryPolicy,
    *,
    random_source: random.Random | None = None,
) -> float | None:
    """Return a bounded delay, or ``None`` when automatic retry must stop."""
    if not info.retryable:
        return None
    if info.retry_after_seconds is not None:
        if info.retry_after_seconds > MAX_AUTOMATIC_WAIT_SECONDS:
            return None
        return info.retry_after_seconds
    source = random_source or random
    return source.uniform(0.1, 0.5)
