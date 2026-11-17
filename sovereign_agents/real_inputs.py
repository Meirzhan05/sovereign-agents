"""Allowlisted model inputs of configuration version 11 (ADR 0041).

Every observation is built fresh from the actor's own state, the public band
of the slot, the actor's own history and, when the configuration carries event
texts, the round's public events (ADR 0044). Quantities are shown in display
units (kb, bcm, kt), prices in dollars and money in million dollars. No
precomputed payoff appears in any request (ADR 0041 "Prompt size").
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .band_rules import BAND_PERCENTS, DIRECTIONS, SeriesBand, point_label, size_label
from .contracts import Stage
from .event_notices import EVENTS_RULE, public_events
from .market_rules import order_cost
from .real_units import UNITS, display_quantity, dollars, million_usd, units
from .series_rules import ESTIMATE_LABELS, STORAGE_CELLS

RULE_SENTENCE = (
    "Prices are set as a share of last month's world price; sizes are fixed steps in real units."
)
FORECAST_TASK = (
    "For each partner, direction and price point, estimate the probability that an offer "
    "at that point settles on its original terms. The same probability applies to every size."
)
SELECT_OBJECTIVE = (
    "Name one partner, direction, size and price point from the legal menu, or HOLD."
)
RESPONSE_OBJECTIVE = "Choose only a legal negotiation response; messages do not change terms."
SELLER_RESERVE = "A seller keeps its own current need in stock after the sale."
BUYER_FUNDS = "A buyer must be able to pay the whole payment."
# ADR 0042 "Observations": one sentence each for the market, access and tariffs.
MARKET_RULE = (
    "The world market buys and sells at last month's price plus or minus a fixed transport cost."
)
ACCESS_RULE = "Closed routes are not offered; a limit caps what the market trades with you in a round."
TARIFF_RULE = "A tariff adds a duty the importer pays on top of the price; the seller receives the price."
# ADRs 0043 and 0045 "Prompt size": one sentence per new rule.
SERIES_RULE = "Each month your import need and exportable supply follow last month's real statistics."
STREAMS_RULE = (
    "Your exportable supply goes to a sell-only stock you can sell but not consume; "
    "purchases go to your stock, which meets your need."
)
STORAGE_RULE = (
    "At round end, after consumption, stock above your storage capacity is discarded, "
    "sell-only stock first; LNG and pipeline gas share one capacity."
)
MARKET_OBJECTIVE = (
    "For each commodity, buy or sell a whole number of steps at the market, or NONE with 0 steps. "
    "Purchases are paid from the money you hold now: steps times buy_cost_per_step, added "
    "over all commodities, must not exceed money_for_all_purchases. Each max_buy_steps is "
    "what that money buys of one commodity alone, so buying the maximum of more than one "
    "commodity exceeds it."
)


def own_state(state: dict[str, Any], resources: tuple[str, ...]) -> dict[str, Any]:
    """The actor's own balances in display units (ADR 0043 "Prompt size").

    ``stock`` is the consumable stock that meets the need; ``sell_amount`` is
    this month's exportable supply, already in the sell-only stock.
    ``estimated_inputs`` lists the series whose need and sell amount are
    estimates rather than the country's own official monthly totals.
    """
    labels = state.get("input_labels", {})
    return {
        "name": state["name"],
        "credits_million_usd": million_usd(int(state["credits"])),
        "stock": {r: display_quantity(r, int(state["reserves"][r])) for r in resources},
        "sell_only_stock": {r: display_quantity(r, int(state["sell_stock"][r])) for r in resources},
        "need": {r: display_quantity(r, int(state["needs"][r])) for r in resources},
        "sell_amount": {r: display_quantity(r, int(state["production"][r])) for r in resources},
        "estimated_inputs": sorted(r for r in resources if labels.get(r) in ESTIMATE_LABELS),
    }


def capacity_view(capacity: dict[str, Any]) -> dict[str, str]:
    """One storage capacity per cell, with its display unit.

    The units table names units per series, and ``gas`` (LNG and pipeline gas
    together) is not a series, so each capacity names its own unit.
    """
    view = {}
    for cell in STORAGE_CELLS:
        series = "lng" if cell == "gas" else cell
        amount = display_quantity(series, int(capacity[cell]["value"]))
        view[cell] = f"{amount} {units(series).display_unit}"
    return view


def display_amounts(value: Any) -> Any:
    """Convert stored amounts in a fact to display units, recursively.

    A mapping keyed by series names becomes display strings; ``credits``
    becomes million dollars. Everything else is copied.
    """
    if isinstance(value, dict):
        if value and all(key in UNITS for key in value) and all(
            isinstance(item, int) and not isinstance(item, bool) for item in value.values()
        ):
            return {key: display_quantity(key, item) for key, item in value.items()}
        result = {}
        for key, item in value.items():
            if key == "credits" and isinstance(item, int) and not isinstance(item, bool):
                result["credits_million_usd"] = million_usd(item)
            else:
                result[key] = display_amounts(item)
        return result
    if isinstance(value, list):
        return [display_amounts(item) for item in value]
    return deepcopy(value)


def units_table(resources: tuple[str, ...]) -> dict[str, dict[str, str]]:
    return {
        series: {
            "traded_as": "kb/d for the month" if units(series).rate else units(series).display_unit,
            "stock_unit": units(series).display_unit,
            "price_unit": units(series).price_unit,
        }
        for series in resources
    }


def band_view(band: SeriesBand) -> dict[str, Any]:
    """The slot's public terms: reference price, five points and four sizes."""
    unit = units(band.series)
    return {
        "commodity": band.series,
        "month": band.month,
        "reference_price": f"{dollars(band.reference_cents)} {unit.price_unit}",
        "price_points": {
            point: f"{dollars(price)} {unit.price_unit}" for point, price in band.prices.items()
        },
        "sizes": {
            size_label(index): (
                f"{size} kb/d" if unit.rate else f"{display_quantity(band.series, size)} {unit.display_unit}"
            )
            for index, size in enumerate(band.sizes)
        },
    }


