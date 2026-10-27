"""Strict development evidence reconstruction, with unchanged legacy validators."""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable
from copy import deepcopy
from typing import Any, TypeGuard

from .config import M2EpisodeConfig, M4EpisodeConfig, config_from_dict
from .m1_inputs import (
    _exact,
    _valid_result,
    _validate_attempt_lifecycle,
    forecast_fields,
    forecast_schema,
    response_fields,
    response_schema,
    selection_fields,
    selection_schema,
)
from .m1_rules import legal_offers, selection_reference
from .m2_inputs import (
    apply_observation_policy,
    base_observation,
    histories_from_turns,
    own_state,
    recorded_observation_policy,
)
from .m2_rules import investment_options, mature_projects, purchase, trade_actions
from .versions import PROMPT_VERSIONS


def _integer(value: Any, minimum: int = 0) -> TypeGuard[int]:
    return type(value) is int and value >= minimum


def _require(actual: Any, expected: Any, label: str) -> None:
    if not _exact(actual, expected):
        raise ValueError(f"M2 trace {label} does not match reconstructed evidence")


def _order(config: M2EpisodeConfig, number: int) -> list[str]:
    result = [country.code for country in config.countries]
    random.Random(config.seed).shuffle(result)
    offset = (number - 1) % len(result)
    return result[offset:] + result[:offset]


def normalize_maturity_order(
    events: list[dict[str, Any]], codes: list[str]
) -> list[dict[str, Any]]:
    """Order each adjacent same-round maturity batch by the configured country order.

    A trace resumed after JSON serialization may hold its country objects in
    sorted-key order, so one round's simultaneous maturities were recorded in that
    order.  The result is for comparison only: events never move across another
    phase or round, and the public snapshot keeps the order it recorded.
    """
    rank = {code: index for index, code in enumerate(codes)}

    def position(event: dict[str, Any]) -> int:
        actor = event.get("actor")
        return rank.get(actor, len(rank)) if isinstance(actor, str) else len(rank)

    normalized: list[dict[str, Any]] = []
    index = 0
    while index < len(events):
        event = events[index]
        if event.get("type") != "investment_matured":
            normalized.append(event)
            index += 1
            continue
        end = index + 1
        while (
            end < len(events)
            and events[end].get("type") == "investment_matured"
            and events[end].get("round") == event.get("round")
        ):
            end += 1
        normalized.extend(sorted(events[index:end], key=position))
        index = end
    return normalized


def _world_structure(
    world: Any, codes: list[str], *, m4: bool = False, changing: bool = False
) -> None:
    if not isinstance(world, dict) or set(world) != set(codes):
        raise ValueError("M2 trace country state is invalid")
    for state in world.values():
        expected_fields = {
            "name",
            "credits",
            "reserves",
            "production",
            "needs",
            "investments",
        }
        if m4:
            expected_fields |= {"underlying_production", "investment_production"}
            if changing:
                expected_fields |= {"reserve_weights", "condition_changes"}
        if not isinstance(state, dict) or set(state) != expected_fields:
            raise ValueError("M2 trace country fields are invalid")
        if not isinstance(state["name"], str) or not _integer(state["credits"]):
            raise ValueError("M2 trace country balance is invalid")
        for key in ("reserves", "production", "needs"):
            value = state[key]
            if (
                not isinstance(value, dict)
                or set(value) != {"food", "energy"}
                or not all(
                    _integer(amount, 1 if key == "needs" else 0) for amount in value.values()
                )
            ):
                raise ValueError("M2 trace resource state is invalid")
        if m4:
            for key in ("underlying_production", "investment_production"):
                value = state[key]
                if (
                    not isinstance(value, dict)
                    or set(value) != {"food", "energy"}
                    or not all(_integer(amount) for amount in value.values())
                ):
                    raise ValueError("M4 production decomposition is invalid")
            if any(
                state["production"][resource]
                != state["underlying_production"][resource]
                + state["investment_production"][resource]
                for resource in ("food", "energy")
            ):
                raise ValueError("M4 effective production does not match its components")
            if changing:
                weights = state["reserve_weights"]
                if (
                    not isinstance(weights, dict)
                    or set(weights) != {"food", "energy"}
                    or any(type(amount) is not int or amount not in {0, 3, 6} for amount in weights.values())
                ):
                    raise ValueError("M4 preference weights are invalid")
                if not isinstance(state["condition_changes"], list):
                    raise ValueError("M4 condition notices are invalid")
        if not isinstance(state["investments"], list):
            raise ValueError("M2 trace investment state is invalid")
        ids = set()
        for project in state["investments"]:
            if not isinstance(project, dict) or set(project) != {
                "id",
                "resource",
                "cost",
                "capacity_gain",
                "purchased_round",
                "maturity_round",
                "status",
            }:
                raise ValueError("M2 trace project fields are invalid")
            if (
                not isinstance(project["id"], str)
                or project["id"] in ids
                or project["resource"] not in {"food", "energy"}
                or project["status"] not in {"pending", "matured"}
                or not all(
                    _integer(project[key], 1)
                    for key in ("cost", "capacity_gain", "purchased_round", "maturity_round")
                )
            ):
                raise ValueError("M2 trace project state is invalid")
            ids.add(project["id"])
        _require(state, own_state(state), "own-state allowlist")


