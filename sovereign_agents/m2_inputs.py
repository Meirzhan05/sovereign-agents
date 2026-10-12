"""Fresh development observations and participant-only experience projections."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .config import M2EpisodeConfig
from .contracts import Stage
from .m1_inputs import base_observation as economic_observation
from .m1_inputs import forecast_fields, selection_fields
from .m2_rules import trade_actions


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
