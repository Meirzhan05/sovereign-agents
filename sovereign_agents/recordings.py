"""Small, display-ready summaries of saved recordings.

Validating a recording replays it in full, which takes seconds for a complete
run. The dashboard lists every saved recording on each rerun, so it reads these
summaries instead; the app caches them by file path, size and modification time.
Opening a recording still loads and validates the full trace.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .episode import EpisodeController
from .trace import read_trace_text

# Rules a new run may use: version 8 (default) and the selectable versions 9 and 10.
CURRENT_RULES = frozenset({("M4", 8), ("M4", 9), ("M4", 10)})


def summarize_recording(path: Path) -> dict[str, Any] | None:
    """Return a summary of a valid recording, or None when it cannot be replayed."""
    try:
        snapshot = EpisodeController.load_replay(read_trace_text(path)).snapshot()
    except Exception:  # one malformed recording must not hide the others
        return None
    return summarize_snapshot(snapshot)


def summarize_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    config = snapshot.get("config", {})
    metrics = snapshot.get("metrics", {})
    metadata = snapshot.get("metadata", {})
    provider = metadata.get("provider") or {}
    # A window shows values only once its four rounds are complete, so a partial
    # last window is never listed as the first-four → last-four comparison.
    early, late = (
        window if window.get("completed_rounds", 0) >= 4 else {}
        for window in (metrics.get("early") or {}, metrics.get("late") or {})
    )

    def needs(window: dict[str, Any]) -> float | None:
        return window.get("overall_fulfillment", window.get("energy_fulfillment"))

    return {
        "run_id": snapshot["run_id"],
        "created_at": snapshot.get("created_at", ""),
        "source_mode": snapshot.get("source_mode"),
        "request_count": len(snapshot.get("requests", [])),
        "status": snapshot.get("status"),
        "scenario": config.get("scenario"),
        "rules_version": config.get("rules_version", "v1"),
        "schema_version": snapshot.get("schema_version"),
        "config_version": metadata.get("config_version", config.get("version")),
        "current_rules": (config.get("rules_version"), config.get("version")) in CURRENT_RULES,
        "rounds_done": len(snapshot.get("rounds", [])),
        "rounds_total": config.get("rounds"),
        "needs_early": needs(early),
        "needs_late": needs(late),
        "forecast_early": early.get("forecast_error"),
        "forecast_late": late.get("forecast_error"),
        "needs_change": metrics.get("overall_improvement", metrics.get("energy_improvement")),
        "forecast_change": metrics.get("forecast_improvement"),
        "joint_status": metrics.get("joint_status", "unavailable"),
        "max_output_tokens": provider.get("max_output_tokens"),
        "max_input_bytes": provider.get("max_input_bytes"),
    }


def started_label(created_at: str) -> str:
    """Local date and time a run started, e.g. "Oct 12, 14:06"."""
    try:
        moment = datetime.fromisoformat(created_at).astimezone()
    except (TypeError, ValueError):
        return "Unknown date"
    return f"{moment:%b} {moment.day}, {moment:%H:%M}"


def conditions_label(summary: dict[str, Any]) -> str:
    scenario = summary.get("scenario")
    if scenario in {"changing", "stable"}:
        return f"{scenario.title()} conditions"
    return "Earlier rules"


def status_label(summary: dict[str, Any]) -> str:
    if summary.get("status") == "complete":
        return "Complete"
    if summary.get("status") == "error":
        return "Stopped on an error"
    # "ready": rounds remain. The run may be paused or still stepping elsewhere.
    return "Unfinished"


def recording_label(summary: dict[str, Any]) -> str:
    """One line naming a recording by when it ran and what it covers."""
    return (
        f"{started_label(summary['created_at'])} · {conditions_label(summary)} · "
        f"{summary['rounds_done']}/{summary['rounds_total']} rounds"
        + ("" if summary.get("status") == "complete" else f" · {status_label(summary).lower()}")
    )


def attempt_row(summary: dict[str, Any]) -> dict[str, Any]:
    """The researcher table row disclosing every genuine attempt."""
    return {
        "Run": summary["run_id"],
        "Started": started_label(summary["created_at"]),
        "Conditions": conditions_label(summary),
        # Tells earlier rules apart in plain words; one text type per column.
        "Recording version": str(summary.get("schema_version") or "unknown"),
        "Rounds": f"{summary['rounds_done']}/{summary['rounds_total']}",
        "Status": status_label(summary),
        # One text type per column: Arrow cannot mix numbers with "legacy".
        "Configuration": str(summary.get("config_version") or "legacy"),
        "Output limit": summary.get("max_output_tokens"),
        "Input limit": summary.get("max_input_bytes"),
        "Needs-met change": summary.get("needs_change"),
        "Forecast improvement": summary.get("forecast_change"),
        "Both improved": summary.get("joint_status"),
    }
