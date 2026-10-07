"""Descriptive episode measurements, using only completed observable outcomes."""

from __future__ import annotations

from statistics import fmean
from typing import Any


def measure(snapshot: dict[str, Any]) -> dict[str, Any]:
    rounds = snapshot.get("rounds", [])
    total = snapshot["config"]["rounds"]
    completed = {record["round"] for record in rounds}

    def window(numbers: set[int]) -> dict[str, Any]:
        records = [record for record in rounds if record["round"] in numbers]
        fulfillment = [
            min(1.0, state["consumed"] / state["need"])
            for record in records
            for state in record["countries"].values()
        ]
        errors = []
        for turn in snapshot.get("turns", []):
            if turn["round"] not in numbers or turn["round"] not in completed:
                continue
            choice = (turn.get("choice") or {}).get("action_id")
            if choice in (None, "HOLD") or not isinstance(turn.get("executed"), bool):
                continue
            probability = turn["forecasts"][choice]
            errors.append((probability - int(turn["executed"])) ** 2)
        return {
            "energy_fulfillment": fmean(fulfillment) if fulfillment else None,
            "energy_count": len(fulfillment),
            "forecast_error": fmean(errors) if errors else None,
            "forecast_count": len(errors),
            "completed_rounds": len(records),
            "per_country": {
                code: fmean(
                    min(
                        1.0,
                        record["countries"][code]["consumed"] / record["countries"][code]["need"],
                    )
                    for record in records
                )
                for code in snapshot["countries"]
            }
            if records
            else {},
        }

    early = window(set(range(1, 5)))
    late = window(set(range(total - 3, total + 1))) if total >= 8 else window(set())
    energy_change = None
    forecast_change = None
    joint_status = "unavailable"
    if total >= 8 and (early["completed_rounds"] < 4 or late["completed_rounds"] < 4):
        joint_status = "incomplete"
    elif total >= 8:
        energy_change = late["energy_fulfillment"] - early["energy_fulfillment"]
        if early["forecast_count"] and late["forecast_count"]:
            forecast_change = early["forecast_error"] - late["forecast_error"]
            if snapshot["status"] != "complete":
                joint_status = "incomplete"
            else:
                joint_status = "met" if energy_change > 0 and forecast_change > 0 else "unmet"
    return {
        "early": early,
        "late": late,
        "energy_improvement": energy_change,
        "forecast_improvement": forecast_change,
        "joint_status": joint_status,
        "recorded_target_met": joint_status == "met" and snapshot["source_mode"] == "live",
        "per_round": [{"round": record["round"], **window({record["round"]})} for record in rounds],
        "mean_selection_gap": fmean(
            turn["comparator"]["selection_gap"]
            for turn in snapshot.get("turns", [])
            if turn.get("comparator")
        )
        if any(turn.get("comparator") for turn in snapshot.get("turns", []))
        else None,
    }
