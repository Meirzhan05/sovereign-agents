"""Fresh development observations and participant-only experience projections."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .config import M2EpisodeConfig, M4WorldEpisodeConfig
from .contracts import Stage
from .m1_inputs import base_observation as economic_observation
from .m1_inputs import forecast_fields, selection_fields
from .m2_rules import trade_actions

# Versioned participant-observation policy (ADR 0017). Version 1 replaces the
# researcher's global scenario-event IDs with country-local condition IDs and
# bounds notebook prose by characters. Traces without the marker keep their
# recorded observations; the boundary is fixed at request zero.
OBSERVATION_POLICY_KEY = "observation_policy"
OBSERVATION_POLICY_VERSION = 1
NOTEBOOK_CHARACTER_LIMIT = 2000


def condition_evidence_id(event: dict[str, Any]) -> str:
    """Return the country-local ID of one applied condition change.

    The sampled schedule has at most one event per round, so round and
    resource identify the change without revealing other countries' events.
    """
    return f"condition:{event['round']}:{event['resource']}"


def condition_evidence_map(events: Any) -> dict[str, str]:
    if not isinstance(events, (list, tuple)):
        raise ValueError("observation policy external events are invalid")
    mapping: dict[str, str] = {}
    for event in events:
        if (
            not isinstance(event, dict)
            or not isinstance(event.get("id"), str)
            or type(event.get("round")) is not int
            or not isinstance(event.get("resource"), str)
            or event["id"] in mapping
        ):
            raise ValueError("observation policy external events are invalid")
        mapping[event["id"]] = condition_evidence_id(event)
    return mapping


def _localize(value: Any, mapping: dict[str, str]) -> Any:
    if isinstance(value, list):
        return [_localize(item, mapping) for item in value]
    if not isinstance(value, dict):
        return deepcopy(value)
    result: dict[str, Any] = {}
    for key, item in value.items():
        if key == "evidence_id" and isinstance(item, str):
            result[key] = mapping.get(item, item)
        elif key == "observable_evidence_ids" and isinstance(item, list):
            result[key] = [
                mapping.get(entry, entry) if isinstance(entry, str) else deepcopy(entry)
                for entry in item
            ]
        else:
            result[key] = _localize(item, mapping)
    return result


def apply_observation_policy(observation: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
    """Project one participant observation under observation policy version 1.

    Idempotent: local IDs are not keys of the researcher mapping.
    """
    value = _localize(observation, mapping)
    if value.get("stage") == "revise_notebook":
        value["character_limit"] = NOTEBOOK_CHARACTER_LIMIT
    return value


def recorded_observation_policy(snapshot: dict[str, Any]) -> dict[str, str] | None:
    """Return the trace's researcher-to-local ID map, or ``None`` for legacy traces."""
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict) or OBSERVATION_POLICY_KEY not in metadata:
        return None
    policy = metadata[OBSERVATION_POLICY_KEY]
    if (
        not isinstance(policy, dict)
        or set(policy) != {"version", "start_request_index"}
        or type(policy["version"]) is not int
        or policy["version"] != OBSERVATION_POLICY_VERSION
        or type(policy["start_request_index"]) is not int
        or policy["start_request_index"] != 0
    ):
        raise ValueError("trace observation policy is invalid")
    config = snapshot.get("config")
    if not isinstance(config, dict) or config.get("rules_version") != "M4":
        raise ValueError("trace observation policy requires an M4 configuration")
    return condition_evidence_map(config.get("external_events", []))


def own_state(state: dict[str, Any]) -> dict[str, Any]:
    value = {
        "name": state["name"],
        "credits": state["credits"],
        **{
            key: {r: state[key][r] for r in ("food", "energy")}
            for key in ("reserves", "production", "needs")
        },
        "investments": [
            {
                key: project[key]
                for key in (
                    "id",
                    "resource",
                    "cost",
                    "capacity_gain",
                    "purchased_round",
                    "maturity_round",
                    "status",
                )
            }
            for project in state["investments"]
        ],
    }
    if "underlying_production" in state:
        value["underlying_production"] = deepcopy(state["underlying_production"])
        value["investment_production"] = deepcopy(state["investment_production"])
    if "reserve_weights" in state:
        value["reserve_weights"] = deepcopy(state["reserve_weights"])
        value["condition_changes"] = deepcopy(state.get("condition_changes", []))
    return value


