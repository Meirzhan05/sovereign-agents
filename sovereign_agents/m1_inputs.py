"""Canonical allowlisted M1 requests, shared by live construction and trace validation."""

from __future__ import annotations

import json
import math
import random
from copy import deepcopy
from typing import Any

from .config import M1EpisodeConfig
from .contracts import Stage
from .m1_rules import legal_offers

FORECAST_TASK = (
    "Estimate the probability that each proposed offer will execute as an accepted and "
    "feasible atomic settlement, not merely receive a verbal acceptance."
)
INTERRUPTION_MESSAGE = (
    "The saved stage was interrupted. Retry resumes retained progress; "
    "previous effects and spending are preserved."
)


def _own_state(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": state["name"],
        "credits": state["credits"],
        **{
            key: {r: state[key][r] for r in ("food", "energy")}
            for key in ("reserves", "production", "needs")
        },
    }


def _history_entry(entry: dict[str, Any]) -> dict[str, Any]:
    fields = (
        "round",
        "action_id",
        "direction",
        "resource",
        "quantity",
        "unit_price",
        "payment",
        "executed",
        "partner",
        "role",
        "forecast",
    )
    projected = {key: deepcopy(entry[key]) for key in fields}
    for key in ("balance_before", "balance_after"):
        projected[key] = _own_state(entry[key])
    if entry["role"] == "initiator":
        projected["forecasts"] = deepcopy(entry["forecasts"])
        projected["decision"] = {
            key: entry["decision"][key] for key in ("action_id", "explanation")
        }
    else:
        projected["forecast"] = None
        projected["response"] = {key: entry["response"][key] for key in ("decision", "explanation")}
    return projected


def forecast_fields(offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "legal_offers": [action for action in offers if action != "HOLD"],
        "offers": deepcopy(offers),
        "forecast_task": FORECAST_TASK,
    }


def selection_fields(
    offers: dict[str, dict[str, Any]], forecasts: dict[str, float]
) -> dict[str, Any]:
    return {
        "legal_actions": list(offers),
        "offers": deepcopy(offers),
        "forecasts": deepcopy(forecasts),
        "objective": "maximize expected immediate payoff relative to HOLD",
    }


def base_observation(
    config: M1EpisodeConfig,
    actor: str,
    state: dict[str, Any],
    history: list[dict[str, Any]],
    round_number: int,
    turn_index: int,
    turn_order: list[str],
    stage: Stage,
    extra: dict[str, Any],
) -> dict[str, Any]:
    """Build the actual model input without accepting a world or trace object."""
    allowed = {
        "forecast": {"legal_offers", "offers", "forecast_task"},
        "select": {"legal_actions", "offers", "forecasts", "objective"},
        "respond": {"offer", "accept_legal", "conditional_payoff", "objective", "response_options"},
    }[stage]
    if set(extra) != allowed:
        raise ValueError("M1 stage input fields do not match the contract")
    if stage == "forecast":
        extra = forecast_fields(extra["offers"])
    elif stage == "select":
        extra = selection_fields(extra["offers"], extra["forecasts"])
    return {
        "country": actor,
        "round": round_number,
        "stage": stage,
        "turn": {
            "round": round_number,
            "turn_index": turn_index + 1,
            "turn_order": list(turn_order),
            "actor": actor,
            "total_turns": len(turn_order),
        },
        "synthetic_world": True,
        "synthetic_data_notice": "Country names are case-study labels, not calibrated government models.",
        "own_state": _own_state(state),
        "public_profiles": {
            country.code: {
                "name": country.name,
                "production": dict(country.production),
                "needs": dict(country.needs),
            }
            for country in config.countries
        },
        "rules": {
            "rules_version": "M1",
            "resources": ["food", "energy"],
            "trade_grids": config.as_dict()["trade_grids"],
            "hold_action": "HOLD",
            "seller_reserve": "retain current traded-resource need",
            "round_protocol": "production once, rotating sequential primary turns with immediate responses, then consumption",
            "payoff_objective": "maximize expected immediate payoff relative to HOLD",
            "need_value_per_unit": 10,
            "history_limit": config.max_history,
            "economy": "closed synthetic world; no external resource or credit flows",
        },
        "history": [_history_entry(entry) for entry in history[-config.max_history :]],
        **deepcopy(extra),
    }


