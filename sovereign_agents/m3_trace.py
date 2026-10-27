"""Canonical M3 phases layered on the shared domestic-economy validator."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .config import M2EpisodeConfig, M3EpisodeConfig, M4EpisodeConfig, config_from_dict
from .m1_inputs import (
    _valid_result,
    forecast_fields,
    forecast_schema,
    selection_fields,
)
from .m1_rules import selection_reference
from .m2_rules import trade_actions
from .m2_trace import _order, _require, validate_economic_snapshot, validate_request_records
from .m2_trace import _turn as validate_development_turn
from .m3_inputs import (
    base_observation,
    histories_from_turns,
    public_terms,
    response_observation,
    response_schema,
    selection_schema,
)
from .m3_rules import conditional_payoff, counter_options, final_accept_legal, project_messages

COMMON_FIELDS = {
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
NEGOTIATION_EMPTY: dict[str, Any] = {
    "counter_offers": {},
    "counter_offer": None,
    "counter_response": None,
    "final_offer": None,
    "original_offer": None,
    "original_executed": None,
    "messages": [],
}


def _validated_result(stage: str, result: Any, observation: dict[str, Any]) -> Any:
    if stage == "forecast":
        return _valid_result(stage, result, observation)
    fields = (
        {"action_id", "message", "explanation"}
        if stage == "select"
        else {"decision", "counter_id", "message", "explanation"}
    )
    if (
        not isinstance(result, dict)
        or set(result) != fields
        or not isinstance(result["message"], str)
        or len(result["message"]) > 280
        or not isinstance(result["explanation"], str)
        or len(result["explanation"]) > 500
    ):
        return None
    if stage == "select":
        action = result["action_id"]
        if not isinstance(action, str) or action not in observation["legal_actions"]:
            return None
        if (
            action == "HOLD" or observation["offers"][action].get("kind") == "investment"
        ) and result["message"]:
            return None
    else:
        decision, counter_id = result["decision"], result["counter_id"]
        if not isinstance(decision, str) or decision not in observation["response_options"]:
            return None
        if decision == "COUNTER":
            if not isinstance(counter_id, str) or counter_id not in observation["counter_offers"]:
                return None
        elif counter_id is not None:
            return None
    return deepcopy(result)


def _original(terms: dict[str, Any], actor: str) -> dict[str, Any]:
    return {
        **deepcopy(terms),
        "buyer": actor if terms["direction"] == "BUY" else terms["partner"],
        "seller": terms["partner"] if terms["direction"] == "BUY" else actor,
    }


def _initial_options(
    state: dict[str, Any], terms: dict[str, Any], counters: dict[str, Any]
) -> list[str]:
    result = ["REJECT"]
    if final_accept_legal(state, terms, terms["partner"]):
        result.append("ACCEPT")
    if counters:
        result.append("COUNTER")
    return result


def _final_options(state: dict[str, Any], terms: dict[str, Any], actor: str) -> list[str]:
    return ["ACCEPT", "REJECT"] if final_accept_legal(state, terms, actor) else ["REJECT"]


def _settle(
    world: dict[str, Any],
    terms: dict[str, Any],
    actor: str,
    number: int,
    events: list[dict[str, Any]],
) -> None:
    buyer, seller, resource = terms["buyer"], terms["seller"], terms["resource"]
    if not final_accept_legal(world[buyer], terms, buyer) or not final_accept_legal(
        world[seller], terms, seller
    ):
        raise ValueError("M3 final settlement is infeasible")
    world[buyer]["credits"] -= terms["payment"]
    world[seller]["credits"] += terms["payment"]
    world[buyer]["reserves"][resource] += terms["quantity"]
    world[seller]["reserves"][resource] -= terms["quantity"]
    events.append(
        {
            "type": "execution",
            "round": number,
            "actor": actor,
            "buyer": buyer,
            "seller": seller,
            "payment": terms["payment"],
            "quantity": terms["quantity"],
            "resource": resource,
        }
    )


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
    assert isinstance(config, M3EpisodeConfig)
    if not isinstance(value, dict) or set(value) != COMMON_FIELDS | set(NEGOTIATION_EMPTY):
        raise ValueError("M3 trace turn fields are invalid")
    shadow = {key: deepcopy(value[key]) for key in COMMON_FIELDS}
    choice = value["choice"]
    if choice is not None:
        if (
            _validated_result(
                "select",
                choice,
                {"legal_actions": list(value["offers"]), "offers": value["offers"]},
            )
            is None
        ):
            raise ValueError("M3 primary choice is invalid")
        shadow["choice"] = {key: choice[key] for key in ("action_id", "explanation")}
    nontrade = (
        choice is None
        or choice["action_id"] == "HOLD"
        or value["offers"][choice["action_id"]].get("kind") == "investment"
    )
    if nontrade:
        for key, expected in NEGOTIATION_EMPTY.items():
            _require(value[key], expected, f"non-trade {key}")
        return validate_development_turn(
            shadow, world, config, number, actor, complete=complete, events=events
        )
    for key in (
        "choice",
        "response",
        "executed",
        "chosen_probability",
        "after",
        "comparator",
        "investment",
    ):
        shadow[key] = None
    expected_world = validate_development_turn(
        shadow, world, config, number, actor, complete=False, events=events
    )
    if not value["forecast_committed"] or value["investment"] is not None:
        raise ValueError("M3 trade does not follow a committed forecast")
    selected = choice["action_id"]
    offer = _original(value["offers"][selected], actor)
    recipient = offer["partner"]
    counters = counter_options(offer, recipient, world[recipient], config)
    _require(value["counter_offers"], counters, "recipient counter menu")
    _require(value["original_offer"], public_terms(offer), "original offer")
    _require(
        value["chosen_probability"], value["forecasts"][selected], "chosen original probability"
    )
    _require(
        value["comparator"],
        selection_reference(trade_actions(value["offers"]), value["forecasts"], selected),
        "original-menu exact-vector reference",
    )
    messages = [project_messages(actor, recipient, "initial_offer", choice["message"])]
    response = value["response"]
    final_terms = None
    if response is None:
        if complete or any(
            value[key] is not None
            for key in (
                "counter_offer",
                "counter_response",
                "final_offer",
                "executed",
                "original_executed",
                "after",
            )
        ):
            raise ValueError("M3 pending original offer contains an unobserved outcome")
    else:
        initial_options = _initial_options(world[recipient], offer, counters)
        if (
            _validated_result(
                "respond",
                response,
                {"response_options": initial_options, "counter_offers": counters},
            )
            is None
        ):
            raise ValueError("M3 initial response is invalid")
        messages.append(project_messages(recipient, actor, "initial_response", response["message"]))
        if response["decision"] == "COUNTER":
            counter = counters[response["counter_id"]]
            _require(value["counter_offer"], counter, "selected counter terms")
            _require(value["original_executed"], False, "original nonexecution after counter")
            final_response = value["counter_response"]
            if final_response is None:
                if complete or any(
                    value[key] is not None for key in ("final_offer", "executed", "after")
                ):
                    raise ValueError("M3 pending counter contains a fabricated final outcome")
            else:
                options = _final_options(world[actor], counter, actor)
                if (
                    _validated_result(
                        "respond",
                        final_response,
                        {"response_options": options, "counter_offers": {}},
                    )
                    is None
                ):
                    raise ValueError("M3 final response is invalid")
                messages.append(
                    project_messages(
                        actor, recipient, "counter_response", final_response["message"]
                    )
                )
                _require(value["final_offer"], counter, "final counter terms")
                final_terms = counter
                outcome = final_response["decision"] == "ACCEPT"
                if value["executed"] is not None:
                    _require(value["executed"], outcome, "final counter outcome")
        else:
            _require(value["counter_offer"], None, "direct counter terms")
            _require(value["counter_response"], None, "direct final response")
            _require(value["final_offer"], offer, "original final terms")
            final_terms = offer
            outcome = response["decision"] == "ACCEPT"
            if value["executed"] is None:
                _require(value["original_executed"], None, "unsettled original outcome")
            else:
                _require(value["executed"], outcome, "direct execution outcome")
                _require(value["original_executed"], outcome, "direct original outcome")
    _require(value["messages"], messages, "participant message chronology")
    if value["executed"] is not None and type(value["executed"]) is not bool:
        raise ValueError("M3 trade execution indicator is invalid")
    if complete and type(value["executed"]) is not bool:
        raise ValueError("M3 completed negotiation lacks a final outcome")
    if value["executed"] is True:
        if final_terms is None:
            raise ValueError("M3 settlement lacks binding final terms")
        _settle(expected_world, final_terms, actor, number, events)
    if complete or value["after"] is not None:
        if type(value["executed"]) is not bool:
            raise ValueError("M3 after-state precedes a resolved trade")
        _require(value["after"], expected_world, "turn final state")
    return expected_world


def validate_m3_snapshot(
    snapshot: dict[str, Any], *, storage_multiplier: int | None = None
) -> dict[str, Any]:
    """Validate an M3 or M4 economic trace.

    ``storage_multiplier`` is set only by the schema 9 projection, whose round
    end discards stock above that multiple of current need (ADR 0033).
    """
    try:
        raw_config = snapshot.get("config")
        if not isinstance(raw_config, dict):
            raise ValueError("M3 trace configuration is invalid")
        config = config_from_dict(raw_config)
        if type(config) not in (M3EpisodeConfig, M4EpisodeConfig):
            raise ValueError("M3 trace configuration version is invalid")
        assert isinstance(config, M3EpisodeConfig)
        schema_version = (
            6
            if isinstance(config, M4EpisodeConfig) and config.scenario == "changing"
            else 5
            if isinstance(config, M4EpisodeConfig)
            else 4
        )
        return validate_economic_snapshot(
            snapshot,
            config,
            schema_version=schema_version,
            turn_validator=_turn,
            history_builder=histories_from_turns,
            request_validator=_validate_requests,
            storage_multiplier=storage_multiplier,
        )
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise ValueError("M3 trace structure is invalid") from exc


def _validate_requests(
    snapshot: dict[str, Any], config: M2EpisodeConfig, turns: list[dict[str, Any]]
) -> None:
    assert isinstance(config, M3EpisodeConfig)
    codes = [country.code for country in config.countries]
    expected: dict[tuple[int, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    targets: dict[tuple[int, str], Any] = {}
    identities: dict[int, tuple[int, str]] = {}
    for index, turn in enumerate(turns):
        actor, number, offers = turn["actor"], turn["round"], turn["offers"]
        normal_index, counter_index = index * 2, index * 2 + 1
        identities[normal_index] = number, actor
        identities[counter_index] = number, f"{actor}:counter"
        order = _order(config, number)
        position = order.index(actor)
        histories = histories_from_turns(turns[:index], codes, config.max_history)
        trades = trade_actions(offers)
        if set(trades) != {"HOLD"}:
            expected[normal_index, "forecast"] = (
                base_observation(
                    config,
                    actor,
                    turn["before"][actor],
                    histories[actor],
                    number,
                    position,
                    order,
                    "forecast",
                    forecast_fields(trades),
                ),
                forecast_schema(trades),
            )
            targets[normal_index, "forecast"] = (
                turn["forecasts"] if turn["forecast_committed"] else None
            )
        if not turn["forecast_committed"]:
            continue
        expected[normal_index, "select"] = (
            base_observation(
                config,
                actor,
                turn["before"][actor],
                histories[actor],
                number,
                position,
                order,
                "select",
                selection_fields(offers, turn["forecasts"]),
            ),
            selection_schema(offers),
        )
        targets[normal_index, "select"] = turn["choice"]
        choice = turn["choice"]
        if (
            choice is None
            or choice["action_id"] == "HOLD"
            or offers[choice["action_id"]].get("kind") == "investment"
        ):
            continue
        offer = _original(offers[choice["action_id"]], actor)
        recipient = offer["partner"]
        counters = counter_options(offer, recipient, turn["before"][recipient], config)
        options = _initial_options(turn["before"][recipient], offer, counters)
        initial_messages = [project_messages(actor, recipient, "initial_offer", choice["message"])]
        expected[normal_index, "respond"] = (
            response_observation(
                config,
                recipient,
                turn["before"][recipient],
                histories[recipient],
                number,
                position,
                order,
                phase="initial",
                original_offer=offer,
                initiator=actor,
                incoming_message=choice["message"],
                response_options=options,
                conditional_payoff=conditional_payoff(turn["before"][recipient], offer, recipient),
                counter_offers=counters,
                prior_messages=initial_messages,
            ),
            response_schema(options, counters),
        )
        targets[normal_index, "respond"] = turn["response"]
        response = turn["response"]
        if response is None or response["decision"] != "COUNTER":
            continue
        counter = counters[response["counter_id"]]
        options = _final_options(turn["before"][actor], counter, actor)
        expected[counter_index, "respond"] = (
            response_observation(
                config,
                actor,
                turn["before"][actor],
                histories[actor],
                number,
                position,
                order,
                phase="counter",
                original_offer=offer,
                initiator=actor,
                incoming_message=response["message"],
                response_options=options,
                conditional_payoff=conditional_payoff(turn["before"][actor], counter, actor),
                counter_offer=counter,
                prior_messages=initial_messages
                + [project_messages(recipient, actor, "initial_response", response["message"])],
            ),
            response_schema(options, {}),
        )
        targets[counter_index, "respond"] = turn["counter_response"]
    validate_request_records(snapshot, codes, expected, targets, identities, _validated_result)