def public_terms(terms: dict[str, Any]) -> dict[str, Any]:
    """Terms of an offer or counter as both parties may see them."""
    series = terms["resource"]
    unit = units(series)
    result = {
        "action_id": terms["action_id"],
        "partner": terms["partner"],
        "commodity": series,
        "direction": terms["direction"],
        "size": size_label(int(terms["size_index"])),
        "amount": (
            f"{terms['quantity']} kb/d" if unit.rate
            else f"{display_quantity(series, int(terms['quantity']))} {unit.display_unit}"
        ),
        "price_point": terms["point"],
        "unit_price": f"{dollars(int(terms['unit_price']))} {unit.price_unit}",
        "payment_million_usd": million_usd(int(terms["payment"])),
    }
    if int(terms.get("duty", 0)):
        result["importer_duty_million_usd"] = million_usd(int(terms["duty"]))
    for key in ("buyer", "seller"):
        if key in terms:
            result[key] = terms[key]
    return result


def _percents(config: Any, resources: tuple[str, ...]) -> tuple[int, ...]:
    """The configuration's band (one band for every series), else the current one."""
    grids = getattr(config, "trade_grids", None)
    if not grids or not resources or resources[0] not in grids:
        return BAND_PERCENTS
    return tuple(grids[resources[0]].prices)


def rules(config: Any, resources: tuple[str, ...]) -> dict[str, Any]:
    return {
        "rules_version": "real-world-v11",
        "commodities": list(resources),
        "units": units_table(resources),
        "price_rule": RULE_SENTENCE,
        "price_points_percent_of_reference": {
            point_label(p): p for p in _percents(config, resources)
        },
        "hold_action": "HOLD",
        "seller_reserve": SELLER_RESERVE,
        "buyer_funds": BUYER_FUNDS,
        "money_unit": "million US dollars",
        "negotiation": "one recipient counter, then one initiator final response",
        "message_limit": 280,
        "forecast_target": "direct settlement of the original terms; counters score false",
        "history_limit": config.max_history,
        "world_market": MARKET_RULE,
        "access": ACCESS_RULE,
        "tariffs": TARIFF_RULE,
        "monthly_series": SERIES_RULE,
        "sell_only_stock": STREAMS_RULE,
        "storage": STORAGE_RULE,
        **({"public_events": EVENTS_RULE} if config.event_texts is not None else {}),
    }