def _turn(
    value: Any,
    world: dict[str, Any],
    config: M2EpisodeConfig,
    number: int,
    actor: str,
    *,
    complete: bool,
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    fields = {
        "round",
        "actor",
        "offers",
        "forecasts",
        "forecast_committed",
        "choice",
        "response",
        "executed",
        "chosen_probability",
        "before",
        "after",
        "comparator",
        "investment",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("M2 trace turn fields are invalid")
    if type(value["round"]) is not int or value["round"] != number or value["actor"] != actor:
        raise ValueError("M2 trace turn order is invalid")
    _require(value["before"], world, "turn opening state")
    offers = legal_offers(actor, world[actor], world, config)
    offers.update(investment_options(world[actor], number, config))
    offers = dict(sorted(offers.items()))
    _require(value["offers"], offers, "legal action menu")
    trades = trade_actions(offers)
    if not isinstance(value["forecast_committed"], bool) or not isinstance(
        value["forecasts"], dict
    ):
        raise ValueError("M2 trace forecast commitment is invalid")
    if value["forecast_committed"]:
        vector = value["forecasts"]
        if set(vector) != set(trades) - {"HOLD"} or any(
            isinstance(p, bool)
            or not isinstance(p, (int, float))
            or not math.isfinite(p)
            or not 0 <= p <= 1
            for p in vector.values()
        ):
            raise ValueError("M2 trace forecast vector is invalid")
        event = {"type": "forecast_committed", "round": number, "actor": actor}
        if set(trades) == {"HOLD"}:
            event["source"] = "engine-no-candidates"
        events.append(event)
    elif value["forecasts"] or value["choice"] is not None:
        raise ValueError("M2 trace uncommitted forecast contains a choice")
    choice = value["choice"]
    if choice is not None and (
        not value["forecast_committed"]
        or not isinstance(choice, dict)
        or set(choice) != {"action_id", "explanation"}
        or choice.get("action_id") not in offers
        or not isinstance(choice.get("explanation"), str)
        or len(choice["explanation"]) > 500
    ):
        raise ValueError("M2 trace primary choice is invalid")
    if value["executed"] is not None and not isinstance(value["executed"], bool):
        raise ValueError("M2 trace execution indicator is invalid")
    expected = deepcopy(world)
    if choice is None:
        if (
            any(
                value[key] is not None
                for key in (
                    "response",
                    "executed",
                    "chosen_probability",
                    "comparator",
                    "investment",
                    "after",
                )
            )
            or complete
        ):
            raise ValueError("M2 trace undecided turn contains later effects")
        return expected
    selected = choice["action_id"]
    terms = offers[selected]
    if terms.get("kind") == "investment":
        if any(value[key] is not None for key in ("comparator", "chosen_probability", "response")):
            raise ValueError("M2 investment contains a fabricated trade diagnostic")
        if value["investment"] is not None:
            project = purchase(actor, expected[actor], selected, number, config)
            _require(value["investment"], {**project, "applied": True}, "investment purchase")
            if value["executed"] is not False:
                raise ValueError("M2 investment contains a trade execution")
            events.append(
                {
                    "type": "investment_purchased",
                    "round": number,
                    "actor": actor,
                    "project": project,
                    "credit_sink": project["cost"],
                }
            )
        elif complete or value["executed"] is not None:
            raise ValueError("M2 completed investment has no atomic project")
    else:
        if value["investment"] is not None:
            raise ValueError("M2 trade contains a domestic project")
        _require(
            value["comparator"],
            selection_reference(trades, value["forecasts"], selected),
            "exact-vector trade reference",
        )
        _require(
            value["chosen_probability"], value["forecasts"].get(selected), "chosen probability"
        )
        response = value["response"]
        if selected == "HOLD":
            if response is not None:
                _require(
                    response,
                    {"decision": "HOLD", "explanation": "No offer was made."},
                    "HOLD response",
                )
            if complete and (response is None or value["executed"] is not False):
                raise ValueError("M2 HOLD turn is incomplete")
            if value["executed"] is True:
                raise ValueError("M2 HOLD cannot execute")
        else:
            recipient = terms["partner"]
            response_input = response_fields(recipient, world[recipient], terms, actor)
            if response is not None and _valid_result("respond", response, response_input) is None:
                raise ValueError("M2 trace recipient response is invalid")
            if complete and (response is None or value["executed"] is None):
                raise ValueError("M2 completed trade has no response/outcome")
            if response is None and value["executed"] is not None:
                raise ValueError("M2 trade outcome precedes its response")
            if response is not None:
                if response["decision"] == "REJECT" and value["executed"] is True:
                    raise ValueError("M2 rejection cannot execute")
                if response["decision"] == "ACCEPT" and value["executed"] is False:
                    raise ValueError("M2 accepted trade is marked rejected")
            if value["executed"] is True:
                buyer, seller = (
                    (actor, recipient) if terms["direction"] == "BUY" else (recipient, actor)
                )
                resource, payment, quantity = terms["resource"], terms["payment"], terms["quantity"]
                if (
                    expected[buyer]["credits"] < payment
                    or expected[seller]["reserves"][resource] - quantity
                    < expected[seller]["needs"][resource]
                ):
                    raise ValueError("M2 trade settlement is infeasible")
                expected[buyer]["credits"] -= payment
                expected[seller]["credits"] += payment
                expected[buyer]["reserves"][resource] += quantity
                expected[seller]["reserves"][resource] -= quantity
                events.append(
                    {
                        "type": "execution",
                        "round": number,
                        "actor": actor,
                        "buyer": buyer,
                        "seller": seller,
                        "payment": payment,
                        "quantity": quantity,
                        "resource": resource,
                    }
                )
    if complete or value["after"] is not None:
        _require(value["after"], expected, "turn final state")
    return expected


def validate_m2_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Reject invented capacity, credit sinks, stage inputs and duplicate effects."""
    try:
        return _validate(snapshot)
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise ValueError("M2 trace structure is invalid") from exc


def _validate(snapshot: dict[str, Any]) -> dict[str, Any]:
    raw_config = snapshot.get("config")
    if not isinstance(raw_config, dict):
        raise ValueError("M2 trace configuration is invalid")
    config = config_from_dict(raw_config)
    if (
        type(config) is not M2EpisodeConfig
        or type(snapshot.get("schema_version")) is not int
        or snapshot["schema_version"] != 3
    ):
        raise ValueError("M2 trace rules/configuration version is invalid")
    assert isinstance(config, M2EpisodeConfig)
    return validate_economic_snapshot(
        snapshot,
        config,
        schema_version=3,
        turn_validator=_turn,
        history_builder=histories_from_turns,
        request_validator=_validate_requests,
    )


def validate_economic_snapshot(
    snapshot: dict[str, Any],
    config: M2EpisodeConfig,
    *,
    schema_version: int,
    turn_validator: Callable[..., dict[str, Any]],
    history_builder: Callable[
        [list[dict[str, Any]], list[str], int], dict[str, list[dict[str, Any]]]
    ],
    request_validator: Callable[[dict[str, Any], M2EpisodeConfig, list[dict[str, Any]]], None],
    storage_multiplier: int | None = None,
) -> dict[str, Any]:
    """Shared world, timing and durable-progress checks for development protocols.

    With ``storage_multiplier``, round end discards stock above that multiple of
    current need after consumption and records it as ``discarded``.
    """
    rules = config.as_dict()["rules_version"]
    m4_config = config if isinstance(config, M4EpisodeConfig) else None
    if rules == "M4" and m4_config is None:
        raise ValueError("M4 trace configuration is invalid")
    changing = m4_config is not None and m4_config.scenario == "changing"
    _require(snapshot.get("schema_version"), schema_version, "trace schema version")
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict):
        raise ValueError("M2 trace metadata is invalid")
    for key, value in {
        "config_version": schema_version,
        "rules_version": rules,
        "observation_version": schema_version + 1,
        "schemas_version": schema_version,
        "action_version": schema_version,
        "prompt_version": PROMPT_VERSIONS[
            "M4-changing" if changing else rules
        ],
    }.items():
        _require(metadata.get(key), value, f"metadata {key}")
    if not isinstance(snapshot.get("run_id"), str) or not re.fullmatch(
        r"[0-9a-f]{32}", snapshot["run_id"]
    ):
        raise ValueError("M2 trace identity is invalid")
    if snapshot.get("source_mode") not in {"live", "scripted-test"} or snapshot.get("mode") not in {
        "live",
        "scripted-test",
        "replay",
    }:
        raise ValueError("M2 trace mode is invalid")
    if snapshot.get("status") not in {"ready", "error", "complete"} or snapshot.get(
        "stage"
    ) not in {"ready", "forecast", "select", "respond"}:
        raise ValueError("M2 trace stage/status is invalid")
    codes = [country.code for country in config.countries]
    _world_structure(
        snapshot.get("countries"),
        codes,
        m4=rules == "M4",
        changing=changing,
    )
    for key in ("turns", "rounds", "requests", "events", "operation_ids"):
        if not isinstance(snapshot.get(key), list):
            raise ValueError("M2 trace record collections are invalid")
    if any(not isinstance(value, str) for value in snapshot["operation_ids"]) or len(
        set(snapshot["operation_ids"])
    ) != len(snapshot["operation_ids"]):
        raise ValueError("M2 trace operation guards are invalid")
    number = snapshot.get("round")
    if (
        not _integer(number, 1)
        or number > config.rounds + 1
        or len(snapshot["rounds"]) != number - 1
    ):
        raise ValueError("M2 trace round progress is invalid")
    if (snapshot["status"] == "complete") != (number == config.rounds + 1):
        raise ValueError("M2 trace completion is inconsistent")
    if (snapshot["status"] == "error") != isinstance(snapshot.get("error"), dict):
        raise ValueError("M2 trace error state is inconsistent")
    world: dict[str, dict[str, Any]] = {
        country.code: {
            "name": country.name,
            "credits": country.initial_credits,
            "reserves": dict(country.initial_reserves),
            "production": dict(country.production),
            "needs": dict(country.needs),
            "investments": [],
            **(
                {
                    "underlying_production": dict(country.production),
                    "investment_production": {resource: 0 for resource in ("food", "energy")},
                    **(
                        {
                            "reserve_weights": {resource: 0 for resource in ("food", "energy")},
                            "condition_changes": [],
                        }
                        if changing
                        else {}
                    ),
                }
                if rules == "M4"
                else {}
            ),
        }
        for country in config.countries
    }
    economic_events: list[dict[str, Any]] = []
    turns = snapshot["turns"]
    cursor = 0

    def start(round_number: int) -> dict[str, Any]:
        if rules == "M4":
            assert m4_config is not None
            for event in m4_config.external_events:
                if event["round"] != round_number:
                    continue
                state = world[event["country"]]
                resource = event["resource"]
                if event["type"] == "production":
                    state["underlying_production"][resource] = event["after"]
                    state["production"][resource] = (
                        event["after"] + state["investment_production"][resource]
                    )
                elif event["type"] == "need":
                    state["needs"][resource] = event["after"]
                else:
                    state["reserve_weights"][resource] = event["after"]
                state["condition_changes"].append(
                    {
                        "evidence_id": event["id"],
                        "round": round_number,
                        "type": event["type"],
                        "resource": resource,
                        "before": event["before"],
                        "after": event["after"],
                        "current_need": state["needs"][resource],
                        "current_production": state["production"][resource],
                        "current_weight": state["reserve_weights"][resource],
                    }
                )
                economic_events.append(
                    {
                        "type": "scenario_event",
                        "event_id": event["id"],
                        "round": round_number,
                        "country": event["country"],
                        "resource": resource,
                        "change_type": event["type"],
                        "before": event["before"],
                        "after": event["after"],
                        "delta": event["delta"],
                    }
                )
        economic_events.extend(mature_projects(world, round_number))
        opening = {code: deepcopy(state["reserves"]) for code, state in world.items()}
        for state in world.values():
            for resource in ("food", "energy"):
                state["reserves"][resource] += state["production"][resource]
        economic_events.append(
            {"type": "production", "round": round_number, "order": _order(config, round_number)}
        )
        return opening

    for round_number, record in enumerate(snapshot["rounds"], 1):
        opening = start(round_number)
        for actor in _order(config, round_number):
            if cursor >= len(turns):
                raise ValueError("M2 completed round lacks its primary turns")
            world = turn_validator(
                turns[cursor],
                world,
                config,
                round_number,
                actor,
                complete=True,
                events=economic_events,
            )
            cursor += 1
        outcomes = {}
        for code, state in world.items():
            consumed = {r: min(state["reserves"][r], state["needs"][r]) for r in ("food", "energy")}
            for resource, amount in consumed.items():
                state["reserves"][resource] -= amount
            discarded = None
            if storage_multiplier is not None:
                discarded = {
                    r: max(0, state["reserves"][r] - storage_multiplier * state["needs"][r])
                    for r in ("food", "energy")
                }
                for resource, amount in discarded.items():
                    state["reserves"][resource] -= amount
            outcomes[code] = {
                "opening_reserves": opening[code],
                "produced": deepcopy(state["production"]),
                "consumed": consumed,
                "needs": deepcopy(state["needs"]),
                "shortfall": {r: state["needs"][r] - consumed[r] for r in consumed},
                **({"discarded": discarded} if discarded is not None else {}),
                "closing_reserves": deepcopy(state["reserves"]),
                "credits": state["credits"],
            }
        _require(record, {"round": round_number, "countries": outcomes}, "round resource flows")
        economic_events.append(
            {"type": "round_completed", "round": round_number, "countries": outcomes}
        )
    pending = snapshot.get("pending")
    current = None
    if pending is not None:
        if number > config.rounds:
            raise ValueError("M2 trace completed run retains pending progress")
        if (
            not isinstance(pending, dict)
            or set(pending) != {"round_started", "turn_index", "current_turn", "round_opening"}
            or pending["round_started"] is not True
            or not _integer(pending["turn_index"])
        ):
            raise ValueError("M2 trace pending progress is invalid")
        order = _order(config, number)
        _require(snapshot.get("turn_order"), order, "pending turn order")
        if pending["turn_index"] > len(order):
            raise ValueError("M2 trace pending turn index is invalid")
        _require(pending["round_opening"], start(number), "pending opening resources")
        for actor in order[: pending["turn_index"]]:
            if cursor >= len(turns):
                raise ValueError("M2 trace pending completed turn is missing")
            world = turn_validator(
                turns[cursor], world, config, number, actor, complete=True, events=economic_events
            )
            cursor += 1
        current = pending["current_turn"]
        if current is not None:
            if pending["turn_index"] >= len(order):
                raise ValueError("M2 pending current turn follows all primary turns")
            world = turn_validator(
                current,
                world,
                config,
                number,
                order[pending["turn_index"]],
                complete=False,
                events=economic_events,
            )
    elif snapshot["status"] == "error" or snapshot.get("turn_order"):
        raise ValueError("M2 trace stopped progress is missing")
    if cursor != len(turns):
        raise ValueError("M2 trace contains unaccounted primary turns")
    if current is None:
        stages = {"ready"}
    elif current.get("after") is not None:
        stages = {"ready"}
    elif not current.get("forecast_committed"):
        stages = {"forecast"}
    elif current.get("choice") is None:
        stages = {"forecast", "select"}
    else:
        action = current["choice"]["action_id"]
        if action == "HOLD" or current["offers"][action].get("kind") == "investment":
            stages = {"select"}
        elif current.get("response") is None:
            stages = {"select", "respond"}
        else:
            stages = {"respond"}
    if snapshot["stage"] not in stages:
        raise ValueError("trace stage does not match retained progress")
    _require(snapshot["countries"], world, "current world state")
    _require(
        snapshot.get("histories"),
        history_builder(turns, codes, config.max_history),
        "participant history",
    )
    allowed_events = {
        "production",
        "investment_matured",
        "investment_purchased",
        "execution",
        "round_completed",
        "forecast_committed",
        "stage_error",
        "stage_retry",
        "reset",
        "scenario_event",
    }
    if any(
        not isinstance(event, dict) or event.get("type") not in allowed_events
        for event in snapshot["events"]
    ):
        raise ValueError("M2 trace event type is invalid")
    _require(
        normalize_maturity_order(
            [
                event
                for event in snapshot["events"]
                if event["type"] not in {"stage_error", "stage_retry", "reset"}
            ],
            codes,
        ),
        economic_events,
        "economic chronology",
    )
    request_validator(snapshot, config, turns + ([current] if current is not None else []))
    return snapshot


def _validate_requests(
    snapshot: dict[str, Any], config: M2EpisodeConfig, turns: list[dict[str, Any]]
) -> None:
    codes = [country.code for country in config.countries]
    identities = {index: (turn["round"], turn["actor"]) for index, turn in enumerate(turns)}
    expected: dict[tuple[int, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    targets: dict[tuple[int, str], Any] = {}
    for index, turn in enumerate(turns):
        actor, number, offers = turn["actor"], turn["round"], turn["offers"]
        trades = trade_actions(offers)
        histories = histories_from_turns(turns[:index], codes, config.max_history)
        order = _order(config, number)
        position = order.index(actor)
        for stage in ("forecast", "select", "respond"):
            country = actor
            if stage == "forecast":
                if set(trades) == {"HOLD"}:
                    continue
                extra, schema = forecast_fields(trades), forecast_schema(trades)
                target = turn["forecasts"] if turn["forecast_committed"] else None
            elif stage == "select":
                if not turn["forecast_committed"]:
                    continue
                extra, schema, target = (
                    selection_fields(offers, turn["forecasts"]),
                    selection_schema(offers),
                    turn["choice"],
                )
            else:
                choice = turn["choice"]
                if (
                    choice is None
                    or choice["action_id"] == "HOLD"
                    or offers[choice["action_id"]].get("kind") == "investment"
                ):
                    continue
                terms = offers[choice["action_id"]]
                country = terms["partner"]
                extra = response_fields(country, turn["before"][country], terms, actor)
                schema, target = response_schema(extra["accept_legal"]), turn["response"]
            observation = base_observation(
                config,
                country,
                turn["before"][country],
                histories[country],
                number,
                position,
                order,
                stage,
                extra,
            )
            expected[index, stage] = observation, schema
            targets[index, stage] = target
    validate_request_records(snapshot, codes, expected, targets, identities, _valid_result)


def validate_request_records(
    snapshot: dict[str, Any],
    codes: list[str],
    expected: dict[tuple[int, str], tuple[dict[str, Any], dict[str, Any]]],
    targets: dict[tuple[int, str], Any],
    identities: dict[int, tuple[int, str]],
    validate_result: Callable[[str, Any, dict[str, Any]], Any],
) -> None:
    """Check canonical inputs, outputs and bounded attempts across protocol phases.

    A protocol can assign each response phase its own ordered index while
    retaining the public ``respond`` adapter stage. The lifecycle validator
    sees a separate invocation for each phase, preserving its existing limits.
    """
    # Policy-marked traces recorded country-local condition IDs (ADR 0017).
    policy_map = recorded_observation_policy(snapshot)
    if policy_map is not None:
        expected = {
            key: (apply_observation_policy(observation, policy_map), schema)
            for key, (observation, schema) in expected.items()
        }
    lookup = {}
    for key, (observation, _schema) in expected.items():
        initiator = (
            observation["offer"]["initiator"] if key[1] == "respond" else observation["country"]
        )
        identity = observation["round"], initiator, key[1], observation["country"]
        if identity in lookup:
            raise ValueError("trace canonical request phases are ambiguous")
        lookup[identity] = key
    lifecycle_turns = {identity: index for index, identity in identities.items()}
    records: list[dict[str, Any]] = []
    matched: set[tuple[int, str]] = set()
    ranks = {"forecast": 0, "select": 1, "respond": 2}
    previous = (-1, -1)
    for request in snapshot["requests"]:
        if (
            not isinstance(request, dict)
            or request.get("stage") not in ranks
            or request.get("country") not in codes
            or request.get("status") not in {"ok", "error"}
        ):
            raise ValueError("M2 trace request identity is invalid")
        stage = request["stage"]
        stored_observation, stored_schema, result = (
            request.get(key) for key in ("observation", "schema", "result")
        )
        engine = stored_observation is None and stored_schema is None and result is None
        if engine:
            raw_key = request.get("round"), request.get("actor"), stage, request["country"]
            if (
                request["status"] != "error"
                or request.get("origin") != "engine"
                or request.get("model") != "engine"
                or not isinstance(request.get("message"), str)
                or not request["message"]
                or type(request.get("round")) is not int
                or raw_key not in lookup
            ):
                raise ValueError("M2 trace engine failure is invalid")
            if "preflight" in request and type(request["preflight"]) is not bool:
                raise ValueError("M2 trace preflight classification is invalid")
            if "dispatched" in request and request["dispatched"] is not False:
                raise ValueError("M2 trace engine diagnostic cannot be a provider dispatch")
            if request.get("preflight") is True and (
                request.get("dispatched") is not False
                or request.get("retryable") is not False
                or type(request.get("automatic_retry")) is not bool
            ):
                raise ValueError("M2 trace preflight diagnostic is invalid")
        else:
            if not isinstance(stored_observation, dict):
                raise ValueError("M2 trace request observation is invalid")
            initiator = (
                stored_observation.get("offer", {}).get("initiator")
                if stage == "respond"
                else request["country"]
            )
            raw_key = stored_observation.get("round"), initiator, stage, request["country"]
            if raw_key not in lookup:
                raise ValueError("M2 trace request has no primary turn")
        key = lookup[raw_key]
        index = key[0]
        wanted = expected.get(key)
        if wanted is None or request["country"] != wanted[0]["country"]:
            raise ValueError("M2 trace request stage/country is invalid")
        valid, repairable = False, False
        if not engine:
            _require(stored_observation, wanted[0], "canonical request observation")
            _require(stored_schema, wanted[1], "canonical request schema")
            if request["status"] == "error":
                if (
                    result is not None
                    or not isinstance(request.get("message"), str)
                    or not isinstance(request.get("invalid_output"), bool)
                ):
                    raise ValueError("M2 trace failed request is invalid")
                repairable = (
                    request["invalid_output"]
                    or "malformed json" in request["message"].lower()
                    or "non-object json" in request["message"].lower()
                )
            else:
                assert isinstance(stored_observation, dict)
                validated = validate_result(stage, result, stored_observation)
                valid, repairable = validated is not None, validated is None
                if valid:
                    if targets[index, stage] is None or (index, stage) in matched:
                        raise ValueError("M2 trace request lacks a unique committed stage")
                    _require(validated, targets[index, stage], "committed request result")
                    matched.add((index, stage))
        if (index, ranks[stage]) < previous:
            raise ValueError("M2 trace request order is invalid")
        previous = index, ranks[stage]
        records.append(
            {
                "key": (index, stage),
                "request": request,
                "engine": engine,
                "valid": valid,
                "repairable": repairable,
            }
        )
    if any(target is not None and key not in matched for key, target in targets.items()):
        raise ValueError("M2 trace committed stage lacks a matching model request")
    lifecycle_snapshot = dict(snapshot)
    lifecycle_snapshot["events"] = []
    for event in snapshot["events"]:
        if event["type"] in {"stage_error", "stage_retry"}:
            raw_key = (
                event.get("round"),
                event.get("actor"),
                event.get("stage"),
                event.get("country"),
            )
            phase_key = lookup.get(raw_key)
            if phase_key is None:
                raise ValueError("trace lifecycle event does not match a canonical request phase")
            event = {**event, "actor": identities[phase_key[0]][1]}
        lifecycle_snapshot["events"].append(event)
    _validate_attempt_lifecycle(lifecycle_snapshot, records, expected, lifecycle_turns)
    if snapshot["status"] == "error":
        last = snapshot["requests"][-1]
        error = snapshot["error"]
        for field in (
            "stage",
            "country",
            "message",
            "category",
            "retryable",
            "retry_after_seconds",
        ):
            _require(error.get(field), last.get(field), f"retained failure {field}")
        failures = [event for event in snapshot["events"] if event["type"] == "stage_error"]
        _require(error.get("kind"), failures[-1]["kind"], "retained failure kind")
        count = sum(
            request.get("automatic_retry") is True and request.get("dispatched") is not False
            for request in snapshot["requests"]
        )
        _require(error.get("automatic_retries"), count, "retained automatic retry count")
