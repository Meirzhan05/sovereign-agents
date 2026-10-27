"""Read-only recovery guidance shared by the dashboard and headless output."""

from __future__ import annotations

from typing import Any

from .providers import OPENAI_MAX_OUTPUT_TOKENS

_MESSAGE_CLASSIFICATION_LABELS = {
    "invalid_schema_message": "invalid schema wording",
    "response_format_message": "response format wording",
    "unsupported_parameter_message": "unsupported parameter wording",
    "unsupported_value_message": "unsupported value wording",
    "context_limit_message": "context limit wording",
    "input_limit_message": "input limit wording",
    "request_size_message": "request size wording",
    "model_access_message": "model access wording",
}


def _recorded_output_limit(snapshot: dict[str, Any]) -> tuple[bool, int | None]:
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict):
        return False, None
    provider = metadata.get("provider")
    if isinstance(provider, dict) and "max_output_tokens" in provider:
        value = provider.get("max_output_tokens")
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return True, value
        if value is None:
            return True, None
    parameters = metadata.get("model_parameters")
    if isinstance(parameters, dict) and "max_output_tokens" in parameters:
        value = parameters.get("max_output_tokens")
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return True, value
        if value is None:
            return True, None
    return False, None


def _current_failed_request(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    requests = snapshot.get("requests")
    if not isinstance(requests, list):
        return None
    error = snapshot.get("error")
    if not isinstance(error, dict):
        return None
    match_fields = ("stage", "country", "operation_id")
    for request in reversed(requests):
        if not isinstance(request, dict) or request.get("status") != "error":
            continue
        if any(
            error.get(field) is not None and request.get(field) != error.get(field)
            for field in match_fields
        ):
            continue
        return request
    return None


def recovery_guidance(snapshot: dict[str, Any]) -> str | None:
    error = snapshot.get("error")
    if not error:
        return None
    category = error.get("category")
    if category in (None, "unknown", "engine"):
        category = error.get("kind")
    provider = (snapshot.get("metadata") or {}).get("provider")
    key_name = (
        "LOCAL_MODEL_API_KEY"
        if isinstance(provider, dict) and provider.get("provider") == "vllm"
        else "OPENAI_API_KEY"
    )
    action = {
        "authentication": f"Check {key_name} in local environment configuration, then retry.",
        "permission": "Check the application's model access, then retry.",
        "quota": "Check the provider's billing or quota before retrying.",
        "billing": "Check the provider's billing or quota before retrying.",
        "budget": "The shared spending ledger rejected this request. Review its accounting state before retrying.",
        "configuration": "Check the application's provider settings before retrying.",
        "invalid_request": "Check the application's provider settings before retrying.",
        "interruption": "Retry failed stage continues from the saved checkpoint.",
        "settlement_error": "Retry failed stage rechecks the retained response. If settlement remains infeasible, reset or load a recording.",
    }.get(category)
    if action is None:
        action = "Use Retry failed stage to continue, or reset or load a saved recording."
    if category == "invalid_request":
        request = _current_failed_request(snapshot)
        diagnostics = request.get("provider_diagnostics") if request else None
        if isinstance(diagnostics, dict):
            reason = diagnostics.get("reason")
            parameter = diagnostics.get("parameter")
            if reason in {"invalid_schema", "context_limit", "unsupported_value", "invalid_parameter"}:
                action += f" Provider diagnostic: {reason.replace('_', ' ')}."
            if isinstance(parameter, str):
                action += f" Affected parameter: {parameter}."
            classification = diagnostics.get("message_classification")
            label = (
                _MESSAGE_CLASSIFICATION_LABELS.get(classification)
                if isinstance(classification, str)
                else None
            )
            if label is not None:
                action += f" Provider message classification: {label}."
    if category == "incomplete":
        request = _current_failed_request(snapshot)
        usage = request.get("usage") if request is not None else None
        actual = usage.get("output_tokens") if isinstance(usage, dict) else None
        if not isinstance(actual, int) or isinstance(actual, bool) or actual < 0:
            actual = None
        request_parameters = request.get("provider_parameters") if request else None
        if isinstance(request_parameters, dict) and "max_output_tokens" in request_parameters:
            raw_limit = request_parameters.get("max_output_tokens")
            limit_known = True
            limit = raw_limit if isinstance(raw_limit, int) and not isinstance(raw_limit, bool) else None
        else:
            limit_known, limit = _recorded_output_limit(snapshot)
        if actual is not None and limit is not None:
            if actual == limit:
                action += f" Recorded provider usage reached {actual}/{limit} output tokens, matching the recorded limit."
            else:
                action += f" Recorded provider usage was {actual}/{limit} output tokens."
        elif limit is not None:
            action += f" The recorded output limit is {limit} tokens; provider usage was unavailable."
        elif actual is not None:
            if limit_known:
                action += (
                    f" Recorded provider usage was {actual} output tokens; no application output "
                    f"limit was set (provider maximum {OPENAI_MAX_OUTPUT_TOKENS})."
                )
            else:
                action += f" Recorded provider usage was {actual} output tokens; the configured output limit was unavailable."
    retained = (
        " Valid forecasts, choices and earlier trades remain recorded. "
        "A new model attempt needs a new budget reservation; unknown usage stays reserved. "
        "Reset preserves spending."
    )
    if snapshot.get("mode") == "replay":
        return "This recorded run stopped at the saved stage. Viewing it makes no model requests." + retained
    retry_count = error.get("automatic_retries", 0)
    retries = (
        f" Automatic retry dispatches recorded in this run: {retry_count}."
        if isinstance(retry_count, int) and not isinstance(retry_count, bool) and retry_count > 0
        else ""
    )
    return action + retained + retries
