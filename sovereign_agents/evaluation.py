"""Descriptive episode measurements, using only completed observable outcomes."""

from __future__ import annotations

import random
from copy import deepcopy
from statistics import fmean
from typing import Any, Callable

from .band_rules import forecast_key
from .m2_inputs import OBSERVATION_POLICY_KEY
from .message_policy import MESSAGE_POLICY_KEY
from .real_units import SERIES
from .versions import (
    PHASE_SCHEMA_VERSIONS,
    PROMPT_VERSIONS,
    REAL_WORLD_SCHEMA_VERSIONS,
    WORLD_SCHEMA_VERSIONS,
)


def measure(snapshot: dict[str, Any]) -> dict[str, Any]:
    if snapshot.get("schema_version") in {2, 3, 4, 5} or snapshot["config"].get(
        "rules_version"
    ) in {
        "M1",
        "M2",
        "M3",
        "M4",
    }:
        result = _measure_m1(snapshot)
        if snapshot["config"].get("rules_version") in {"M2", "M3", "M4"}:
            projects = [
                project
                for state in snapshot["countries"].values()
                for project in state["investments"]
            ]
            result["development"] = {
                "investment_count": len(projects),
                "credits_spent": sum(project["cost"] for project in projects),
                "matured_count": sum(project["status"] == "matured" for project in projects),
                "pending_count": sum(project["status"] == "pending" for project in projects),
                "selection_gap_scope": "immediate trades only; investment gaps unavailable",
            }
        if snapshot.get("schema_version") in PHASE_SCHEMA_VERSIONS:
            result["development"]["selection_gap_scope"] = COMMODITY_SLOT_GAP_SCOPE
            result["phases"] = _phase_diagnostics(snapshot)
        return result
    return _measure_v1(snapshot)


def _measure_v1(snapshot: dict[str, Any]) -> dict[str, Any]:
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
            probability = _chosen_forecast(snapshot, turn, choice)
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


def _change(after: float | None, before: float | None) -> float | None:
    """A window difference; undefined when either side is (a zero total need, version 11)."""
    return None if after is None or before is None else after - before


def _resources(snapshot: dict[str, Any]) -> tuple[str, ...]:
    """Traded series of a recording: the real series from version 11 on."""
    if snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS:
        return SERIES
    return ("food", "energy")


def _chosen_forecast(snapshot: dict[str, Any], turn: dict[str, Any], choice: Any) -> float:
    """The stored probability of the chosen action (one F2 cell from version 11 on)."""
    if snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS:
        cell = turn["offers"][choice]
        return float(turn["forecasts"][forecast_key(cell["partner"], cell["direction"], cell["point"])])
    return float(turn["forecasts"][choice])


