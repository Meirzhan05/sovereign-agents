"""M4 soft reserve preferences layered on the M1--M3 trade rules."""

from __future__ import annotations

from typing import Any


def reserve_value(state: dict[str, Any], resource: str, *, stock: int | None = None) -> float:
    """Return the value of up to two units of surplus reserve.

    The preference weight is deliberately a soft objective.  It changes the
    payoff used for choosing an action, while legality remains the existing
    affordability and reserve-protection check.
    """
    weights = state.get("reserve_weights")
    if not isinstance(weights, dict):
        return 0.0
    weight = int(weights.get(resource, 0))
    if stock is None:
        stock = int(state["reserves"][resource])
    need = int(state["needs"][resource])
    return float(weight * min(2, max(stock - need, 0)))


def conditional_payoff(state: dict[str, Any], terms: dict[str, Any], actor: str) -> float:
    """Calculate the immediate payoff for either actor in a candidate trade."""
    resource = terms["resource"]
    quantity = int(terms["quantity"])
    payment = int(terms["payment"])
    if terms["buyer"] == actor:
        stock = int(state["reserves"][resource])
        need = max(0, int(state["needs"][resource]) - stock)
        base = 10 * min(quantity, need) - payment
        after_stock = stock + quantity
    else:
        base = payment
        stock = int(state["reserves"][resource])
        after_stock = stock - quantity
    return float(base + reserve_value(state, resource, stock=after_stock) - reserve_value(state, resource, stock=stock))