def response_fields(
    recipient: str, state: dict[str, Any], offer: dict[str, Any], initiator: str
) -> dict[str, Any]:
    resource, quantity, payment = offer["resource"], offer["quantity"], offer["payment"]
    buyer, seller = (
        (initiator, recipient) if offer["direction"] == "BUY" else (recipient, initiator)
    )
    legal = (
        state["reserves"][resource] >= state["needs"][resource] + quantity
        if buyer != recipient
        else state["credits"] >= payment
    )
    payoff = (
        10 * min(quantity, max(0, state["needs"][resource] - state["reserves"][resource])) - payment
        if buyer == recipient
        else payment
    )
    return {
        "offer": {
            "action_id": offer["action_id"],
            "initiator": initiator,
            "partner": initiator,
            "buyer": buyer,
            "seller": seller,
            **{
                key: offer[key]
                for key in ("direction", "quantity", "unit_price", "payment", "resource")
            },
        },
        "accept_legal": legal,
        "conditional_payoff": float(payoff),
        "objective": "maximize immediate payoff relative to REJECT",
        "response_options": ["REJECT"] + (["ACCEPT"] if legal else []),
    }


def forecast_schema(offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    actions = [action for action in offers if action != "HOLD"]
    return {
        "type": "object",
        "properties": {
            "forecasts": {
                "type": "object",
                "properties": {
                    action: {"type": "number", "minimum": 0, "maximum": 1} for action in actions
                },
                "required": actions,
                "additionalProperties": False,
            }
        },
        "required": ["forecasts"],
        "additionalProperties": False,
    }


def selection_schema(offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "action_id": {"type": "string", "enum": list(offers)},
            "explanation": {"type": "string", "maxLength": 500},
        },
        "required": ["action_id", "explanation"],
        "additionalProperties": False,
    }


def response_schema(accept_legal: bool) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "decision": {
                "type": "string",
                "enum": ["REJECT", "ACCEPT"] if accept_legal else ["REJECT"],
            },
            "explanation": {"type": "string", "maxLength": 500},
        },
        "required": ["decision", "explanation"],
        "additionalProperties": False,
    }


def _prior_history(turns: list[dict[str, Any]], actor: str, limit: int) -> list[dict[str, Any]]:
    entries = []
    for turn in turns:
        action = turn["choice"]["action_id"]
        if action == "HOLD":
            continue
        offer = turn["offers"][action]
        initiator, partner = turn["actor"], offer["partner"]
        if actor not in (initiator, partner):
            continue
        entry = {
            "round": turn["round"],
            "action_id": action,
            **{
                key: offer[key]
                for key in ("direction", "resource", "quantity", "unit_price", "payment")
            },
            "executed": turn["executed"],
            "partner": partner if actor == initiator else initiator,
            "role": "initiator" if actor == initiator else "recipient",
            "forecast": turn["chosen_probability"] if actor == initiator else None,
            "balance_before": _own_state(turn["before"][actor]),
            "balance_after": _own_state(turn["after"][actor]),
        }
        if actor == initiator:
            entry.update(forecasts=deepcopy(turn["forecasts"]), decision=deepcopy(turn["choice"]))
        else:
            entry["response"] = deepcopy(turn["response"])
        entries.append(entry)
    return entries[-limit:]