def _measure_m1(snapshot: dict[str, Any]) -> dict[str, Any]:
    resources = _resources(snapshot)
    rounds = snapshot.get("rounds", [])
    total = snapshot["config"]["rounds"]
    completed = {record["round"] for record in rounds}
    current_m4 = (
        snapshot["config"].get("rules_version") == "M4" and snapshot.get("schema_version", 0) >= 6
    )
    world_rules = snapshot.get("schema_version") in WORLD_SCHEMA_VERSIONS

    def needs_met_upper_bound(records: list[dict[str, Any]]) -> dict[str, float | None]:
        """ADR 0032 upper bound: world supply over world need, capped at 1, pooled like needs met.

        Per round, at most ``min(need, production + opening stock)`` can be
        consumed worldwide; a window pools those units over its total need. The
        bound ignores the trading rules (one offer per country per round, 1- or
        3-unit trades, sellers keep their own need), so it may not be reachable.
        Version 11 adds the world market as an outside source (ADR 0042): what
        it could have supplied each country at its market step, within that
        country's access, limits and the credits it then held, whether or not
        the country bought. Each series' capacity assumes all those credits go
        to it, so the bound stays an upper bound.
        """
        result: dict[str, float | None] = {}
        for resource in resources:
            need = supply = 0
            for record in records:
                states = record["countries"].values()
                round_need = sum(state["needs"][resource] for state in states)
                need += round_need
                supply += min(
                    round_need,
                    sum(
                        state["produced"][resource] + state["opening_reserves"][resource]
                        # Version 11: unsold supply carried in sell-only stock (ADR 0043).
                        + state.get("opening_sell_stock", {}).get(resource, 0)
                        # Version 11: what the world market could have supplied (ADR 0042).
                        + state.get("market", {}).get("available", {}).get(resource, 0)
                        for state in states
                    ),
                )
            result[resource] = supply / need if need else None
        return result

    def outcome_summary(states: list[dict[str, Any]]) -> dict[str, Any]:
        # Version 11's needs follow real imports (ADR 0043), so a country may
        # need none of a series: its fulfillment there is undefined (None).
        fulfillment = {
            resource: (
                (sum(state["consumed"][resource] for state in states) / total
                 if (total := sum(state["needs"][resource] for state in states)) else None)
                if current_m4
                else fmean(
                    min(1.0, state["consumed"][resource] / state["needs"][resource])
                    for state in states
                )
            )
            if states
            else None
            for resource in resources
        }
        defined = [value for value in fulfillment.values() if value is not None]
        return {
            "fulfillment": fulfillment,
            "overall_fulfillment": fmean(defined) if defined else None,
            "shortages": {
                resource: sum(state["shortfall"][resource] for state in states)
                for resource in resources
            },
        }

    def window(numbers: set[int], *, require_full: bool = False) -> dict[str, Any]:
        records = [record for record in rounds if record["round"] in numbers]
        states = [state for record in records for state in record["countries"].values()]
        errors: dict[str, list[float]] = {resource: [] for resource in resources}
        for turn in snapshot.get("turns", []):
            if turn["round"] not in numbers or turn["round"] not in completed:
                continue
            choice = (turn.get("choice") or {}).get("action_id")
            if choice in (None, "HOLD") or not isinstance(turn.get("executed"), bool):
                continue
            if turn["offers"][choice].get("kind") == "investment":
                continue
            resource = turn["offers"][choice]["resource"]
            probability = _chosen_forecast(snapshot, turn, choice)
            outcome = (
                turn.get("original_executed")
                if snapshot.get("schema_version") in {4, 5}
                or snapshot["config"].get("rules_version") in {"M3", "M4"}
                else turn["executed"]
            )
            if not isinstance(outcome, bool):
                continue
            errors[resource].append((probability - int(outcome)) ** 2)
        pooled_errors = [error for scores in errors.values() for error in scores]
        result = {
            **outcome_summary(states),
            "country_round_count": len(states),
            "resource_count": len(states) * len(resources),
            "forecast_error": fmean(pooled_errors) if pooled_errors else None,
            "forecast_count": len(pooled_errors),
            "forecast_by_resource": {
                resource: {
                    "error": fmean(errors[resource]) if errors[resource] else None,
                    "count": len(errors[resource]),
                }
                for resource in resources
            },
            "completed_rounds": len(records),
            "per_country": {
                code: outcome_summary([record["countries"][code] for record in records])
                for code in snapshot["countries"]
            }
            if records
            else {},
        }
        if current_m4:
            eligible_turns = [
                turn
                for turn in snapshot.get("turns", [])
                if turn["round"] in numbers and turn["round"] in completed
            ]
            gaps = [
                turn["comparator"]["selection_gap"]
                for turn in eligible_turns
                if turn.get("comparator")
            ]
            trade_turns = [
                turn
                for turn in eligible_turns
                if (turn.get("choice") or {}).get("action_id") not in (None, "HOLD")
                and turn["offers"][turn["choice"]["action_id"]].get("kind") != "investment"
                and isinstance(turn.get("executed"), bool)
            ]
            result.update(
                requested_rounds=sorted(numbers),
                included_rounds=sorted(numbers & completed),
                missing_rounds=sorted(numbers - completed),
                available=bool(numbers) and (not require_full or numbers <= completed),
                consumed={
                    resource: sum(state["consumed"][resource] for state in states)
                    for resource in resources
                },
                needs={
                    resource: sum(state["needs"][resource] for state in states)
                    for resource in resources
                },
                mean_selection_gap=fmean(gaps) if gaps else None,
                selection_gap_count=len(gaps),
                final_settlement_count=sum(turn["executed"] is True for turn in trade_turns),
                trade_attempt_count=len(trade_turns),
                settlement_by_resource={
                    resource: {
                        "attempt_count": sum(
                            turn["offers"][turn["choice"]["action_id"]]["resource"] == resource
                            for turn in trade_turns
                        ),
                        "settled_count": sum(
                            turn["executed"] is True and turn["final_offer"]["resource"] == resource
                            for turn in trade_turns
                        ),
                    }
                    for resource in resources
                },
            )
            if world_rules:
                bound = needs_met_upper_bound(records)
                result["needs_met_upper_bound"] = bound
                bounded = [value for value in bound.values() if value is not None]
                result["overall_needs_met_upper_bound"] = fmean(bounded) if bounded else None
                result["upper_bound_gap"] = {
                    resource: bound[resource] - result["fulfillment"][resource]
                    if bound[resource] is not None and result["fulfillment"][resource] is not None
                    else None
                    for resource in resources
                }
                result["discarded"] = {
                    resource: sum(state["discarded"][resource] for state in states)
                    for resource in resources
                }
            if require_full and not result["available"]:
                result["fulfillment"] = {resource: None for resource in resources}
                if world_rules:
                    result["needs_met_upper_bound"] = {resource: None for resource in resources}
                    result["overall_needs_met_upper_bound"] = None
                    result["upper_bound_gap"] = {resource: None for resource in resources}
                    result["discarded"] = {resource: None for resource in resources}
                result["overall_fulfillment"] = None
                result["forecast_error"] = None
                result["mean_selection_gap"] = None
                for values in result["forecast_by_resource"].values():
                    values["error"] = None
                for values in result["per_country"].values():
                    values["fulfillment"] = {resource: None for resource in resources}
                    values["overall_fulfillment"] = None
        return result

    early = window(set(range(1, 5)), require_full=current_m4)
    late = (
        window(set(range(total - 3, total + 1)), require_full=current_m4)
        if total >= 8
        else window(set(), require_full=current_m4)
    )
    overall_change = None
    resource_change: dict[str, float | None] = {resource: None for resource in resources}
    forecast_change = None
    joint_status = "unavailable"
    if total >= 8 and (early["completed_rounds"] < 4 or late["completed_rounds"] < 4):
        joint_status = "incomplete"
    elif total >= 8:
        overall_change = _change(late["overall_fulfillment"], early["overall_fulfillment"])
        resource_change = {
            resource: _change(late["fulfillment"][resource], early["fulfillment"][resource])
            for resource in resources
        }
        if early["forecast_count"] and late["forecast_count"]:
            forecast_change = early["forecast_error"] - late["forecast_error"]
            if snapshot["status"] != "complete" or completed != set(range(1, total + 1)):
                joint_status = "incomplete"
            elif overall_change is None:
                # Version 11: no country needed anything in a window.
                joint_status = "unavailable"
            else:
                joint_status = "met" if overall_change > 0 and forecast_change > 0 else "unmet"
    result = {
        "early": early,
        "late": late,
        "overall_improvement": overall_change,
        "resource_improvement": resource_change,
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
    if current_m4:
        result["adaptation"] = _adaptation_evidence(snapshot, window)
    if world_rules:
        result["upper_bound_basis"] = (
            "Upper bound on needs met: min(1, (world production + world opening stock) / "
            "world need) per round and resource; windows pool bounded units over total need. "
            + (
                "It ignores the one-offer-per-partner-per-commodity, 1-or-3-unit and "
                "seller-keeps-need trading rules, "
                if snapshot.get("schema_version") in PHASE_SCHEMA_VERSIONS
                else "It ignores the one-offer-per-round, 1-or-3-unit and seller-keeps-need trading rules, "
            )
            + "so it may not be reachable. Compare needs met with this bound, not with 100%."
        )
    return result


COMMODITY_SLOT_GAP_SCOPE = (
    "commodity-slot gap (ADR 0040): each gap covers one commodity slot's partners and terms; "
    "skipped and domestic slots have none; not comparable with versions 1-9"
)


def _phase_diagnostics(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Version 10 descriptive diagnostics (ADR 0040); not decision-quality scores.

    Skipped slots are counted and excluded from forecast and gap measures. The
    cross-commodity split gives, per completed round, country and commodity,
    the credits paid and received in settled trades and the need left unmet at
    round end. ``reexport_upper_bound`` (versions before 11) is ``min(bought,
    sold)`` per country, round and commodity: an upper bound on re-exported
    units, since a country that bought and sold in one round may have sold its
    own stock. Version 11 keeps its own supply in a separate sell-only stock
    (ADR 0043, S2), so every sale records the volume it took from the
    consumable stock, and ``reexports`` gives those exact volumes, in stored
    units (the unit of the unmet need), from trades and market sales.
    """
    turns = snapshot.get("turns", [])
    # Version 11 compares in stored units (crude kb, not the traded kb/d rate),
    # the unit of the unmet need.
    real_world = snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS
    amount = "volume" if real_world else "quantity"
    skipped: dict[str, int] = {}
    slots = {"trade": 0, "domestic": 0, "skipped": 0}
    for turn in turns:
        if turn.get("skipped"):
            slots["skipped"] += 1
            skipped[turn["skipped"]] = skipped.get(turn["skipped"], 0) + 1
        elif turn.get("phase") == "domestic":
            slots["domestic"] += 1
        else:
            slots["trade"] += 1
    split = []
    reexports = []
    for record in snapshot.get("rounds", []):
        number = record["round"]
        flows: dict[tuple[str, str], dict[str, int]] = {}
        for turn in turns:
            choice = (turn.get("choice") or {}).get("action_id")
            if turn["round"] != number or turn.get("executed") is not True or choice in (None, "HOLD"):
                continue
            terms = turn["offers"][choice]
            if terms.get("kind") == "investment":
                continue
            final = turn.get("final_offer") or terms
            buyer = turn["actor"] if terms["direction"] == "BUY" else terms["partner"]
            seller = terms["partner"] if buyer == turn["actor"] else turn["actor"]
            # Version 11: a tariffed buyer also pays the duty (ADR 0042, T-a).
            for code, paid, received, bought, sold in (
                (buyer, final["payment"] + final.get("duty", 0), 0, final[amount], 0),
                (seller, 0, final["payment"], 0, final[amount]),
            ):
                entry = flows.setdefault(
                    (code, final["resource"]),
                    {"credits_paid": 0, "credits_received": 0, "bought": 0, "sold": 0},
                )
                entry["credits_paid"] += paid
                entry["credits_received"] += received
                entry["bought"] += bought
                entry["sold"] += sold
        for code, outcome in record["countries"].items():
            for resource, unmet in outcome["shortfall"].items():
                entry = flows.get(
                    (code, resource),
                    {"credits_paid": 0, "credits_received": 0, "bought": 0, "sold": 0},
                )
                split.append({"round": number, "country": code, "commodity": resource,
                              **entry, "unmet_need": unmet})
                if not real_world and entry["bought"] and entry["sold"]:
                    reexports.append({"round": number, "country": code, "commodity": resource,
                                      "units_upper_bound": min(entry["bought"], entry["sold"])})
    if real_world:
        return {
            "slot_counts": slots,
            "skipped_by_reason": dict(sorted(skipped.items())),
            "cross_commodity_split": split,
            "reexports": _exact_reexports(snapshot),
            "basis": "Descriptive only. Skipped slots are excluded from forecast and gap measures.",
        }
    return {
        "slot_counts": slots,
        "skipped_by_reason": dict(sorted(skipped.items())),
        "cross_commodity_split": split,
        "reexport_upper_bound": reexports,
        "basis": "Descriptive only. Skipped slots are excluded from forecast and gap measures.",
    }


def _exact_reexports(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Version 11: stored volume each country sold from its consumable stock, per round.

    Settled trades record it on the ``execution`` event and market sales on the
    ``market`` event; only completed rounds are reported.
    """
    completed = {record["round"] for record in snapshot.get("rounds", [])}
    totals: dict[tuple[int, str, str], int] = {}
    for event in snapshot.get("events", []):
        if event.get("round") not in completed:
            continue
        if event.get("type") == "execution" and event.get("reexported"):
            key = (event["round"], event["seller"], event["resource"])
            totals[key] = totals.get(key, 0) + event["reexported"]
        elif event.get("type") == "market":
            for series, volume in (event.get("reexported") or {}).items():
                if volume:
                    key = (event["round"], event["country"], series)
                    totals[key] = totals.get(key, 0) + volume
    return [{"round": number, "country": code, "commodity": series, "units": units}
            for (number, code, series), units in sorted(totals.items())]


def _adaptation_evidence(
    snapshot: dict[str, Any], window: Callable[..., dict[str, Any]]
) -> dict[str, Any]:
    """Project fixed economic windows without making a causal attribution."""
    events = snapshot["config"].get("external_events", [])
    comparisons = []
    for event in events:
        number = event["round"]
        before_rounds, after_rounds = set(range(number - 4, number)), set(range(number, number + 4))
        before = window(before_rounds, require_full=True)
        after = window(after_rounds, require_full=True)
        available = before["available"] and after["available"]
        other_events = [
            {
                "event": deepcopy(other),
                "windows": [
                    label
                    for label, numbers in (("before", before_rounds), ("after", after_rounds))
                    if other["round"] in numbers
                ],
            }
            for other in events
            if other["id"] != event["id"] and other["round"] in before_rounds | after_rounds
        ]
        comparison = {
            "overall_improvement": (
                _change(after["overall_fulfillment"], before["overall_fulfillment"])
                if available
                else None
            ),
            "forecast_improvement": (
                before["forecast_error"] - after["forecast_error"]
                if available and before["forecast_count"] and after["forecast_count"]
                else None
            ),
            "resource_improvement": {
                resource: _change(after["fulfillment"][resource], before["fulfillment"][resource])
                if available
                else None
                for resource in _resources(snapshot)
            },
            "selection_gap_change": (
                after["mean_selection_gap"] - before["mean_selection_gap"]
                if available and before["selection_gap_count"] and after["selection_gap_count"]
                else None
            ),
        }
        comparisons.append(
            {
                "event": deepcopy(event),
                "before": before,
                "after": after,
                "comparison_available": available,
                "other_events": other_events,
                "comparison": comparison,
            }
        )
    return {
        "contract": "m4-adaptation-1",
        "interpretation": (
            "Descriptive demonstration evidence. Events, investments, negotiations, stock and "
            "model choices evolve together; these comparisons do not establish a causal notebook "
            "effect or known partner execution probabilities."
        ),
        "needs_met_basis": "consumed units / actual required units, separately by resource",
        "objective_scope": (
            "Physical needs and shortages are separate from preference-dependent trade utility; "
            "there is no fixed episode-wide welfare or whole-bargaining optimality score."
        ),
        "event_comparisons": comparisons,
    }


def _recording_contract(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Summarize the versions, model and policies a recording was produced under.

    The baseline tuples split by scenario (configuration versions 5 and 6, and the
    stable and changing baseline prompts); that split is the designed condition
    difference, so those pairs normalize to one baseline contract.
    """
    configuration = snapshot.get("config", {})
    metadata = snapshot.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    version = configuration.get("version")
    prompt = metadata.get("prompt_version")
    policy = metadata.get(MESSAGE_POLICY_KEY)
    observation_policy = metadata.get(OBSERVATION_POLICY_KEY)
    return {
        "configuration version": "baseline" if version in {5, 6} else version,
        "notebook policy": configuration.get("notebook_policy"),
        "model": snapshot.get("model_id"),
        "prompt version": PROMPT_VERSIONS["M4"]
        if prompt == PROMPT_VERSIONS["M4-changing"]
        else prompt,
        "message policy": policy.get("version") if isinstance(policy, dict) else None,
        # Recordings without the marker show the researcher's global event IDs and
        # no notebook character bound (ADR 0017); they are not the same experiment.
        "observation policy": observation_policy.get("version")
        if isinstance(observation_policy, dict)
        else None,
    }


def compare_m4_recordings(stable: dict[str, Any], changing: dict[str, Any]) -> dict[str, Any]:
    """Check a recorded pair's controls, then expose descriptive measurements.

    The inputs are validated controller snapshots. This function reads their
    recorded economic evidence and never requests a country or report model.
    """
    mismatches = []
    for label, snapshot, scenario in (
        ("stable", stable, "stable"),
        ("changing", changing, "changing"),
    ):
        configuration = snapshot["config"]
        if configuration.get("rules_version") != "M4" or configuration.get("scenario") != scenario:
            mismatches.append(f"{label} recording is not an M4 {scenario} scenario")
    for field in ("countries", "trade_grids", "investment_rules", "rounds", "max_history", "seed"):
        if stable["config"].get(field) != changing["config"].get(field):
            mismatches.append(f"configuration {field} differs")
    contracts = (_recording_contract(stable), _recording_contract(changing))
    contract_differences = [
        f"{label}: stable {contracts[0][label]!r}, changing {contracts[1][label]!r}"
        for label in contracts[0]
        if contracts[0][label] != contracts[1][label]
    ]
    mismatches.extend(f"recording contract differs in {item}" for item in contract_differences)
    completed = [
        {record["round"] for record in snapshot.get("rounds", [])}
        for snapshot in (stable, changing)
    ]
    compared_rounds = sorted(completed[0] & completed[1])
    if not compared_rounds:
        mismatches.append("no corresponding completed economic rounds to verify")
    orders = [
        {
            event["round"]: event.get("order")
            for event in snapshot.get("events", [])
            if event["type"] == "production"
        }
        for snapshot in (stable, changing)
    ]
    for number in compared_rounds:
        if orders[0].get(number) != orders[1].get(number):
            mismatches.append(f"recorded order differs in round {number}")
        for label, snapshot, recorded in zip(
            ("stable", "changing"), (stable, changing), orders, strict=True
        ):
            base = [country["code"] for country in snapshot["config"].get("countries", [])]
            random.Random(snapshot["config"].get("seed")).shuffle(base)
            offset = (number - 1) % len(base) if base else 0
            expected = base[offset:] + base[:offset]
            if not base or recorded.get(number) != expected:
                mismatches.append(
                    f"{label} recorded order disagrees with generating inputs in round {number}"
                )
    measurement_basis = {
        label: (
            "consumed units / actual required units, separately by resource"
            if snapshot.get("schema_version", 0) >= 6
            else "equal country-round and resource fractions (original legacy contract)"
        )
        for label, snapshot in (("stable", stable), ("changing", changing))
    }
    return {
        "contract": "m4-recording-pair-1",
        "matched": not mismatches,
        "contract_compatible": not contract_differences,
        "contract_differences": contract_differences,
        "mismatches": mismatches,
        "compared_rounds": compared_rounds,
        "measurement_compatible": measurement_basis["stable"] == measurement_basis["changing"],
        "measurement_basis": measurement_basis,
        "unpaired_rounds": {
            "stable": sorted(completed[0] - completed[1]),
            "changing": sorted(completed[1] - completed[0]),
        },
        "stable_run_id": stable.get("run_id"),
        "changing_run_id": changing.get("run_id"),
        "stable_metrics": measure(stable),
        "changing_metrics": measure(changing),
        "interpretation": (
            "Matched controls describe shared starting conditions and verified turn orders for "
            "the listed corresponding economic rounds, between recordings produced under the same "
            "contract versions, model, prompts and message policy. Model trajectories may diverge. "
            "This is a whole-environment comparison, not a causal notebook test."
        ),
    }