def base_observation(
    config: Any,
    actor: str,
    state: dict[str, Any],
    history: list[dict[str, Any]],
    round_number: int,
    month: str,
    turn_index: int,
    turn_order: list[str],
    stage: Stage,
    extra: dict[str, Any],
) -> dict[str, Any]:
    resources = tuple(type(config).RESOURCE_NAMES)
    return {
        "country": actor,
        "round": round_number,
        "month": month,
        "stage": stage,
        "turn": {
            "round": round_number,
            "turn_index": turn_index + 1,
            "turn_order": list(turn_order),
            "actor": actor,
            "total_turns": len(turn_order),
        },
        **_data_notice(config),
        "own_state": {**own_state(state, resources),
                      "storage_capacity": capacity_view(config.capacities[actor])},
        "rules": rules(config, resources),
        **_events_block(config, month),
        "history": deepcopy(history[-config.max_history:]),
        **deepcopy(extra),
    }


TEST_WORLD_NOTICE = "Quantities and prices in this test world are illustrative, not statistics."
# Milestone 6 PR 6: a run built from a world-inputs file.
REAL_DATA_NOTICE = (
    "Needs, exportable supply and prices follow published monthly statistics, some estimated "
    "(listed under estimated_inputs); starting money and storage capacity are set by fixed "
    "rules from such statistics; the trading rules are simplified."
)


def _data_notice(config: Any) -> dict[str, Any]:
    if config.world_inputs is None:
        return {"synthetic_world": True, "synthetic_data_notice": TEST_WORLD_NOTICE}
    return {"synthetic_world": False, "data_notice": REAL_DATA_NOTICE}


def _events_block(config: Any, month: str) -> dict[str, Any]:
    """``{"public_events": ...}`` placed after the rules, or nothing (ADR 0044)."""
    block = public_events(config.event_texts, month)
    return {} if block is None else {"public_events": block}


def forecast_extra(cells: dict[str, dict[str, Any]], band: SeriesBand, keys: list[str]) -> dict[str, Any]:
    partners = sorted({cell["partner"] for action, cell in cells.items() if action != "HOLD"})
    return {
        "slot_terms": band_view(band),
        "partners": partners,
        "forecast_keys": list(keys),
        "forecast_task": FORECAST_TASK,
    }


def legal_factors(cells: dict[str, dict[str, Any]]) -> dict[str, dict[str, list[str]]]:
    """Per partner and direction, the sizes legal at any price point.

    Lets the model see which combinations its own funds and stock allow,
    without any payoff.
    """
    result: dict[str, dict[str, set[str]]] = {}
    for action, cell in cells.items():
        if action == "HOLD":
            continue
        key = f"{cell['partner']}_{cell['direction']}"
        result.setdefault(key, {}).setdefault(size_label(cell["size_index"]), set()).add(cell["point"])
    return {
        key: {size: sorted(points) for size, points in sorted(sizes.items())}
        for key, sizes in sorted(result.items())
    }


def selection_extra(
    cells: dict[str, dict[str, Any]], band: SeriesBand, forecasts: dict[str, float]
) -> dict[str, Any]:
    return {
        "slot_terms": band_view(band),
        "legal_combinations": legal_factors(cells),
        "forecasts": deepcopy(forecasts),
        "objective": SELECT_OBJECTIVE,
    }


def forecast_schema(keys: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "forecasts": {
                "type": "object",
                "properties": {key: {"type": "number", "minimum": 0, "maximum": 1} for key in keys},
                "required": list(keys),
                "additionalProperties": False,
            }
        },
        "required": ["forecasts"],
        "additionalProperties": False,
    }


def selection_schema(cells: dict[str, dict[str, Any]], band: SeriesBand) -> dict[str, Any]:
    partners = sorted({cell["partner"] for action, cell in cells.items() if action != "HOLD"})
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["OFFER", "HOLD"]},
            "partner": {"type": ["string", "null"], "enum": [*partners, None]},
            "direction": {"type": ["string", "null"], "enum": [*DIRECTIONS, None]},
            "size": {
                "type": ["string", "null"],
                "enum": [*(size_label(index) for index in range(len(band.sizes))), None],
            },
            "price_point": {
                "type": ["string", "null"],
                "enum": [*(point_label(p) for p in band.percents), None],
            },
            "explanation": {"type": "string", "maxLength": 500},
            "message": {"type": "string", "maxLength": 280},
        },
        "required": ["action", "partner", "direction", "size", "price_point", "explanation", "message"],
        "additionalProperties": False,
    }


