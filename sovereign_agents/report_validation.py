"""Validate legacy facts used by reporting without upgrading old recordings."""

from __future__ import annotations

import math
import random
from typing import Any

from .config import EpisodeConfig
from .m1_rules import selection_reference


def validate_legacy_facts(original: dict[str, Any], config: EpisodeConfig) -> None:
    """Reconcile v1 trade/round facts omitted from the legacy replay checks.

    Historical metadata, forecast-commit flags and observation-version fields
    are optional. Existing state, candidates and outcomes must agree whenever
    reporting relies on them. Float tolerance accommodates the original v1
    comparator's floating arithmetic, without changing its recorded scores.
    """
    states: dict[str, dict[str, Any]] = {
        country.code: {
            "name": country.name,
            "energy": country.initial_energy,
            "credits": country.initial_credits,
            "production": country.production,
            "need": country.need,
        }
        for country in config.countries
    }

    def check(condition: bool) -> None:
        if not condition:
            raise ValueError("Legacy recording facts are inconsistent.")

    def close(left: Any, right: Any) -> bool:
        return (
            not isinstance(left, bool)
            and isinstance(left, (int, float))
            and math.isfinite(left)
            and math.isclose(left, right, abs_tol=1e-12, rel_tol=1e-12)
        )

    def menu(actor: str) -> dict[str, Any]:
        state = states[actor]
        offers = {"HOLD": {"action_id": "HOLD", "payoff": 0.0}}
        for partner in states:
            if partner == actor:
                continue
            for name, price in (("LOW", 2), ("HIGH", 4)):
                payment = 3 * price
                for direction in ("BUY", "SELL"):
                    if direction == "BUY" and state["credits"] < payment:
                        continue
                    if direction == "SELL" and state["energy"] - 3 < state["need"]:
                        continue
                    action = f"{direction}_{partner}_{name}"
                    offers[action] = {
                        "action_id": action,
                        "partner": partner,
                        "direction": direction,
                        "quantity": 3,
                        "unit_price": price,
                        "payment": payment,
                        "payoff": float(
                            10 * min(3, max(0, state["need"] - state["energy"])) - payment
                            if direction == "BUY"
                            else payment
                        ),
                    }
        return offers

    def turn(value: dict[str, Any], complete: bool) -> None:
        check(value.get("before") == states)
        offers = value.get("offers", {})
        forecasts = value.get("forecasts", {})
        choice = value.get("choice")
        committed = value.get("forecast_committed", bool(forecasts) or choice is not None)
        check(not offers or offers == menu(value["actor"]))
        if committed:
            check(set(forecasts) == set(offers) - {"HOLD"})
        else:
            check(not forecasts and choice is None)
        response = value.get("response")
        executed = value.get("executed")
        check(executed is None or isinstance(executed, bool))
        recorded_requests: dict[str, list[dict[str, Any]]] = {
            stage: [] for stage in ("forecast", "select", "respond")
        }
        for request in original["requests"]:
            observation = request.get("observation")
            if not isinstance(observation, dict) or observation.get("round") != value["round"]:
                continue
            stage = request["stage"]
            initiator = (
                (observation.get("offer") or {}).get("initiator")
                if stage == "respond"
                else request["country"]
            )
            if initiator != value["actor"]:
                continue
            recorded_requests[stage].append(request)
            country = request["country"]
            check(observation.get("country") == country)
            if "own_state" in observation:
                check(observation["own_state"] == states[country])
            if stage == "select" and "forecasts" in observation:
                check(observation["forecasts"] == forecasts)
            if stage != "respond" and "offers" in observation:
                check(observation["offers"] == offers)
            for entry in observation.get("history", []):
                if entry.get("role") == "recipient":
                    check(entry.get("forecast") is None and not entry.get("forecasts"))
        forecast_requests = recorded_requests["forecast"]
        if committed and forecast_requests:
            check(
                any(
                    request.get("status") == "ok"
                    and request.get("result") == {"forecasts": forecasts}
                    for request in forecast_requests
                )
            )
        if choice is None:
            check(not complete and response is None and executed is None)
            check(value.get("comparator") is None and value.get("chosen_probability") is None)
            return
        chosen = choice["action_id"]
        check(
            chosen in offers
            and ("explanation" not in choice or isinstance(choice["explanation"], str))
        )
        reference = selection_reference(offers, forecasts, chosen)
        comparator = value.get("comparator")
        if not isinstance(comparator, dict):
            raise ValueError("Legacy recording decision reference is invalid.")
        check(comparator.get("best_action") == reference["best_action"])
        check(close(comparator.get("selection_gap"), reference["selection_gap"]))
        expected = comparator.get("expected_payoffs", {})
        check(set(expected) == set(reference["expected_payoffs"]))
        check(
            all(
                close(expected[action], score)
                for action, score in reference["expected_payoffs"].items()
            )
        )
        check(value.get("chosen_probability") == forecasts.get(chosen))
        if response is not None:
            check(
                isinstance(response, dict)
                and ("explanation" not in response or isinstance(response["explanation"], str))
            )
            check(
                response.get("decision") in ({"HOLD"} if chosen == "HOLD" else {"ACCEPT", "REJECT"})
            )
        for stage, output in (
            ("select", choice),
            ("respond", response if chosen != "HOLD" else None),
        ):
            candidates = recorded_requests[stage]
            if output is not None and candidates:
                check(
                    any(
                        request.get("status") == "ok"
                        and isinstance(request.get("result"), dict)
                        and all(
                            request["result"].get(key) == field for key, field in output.items()
                        )
                        for request in candidates
                    )
                )
        if complete:
            check(response is not None and isinstance(executed, bool))
        if executed:
            check(chosen != "HOLD" and (response or {}).get("decision") == "ACCEPT")
            terms = offers[chosen]
            actor, partner = value["actor"], terms["partner"]
            buyer, seller = (actor, partner) if terms["direction"] == "BUY" else (partner, actor)
            check(states[buyer]["credits"] >= terms["payment"])
            check(states[seller]["energy"] - 3 >= states[seller]["need"])
            states[buyer]["credits"] -= terms["payment"]
            states[seller]["credits"] += terms["payment"]
            states[buyer]["energy"] += 3
            states[seller]["energy"] -= 3
        elif executed is False:
            check((response or {}).get("decision") in {"REJECT", "HOLD"})
        if value.get("after") is not None:
            check(value["after"] == states)
        elif complete:
            check(False)

    round_records = original["rounds"]
    check([r["round"] for r in round_records] == list(range(1, len(round_records) + 1)))
    check(original["round"] == len(round_records) + 1)
    check((original["status"] == "complete") == (len(round_records) == config.rounds))
    pending = (original.get("pending") or {}).get("current_turn")
    turns = original["turns"]
    initial_order = [country.code for country in config.countries]
    random.Random(config.seed).shuffle(initial_order)

    def order_for(number: int) -> list[str]:
        offset = (number - 1) % len(initial_order)
        return initial_order[offset:] + initial_order[:offset]

    progress = original.get("pending")
    if progress is not None:
        check(isinstance(progress.get("round_started"), bool))
        index = progress.get("turn_index")
        check(not isinstance(index, bool) and isinstance(index, int) and 0 <= index <= len(states))
        if not progress["round_started"]:
            check(index == 0 and pending is None)
        else:
            check(original["status"] != "complete")
            order = order_for(original["round"])
            check(original.get("turn_order") == order)
            completed_here = [t for t in turns if t["round"] == original["round"]]
            check(len(completed_here) == index)
            check([t["actor"] for t in completed_here] == order[:index])
            if pending is not None:
                check(index < len(order))
                check(
                    pending.get("round") == original["round"]
                    and pending.get("actor") == order[index]
                )
                check(
                    not any(
                        t["round"] == pending["round"] and t["actor"] == pending["actor"]
                        for t in turns
                    )
                )
    check([t["round"] for t in turns] == sorted(t["round"] for t in turns))
    check(all(1 <= t["round"] <= original["round"] for t in turns))
    numbers = set(r["round"] for r in round_records) | {t["round"] for t in turns}
    if (original.get("pending") or {}).get("round_started"):
        numbers.add(original["round"])
    for number in sorted(numbers):
        for state in states.values():
            state["energy"] += state["production"]
        recorded_turns = [t for t in turns if t["round"] == number]
        check(len({t["actor"] for t in recorded_turns}) == len(recorded_turns))
        check([t["actor"] for t in recorded_turns] == order_for(number)[: len(recorded_turns)])
        for value in recorded_turns:
            turn(value, complete=True)
        if pending and pending["round"] == number:
            turn(pending, complete=False)
        if number <= len(round_records):
            check(len(recorded_turns) == len(states))
            record = round_records[number - 1]
            for code, state in states.items():
                consumed = min(state["energy"], state["need"])
                check(
                    record["countries"][code]
                    == {
                        "consumed": consumed,
                        "need": state["need"],
                        "shortfall": state["need"] - consumed,
                    }
                )
                state["energy"] -= consumed
    check(states == original["countries"])
    for event in original["events"]:
        if event["type"] == "round_completed":
            number = event.get("round")
            check(isinstance(number, int) and 1 <= number <= len(round_records))
            check(event.get("countries") == round_records[number - 1]["countries"])


def reject_secret_fields(value: Any) -> None:
    """Reject credential-shaped extras; errors never retain detected values.

    The depth-first walk is iterative so deeply nested input cannot raise
    RecursionError; it reports the same first finding as a recursive walk.
    """
    pending: list[tuple[Any, Any]] = [(None, value)]
    while pending:
        key, value = pending.pop()
        if key is not None:
            normalized = str(key).lower().replace("-", "").replace("_", "")
            if normalized in {
                "apikey",
                "openaiapikey",
                "authorization",
                "accesstoken",
                "refreshtoken",
                "password",
                "secret",
                "clientsecret",
                "secretkey",
                "authtoken",
                "credentials",
            }:
                raise ValueError("Recording contains credential-like fields.")
        if isinstance(value, dict):
            pending.extend(reversed(list(value.items())))
        elif isinstance(value, list):
            pending.extend((None, item) for item in reversed(value))
        elif isinstance(value, str) and (value.startswith(("sk-", "Bearer ")) and len(value) > 16):
            raise ValueError("Recording contains credential-like data.")
