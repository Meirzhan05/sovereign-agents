"""Validate the versioned economic evidence before replay or paid resume."""

from __future__ import annotations

import math
import re
from copy import deepcopy
from typing import Any, TypeGuard

from .config import M1EpisodeConfig, config_from_dict
from .m1_rules import legal_offers, selection_reference

RESOURCES = {"food", "energy"}


def _integer(value: Any, minimum: int = 0) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _resource_map(value: Any, positive: bool = False) -> bool:
    return (
        isinstance(value, dict)
        and set(value) == RESOURCES
        and all(_integer(n, 1 if positive else 0) for n in value.values())
    )


def validate_m1_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    raw_config = snapshot.get("config")
    if not isinstance(raw_config, dict):
        raise ValueError("trace configuration is missing")
    config = config_from_dict(raw_config)
    if not isinstance(config, M1EpisodeConfig):
        raise ValueError("trace configuration version does not match M1")
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict) or any(
        metadata.get(key) != expected or isinstance(metadata.get(key), bool)
        for key, expected in {
            "config_version": 2,
            "rules_version": "M1",
            "observation_version": 3,
            "schemas_version": 2,
            "action_version": 2,
        }.items()
    ):
        raise ValueError("trace metadata version does not match M1")
    if not isinstance(snapshot.get("run_id"), str) or not re.fullmatch(
        r"[0-9a-f]{32}", snapshot["run_id"]
    ):
        raise ValueError("trace run_id is invalid")
    profiles = {country.code: country for country in config.countries}

    def states(value: Any) -> None:
        if not isinstance(value, dict) or set(value) != set(profiles):
            raise ValueError("trace country state is invalid")
        for code, state in value.items():
            expected = profiles[code]
            if (
                not isinstance(state, dict)
                or set(state) != {"name", "credits", "reserves", "production", "needs"}
                or state["name"] != expected.name
                or not _integer(state["credits"])
                or not _resource_map(state["reserves"])
                or not _resource_map(state["production"])
                or not _resource_map(state["needs"], positive=True)
                or state["production"] != dict(expected.production)
                or state["needs"] != dict(expected.needs)
            ):
                raise ValueError("trace country state does not match configuration")

    states(snapshot.get("countries"))
    if snapshot.get("source_mode") not in {"live", "scripted-test"} or snapshot.get("mode") not in {
        "live",
        "scripted-test",
        "replay",
    }:
        raise ValueError("trace mode is invalid")
    if snapshot.get("status") not in {"ready", "error", "complete"} or snapshot.get(
        "stage"
    ) not in {
        "ready",
        "forecast",
        "select",
        "respond",
    }:
        raise ValueError("trace stage/status is invalid")
    number = snapshot.get("round")
    if not _integer(number, 1) or number > config.rounds + 1:
        raise ValueError("trace round is invalid")
    for key in ("turns", "rounds", "requests", "events", "operation_ids"):
        if not isinstance(snapshot.get(key), list):
            raise ValueError(f"trace {key} is invalid")
    if any(not isinstance(op, str) for op in snapshot["operation_ids"]):
        raise ValueError("trace operation IDs are invalid")

    def probability(value: Any) -> bool:
        return (
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            and 0 <= value <= 1
        )

    def offer(action: str, value: Any, actor: str) -> None:
        if not isinstance(value, dict) or value.get("action_id") != action:
            raise ValueError("trace offer is invalid")
        if action == "HOLD":
            if value.get("payoff") != 0:
                raise ValueError("trace HOLD payoff is invalid")
            return
        resource = value.get("resource")
        partner = value.get("partner")
        direction = value.get("direction")
        quantity, price = value.get("quantity"), value.get("unit_price")
        if (
            not isinstance(resource, str)
            or resource not in RESOURCES
            or not isinstance(partner, str)
            or partner not in profiles
            or partner == actor
            or not isinstance(direction, str)
            or direction
            not in {
                "BUY",
                "SELL",
            }
        ):
            raise ValueError("trace offer terms are invalid")
        grid = config.trade_grids[resource]
        if (
            not _integer(quantity, 1)
            or not _integer(price, 1)
            or quantity not in grid.quantities
            or price not in grid.prices
        ):
            raise ValueError("trace offer grid is invalid")
        canonical = f"{direction}_{resource.upper()}_{partner}_Q{quantity}_P{price}"
        payoff = value.get("payoff")
        if (
            action != canonical
            or not _integer(value.get("payment"), 1)
            or value.get("payment") != quantity * price
            or isinstance(payoff, bool)
            or not isinstance(payoff, (int, float))
            or not math.isfinite(payoff)
        ):
            raise ValueError("trace candidate reference or payment is invalid")

    def turn(value: Any, complete: bool) -> None:
        if (
            not isinstance(value, dict)
            or not isinstance(value.get("actor"), str)
            or value.get("actor") not in profiles
            or not _integer(value.get("round"), 1)
        ):
            raise ValueError("trace turn is invalid")
        states(value.get("before"))
        actor = value["actor"]
        offers = value.get("offers")
        forecasts = value.get("forecasts")
        if not isinstance(offers, dict) or not isinstance(forecasts, dict):
            raise ValueError("trace candidates or forecast is invalid")
        for action, terms in offers.items():
            offer(action, terms, actor)
        if (offers or value.get("forecast_committed")) and offers != legal_offers(
            actor, value["before"][actor], profiles, config
        ):
            raise ValueError("trace legal candidates or payoff table is invalid")
        if not all(probability(p) for p in forecasts.values()) or (
            value.get("forecast_committed") and set(forecasts) != set(offers) - {"HOLD"}
        ):
            raise ValueError("trace turn forecast is invalid")
        choice = value.get("choice")
        if choice is not None and (
            not isinstance(choice, dict)
            or not isinstance(choice.get("action_id"), str)
            or choice.get("action_id") not in offers
            or not isinstance(choice.get("explanation"), str)
            or len(choice["explanation"]) > 500
        ):
            raise ValueError("trace turn choice is invalid")
        comparator = value.get("comparator")
        chosen_probability = value.get("chosen_probability")
        if choice is not None:
            chosen = choice["action_id"]
            if (
                chosen != "HOLD" and not probability(chosen_probability)
            ) or chosen_probability != forecasts.get(chosen):
                raise ValueError("trace chosen probability does not match committed forecast")
            reference = selection_reference(offers, forecasts, chosen)
            if (
                not isinstance(comparator, dict)
                or set(comparator) != set(reference)
                or not isinstance(comparator.get("expected_payoffs"), dict)
            ):
                raise ValueError("trace decision reference is invalid")
            numeric = [comparator.get("selection_gap"), *comparator["expected_payoffs"].values()]
            if (
                any(
                    isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n)
                    for n in numeric
                )
                or comparator != reference
            ):
                raise ValueError("trace decision reference does not use committed forecasts")
        elif comparator is not None or chosen_probability is not None:
            raise ValueError("trace undecided turn contains a decision reference")
        response = value.get("response")
        if response is not None and (
            not isinstance(response, dict)
            or response.get("decision") not in {"ACCEPT", "REJECT", "HOLD"}
            or not isinstance(response.get("explanation"), str)
        ):
            raise ValueError("trace response is invalid")
        executed = value.get("executed")
        if executed is not None and not isinstance(executed, bool):
            raise ValueError("trace execution is invalid")
        if complete:
            if choice is None or response is None or not isinstance(executed, bool):
                raise ValueError("trace completed turn is incomplete")
            states(value.get("after"))
            expected = deepcopy(value["before"])
            chosen = choice["action_id"]
            if executed:
                if chosen == "HOLD" or response["decision"] != "ACCEPT":
                    raise ValueError("trace execution contradicts response")
                terms = offers[chosen]
                partner, r = terms["partner"], terms["resource"]
                buyer, seller = (
                    (actor, partner) if terms["direction"] == "BUY" else (partner, actor)
                )
                expected[buyer]["credits"] -= terms["payment"]
                expected[seller]["credits"] += terms["payment"]
                expected[buyer]["reserves"][r] += terms["quantity"]
                expected[seller]["reserves"][r] -= terms["quantity"]
                if (
                    expected[buyer]["credits"] < 0
                    or expected[seller]["reserves"][r] < expected[seller]["needs"][r]
                ):
                    raise ValueError("trace infeasible settlement")
            elif (chosen == "HOLD") != (response["decision"] == "HOLD") or response[
                "decision"
            ] == "ACCEPT":
                raise ValueError("trace nonexecution contradicts response")
            if expected != value["after"]:
                raise ValueError("trace atomic settlement state is invalid")

    for entry in snapshot["turns"]:
        turn(entry, complete=True)
    histories = snapshot.get("histories")
    if not isinstance(histories, dict) or set(histories) != set(profiles):
        raise ValueError("trace histories are invalid")
    for actor, entries in histories.items():
        if not isinstance(entries, list) or len(entries) > config.max_history:
            raise ValueError("trace histories are invalid")
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("role") not in {"initiator", "recipient"}:
                raise ValueError("trace history is invalid")
            if (
                entry.get("partner") not in profiles
                or entry["partner"] == actor
                or entry.get("resource") not in RESOURCES
            ):
                raise ValueError("trace history participant/resource is invalid")
            if entry.get("forecast") is not None and not probability(entry["forecast"]):
                raise ValueError("trace history forecast is invalid")
            if entry["role"] == "recipient" and (
                entry.get("forecast") is not None or "forecasts" in entry
            ):
                raise ValueError("trace recipient history contains private forecasts")
            initiator = actor if entry["role"] == "initiator" else entry["partner"]
            source = next(
                (
                    t
                    for t in snapshot["turns"]
                    if (
                        t["round"] == entry.get("round")
                        and t["actor"] == initiator
                        and t["choice"]["action_id"] == entry.get("action_id")
                    )
                ),
                None,
            )
            if source is None or entry["action_id"] == "HOLD":
                raise ValueError("trace history has no observed interaction")
            terms = source["offers"][entry["action_id"]]
            if (
                any(
                    entry.get(k) != terms[k]
                    for k in (
                        "resource",
                        "direction",
                        "quantity",
                        "unit_price",
                        "payment",
                    )
                )
                or entry.get("executed") != source["executed"]
            ):
                raise ValueError("trace history terms do not match interaction")
            if (
                entry.get("balance_before") != source["before"][actor]
                or entry.get("balance_after") != source["after"][actor]
            ):
                raise ValueError("trace history balance contains unobserved data")
            if entry["role"] == "initiator" and (
                entry.get("forecast") != source["chosen_probability"]
                or entry.get("forecasts") != source["forecasts"]
                or entry.get("decision") != source["choice"]
            ):
                raise ValueError("trace history forecasts do not match initiator")
            if entry["role"] == "recipient" and entry.get("response") != source["response"]:
                raise ValueError("trace history response does not match recipient")
        observed = [
            (t["round"], t["actor"], t["choice"]["action_id"])
            for t in snapshot["turns"]
            if t["choice"]["action_id"] != "HOLD"
            and (t["actor"] == actor or t["offers"][t["choice"]["action_id"]]["partner"] == actor)
        ][-config.max_history :]
        retained = [
            (e["round"], actor if e["role"] == "initiator" else e["partner"], e["action_id"])
            for e in entries
        ]
        if observed != retained:
            raise ValueError("trace history is not the last observed interactions")
    for index, record in enumerate(snapshot["rounds"], 1):
        if (
            not isinstance(record, dict)
            or record.get("round") != index
            or not isinstance(record.get("countries"), dict)
            or set(record["countries"]) != set(profiles)
        ):
            raise ValueError("trace completed round is invalid")
        for code, outcome in record["countries"].items():
            if not isinstance(outcome, dict) or any(
                not _resource_map(outcome.get(k))
                for k in (
                    "opening_reserves",
                    "closing_reserves",
                    "produced",
                    "consumed",
                    "needs",
                    "shortfall",
                )
            ):
                raise ValueError("trace round outcome is invalid")
            if (
                outcome["needs"] != dict(profiles[code].needs)
                or outcome["produced"] != dict(profiles[code].production)
                or any(
                    outcome["consumed"][r] + outcome["shortfall"][r] != outcome["needs"][r]
                    for r in RESOURCES
                )
            ):
                raise ValueError("trace round outcome does not match needs")
    if len(snapshot["rounds"]) != number - 1 or (snapshot["status"] == "complete") != (
        number == config.rounds + 1
    ):
        raise ValueError("trace round progress is inconsistent")
    pending = snapshot.get("pending")
    if pending is not None:
        if (
            not isinstance(pending, dict)
            or not isinstance(pending.get("round_started"), bool)
            or not _integer(pending.get("turn_index"))
        ):
            raise ValueError("trace pending progress is invalid")
        order = snapshot.get("turn_order")
        if (
            not isinstance(order, list)
            or len(order) != len(profiles)
            or set(order) != set(profiles)
            or pending["turn_index"] > len(order)
        ):
            raise ValueError("trace pending turn order is invalid")
        opening = pending.get("round_opening")
        if (
            not isinstance(opening, dict)
            or set(opening) != set(profiles)
            or not all(_resource_map(v) for v in opening.values())
        ):
            raise ValueError("trace pending production accounting is invalid")
        current = pending.get("current_turn")
        if current is not None:
            turn(current, complete=False)
            if (
                pending["turn_index"] >= len(order)
                or current["actor"] != order[pending["turn_index"]]
            ):
                raise ValueError("trace pending actor is invalid")
        completed_here = [t for t in snapshot["turns"] if t["round"] == number]
        if len(completed_here) != pending["turn_index"]:
            raise ValueError("trace pending progress would duplicate turns")
    elif snapshot["status"] == "error":
        raise ValueError("trace error is missing pending progress")
    world: dict[str, dict[str, Any]] = {
        code: {
            "name": p.name,
            "credits": p.initial_credits,
            "reserves": dict(p.initial_reserves),
            "production": dict(p.production),
            "needs": dict(p.needs),
        }
        for code, p in profiles.items()
    }
    for record in snapshot["rounds"]:
        opening = {code: dict(s["reserves"]) for code, s in world.items()}
        for state in world.values():
            for r in RESOURCES:
                state["reserves"][r] += state["production"][r]
        round_turns = [t for t in snapshot["turns"] if t["round"] == record["round"]]
        if len(round_turns) != len(profiles) or {t["actor"] for t in round_turns} != set(profiles):
            raise ValueError("trace completed round is missing country turns")
        for t in round_turns:
            if t["before"] != world:
                raise ValueError("trace consecutive trade state is inconsistent")
            world = deepcopy(t["after"])
        for code, state in world.items():
            outcome = record["countries"][code]
            consumed = {r: min(state["reserves"][r], state["needs"][r]) for r in RESOURCES}
            if (
                outcome["opening_reserves"] != opening[code]
                or outcome["consumed"] != consumed
                or outcome.get("credits") != state["credits"]
            ):
                raise ValueError("trace resource accounting is inconsistent")
            for r in RESOURCES:
                state["reserves"][r] -= consumed[r]
            if outcome["closing_reserves"] != state["reserves"]:
                raise ValueError("trace resource closing flow is inconsistent")
    remaining = [t for t in snapshot["turns"] if t["round"] == number]
    if pending:
        if pending["round_opening"] != {code: s["reserves"] for code, s in world.items()}:
            raise ValueError("trace pending opening stock is inconsistent")
        for state in world.values():
            for r in RESOURCES:
                state["reserves"][r] += state["production"][r]
        for t in remaining:
            if t["before"] != world:
                raise ValueError("trace pending trade state is inconsistent")
            world = deepcopy(t["after"])
        current = pending.get("current_turn")
        if current:
            if current["before"] != world:
                raise ValueError("trace pending observation state is inconsistent")
            if current.get("executed"):
                terms = current["offers"][current["choice"]["action_id"]]
                actor, partner = current["actor"], terms["partner"]
                buyer, seller = (
                    (actor, partner) if terms["direction"] == "BUY" else (partner, actor)
                )
                r = terms["resource"]
                world[buyer]["credits"] -= terms["payment"]
                world[seller]["credits"] += terms["payment"]
                world[buyer]["reserves"][r] += terms["quantity"]
                world[seller]["reserves"][r] -= terms["quantity"]
    elif remaining:
        raise ValueError("trace incomplete turns lack pending progress")
    if world != snapshot["countries"]:
        raise ValueError("trace current stock does not match recorded flows")
    from .m1_inputs import validate_stored_requests

    validate_stored_requests(snapshot, config)
    if any(
        not isinstance(e, dict) or not isinstance(e.get("type"), str) for e in snapshot["events"]
    ):
        raise ValueError("trace event is invalid")
    return snapshot