def response_extra(
    *,
    phase: str,
    original_offer: dict[str, Any],
    initiator: str,
    incoming_message: str,
    response_options: list[str],
    counter_offers: dict[str, dict[str, Any]] | None = None,
    counter_offer: dict[str, Any] | None = None,
    prior_messages: list[dict[str, str]] | None = None,
    band: SeriesBand,
) -> dict[str, Any]:
    offer = public_terms(original_offer)
    return {
        "slot_terms": band_view(band),
        "offer": {**offer, "initiator": initiator},
        "accept_legal": "ACCEPT" in response_options,
        "objective": RESPONSE_OBJECTIVE,
        "response_options": list(response_options),
        "negotiation_phase": phase,
        "original_offer": offer,
        "incoming_message": incoming_message,
        "counter_offers": {
            key: public_terms(terms) for key, terms in (counter_offers or {}).items()
        },
        "counter_offer": public_terms(counter_offer) if counter_offer else None,
        "prior_messages": deepcopy(prior_messages or []),
    }


def histories_from_turns(
    turns: list[dict[str, Any]], countries: list[str], limit: int
) -> dict[str, list[dict[str, Any]]]:
    """Each completed interaction, once, in each participant's own history."""
    histories: dict[str, list[dict[str, Any]]] = {country: [] for country in countries}
    for turn in turns:
        choice = turn.get("choice") or {}
        action = choice.get("action_id")
        if action in (None, "HOLD"):
            continue
        offer = turn["offers"][action]
        actor, partner = turn["actor"], offer["partner"]
        for code, other, role in ((actor, partner, "initiator"), (partner, actor, "recipient")):
            entry: dict[str, Any] = {
                "round": turn["round"],
                "role": role,
                "partner": other,
                "original_offer": public_terms(offer),
                "counter_offer": (
                    public_terms(turn["counter_offer"]) if turn.get("counter_offer") else None
                ),
                "final_offer": public_terms(turn["final_offer"]) if turn.get("final_offer") else None,
                "executed": turn.get("executed"),
                "messages": [
                    {key: message[key] for key in ("speaker", "recipient", "phase", "text")}
                    for message in turn.get("messages", [])
                ],
            }
            if role == "initiator":
                entry["forecast"] = turn.get("chosen_probability")
                entry["decision"] = {"explanation": choice.get("explanation", "")}
            else:
                response = turn.get("response") or {}
                entry["response"] = {
                    key: response[key] for key in ("decision", "explanation") if key in response
                }
            histories[code].append(entry)
        for code in histories:
            histories[code] = histories[code][-limit:]
    return histories


def _amount(series: str, quantity: int) -> str:
    unit = units(series)
    return f"{quantity} kb/d" if unit.rate else f"{display_quantity(series, quantity)} {unit.display_unit}"


def _price(series: str, cents: int | None) -> str:
    return "closed" if cents is None else f"{dollars(cents)} {units(series).price_unit}"


def _labeled(entry: dict[str, Any], events: tuple[str, ...]) -> dict[str, Any]:
    """Add the IDs of the events behind a rule's effect (ADR 0044 Decision 5)."""
    return {**entry, "events": list(events)} if events else entry


