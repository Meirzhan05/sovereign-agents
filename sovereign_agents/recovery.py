"""Safe provider failure classification and bounded retry timing."""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Protocol

from .contracts import FailureCategory

MAX_AUTOMATIC_WAIT_SECONDS = 10.0

_SAFE_ERROR_TYPES = frozenset(
    {
        "invalid_request_error",
        "authentication_error",
        "permission_error",
        "rate_limit_error",
        "server_error",
        "api_error",
    }
)
_SAFE_ERROR_CODES = frozenset(
    {
        "invalid_json_schema",
        "context_length_exceeded",
        "unsupported_value",
        "invalid_type",
        "invalid_request_error",
        "insufficient_quota",
        "quota_exceeded",
        "model_not_found",
        "unsupported_parameter",
        "missing_required_parameter",
        "invalid_value",
        "invalid_parameter",
    }
)
_SAFE_PARAMETERS = frozenset(
    {
        "input",
        "model",
        "instructions",
        "max_output_tokens",
        "text.format",
        "text.format.schema",
        "text.format.name",
        "text.format.strict",
        "reasoning.effort",
        "service_tier",
        "store",
    }
)
_SAFE_REASONS = frozenset(
    {"invalid_schema", "context_limit", "unsupported_value", "invalid_parameter"}
)
_SAFE_MESSAGE_CLASSIFICATIONS = frozenset(
    {
        "invalid_schema_message",
        "response_format_message",
        "unsupported_parameter_message",
        "unsupported_value_message",
        "context_limit_message",
        "input_limit_message",
        "request_size_message",
        "model_access_message",
    }
)
_MESSAGE_CLASSIFICATION_PATTERNS = (
    (
        "invalid_schema_message",
        re.compile(r"^\s*invalid\s+(?:json\s+)?schema\b", re.IGNORECASE),
    ),
    (
        "response_format_message",
        re.compile(r"^\s*(?:invalid|unsupported)\s+response[_ ]format\b", re.IGNORECASE),
    ),
    (
        "unsupported_parameter_message",
        re.compile(
            r"^\s*(?:(?:invalid|unsupported|unknown|unrecognized)\s+(?:request\s+)?(?:parameter|argument)|parameter\b[^.]{0,160}\bnot\s+supported\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "unsupported_value_message",
        re.compile(
            r"^\s*(?:(?:unsupported|invalid)\s+value\b|value\b[^.]{0,160}\bnot\s+supported\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "context_limit_message",
        re.compile(
            r"^\s*(?:this\s+model(?:'s)?\s+maximum\s+context\s+length|maximum\s+context\s+length|context\s+length)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "input_limit_message",
        re.compile(
            r"^\s*(?:input\s+(?:(?:token|tokens|length)\s+limit|is\s+too\s+long|exceeds?\s+(?:the\s+)?(?:maximum\s+)?(?:token|tokens|length)\s+limit)|token\s+limit\s+exceeded)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "request_size_message",
        re.compile(
            r"^\s*(?:request\s+(?:body\s+)?too\s+large|(?:request|input)\s+size\s+(?:exceeds?|too\s+large))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "model_access_message",
        re.compile(
            r"^\s*(?:the\s+)?model\b[^.]{0,160}\b(?:does\s+not\s+exist|not\s+found|no\s+access|do\s+not\s+have\s+access)\b",
            re.IGNORECASE,
        ),
    ),
)
_CODE_REASONS = {
    "invalid_json_schema": "invalid_schema",
    "context_length_exceeded": "context_limit",
    "unsupported_value": "unsupported_value",
    "invalid_type": "invalid_parameter",
    "unsupported_parameter": "invalid_parameter",
    "missing_required_parameter": "invalid_parameter",
    "invalid_value": "invalid_parameter",
    "invalid_parameter": "invalid_parameter",
}


@dataclass(frozen=True)
class ProviderFailureInfo:
    category: FailureCategory
    retryable: bool
    retry_after_seconds: float | None = None
    diagnostics: dict[str, Any] | None = None


class RetryPolicy(Protocol):
    retryable: bool
    retry_after_seconds: float | None


def _status_code(exc: BaseException) -> int | None:
    value = getattr(exc, "status_code", None)
    if type(value) is int:
        return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if type(value) is int else None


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


def _structured_error(exc: BaseException) -> dict[str, Any]:
    body = getattr(exc, "body", None)
    if not isinstance(body, dict):
        return {}
    error = body.get("error")
    if isinstance(error, dict):
        return error
    return body


def _structured_field(exc: BaseException, error: dict[str, Any], key: str) -> Any:
    if key in error:
        return error.get(key)
    return getattr(exc, key, None)


def _message_classification(message: Any) -> str | None:
    if not isinstance(message, str):
        return None
    for classification, pattern in _MESSAGE_CLASSIFICATION_PATTERNS:
        if pattern.search(message):
            return classification
    return None


def provider_diagnostics(exc: BaseException) -> dict[str, Any] | None:
    """Extract a small allowlisted diagnostic record without provider text."""
    error = _structured_error(exc)
    result: dict[str, Any] = {}
    status = _status_code(exc)
    if status is not None and 100 <= status <= 599:
        result["status_code"] = status
    for source_key, target_key, allowed in (
        ("type", "error_type", _SAFE_ERROR_TYPES),
        ("code", "error_code", _SAFE_ERROR_CODES),
        ("param", "parameter", _SAFE_PARAMETERS),
    ):
        value = _structured_field(exc, error, source_key)
        if isinstance(value, str) and value in allowed:
            result[target_key] = value
    code = result.get("error_code")
    mapped_reason = _CODE_REASONS.get(code) if isinstance(code, str) else None
    if mapped_reason is not None:
        result["reason"] = mapped_reason
    if code is None or code == "invalid_request_error":
        classification = _message_classification(_structured_field(exc, error, "message"))
        if classification is not None:
            result["message_classification"] = classification
    return result or None


def validate_provider_diagnostics(value: Any) -> None:
    """Validate persisted provider diagnostics, including legacy omission."""
    if value is None:
        return
    if not isinstance(value, dict) or not value or set(value) - {
        "status_code",
        "error_type",
        "error_code",
        "parameter",
        "reason",
        "message_classification",
    }:
        raise ValueError("provider diagnostics are invalid")
    if "status_code" in value and (
        type(value["status_code"]) is not int or not 100 <= value["status_code"] <= 599
    ):
        raise ValueError("provider diagnostic status is invalid")
    for key, allowed in (
        ("error_type", _SAFE_ERROR_TYPES),
        ("error_code", _SAFE_ERROR_CODES),
        ("parameter", _SAFE_PARAMETERS),
        ("reason", _SAFE_REASONS),
        ("message_classification", _SAFE_MESSAGE_CLASSIFICATIONS),
    ):
        if key in value and (type(value[key]) is not str or value[key] not in allowed):
            raise ValueError("provider diagnostic value is invalid")
    code = value.get("error_code")
    reason = value.get("reason")
    expected_reason = _CODE_REASONS.get(code) if isinstance(code, str) else None
    if expected_reason is None and reason is not None:
        raise ValueError("provider diagnostic reason is not derived from an error code")
    if expected_reason is not None and reason != expected_reason:
        raise ValueError("provider diagnostic reason does not match the error code")
    if code not in {None, "invalid_request_error"} and "message_classification" in value:
        raise ValueError("provider diagnostic classification conflicts with the error code")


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
    diagnostics = provider_diagnostics(exc)
    if code in {
        "insufficient_quota",
        "quota_exceeded",
        "billing_hard_limit_reached",
        "billing_not_active",
        "billing_not_enabled",
    }:
        return ProviderFailureInfo("quota", False, diagnostics=diagnostics)
    if status in {401} or name in {"AuthenticationError"}:
        return ProviderFailureInfo("authentication", False, diagnostics=diagnostics)
    if status in {403} or name in {"PermissionDeniedError"}:
        return ProviderFailureInfo("permission", False, diagnostics=diagnostics)
    if status in {400, 422} or name in {"BadRequestError", "UnprocessableEntityError"}:
        return ProviderFailureInfo("invalid_request", False, diagnostics=diagnostics)
    if status == 408 or name in {"APITimeoutError"}:
        return ProviderFailureInfo("timeout", True, _retry_after_seconds(exc), diagnostics)
    if status == 409 or name in {"ConflictError"}:
        return ProviderFailureInfo("conflict", True, _retry_after_seconds(exc), diagnostics)
    if status == 429 or name in {"RateLimitError"}:
        return ProviderFailureInfo("rate_limit", True, _retry_after_seconds(exc), diagnostics)
    if status is not None and 500 <= status <= 599:
        return ProviderFailureInfo("server", True, _retry_after_seconds(exc), diagnostics)
    if name in {"APIConnectionError", "APIConnectionTimeoutError", "ConnectionError"}:
        return ProviderFailureInfo("connection", True, _retry_after_seconds(exc), diagnostics)
    return ProviderFailureInfo("unknown", False, diagnostics=diagnostics)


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
