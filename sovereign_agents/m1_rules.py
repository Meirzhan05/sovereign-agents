"""Economic decisions shared by live execution and recorded-evidence checks."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from .config import M1EpisodeConfig


def legal_offers(
    actor: str, own_state: dict[str, Any], partners: Iterable[str], config: M1EpisodeConfig
) -> dict[str, dict[str, Any]]:
    """Own feasibility and public terms never inspect a partner's private balances."""
    offers: dict[str, dict[str, Any]] = {"HOLD": {"action_id": "HOLD", "payoff": 0.0}}
    for partner in partners:
        if partner == actor:
            continue
        for resource, grid in config.trade_grids.items():
            stock, need = own_state["reserves"][resource], own_state["needs"][resource]
            for quantity in grid.quantities:
                for price in grid.prices:
                    payment = quantity * price
                    for direction in ("BUY", "SELL"):
                        if direction == "BUY" and own_state["credits"] < payment:
                            continue
                        if direction == "SELL" and stock - quantity < need:
                            continue
                        action = f"{direction}_{resource.upper()}_{partner}_Q{quantity}_P{price}"
                        payoff = (
                            10 * min(quantity, max(0, need - stock)) - payment
                            if direction == "BUY"
                            else payment
                        )
                        if "reserve_weights" in own_state:
                            from .m4_rules import conditional_payoff

                            payoff = conditional_payoff(
                                own_state,
                                {
                                    "buyer": actor if direction == "BUY" else partner,
                                    "seller": partner if direction == "BUY" else actor,
                                    "resource": resource,
                                    "quantity": quantity,
                                    "payment": payment,
                                },
                                actor,
                            )
                        offers[action] = {
                            "action_id": action,
                            "partner": partner,
                            "resource": resource,
                            "direction": direction,
                            "quantity": quantity,
                            "unit_price": price,
                            "payment": payment,
                            "payoff": float(payoff),
                        }
    return dict(sorted(offers.items()))


def selection_reference(
    offers: dict[str, dict[str, Any]], forecasts: dict[str, float], chosen: str
) -> dict[str, Any]:
    expected = {
        action: Decimal(str(forecasts.get(action, 0.0))) * Decimal(str(terms["payoff"]))
        for action, terms in offers.items()
    }
    best = sorted(expected, key=lambda action: (-expected[action], action))[0]
    return {
        "best_action": best,
        "expected_payoffs": {action: float(value) for action, value in expected.items()},
        "selection_gap": float(max(Decimal("0"), expected[best] - expected[chosen])),
    }