def route_view(
    actor: str, partners: list[str], series: str, access: Any, market: Any
) -> dict[str, Any]:
    """The actor's own access row for one series (ADR 0042 "Observations").

    ``access(exporter, importer)`` gives the pair's ``market_rules.Access``;
    ``market`` is the actor's own market terms. No other country's access is
    shown. A closed route, a tariff the actor pays, and its market terms name
    the events whose texts announced them (ADR 0044 Decision 5).
    """
    closed_routes, tariffs = [], []
    for partner in partners:
        if partner == actor:
            continue
        for direction, exporter, importer in (("BUY", partner, actor), ("SELL", actor, partner)):
            found = access(exporter, importer)
            if found.closed:
                closed_routes.append(
                    _labeled({"partner": partner, "direction": direction}, found.events)
                )
            elif found.tariff_rate and direction == "BUY":
                tariffs.append(
                    _labeled({"partner": partner, "rate": str(found.tariff_rate)}, found.events)
                )
    prices: dict[str, Any] = {
        "buy": _price(series, market.buy_cents),
        "sell": _price(series, market.sell_cents),
        **({"tariff_on_market_purchases": str(market.tariff_rate)} if market.tariff_rate else {}),
    }
    if market.buy_events:
        prices["buy_events"] = list(market.buy_events)
    if market.sell_events:
        prices["sell_events"] = list(market.sell_events)
    return {
        "own_routes": {"commodity": series, "closed": closed_routes, "tariffs_you_pay": tariffs},
        "own_market_prices": prices,
    }


def market_rows(
    bands: dict[str, SeriesBand],
    terms: dict[str, Any],
    state: dict[str, Any],
    bounds: dict[str, tuple[int, int]],
) -> list[dict[str, Any]]:
    """The market request's table: one short row per series (ADR 0042)."""
    rows = []
    for series in sorted(bands):
        own = terms[series]
        need, stock = int(state["needs"][series]), int(state["reserves"][series])
        row: dict[str, Any] = {
            "commodity": series,
            "need_left": display_quantity(series, max(0, need - stock)),
            "stock": display_quantity(series, stock),
            "sell_only_stock": display_quantity(series, int(state["sell_stock"][series])),
            "step": _amount(series, own.step_quantity),
            "buy_price": _price(series, own.buy_cents),
            "sell_price": _price(series, own.sell_cents),
            # Owner decision, November 16, 2026: Olmo bought every line's maximum,
            # unable to price a step from its size and price; the cost includes any duty.
            "buy_cost_per_step": (
                "closed" if own.buy_cents is None
                else f"{million_usd(sum(order_cost(bands[series], own, 1)[2:]))} million US dollars"
            ),
            "max_buy_steps": bounds[series][0],
            "max_sell_steps": bounds[series][1],
        }
        if own.tariff_rate:
            row["tariff_rate"] = str(own.tariff_rate)
        if own.buy_limit is not None:
            row["buy_limit"] = display_quantity(series, own.buy_limit)
        if own.sell_limit is not None:
            row["sell_limit"] = display_quantity(series, own.sell_limit)
        if own.buy_events:
            row["buy_events"] = list(own.buy_events)
        if own.sell_events:
            row["sell_events"] = list(own.sell_events)
        rows.append(row)
    return rows


def market_extra(rows: list[dict[str, Any]], credits: int) -> dict[str, Any]:
    """The market request's extras. Owner decision, November 17, 2026: show the one
    spending limit for all purchases beside each line's maximum, which a model read as
    a separate allowance per commodity in the first timed run."""
    return {"world_market": rows,
            "money_for_all_purchases": f"{million_usd(credits)} million US dollars",
            "objective": MARKET_OBJECTIVE}


def _order_shape(side: str, most: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "side": {"type": "string", "enum": [side]},
            "steps": {"type": "integer", "minimum": 0, "maximum": most},
        },
        "required": ["side", "steps"],
        "additionalProperties": False,
    }


def market_schema(bounds: dict[str, tuple[int, int]]) -> dict[str, Any]:
    """One shape per side a series allows, each with its own step bound.

    The side comes first, so constrained decoding picks it before the steps it
    bounds. The schema matches ``market_rules.validate_orders`` except the
    check that all purchases together fit the credits.
    """
    order: dict[str, Any] = {}
    for series, (buy, sell) in sorted(bounds.items()):
        shapes = [_order_shape(side, most) for side, most in (("BUY", buy), ("SELL", sell)) if most]
        shapes.append(_order_shape("NONE", 0))
        order[series] = shapes[0] if len(shapes) == 1 else {"anyOf": shapes}
    return {
        "type": "object",
        "properties": {
            "orders": {
                "type": "object",
                "properties": order,
                "required": sorted(bounds),
                "additionalProperties": False,
            },
            "explanation": {"type": "string", "maxLength": 500},
        },
        "required": ["orders", "explanation"],
        "additionalProperties": False,
    }
