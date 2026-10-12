"""Engine-owned, one-counter negotiation rules for the M3 economy."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .config import M3EpisodeConfig


def _feasible(state: dict[str, Any], terms: dict[str, Any], actor: str) -> bool:
    if terms["buyer"] == actor:
        return state["credits"] >= terms["payment"]
    resource = terms["resource"]
    return state["reserves"][resource] - terms["quantity"] >= state["needs"][resource]


def conditional_payoff(state: dict[str, Any], terms: dict[str, Any], actor: str) -> float:
    """Immediate actor payoff shared by offers, responses and reconstruction.

    This is deliberately the legacy M3 objective.  M4's preference slice can
    extend this single seam while keeping the original M1–M3 calculations
    unchanged.
    """
    if "reserve_weights" in state:
        from .m4_rules import conditional_payoff as m4_conditional_payoff

        return m4_conditional_payoff(state, terms, actor)
    if terms["buyer"] == actor:
        resource = terms["resource"]
        need = max(0, state["needs"][resource] - state["reserves"][resource])
        return float(10 * min(terms["quantity"], need) - terms["payment"])
    return float(terms["payment"])


_payoff = conditional_payoff


def counter_options(
    original: dict[str, Any], recipient: str, state: dict[str, Any], config: M3EpisodeConfig
) -> dict[str, dict[str, Any]]:
    """Build the recipient-visible menu from public grids and own feasibility only."""
    grid = config.trade_grids[original["resource"]]
    result: dict[str, dict[str, Any]] = {}
    for quantity in grid.quantities:
        for price in grid.prices:
            if quantity == original["quantity"] and price == original["unit_price"]:
                continue
            terms = {
                "action_id": f"COUNTER_Q{quantity}_P{price}",
                "kind": "counter",
                "partner": original["partner"],
                "buyer": original["buyer"],
                "seller": original["seller"],
                "resource": original["resource"],
                "direction": original["direction"],
                "quantity": quantity,
                "unit_price": price,
                "payment": quantity * price,
            }
            if _feasible(state, terms, recipient):
                terms["payoff"] = conditional_payoff(state, terms, recipient)
                result[terms["action_id"]] = terms
    return dict(sorted(result.items()))


def counter_is_legal(
    original: dict[str, Any], counter: dict[str, Any], recipient: str, config: M3EpisodeConfig
) -> bool:
    del recipient
    if not isinstance(counter, dict):
        return False
    if any(counter.get(key) != original.get(key) for key in ("partner", "buyer", "seller", "resource", "direction")):
        return False
    grid = config.trade_grids[original["resource"]]
    if counter.get("quantity") not in grid.quantities or counter.get("unit_price") not in grid.prices:
        return False
    if (counter["quantity"], counter["unit_price"]) == (
        original["quantity"],
        original["unit_price"],
    ):
        return False
    expected_id = f"COUNTER_Q{counter['quantity']}_P{counter['unit_price']}"
    return counter.get("action_id") == expected_id and counter.get("payment") == (
        counter["quantity"] * counter["unit_price"]
    )


def final_accept_legal(state: dict[str, Any], terms: dict[str, Any], actor: str) -> bool:
    return _feasible(state, terms, actor)


def project_messages(
    actor: str, recipient: str, phase: str, text: str
) -> dict[str, str]:
    return {"speaker": actor, "recipient": recipient, "phase": phase, "text": text}


def copy_terms(terms: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(terms)