def _exact(actual: Any, expected: Any) -> bool:
    """Compare JSON types too: bool cannot masquerade as an integer or probability."""
    return json.dumps(actual, sort_keys=True, separators=(",", ":"), allow_nan=False) == json.dumps(
        expected, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _valid_result(stage: str, result: Any, observation: dict[str, Any]) -> Any:
    if not isinstance(result, dict):
        return None
    if stage == "forecast":
        vector = result.get("forecasts")
        if (
            set(result) != {"forecasts"}
            or not isinstance(vector, dict)
            or set(vector) != set(observation["legal_offers"])
        ):
            return None
        if any(
            isinstance(p, bool)
            or not isinstance(p, (int, float))
            or not 0 <= p <= 1
            or not math.isfinite(p)
            for p in vector.values()
        ):
            return None
        return {action: float(p) for action, p in vector.items()}
    decision = "action_id" if stage == "select" else "decision"
    options = observation["legal_actions"] if stage == "select" else observation["response_options"]
    if (
        set(result) != {decision, "explanation"}
        or result.get(decision) not in options
        or not isinstance(result.get("explanation"), str)
        or len(result["explanation"]) > 500
    ):
        return None
    return result


def _validate_attempt_lifecycle(
    snapshot: dict[str, Any],
    records: list[dict[str, Any]],
    expected: dict[tuple[int, str], tuple[dict[str, Any], dict[str, Any]]],
    turns: dict[tuple[int, str], int],
) -> None:
    boundaries: dict[int, list[tuple[dict[str, Any], tuple[int, str]]]] = {}
    last_count = -1
    for event in snapshot["events"]:
        if (
            not isinstance(event, dict)
            or not isinstance(event.get("type"), str)
            or event.get("type") not in {"stage_error", "stage_retry"}
        ):
            continue
        fields = {"type", "round", "actor", "stage", "country", "request_count"}
        if event["type"] == "stage_error":
            fields.add("kind")
        count = event.get("request_count")
        if (
            set(event) != fields
            or isinstance(count, bool)
            or not isinstance(count, int)
            or not 1 <= count <= len(records)
            or count < last_count
            or isinstance(event.get("round"), bool)
            or not isinstance(event.get("round"), int)
            or not isinstance(event.get("actor"), str)
            or not isinstance(event.get("stage"), str)
            or (event["round"], event["actor"]) not in turns
        ):
            raise ValueError("trace request lifecycle boundary is invalid")
        key = turns[event["round"], event["actor"]], event["stage"]
        if key not in expected or event.get("country") != expected[key][0]["country"]:
            raise ValueError("trace request lifecycle stage/country is invalid")
        if event["type"] == "stage_error" and (
            not isinstance(event.get("kind"), str)
            or event.get("kind")
            not in {
                "model",
                "engine",
                "settlement_error",
                "interruption",
            }
        ):
            raise ValueError("trace request lifecycle error kind is invalid")
        boundaries.setdefault(count, []).append((event, key))
        last_count = count

    invocations: dict[tuple[int, str], dict[str, Any]] = {}
    waiting: tuple[int, str] | None = None
    engine_failures: set[int] = set()
    for count in range(len(records) + 1):
        for event, key in boundaries.get(count, []):
            invocation = invocations.get(key)
            last = records[count - 1]
            if event["type"] == "stage_error":
                if invocation is None or waiting is not None or last["key"] != key or last["valid"]:
                    raise ValueError("trace request lifecycle does not close a failed stage")
                known_pause = (
                    event["kind"] == "settlement_error"
                    and last["request"].get("message") == "Atomic settlement became infeasible."
                ) or (
                    event["kind"] == "interruption"
                    and last["request"].get("message") == INTERRUPTION_MESSAGE
                )
                if invocation["success"] and (
                    not last["engine"]
                    or key[1] != "respond"
                    or not known_pause
                    or last["request"].get("model") != "engine"
                ):
                    raise ValueError("trace committed stage has an invalid engine failure")
                if event["kind"] == "interruption" and (
                    not last["engine"]
                    or last["request"].get("model") != "engine"
                    or last["request"].get("message") != INTERRUPTION_MESSAGE
                ):
                    raise ValueError("trace interruption lacks its explicit engine pause")
                if last["engine"]:
                    engine_failures.add(count - 1)
                invocation["closed"] = True
                waiting = key
            else:
                if (
                    invocation is None
                    or waiting != key
                    or not invocation["closed"]
                    or last["key"] != key
                ):
                    raise ValueError(
                        "trace retry lacks its matching failed-stage lifecycle boundary"
                    )
                invocation.update(
                    attempts=0,
                    repairable=False,
                    repair_used=False,
                    transport_retry_used=False,
                    closed=False,
                    engine_pending=False,
                    success=False,
                )
                waiting = None
        if count == len(records):
            break
        record = records[count]
        key = record["key"]
        if waiting is not None:
            raise ValueError("trace attempt follows a failed stage without an explicit retry")
        invocation = invocations.setdefault(
            key,
            {
                "attempts": 0,
                "repairable": False,
                "repair_used": False,
                "transport_retry_used": False,
                "closed": False,
                "success": False,
                "engine_pending": False,
            },
        )
        if invocation["engine_pending"]:
            raise ValueError(
                "trace attempt follows an engine failure without its lifecycle boundary"
            )
        if record["engine"]:
            invocation["engine_pending"] = True
            continue
        if invocation["success"]:
            raise ValueError("trace model attempt follows a committed valid result")
        if invocation["attempts"] >= 3:
            raise ValueError("trace exceeds bounded attempts for one stage invocation")
        request = record["request"]
        repair = request.get("repair")
        automatic_retry = request.get("automatic_retry", False)
        if not isinstance(repair, bool) or not isinstance(automatic_retry, bool):
            raise ValueError("trace automatic attempt classification is invalid")
        previous: dict[str, Any] | None = (
            records[count - 1]["request"] if invocation["attempts"] else None
        )
        if automatic_retry:
            if (
                invocation["attempts"] == 0
                or invocation["transport_retry_used"]
                or previous is None
                or previous.get("status") != "error"
                or not previous.get("retryable", False)
                or repair != bool(previous.get("repair", False))
            ):
                raise ValueError("trace automatic retry lacks its eligible failed attempt")
            invocation["transport_retry_used"] = True
        elif repair != (
            invocation["repair_used"]
            or invocation["attempts"] > 0 and invocation["repairable"]
        ):
            raise ValueError("trace automatic repair attempt lacks its failed output")
        if repair and not invocation["repairable"] and not automatic_retry:
            raise ValueError("trace automatic repair attempt lacks its failed output")
        invocation["attempts"] += 1
        invocation["repairable"] = record["repairable"]
        invocation["repair_used"] = invocation["repair_used"] or repair
        invocation["success"] = record["valid"]
    if any(
        record["engine"] and number not in engine_failures for number, record in enumerate(records)
    ):
        raise ValueError("trace engine failure lacks its anchored lifecycle boundary")
    if snapshot["status"] == "error":
        if waiting is None:
            raise ValueError("trace failed stage lacks its lifecycle boundary")
        wanted = expected[waiting][0]
        error = snapshot.get("error") or {}
        if (
            error.get("stage") != wanted["stage"]
            or error.get("country") != wanted["country"]
            or snapshot["round"] != wanted["round"]
        ):
            raise ValueError("trace failed-stage lifecycle does not match current progress")
    elif waiting is not None:
        raise ValueError("trace retained failure lacks an explicit retry")


def validate_stored_requests(snapshot: dict[str, Any], config: M1EpisodeConfig) -> None:
    turns = list(snapshot["turns"])
    current = (snapshot.get("pending") or {}).get("current_turn")
    if current is not None:
        turns.append(current)
    keys = {(t["round"], t["actor"]): index for index, t in enumerate(turns)}
    expected: dict[tuple[int, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    targets: dict[tuple[int, str], Any] = {}
    countries = [country.code for country in config.countries]
    for index, turn in enumerate(turns):
        order = list(countries)
        random.Random(config.seed).shuffle(order)
        offset = (turn["round"] - 1) % len(order)
        order = order[offset:] + order[:offset]
        position = order.index(turn["actor"])
        offers = legal_offers(turn["actor"], turn["before"][turn["actor"]], countries, config)
        for stage in ("forecast", "select", "respond"):
            actor = turn["actor"]
            target: Any
            extra: dict[str, Any]
            if stage == "forecast":
                if set(offers) == {"HOLD"}:
                    continue
                extra = forecast_fields(offers)
                schema = forecast_schema(offers)
                target = turn["forecasts"] if turn.get("forecast_committed") else None
            elif stage == "select":
                if not turn.get("forecast_committed"):
                    continue
                extra = selection_fields(offers, turn["forecasts"])
                schema, target = selection_schema(offers), turn.get("choice")
            else:
                choice = turn.get("choice")
                if not choice or choice["action_id"] == "HOLD":
                    continue
                offer = offers[choice["action_id"]]
                actor = offer["partner"]
                extra = response_fields(actor, turn["before"][actor], offer, turn["actor"])
                schema, target = response_schema(extra["accept_legal"]), turn.get("response")
            observation = base_observation(
                config,
                actor,
                turn["before"][actor],
                _prior_history(turns[:index], actor, config.max_history),
                turn["round"],
                position,
                order,
                stage,
                extra,
            )
            expected[index, stage] = observation, schema
            targets[index, stage] = target
    matched: set[tuple[int, str]] = set()
    previous = (-1, -1)
    ranks = {"forecast": 0, "select": 1, "respond": 2}
    records: list[dict[str, Any]] = []
    for request in snapshot["requests"]:
        if (
            not isinstance(request, dict)
            or not isinstance(request.get("stage"), str)
            or request.get("stage") not in ranks
            or not isinstance(request.get("country"), str)
            or request.get("country") not in countries
            or not isinstance(request.get("status"), str)
            or request.get("status") not in {"ok", "error"}
        ):
            raise ValueError("trace request identity/status is invalid")
        stage = request["stage"]
        stored_observation, stored_schema, raw_result = (
            request.get(key) for key in ("observation", "schema", "result")
        )
        valid, repairable, engine = False, False, False
        if stored_observation is None and stored_schema is None and raw_result is None:
            engine = True
            if (
                request["status"] != "error"
                or request.get("origin") != "engine"
                or not isinstance(request.get("message"), str)
                or not request["message"]
            ):
                raise ValueError("trace request lacks an explicit engine error")
            if (
                isinstance(request.get("round"), bool)
                or not isinstance(request.get("round"), int)
                or not isinstance(request.get("actor"), str)
                or (request.get("round"), request.get("actor")) not in keys
            ):
                raise ValueError("trace engine request has no recorded turn")
            index = keys[request["round"], request["actor"]]
            wanted = expected.get((index, stage))
            if wanted is None or request["country"] != wanted[0]["country"]:
                raise ValueError("trace engine request stage/country is invalid")
        else:
            if not isinstance(stored_observation, dict) or not isinstance(stored_schema, dict):
                raise ValueError("trace request observation/schema is invalid")
            if stage == "respond":
                public_offer = stored_observation.get("offer")
                if not isinstance(public_offer, dict):
                    raise ValueError("trace request response offer is invalid")
                initiator = public_offer.get("initiator")
            else:
                initiator = request["country"]
            if (
                not isinstance(initiator, str)
                or not isinstance(stored_observation.get("round"), int)
                or isinstance(stored_observation.get("round"), bool)
            ):
                raise ValueError("trace request round/initiator is invalid")
            key = (stored_observation.get("round"), initiator)
            if key not in keys:
                raise ValueError("trace request has no recorded turn")
            index = keys[key]
            wanted = expected.get((index, stage))
            if (
                wanted is None
                or request["country"] != wanted[0]["country"]
                or not _exact(stored_observation, wanted[0])
                or not _exact(stored_schema, wanted[1])
            ):
                raise ValueError("trace request does not match its canonical stage input")
            if request["status"] == "error":
                if raw_result is not None or not isinstance(request.get("message"), str):
                    raise ValueError("trace failed request result is invalid")
                if not isinstance(request.get("invalid_output"), bool):
                    raise ValueError("trace failed request output classification is invalid")
                message = request["message"].lower()
                repairable = (
                    request["invalid_output"]
                    or "malformed json" in message
                    or "non-object json" in message
                )
            else:
                if raw_result is None:
                    raise ValueError("trace successful request lacks its raw output")
                validated = _valid_result(stage, raw_result, stored_observation)
                valid = validated is not None
                repairable = not valid
                if validated is not None:
                    if (
                        targets[index, stage] is None
                        or validated != targets[index, stage]
                        or (index, stage) in matched
                    ):
                        raise ValueError(
                            "trace valid request result contradicts its committed stage"
                        )
                    matched.add((index, stage))
        request_position = (index, ranks[stage])
        if request_position < previous:
            raise ValueError("trace request order contradicts committed stages")
        previous = request_position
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
        raise ValueError("trace committed stage lacks a matching valid model request")
    _validate_attempt_lifecycle(snapshot, records, expected, keys)
