"""Participant-only observations for bounded M3 negotiation."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .config import M3EpisodeConfig
from .contracts import Stage
from .m2_inputs import base_observation as development_observation
from .m2_inputs import history_entry as development_history_entry


def selection_schema(offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Return the canonical M3 selection contract used in traces and requests."""
    return {
        "type": "object",
        "properties": {
            "action_id": {"type": "string", "enum": list(offers)},
            "explanation": {"type": "string", "maxLength": 500},
            "message": {"type": "string", "maxLength": 280},
        },
        "required": ["action_id", "explanation", "message"],
        "additionalProperties": False,
    }


def response_schema(
    options: list[str], counter_offers: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Return the canonical phase-specific M3 response contract."""
    return {
        "type": "object",
        "properties": {
            "decision": {"type": "string", "enum": options},
            "counter_id": {
                "type": ["string", "null"],
                "enum": [*counter_offers, None],
            },
            "message": {"type": "string", "maxLength": 280},
            "explanation": {"type": "string", "maxLength": 500},
        },
        "required": ["decision", "counter_id", "message", "explanation"],
        "additionalProperties": False,
    }


def public_terms(terms: dict[str, Any]) -> dict[str, Any]:
    return {
        key: deepcopy(terms[key])
        for key in (
            "action_id",
            "partner",
            "buyer",
            "seller",
            "resource",
            "direction",
            "quantity",
            "unit_price",
            "payment",
        )
        if key in terms
    }


def initiator_counter_terms(terms: dict[str, Any] | None) -> dict[str, Any] | None:
    """Expose selected counter terms without the recipient's private payoff."""
    if not terms:
        return None
    result = public_terms(terms)
    result.pop("payoff", None)
    return result


def history_entry(entry: dict[str, Any]) -> dict[str, Any]:
    result = development_history_entry(entry)
    if entry.get("kind") != "trade" or "messages" not in entry:
        return result
    result["messages"] = [
        {
            key: message[key]
            for key in ("speaker", "recipient", "phase", "text")
        }
        for message in entry["messages"]
    ]
    result["original_offer"] = public_terms(entry["original_offer"])
    result["counter_offer"] = (
        public_terms(entry["counter_offer"]) if entry.get("counter_offer") else None
    )
    result["final_offer"] = (
        public_terms(entry["final_offer"]) if entry.get("final_offer") else None
    )
    result["original_executed"] = entry.get("original_executed")
    result["executed"] = entry.get("executed")
    final_response = entry.get("counter_response")
    if final_response is not None:
        projected_response = {
            "decision": final_response["decision"],
            "message": final_response["message"],
        }
        if entry.get("role") == "initiator":
            projected_response["explanation"] = final_response["explanation"]
        result["counter_response"] = projected_response
    return result


def base_observation(
    config: M3EpisodeConfig,
    actor: str,
    state: dict[str, Any],
    history: list[dict[str, Any]],
    round_number: int,
    turn_index: int,
    turn_order: list[str],
    stage: Stage,
    extra: dict[str, Any],
) -> dict[str, Any]:
    value = development_observation(
        config, actor, state, history, round_number, turn_index, turn_order, stage, extra
    )
    value["history"] = [history_entry(entry) for entry in history[-config.max_history :]]
    value["rules"].update(
        rules_version=config.as_dict()["rules_version"],
        negotiation="one recipient counter, then one initiator final response",
        message_limit=280,
        forecast_target="direct settlement of the original terms; counters score false",
        negotiation_selection_gap="original trade menu only",
    )
    return value


def response_observation(
    config: M3EpisodeConfig,
    actor: str,
    state: dict[str, Any],
    history: list[dict[str, Any]],
    round_number: int,
    turn_index: int,
    turn_order: list[str],
    *,
    phase: str,
    original_offer: dict[str, Any],
    initiator: str,
    incoming_message: str,
    response_options: list[str],
    conditional_payoff: float,
    counter_offers: dict[str, dict[str, Any]] | None = None,
    counter_offer: dict[str, Any] | None = None,
    prior_messages: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    offer = public_terms(original_offer)
    extra = {
        "offer": {
            **offer,
            "initiator": initiator,
        },
        "accept_legal": "ACCEPT" in response_options,
        "conditional_payoff": conditional_payoff,
        "objective": "Choose only a legal negotiation response; messages do not change terms.",
        "response_options": response_options,
    }
    value = base_observation(
        config,
        actor,
        state,
        history,
        round_number,
        turn_index,
        turn_order,
        "respond",
        extra,
    )
    value.update(
        {
            "negotiation_phase": phase,
            "original_offer": offer,
            "incoming_message": incoming_message,
            "counter_offers": deepcopy(counter_offers or {}),
            "counter_offer": initiator_counter_terms(counter_offer),
            "prior_messages": deepcopy(prior_messages or []),
        }
    )
    return value


def histories_from_turns(
    turns: list[dict[str, Any]], countries: list[str], limit: int
) -> dict[str, list[dict[str, Any]]]:
    """Project each completed negotiation once into each participant's history."""
    histories: dict[str, list[dict[str, Any]]] = {country: [] for country in countries}
    for turn in turns:
        choice = turn.get("choice") or {}
        action = choice.get("action_id")
        if action in (None, "HOLD"):
            continue
        offer = turn["offers"][action]
        if offer.get("kind") == "investment":
            from .m2_inputs import history_entry as m2_history_entry

            histories[turn["actor"]].append(
                m2_history_entry(
                    {
                        "kind": "investment",
                        "round": turn["round"],
                        "action_id": action,
                        "role": "domestic",
                        "investment": turn["investment"],
                        "decision": choice,
                        "balance_before": turn["before"][turn["actor"]],
                        "balance_after": turn["after"][turn["actor"]],
                    }
                )
            )
        else:
            actor, partner = turn["actor"], offer["partner"]
            for code, other, role in ((actor, partner, "initiator"), (partner, actor, "recipient")):
                entry = {
                    "kind": "trade",
                    "round": turn["round"],
                    "action_id": action,
                    "direction": offer["direction"],
                    "resource": offer["resource"],
                    "quantity": offer["quantity"],
                    "unit_price": offer["unit_price"],
                    "payment": offer["payment"],
                    "executed": turn.get("executed"),
                    "partner": other,
                    "role": role,
                    "forecast": turn.get("chosen_probability") if role == "initiator" else None,
                    "balance_before": turn["before"][code],
                    "balance_after": turn["after"][code],
                    "messages": turn.get("messages", []),
                    "original_offer": turn.get("original_offer", offer),
                    "counter_offer": turn.get("counter_offer"),
                    "final_offer": turn.get("final_offer"),
                    "counter_response": turn.get("counter_response"),
                    "original_executed": turn.get("original_executed"),
                }
                if role == "initiator":
                    entry.update(forecasts=turn.get("forecasts", {}), decision=choice)
                else:
                    entry["response"] = turn.get("response")
                histories[code].append(history_entry(entry))
        for code in histories:
            histories[code] = histories[code][-limit:]
    return histories
