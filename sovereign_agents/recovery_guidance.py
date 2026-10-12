"""Read-only recovery guidance shared by the dashboard and headless output."""

from __future__ import annotations

from typing import Any


def recovery_guidance(snapshot: dict[str, Any]) -> str | None:
    error = snapshot.get("error")
    if not error:
        return None
    category = error.get("category")
    if category in (None, "unknown", "engine"):
        category = error.get("kind")
    action = {
        "authentication": "Check OPENAI_API_KEY in local environment configuration, then retry.",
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
