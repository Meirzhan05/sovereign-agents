"""Engine-owned domestic project rules, distinct from immediate trade payoffs."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .config import M2EpisodeConfig
from .contracts import ModelFailure


def investment_options(
    own_state: dict[str, Any], round_number: int, config: M2EpisodeConfig
) -> dict[str, dict[str, Any]]:
    rules = config.investment_rules
    if own_state["credits"] < rules.cost:
        return {}
    maturity = round_number + rules.delay
    productive_rounds = max(0, config.rounds - maturity + 1)
    return {
        f"INVEST_{resource.upper()}": {
            "kind": "investment",
            "action_id": f"INVEST_{resource.upper()}",
            "resource": resource,
            "cost": rules.cost,
            "capacity_gain": rules.capacity_gain,
            "delay": rules.delay,
            "maturity_round": maturity,
            "remaining_production_rounds": productive_rounds,
            "additional_production_units": productive_rounds * rules.capacity_gain,
        }
        for resource in ("food", "energy")
    }


def trade_actions(offers: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {action: terms for action, terms in offers.items() if terms.get("kind") != "investment"}


def purchase(
    actor: str, state: dict[str, Any], action: str, round_number: int, config: M2EpisodeConfig
) -> dict[str, Any]:
    option = investment_options(state, round_number, config).get(action)
    if option is None:
        raise ModelFailure("Domestic investment is not affordable or legal.", model="engine")
    project = {
        "id": f"{actor}:R{round_number}:{action}",
        "resource": option["resource"],
        "cost": option["cost"],
        "capacity_gain": option["capacity_gain"],
        "purchased_round": round_number,
        "maturity_round": option["maturity_round"],
        "status": "pending",
    }
    if any(saved["id"] == project["id"] for saved in state["investments"]):
        raise ModelFailure("Domestic investment was already applied.", model="engine")
    state["credits"] -= project["cost"]
    state["investments"].append(project)
    return deepcopy(project)


def mature_projects(
    countries: dict[str, dict[str, Any]], round_number: int
) -> list[dict[str, Any]]:
    events = []
    for actor, state in countries.items():
        for project in state["investments"]:
            if project["status"] == "pending" and project["maturity_round"] <= round_number:
                resource = project["resource"]
                if "investment_production" in state:
                    state["investment_production"][resource] += project["capacity_gain"]
                    state["production"][resource] = (
                        state["underlying_production"][resource]
                        + state["investment_production"][resource]
                    )
                else:
                    state["production"][resource] += project["capacity_gain"]
                project["status"] = "matured"
                events.append(
                    {
                        "type": "investment_matured",
                        "round": round_number,
                        "actor": actor,
                        "project": deepcopy(project),
                    }
                )
    return events