def history_entry(entry: dict[str, Any]) -> dict[str, Any]:
    if entry.get("kind") == "investment":
        return {
            "kind": "investment",
            "round": entry["round"],
            "action_id": entry["action_id"],
            "role": "domestic",
            "investment": {
                key: entry["investment"][key]
                for key in (
                    "id",
                    "resource",
                    "cost",
                    "capacity_gain",
                    "purchased_round",
                    "maturity_round",
                    "status",
                    "applied",
                )
            },
            "decision": {key: entry["decision"][key] for key in ("action_id", "explanation")},
            **{key: own_state(entry[key]) for key in ("balance_before", "balance_after")},
        }
    from .m1_inputs import _history_entry

    result = _history_entry(entry)
    result["kind"] = "trade"
    for key in ("balance_before", "balance_after"):
        result[key] = own_state(entry[key])
    return result


def base_observation(
    config: M2EpisodeConfig,
    actor: str,
    state: dict[str, Any],
    history: list[dict[str, Any]],
    round_number: int,
    turn_index: int,
    turn_order: list[str],
    stage: Stage,
    extra: dict[str, Any],
) -> dict[str, Any]:
    original_extra = deepcopy(extra)
    if stage == "forecast":
        extra = forecast_fields(trade_actions(extra["offers"]))
    elif stage == "select":
        extra = selection_fields(trade_actions(extra["offers"]), extra["forecasts"])
    value = economic_observation(
        config, actor, state, [], round_number, turn_index, turn_order, stage, extra
    )
    value["own_state"] = own_state(state)
    value["history"] = [history_entry(entry) for entry in history[-config.max_history :]]
    value["rules"].update(
        rules_version=config.as_dict()["rules_version"],
        investment_rules=config.investment_rules.as_dict(),
        investment_timing="purchase in r; maturity at start r+delay before production",
        public_profiles_visibility="initial profiles; other countries' current capacity is private",
        economy="closed resource trading; investment costs are explicit credit sinks",
        total_rounds=config.rounds,
    )
    if config.as_dict()["rules_version"] == "M4":
        value["rules"].update(
            conditions="Conditions may change during the episode; initial public profiles may be outdated.",
            private_state_visibility="Only own current state and own observed history are private inputs.",
        )
        if config.as_dict().get("version") == 5:
            value["rules"]["conditions_baseline"] = (
                "The stable M4 episode keeps the initial condition profiles unchanged."
            )
        value["condition_changes"] = deepcopy(state.get("condition_changes", []))
        if isinstance(config, M4WorldEpisodeConfig):
            from .world_rules import apply_world_observation

            apply_world_observation(value)
    if stage == "select":
        value["legal_actions"] = list(original_extra["offers"])
        value["offers"] = original_extra["offers"]
        value["objective"] = (
            "Choose one primary action. Evaluate trades by expected immediate payoff relative "
            "to HOLD using the exact forecasts; evaluate investment separately over the "
            "remaining finite episode horizon."
        )
        value["investment_objective"] = {
            "horizon": "remaining configured episode rounds",
            "action_budget": "investment replaces the primary trade or HOLD; responses remain separate",
            "production_notice": "Additional production units are not guaranteed consumption or payoff.",
            "late_projects": "Legal if affordable; no refund or post-episode benefit is measured.",
            "trade_selection_gap": "unavailable when investment is chosen",
        }
    return value


def histories_from_turns(
    turns: list[dict[str, Any]], countries: list[str], limit: int
) -> dict[str, list[dict[str, Any]]]:
    histories: dict[str, list[dict[str, Any]]] = {actor: [] for actor in countries}
    for turn in turns:
        chosen, actor = turn["choice"]["action_id"], turn["actor"]
        if chosen == "HOLD":
            continue
        offer = turn["offers"][chosen]
        if offer.get("kind") == "investment":
            histories[actor].append(
                history_entry(
                    {
                        "kind": "investment",
                        "round": turn["round"],
                        "action_id": chosen,
                        "role": "domestic",
                        "investment": turn["investment"],
                        "decision": turn["choice"],
                        "balance_before": turn["before"][actor],
                        "balance_after": turn["after"][actor],
                    }
                )
            )
        else:
            partner = offer["partner"]
            common = {
                "round": turn["round"],
                "action_id": chosen,
                **{
                    key: offer[key]
                    for key in ("direction", "resource", "quantity", "unit_price", "payment")
                },
                "executed": turn["executed"],
            }
            for code, other, role in ((actor, partner, "initiator"), (partner, actor, "recipient")):
                entry = {
                    **common,
                    "partner": other,
                    "role": role,
                    "forecast": turn["chosen_probability"] if code == actor else None,
                    "balance_before": turn["before"][code],
                    "balance_after": turn["after"][code],
                }
                if code == actor:
                    entry.update(forecasts=turn["forecasts"], decision=turn["choice"])
                else:
                    entry["response"] = turn["response"]
                histories[code].append(history_entry(entry))
        for code in histories:
            histories[code] = histories[code][-limit:]
    return histories
