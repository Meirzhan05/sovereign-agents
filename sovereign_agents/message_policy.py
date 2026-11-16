"""Versioned policy for participant-facing M3/M4 negotiation messages."""

from __future__ import annotations

from typing import Any

MESSAGE_POLICY_VERSION = 1
MESSAGE_POLICY_KEY = "bilateral_message_policy"
REQUEST_POLICY_KEY = "bilateral_message_policy_version"


def requires_trade_message(*, stage: str, result: dict[str, Any], observation: dict[str, Any]) -> bool:
    """Return whether a successful current request must contain speech.

    Malformed values raise ``ValueError`` so callers classify them as invalid
    output rather than as an engine failure.
    """
    if not isinstance(result, dict) or not isinstance(observation, dict):
        raise ValueError("trade negotiation result is not an object")
    if stage == "select":
        if "action_id" not in result and "action" in result:
            # Version 11 (ADR 0041) selects OFFER with its terms, or HOLD; there is no
            # investment, so every offer is a trade that carries a message.
            return result["action"] != "HOLD"
        action = result.get("action_id")
        if action == "HOLD":
            return False
        offers = observation.get("offers", {})
        if not isinstance(offers, dict):
            return True
        try:
            offer = offers.get(action, {})
        except TypeError as exc:  # an unhashable action identifier
            raise ValueError("trade negotiation action is invalid") from exc
        if not isinstance(offer, dict):
            raise ValueError("trade negotiation offer is invalid")
        return offer.get("kind") != "investment"
    return stage == "respond"


def validate_message_result(
    *, stage: str, result: dict[str, Any], observation: dict[str, Any]
) -> None:
    if not isinstance(result, dict) or not isinstance(observation, dict):
        raise ValueError("trade negotiation result is not an object")
    message = result.get("message")
    if not isinstance(message, str):
        raise ValueError("trade negotiation message must be text")
    if not requires_trade_message(stage=stage, result=result, observation=observation):
        if message != "":
            raise ValueError("HOLD and investment messages must be empty")
        return
    if not message.strip():
        raise ValueError("trade negotiation message must contain non-whitespace text")


def validate_snapshot_policy(snapshot: dict[str, Any]) -> None:
    """Validate the optional current-policy boundary without changing legacy traces."""
    schema_version = snapshot.get("schema_version")
    if not isinstance(schema_version, int) or schema_version < 4:
        return
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict) or MESSAGE_POLICY_KEY not in metadata:
        requests = snapshot.get("requests")
        if isinstance(requests, list) and any(
            isinstance(request, dict) and REQUEST_POLICY_KEY in request for request in requests
        ):
            raise ValueError("trace request bilateral message policy is undeclared")
        return
    policy = metadata[MESSAGE_POLICY_KEY]
    if not isinstance(policy, dict) or set(policy) != {"version", "start_request_index"}:
        raise ValueError("trace bilateral message policy is invalid")
    if type(policy.get("version")) is not int or policy.get("version") != MESSAGE_POLICY_VERSION:
        raise ValueError("trace bilateral message policy version is unsupported")
    requests = snapshot.get("requests")
    start = policy.get("start_request_index")
    if not isinstance(requests, list) or type(start) is not int or not 0 <= start <= len(requests):
        raise ValueError("trace bilateral message policy boundary is invalid")
    for index, request in enumerate(requests):
        if not isinstance(request, dict):
            continue
        if index < start:
            if REQUEST_POLICY_KEY in request:
                raise ValueError("trace request bilateral message policy precedes its boundary")
            continue
        stage = request.get("stage")
        marked = request.get(REQUEST_POLICY_KEY)
        if type(marked) is not int or marked != MESSAGE_POLICY_VERSION:
            raise ValueError("trace request bilateral message policy is missing or invalid")
        if request.get("result") is None:
            continue
        if stage not in {"select", "respond"}:
            continue
        observation = request.get("observation")
        result = request.get("result")
        if not isinstance(observation, dict) or not isinstance(result, dict):
            raise ValueError("trace bilateral message request is invalid")
        try:
            validate_message_result(stage=stage, result=result, observation=observation)
        except ValueError as exc:
            raise ValueError("trace contains a blank current bilateral message") from exc
