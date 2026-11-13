"""Deterministic researcher facts, distinct from country observations."""

from __future__ import annotations

from copy import deepcopy
from statistics import fmean
from typing import Any

from .evaluation import measure
from .versions import (
    M4_SCHEMA_VERSIONS,
    PHASE_SCHEMA_VERSIONS,
    REAL_WORLD_SCHEMA_VERSIONS,
    ROUND_FEEDBACK_SCHEMA_VERSIONS,
    WORLD_SCHEMA_VERSIONS,
)

OBSERVATION_FIELDS = {
    "country",
    "round",
    "stage",
    "synthetic_world",
    "own_state",
    "public_profiles",
    "history",
    "rules",
    "legal_offers",
    "legal_actions",
    "offers",
    "forecasts",
    "objective",
    "offer",
    "accept_legal",
    "conditional_payoff",
    "response_options",
    "turn_position",
    "turn_order",
    "rules_version",
    "resources",
    "turn",
    "synthetic_data_notice",
    "forecast_task",
}


def build_facts(
    snapshot: dict[str, Any], original: dict[str, Any], digest: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Dispatch the frozen fact contract without upgrading historical evidence."""
    if snapshot["schema_version"] in (1, 2):
        return _build_facts(snapshot, original, digest)
    if snapshot["schema_version"] == 3:
        return _build_facts(snapshot, original, digest, development=True)
    if snapshot["schema_version"] == 4:
        return _build_facts(snapshot, original, digest, development=True, negotiating=True)
    if snapshot["schema_version"] in REAL_WORLD_SCHEMA_VERSIONS:
        # This contract rebuilds food and energy states with one stock each.
        # Version 11 (real series, sell-only stock, world market) needs its own
        # fact contract, which arrives with the version 11 reports.
        raise ValueError(
            "Reports for version 11 recordings are not built yet; "
            "their commodities and two stocks need their own fact contract."
        )
    if snapshot["schema_version"] in M4_SCHEMA_VERSIONS:
        from .report_m4 import add_notebook_evidence

        facts, references = _build_facts(
            snapshot, original, digest, development=True, negotiating=True, m4=True
        )
        add_notebook_evidence(facts, references, original, digest)
        return facts, references
    raise ValueError("Unsupported reporting fact contract.")


def _build_facts(
    snapshot: dict[str, Any],
    original: dict[str, Any],
    digest: str,
    *,
    development: bool = False,
    negotiating: bool = False,
    m4: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Legacy construction is unchanged when development is false."""
    m1 = snapshot["schema_version"] == 2 or development
    current_m4 = m4 and snapshot["schema_version"] >= 6
    resources = ["food", "energy"] if m1 else ["energy"]
    references: dict[str, Any] = {}

    def reference(location: str) -> str:
        identity = f"sha256:{digest}#{location}"
        references[identity] = {"kind": "source", "location": location}
        return identity

    def initial_state() -> dict[str, Any]:
        states = {}
        for country in snapshot["config"]["countries"]:
            states[country["code"]] = {
                "name": country["name"],
                "credits": country["initial_credits"],
                **(
                    {
                        "reserves": deepcopy(country["initial_reserves"]),
                        "production": deepcopy(country["production"]),
                        "needs": deepcopy(country["needs"]),
                    }
                    if m1
                    else {
                        "energy": country["initial_energy"],
                        "production": country["production"],
                        "need": country["need"],
                    }
                ),
            }
            if development:
                states[country["code"]]["investments"] = []
            if m4:
                states[country["code"]]["underlying_production"] = deepcopy(country["production"])
                states[country["code"]]["investment_production"] = {
                    resource: 0 for resource in resources
                }
                if current_m4:
                    states[country["code"]]["reserve_weights"] = {
                        resource: 0 for resource in resources
                    }
                    states[country["code"]]["condition_changes"] = []
        return states

    # Version 10 (ADR 0040): a country has several slots per round, so economic
    # requests belong to a slot, not to (round, actor). The slot's actor sees its
    # slot ID; a responder does not, and answers the slot selected just before.
    request_slots: dict[int, str] = {}
    if snapshot["schema_version"] in PHASE_SCHEMA_VERSIONS:
        current_slot = None
        for index, request in enumerate(original["requests"]):
            observation = request.get("observation")
            if not isinstance(observation, dict) or request["stage"] == "revise_notebook":
                continue
            slot = (observation.get("turn") or {}).get("slot_id")
            current_slot = slot or current_slot
            if current_slot is not None:
                request_slots[index] = current_slot

    def observations(turn: dict[str, Any]) -> list[dict[str, Any]]:
        result = []
        for index, request in enumerate(original["requests"]):
            observation = request.get("observation")
            if not isinstance(observation, dict) or observation.get("round") != turn["round"]:
                continue
            stage = request["stage"]
            if m4 and stage == "revise_notebook":
                continue
            if "slot_id" in turn:
                if request_slots.get(index) != turn["slot_id"]:
                    continue
            else:
                actor = request.get("actor") or (
                    (observation.get("offer") or {}).get("initiator")
                    if stage == "respond"
                    else request["country"]
                )
                if actor != turn["actor"]:
                    continue
            result.append(
                {
                    "country": request["country"],
                    "stage": stage,
                    "request_status": request.get("status"),
                    "reference": reference(f"/requests/{index}/observation"),
                    "value": {
                        key: deepcopy(value)
                        for key, value in observation.items()
                        if key in OBSERVATION_FIELDS
                        or development
                        and key in {"investment_objective"}
                        or negotiating
                        and key
                        in {
                            "negotiation_phase",
                            "original_offer",
                            "incoming_message",
                            "counter_offers",
                            "counter_offer",
                            "prior_messages",
                        }
                        or m4
                        and key in {"strategy_notebook", "notebook_policy", "reserve_objective"}
                    },
                }
            )
        return result

    def turn_fact(turn: dict[str, Any], location: str, pending: bool = False) -> dict[str, Any]:
        choice = turn.get("choice")
        chosen = (choice or {}).get("action_id")
        offer = deepcopy(turn.get("offers", {}).get(chosen))
        investment_terms = (
            offer if development and (offer or {}).get("kind") == "investment" else None
        )
        if investment_terms:
            offer = None
        response = deepcopy(turn.get("response"))
        actor = turn["actor"]
        transfer = None
        settlement_offer = deepcopy(turn.get("final_offer")) if negotiating else offer
        if settlement_offer and chosen != "HOLD":
            settlement_offer["resource"] = settlement_offer.get("resource", "energy")
            offer["resource"] = offer.get("resource", "energy")
            if turn.get("executed") is True:
                buyer, seller = (
                    (actor, settlement_offer["partner"])
                    if settlement_offer["direction"] == "BUY"
                    else (settlement_offer["partner"], actor)
                )
                transfer = {
                    "buyer": buyer,
                    "seller": seller,
                    "resource": settlement_offer["resource"],
                    "quantity": settlement_offer["quantity"],
                    "payment": settlement_offer["payment"],
                }

        def explanation(value: Any) -> dict[str, Any] | None:
            if value and isinstance(value.get("explanation"), str):
                return {"attribution": "recorded country explanation", "text": value["explanation"]}
            return None

        result = {
            "round": turn["round"],
            "actor": actor,
            "pending": pending,
            "complete": not pending,
            "reference": reference(location),
            "forecast_committed": bool(turn.get("forecast_committed", choice is not None)),
            "commitment": {
                "forecast": bool(turn.get("forecast_committed", choice is not None)),
                "choice": choice is not None,
                "response": response is not None,
                "execution": isinstance(turn.get("executed"), bool),
            },
            "forecasts": deepcopy(turn.get("forecasts", {})),
            "offers": deepcopy(turn.get("offers", {})),
            "offer": offer,
            "choice": deepcopy(choice),
            "response": response,
            "executed": turn.get("executed"),
            "transfer": transfer,
            "chosen_probability": turn.get("chosen_probability"),
            "comparator": deepcopy(turn.get("comparator")),
            "forecast_error": (
                (
                    turn["forecasts"][chosen]
                    - int(turn["original_executed"] if negotiating else turn["executed"])
                )
                ** 2
                if chosen not in (None, "HOLD")
                and investment_terms is None
                and isinstance(turn.get("executed"), bool)
                and turn["round"] in {r["round"] for r in snapshot["rounds"]}
                else None
            ),
            "knowledge": {
                "researcher_before": deepcopy(turn.get("before")),
                "researcher_after": deepcopy(turn.get("after")),
                "country_observations": observations(turn),
            },
            "explanations": {
                "selection": explanation(choice),
                "response": explanation(response) if chosen != "HOLD" else None,
                "engine_text": response.get("explanation")
                if chosen == "HOLD" and response
                else None,
                "forecast_rationale": None,
                "private_reasoning": None,
            },
        }
        if development:
            result.update(
                action_kind="investment"
                if investment_terms
                else "hold"
                if chosen == "HOLD"
                else "trade"
                if chosen
                else None,
                investment=deepcopy(turn.get("investment")),
                investment_horizon=None
                if investment_terms is None
                else {
                    "maturity_round": investment_terms["maturity_round"],
                    "remaining_production_rounds": investment_terms["remaining_production_rounds"],
                    "additional_production_units": investment_terms["additional_production_units"],
                    "actual_additional_production_units": investment_terms["capacity_gain"]
                    * sum(
                        event["type"] == "production"
                        and event["round"] >= investment_terms["maturity_round"]
                        for event in original["events"]
                    )
                    if turn.get("investment")
                    else 0,
                },
            )
        if negotiating:
            result["original_executed"] = turn.get("original_executed")
            result["negotiation"] = {
                key: deepcopy(turn.get(key))
                for key in (
                    "original_offer",
                    "response",
                    "counter_offer",
                    "counter_response",
                    "final_offer",
                    "messages",
                )
            }
            result["explanations"]["counter_response"] = explanation(turn.get("counter_response"))
            stages = []

            def stage(name: str, suffix: str, value: Any) -> None:
                if value is not None:
                    stages.append(
                        {
                            "stage": name,
                            "reference": reference(f"{location}/{suffix}"),
                            "value": deepcopy(value),
                        }
                    )

            stage("original_offer", "original_offer", turn.get("original_offer"))
            for index, message in enumerate(turn.get("messages", [])):
                if message["phase"] == "initial_response":
                    stage("initial_response", "response", response)
                    stage("counter_offer", "counter_offer", turn.get("counter_offer"))
                elif message["phase"] == "counter_response":
                    stage("final_response", "counter_response", turn.get("counter_response"))
                stage("message", f"messages/{index}", message)
            stage("final_terms", "final_offer", turn.get("final_offer"))
            if offer and chosen != "HOLD":
                stage("settlement_outcome", "executed", turn.get("executed"))
            result["negotiation_stages"] = stages
        return result

    turns = [turn_fact(turn, f"/turns/{index}") for index, turn in enumerate(original["turns"])]
    pending = (original.get("pending") or {}).get("current_turn")
    if pending and not any(
        turn["round"] == pending["round"] and turn["actor"] == pending["actor"] for turn in turns
    ):
        turns.append(turn_fact(pending, "/pending/current_turn", pending=True))
    request_audit = []
    for index, request in enumerate(original["requests"]):
        observation = request.get("observation") or {}
        stage = request["stage"]
        actor = (request.get("actor") if negotiating else None) or (
            (observation.get("offer") or {}).get("initiator")
            if stage == "respond"
            else request["country"]
        )
        source_turn = next(
            (
                turn
                for turn in turns
                if turn["actor"] == actor and turn["round"] == observation.get("round")
            ),
            None,
        )
        committed = (
            None
            if source_turn is None
            else (
                {"forecasts": source_turn["forecasts"]}
                if stage == "forecast" and source_turn["forecast_committed"]
                else source_turn["choice"]
                if stage == "select"
                else source_turn["negotiation"]["counter_response"]
                if stage == "respond"
                and negotiating
                and observation.get("negotiation_phase") == "counter"
                else source_turn["response"]
                if stage == "respond"
                else None
            )
        )
        if m4 and stage == "revise_notebook":
            revision = next(
                (
                    item
                    for item in original.get("notebook_revisions", [])
                    if item["request_index"] == index
                ),
                None,
            )
            committed = None if revision is None else revision["notebook"]
        request_audit.append(
            {
                "country": request["country"],
                "stage": stage,
                "status": request.get("status"),
                "repair": request.get("repair"),
                "model": request.get("model"),
                "usage": deepcopy(request.get("usage")),
                "message": request.get("message"),
                "committed_output": committed is not None and request.get("result") == committed,
                "reference": reference(f"/requests/{index}"),
            }
        )
        if negotiating:
            request_audit[-1]["negotiation_phase"] = observation.get("negotiation_phase")
        if m4 and stage == "revise_notebook":
            request_audit[-1]["operation_id"] = request.get("operation_id")
    round_records = {record["round"]: record for record in snapshot["rounds"]}
    numbers = sorted(set(round_records) | {turn["round"] for turn in turns})
    if (original.get("pending") or {}).get("round_started"):
        numbers = sorted(set(numbers) | {snapshot["round"]})
    opening = initial_state()
    rounds = []
    for number in numbers:
        round_turns = [turn for turn in turns if turn["round"] == number]
        start_state = deepcopy(opening)
        chronology = []
        if m4:
            for index, event in enumerate(original["events"]):
                if event["type"] != "scenario_event" or event["round"] != number:
                    continue
                chronology.append(
                    {
                        "kind": "scenario_event",
                        "reference": reference(f"/events/{index}"),
                        "value": deepcopy(event),
                    }
                )
                state = start_state[event["country"]]
                resource = event["resource"]
                change = event["change_type"]
                if change == "production":
                    state["underlying_production"][resource] = event["after"]
                    state["production"][resource] = (
                        event["after"] + state["investment_production"][resource]
                    )
                elif change == "need":
                    state["needs"][resource] = event["after"]
                else:
                    state["reserve_weights"][resource] = event["after"]
                state["condition_changes"].append(
                    {
                        "evidence_id": event["event_id"],
                        "round": number,
                        "type": change,
                        "resource": resource,
                        "before": event["before"],
                        "after": event["after"],
                        "current_need": state["needs"][resource],
                        "current_production": state["production"][resource],
                        "current_weight": state["reserve_weights"][resource],
                    }
                )
        investment_events = []
        if development:
            for index, event in enumerate(original["events"]):
                if event["type"] not in {
                    "investment_matured",
                    "investment_purchased",
                } or event["round"] != number:
                    continue
                investment_events.append(
                    {"event": deepcopy(event), "reference": reference(f"/events/{index}")}
                )
                if event["type"] == "investment_matured":
                    project = event["project"]
                    state = start_state[event["actor"]]
                    state["production"][project["resource"]] += project["capacity_gain"]
                    if m4:
                        state["investment_production"][project["resource"]] += project[
                            "capacity_gain"
                        ]
                    for saved in state["investments"]:
                        if saved["id"] == project["id"]:
                            saved["status"] = "matured"
        production = {
            code: deepcopy(state["production"]) if m1 else {"energy": state["production"]}
            for code, state in start_state.items()
        }
        after = deepcopy(start_state)
        for code, state in after.items():
            if m1:
                for resource in resources:
                    state["reserves"][resource] += production[code][resource]
            else:
                state["energy"] += production[code]["energy"]
        for turn in round_turns:
            if turn["knowledge"]["researcher_after"] is not None:
                after = deepcopy(turn["knowledge"]["researcher_after"])
        record = round_records.get(number)
        consumption = None
        closing = None
        if record:
            consumption = {}
            for code, outcome in record["countries"].items():
                consumed = outcome["consumed"] if m1 else {"energy": outcome["consumed"]}
                consumption[code] = {
                    "consumed": deepcopy(consumed),
                    "needs": deepcopy(outcome["needs"]) if m1 else {"energy": outcome["need"]},
                    "shortfall": deepcopy(outcome["shortfall"])
                    if m1
                    else {"energy": outcome["shortfall"]},
                }
                # Version 9 storage capacity discards stock after consumption (ADR 0033).
                discarded = outcome["discarded"] if snapshot["schema_version"] in WORLD_SCHEMA_VERSIONS else None
                if discarded is not None:
                    consumption[code]["discarded"] = deepcopy(discarded)
                if m1:
                    for resource in resources:
                        after[code]["reserves"][resource] -= consumed[resource] + (
                            discarded[resource] if discarded is not None else 0
                        )
                else:
                    after[code]["energy"] -= consumed["energy"]
            closing = after
        rounds.append(
            {
                "round": number,
                "complete": record is not None,
                "opening": deepcopy(opening),
                "production": production,
                "turns": round_turns,
                "consumption": consumption,
                "closing": closing,
                "reference": reference(f"/rounds/{snapshot['rounds'].index(record)}")
                if record
                else None,
            }
        )
        if development:
            rounds[-1]["investment_events"] = investment_events
        if m4:
            rounds[-1]["chronology"] = chronology
            rounds[-1]["production_components"] = {
                code: {
                    "underlying": deepcopy(state["underlying_production"]),
                    "purchased": deepcopy(state["investment_production"]),
                    "total": deepcopy(state["production"]),
                }
                for code, state in start_state.items()
            }
            rounds[-1]["objectives"] = {
                code: {
                    "needs": deepcopy(state["needs"]),
                    "reserve_weights": deepcopy(state.get("reserve_weights")),
                    "preferred_buffer_units": 2 if current_m4 else None,
                    "buffer_value_formula": "own_weight * min(2, max(stock - current_need, 0))"
                    if current_m4
                    else None,
                }
                for code, state in start_state.items()
            }
        if closing:
            opening = deepcopy(closing)
    choices = [turn for turn in turns if turn["choice"] is not None]
    offers = [
        turn
        for turn in choices
        if turn["choice"]["action_id"] != "HOLD"
        and (not development or turn["action_kind"] == "trade")
    ]
    counts = {
        "primary_turns": len(turns),
        "committed_choices": len(choices),
        "offers": len(offers),
        "holds": len(choices) - len(offers),
        "responses": sum(turn["response"] is not None for turn in offers),
        "acceptances": sum((turn["response"] or {}).get("decision") == "ACCEPT" for turn in offers),
        "rejections": sum((turn["response"] or {}).get("decision") == "REJECT" for turn in offers),
        "executions": sum(turn["executed"] is True for turn in offers),
    }
    if development:
        counts["holds"] = sum(turn["choice"]["action_id"] == "HOLD" for turn in choices)
        counts["investments"] = sum(turn["investment"] is not None for turn in turns)
    if negotiating:
        counts.update(
            counteroffers=sum(turn["negotiation"]["counter_offer"] is not None for turn in offers),
            final_responses=sum(
                turn["negotiation"]["counter_response"] is not None for turn in offers
            ),
            final_acceptances=sum(
                (turn["negotiation"]["counter_response"] or {}).get("decision") == "ACCEPT"
                for turn in offers
            ),
            final_rejections=sum(
                (turn["negotiation"]["counter_response"] or {}).get("decision") == "REJECT"
                for turn in offers
            ),
        )
    consumed_rounds = [record for record in rounds if record["complete"]]
    per_country = {}
    for code, state in snapshot["countries"].items():
        country_consumption = [record["consumption"][code] for record in consumed_rounds]
        fulfillment = {
            resource: (
                (sum(row["consumed"][resource] for row in country_consumption) / total
                 if (total := sum(row["needs"][resource] for row in country_consumption))
                 else None)
                if current_m4
                else fmean(
                    row["consumed"][resource] / row["needs"][resource]
                    for row in country_consumption
                )
            )
            if country_consumption
            else None
            for resource in resources
        }
        per_country[code] = {
            "consumed": {
                resource: sum(row["consumed"][resource] for row in country_consumption)
                for resource in resources
            },
            "shortfall": {
                resource: sum(row["shortfall"][resource] for row in country_consumption)
                for resource in resources
            },
            "fulfillment": fulfillment,
            "overall_fulfillment": fmean(defined)
            if (defined := [value for value in fulfillment.values() if value is not None])
            else None,
            "country_round_count": len(country_consumption),
            **(
                {
                    "discarded": {
                        resource: sum(row["discarded"][resource] for row in country_consumption)
                        for resource in resources
                    }
                }
                if snapshot.get("schema_version") in WORLD_SCHEMA_VERSIONS
                else {}
            ),
            "reserves": deepcopy(state["reserves"]) if m1 else {"energy": state["energy"]},
            "credits": state["credits"],
        }
        if current_m4:
            per_country[code]["needs"] = {
                resource: sum(row["needs"][resource] for row in country_consumption)
                for resource in resources
            }
    totals = {
        "produced": {
            resource: sum(
                record["production"][code][resource]
                for record in rounds
                for code in snapshot["countries"]
            )
            for resource in resources
        },
        "consumed": {
            resource: sum(row["consumed"][resource] for row in per_country.values())
            for resource in resources
        },
        "shortfall": {
            resource: sum(row["shortfall"][resource] for row in per_country.values())
            for resource in resources
        },
        "transferred": {
            resource: sum(
                turn["transfer"]["quantity"]
                for turn in turns
                if turn["transfer"] and turn["transfer"]["resource"] == resource
            )
            for resource in resources
        },
        "payments": sum(turn["transfer"]["payment"] for turn in turns if turn["transfer"]),
        "per_country": per_country,
    }
    if snapshot.get("schema_version") in WORLD_SCHEMA_VERSIONS:
        totals["discarded"] = {
            resource: sum(row["discarded"][resource] for row in per_country.values())
            for resource in resources
        }
    if development:
        totals["investment_cost"] = sum(
            turn["investment"]["cost"] for turn in turns if turn["investment"]
        )
    pending_step = snapshot["stage"]
    if pending and pending.get("forecast_committed"):
        if pending.get("choice") is None:
            pending_step = "select"
        elif (
            development
            and pending["offers"][pending["choice"]["action_id"]].get("kind") == "investment"
            and pending.get("investment") is None
        ):
            pending_step = "investment_purchase"
        elif pending["choice"]["action_id"] != "HOLD" and pending.get("executed") is None:
            if pending.get("response") is None:
                pending_step = "respond"
            elif pending["response"]["decision"] == "ACCEPT":
                pending_step = "settlement"
            elif negotiating and pending["response"]["decision"] == "COUNTER":
                pending_step = (
                    "final_response" if pending.get("counter_response") is None else "settlement"
                )
    facts = {
        "resources": resources,
        "config": deepcopy(snapshot["config"]),
        "configuration_reference": reference("/config"),
        "model_id": original.get("model_id"),
        "rounds": rounds,
        "recording_metadata": {
            key: deepcopy(value)
            for key, value in original.get("metadata", {}).items()
            if key
            in {
                "config_version",
                "rules_version",
                "prompt_version",
                "schemas_version",
                "observation_version",
                "action_version",
            }
        },
        "returned_models": sorted(
            {
                request["model"]
                for request in request_audit
                if request["model"] and request["status"] == "ok"
            }
        ),
        "request_audit": request_audit,
        "metrics": measure(snapshot),
        "counts": counts,
        "totals": totals,
        "current_state": deepcopy(snapshot["countries"]),
        "source_complete": snapshot["status"] == "complete",
        "stopping_point": None
        if snapshot["status"] == "complete"
        else {
            "round": snapshot["round"],
            "stage": snapshot["stage"],
            "pending_step": pending_step,
            "status": snapshot["status"],
            "error": deepcopy(snapshot.get("error")),
        },
        "definitions": {
            "forecast_error": "Selected settled non-HOLD offers in completed rounds only; mean (p-y)^2. Empty samples are unavailable.",
            "selection_gap": "Same-state expected immediate payoff calculation using the committed vector; tied best choices have zero gap. The alternative was not executed.",
            "comparison": "Rounds 1–4 versus configured final four, only for at least eight rounds; descriptive, not causal.",
            "fulfillment": "Equal country-round weights"
            + (" and equal food/energy weights." if m1 else "; energy only."),
            "counts": "Primary turns include the pending turn; choices/offers/responses count committed fields; executions count actual settlement, including unfinished rounds.",
        },
    }
    metric_reference = f"sha256:{digest}#fact/metrics"
    references[metric_reference] = {
        "kind": "fact",
        "location": "/metrics",
        "source_references": [reference("/config"), reference("/turns"), reference("/rounds")],
    }
    facts["metrics_reference"] = metric_reference
    if development:
        facts["fact_contract_version"] = "m2-report-facts-1"
        facts["definitions"].update(
            investment="Purchases are explicit credit sinks. Maturity increases production before that round's output; potential future output is not measured consumption or guaranteed payoff. Beyond-horizon projects have no refund or salvage.",
            selection_gap="Same-state immediate trade/HOLD reference using the exact committed vector; investments have no immediate selection gap. The numerical alternative was not executed.",
            forecast_error="Selected settled trade offers in completed rounds only; investments and HOLD are excluded. Empty samples are unavailable.",
            counts="Primary turns include the pending turn; trade offers and domestic purchases are counted separately. Investments count applied purchases only, while committed choices include selected pending investments.",
        )
    if negotiating:
        facts["fact_contract_version"] = "m3-report-facts-1"
        facts["definitions"].update(
            forecast_error="Direct execution of original chosen trade terms in completed rounds only. Counteroffers score original nonexecution even if final terms settle; HOLD, investments and incomplete exchanges are excluded.",
            selection_gap="Exact stored forecast vector and original immediate trade/HOLD menu only. This does not evaluate the complete bargaining policy or investment horizon; the numerical alternative was not executed.",
            negotiation="Original proposals, participant messages and initial/final responses are recorded statements. Only engine-validated final terms transfer resources and credits; refusal and counters are distinct from direct original execution.",
            counts="Initial response counts and final counter-response counts are separate. Executions count actual final settlement; domestic investment purchases are separate from trade offers.",
        )
    if m4:
        facts["fact_contract_version"] = "m4-report-facts-1"
        facts["narration_contract_version"] = "m4-report-narration-1"
        facts["scenario"] = {
            "name": snapshot["config"]["scenario"],
            "event_seed": snapshot["config"]["event_seed"],
        }
        facts["completion"] = {
            "economic_rounds_completed": len(snapshot["rounds"]),
            "notebook_rounds_completed": snapshot.get("notebook_rounds_completed"),
            "notebook_feedback_required": snapshot["schema_version"] in ROUND_FEEDBACK_SCHEMA_VERSIONS,
            "episode_complete": snapshot["status"] == "complete",
        }
        facts["definitions"].update(
            production="Total production is the recorded underlying capacity plus purchased investment capacity. Scenario changes and investment maturity are distinct sources of capacity changes.",
            completion="Completed economic rounds include consumption and shortages. A full notebook episode remains partial until all triggered notebook feedback stages finish.",
            scenario="Realized chronology contains recorded applied changes only. A saved event seed and schedule are configuration evidence; they do not prove historical entropy origin or a causal effect of notebooks.",
            preference="Changing and notebook M4 contracts value a soft two-unit buffer as own_weight * min(2, max(stock - current_need, 0)); immediate trade payoff includes after-minus-before buffer value. These scoring points do not transfer physical resources or credits, and are separate from actual needs met. Historical tuple 5 retains its original immediate payoff contract.",
        )
        if current_m4:
            facts["definitions"]["fulfillment"] = (
                "Consumed units / actual required units, separately by resource, with equal food/energy weights. Changed needs alter the physical denominator; preference utility is separate."
            )
        if snapshot["schema_version"] in WORLD_SCHEMA_VERSIONS:
            facts["definitions"].update(
                storage="Version 9 storage capacity is 3 x a country's current need per resource. At round end, after consumption, stock above capacity is discarded; trades may exceed capacity during the round.",
                discarded="Units removed at round end by the storage rule, an explicit sink recorded per country, round and resource. Closing stock = opening stock + production +/- trades - consumption - discarded.",
                needs_met_upper_bound="Version 9 upper bound on needs met: min(1, (world production + world opening stock) / world need) per round and resource, pooled over a window's total need. It ignores the one-offer-per-round, 1-or-3-unit and seller-keeps-need trading rules, so it may not be reachable. Compare needs met with this bound, not with 100%.",
            )
    return facts, references
