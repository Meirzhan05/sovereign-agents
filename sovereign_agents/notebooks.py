"""Private country beliefs with bounded, actor-observed evidence provenance."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .contracts import ModelFailure
from .m2_inputs import own_state
from .m3_inputs import histories_from_turns
from .world_rules import STORAGE_RULE, storage_capacity

NOTEBOOK_LABEL = "Country beliefs and plans"
NOTEBOOK_POLICY = (
    "The notebook contains nonbinding beliefs and plans, not established facts. "
    "Current own state, objectives and legal rules take precedence over older plans. "
    "Model weights stay fixed. Evidence validation certifies observability only."
)


def public_reserve_objective(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "preferred_buffer_units": 2,
        "buffer_value_formula": "own_weight * min(2, max(stock - current_need, 0))",
        "reserve_weights": deepcopy(state["reserve_weights"]),
        "trade_payoff": "Existing immediate payoff plus after-minus-before buffer value when executed; nonexecution and HOLD have zero incremental payoff.",
        "legality": "Sales protect current domestic needs; purchases require affordability. Buffer preferences are nonbinding and do not restrict legal sales.",
        "valuation_units": "Scoring points only; valuation does not transfer credits or resources.",
    }


def notebook_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            **{name: {"type": "string"} for name in ("beliefs", "plan", "uncertainties")},
            "evidence_refs": {"type": "array", "items": {"type": "string"}, "maxItems": 12},
        },
        "required": ["beliefs", "plan", "uncertainties", "evidence_refs"],
        "additionalProperties": False,
    }


def validate_notebook(
    value: Any, observable_ids: list[str], character_limit: int | None = None
) -> dict[str, Any]:
    """Validate one notebook revision.

    ``character_limit`` is the observation's recorded size bound (ADR 0017);
    legacy revision observations carry none and keep the word bound only.
    """
    if not isinstance(value, dict) or set(value) != set(notebook_schema()["required"]):
        raise ModelFailure("Notebook fields are invalid.", invalid_output=True)
    if any(not isinstance(value[name], str) for name in ("beliefs", "plan", "uncertainties")):
        raise ModelFailure("Notebook prose must be strings.", invalid_output=True)
    if sum(len(value[name].split()) for name in ("beliefs", "plan", "uncertainties")) > 200:
        raise ModelFailure("Notebook prose exceeds 200 words.", invalid_output=True)
    # Code points, so zero-width joiners and other format characters count
    # like any other character and cannot hide unbounded text inside "words".
    if character_limit is not None and sum(
        len(value[name]) for name in ("beliefs", "plan", "uncertainties")
    ) > character_limit:
        raise ModelFailure(
            f"Notebook prose exceeds {character_limit} characters.", invalid_output=True
        )
    refs = value["evidence_refs"]
    if (
        not isinstance(refs, list)
        or len(refs) > 12
        or any(not isinstance(ref, str) or ref not in observable_ids for ref in refs)
        or len(refs) != len(set(refs))
    ):
        # The message is the recorded text (replay compares it); the hint names the
        # problem. xgrammar rejects ``uniqueItems``, and Olmo 3 7B repeated a duplicate
        # reference through a repair that only restated the message.
        repeated = sorted({ref for ref in refs if isinstance(ref, str) and refs.count(ref) > 1}) \
            if isinstance(refs, list) else []
        raise ModelFailure(
            "Notebook references must identify observable evidence.",
            invalid_output=True,
            repair_hint=(
                "List each evidence reference at most once. Repeated: " + ", ".join(repeated)
                if repeated else None
            ),
        )
    return deepcopy(value)


def interaction_trigger(turn: dict[str, Any], index: int) -> dict[str, Any] | None:
    action = turn["choice"]["action_id"]
    if action == "HOLD":
        return None
    investment = turn["offers"][action].get("kind") == "investment"
    return {
        "evidence_id": f"interaction:{index + 1}",
        "kind": "investment" if investment else "exchange",
        "round": turn["round"],
        "actor": turn["actor"],
        "action_id": action,
    }


def revision_participants(turn: dict[str, Any]) -> list[str]:
    offer = turn["offers"][turn["choice"]["action_id"]]
    return [turn["actor"]] if offer.get("kind") == "investment" else [turn["actor"], offer["partner"]]


def recent_evidence(
    turns: list[dict[str, Any]], country: str, *, real_world: bool = False
) -> list[dict[str, Any]]:
    """The country's last six interactions, oldest first (scanned from the end).

    ``real_world`` (version 11) projects them in real units.
    """
    project = histories_from_turns
    if real_world:
        from .real_inputs import histories_from_turns as project
    result: list[dict[str, Any]] = []
    for index in range(len(turns) - 1, -1, -1):
        if len(result) == 6:
            break
        turn = turns[index]
        trigger = interaction_trigger(turn, index)
        if trigger is None or country not in revision_participants(turn):
            continue
        entry = project([turn], list(turn["before"]), 6)[country][0]
        result.append({"evidence_id": trigger["evidence_id"], "interaction": entry})
    return list(reversed(result))


def revision_observation(
    country: str,
    state: dict[str, Any],
    previous: dict[str, Any] | None,
    turns: list[dict[str, Any]],
    trigger: dict[str, Any],
    own_evidence: list[dict[str, Any]] | None = None,
    *,
    storage: bool = False,
    resources: tuple[str, ...] | None = None,
    capacity: dict[str, Any] | None = None,
    public_events: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one notebook revision request.

    ``storage`` (version 9 on) adds the country's own storage capacity and
    the public storage rule, matching its economic observations (ADR 0033).
    ``resources`` (version 11 only) shows own facts and evidence in real
    units, without the M4 reserve objective (ADR 0041: w = 0), with the
    country's fixed ``capacity`` per storage cell and version 11's storage
    rule (ADR 0045). ``public_events`` (version 11 with event texts) is the
    round's "Public events" block, shown in every request of the round
    (ADR 0044 Decision 2).
    """
    real_world = resources is not None
    recent = recent_evidence(turns, country, real_world=real_world)
    if own_evidence is None:
        own_evidence = deepcopy(state.get("condition_changes", []))
    current_id = f"own-facts:{country}:{trigger['evidence_id']}"
    inherited = [] if previous is None else previous["evidence_refs"]
    # Version 10 (ADR 0040): a phase-end revision may also cite the phase it closes.
    phase_end = [trigger["evidence_id"]] if trigger.get("kind") == "phase_end" else []
    available = sorted(
        set(inherited + [item["evidence_id"] for item in recent] + [current_id] + phase_end)
    )
    # A later round-end stage can supply own observed facts through this seam.
    for fact in own_evidence or []:
        if fact["evidence_id"] not in available:
            available.append(fact["evidence_id"])
    if resources is not None:
        from .real_inputs import STORAGE_RULE as REAL_STORAGE_RULE
        from .real_inputs import capacity_view, display_amounts
        from .real_inputs import own_state as real_own_state

        current_own_facts = {"evidence_id": current_id, **real_own_state(state, resources)}
        if storage:
            if capacity is None:
                raise ValueError("a version 11 revision needs the country's storage capacity")
            current_own_facts["storage_capacity"] = capacity_view(capacity)
        own_evidence = [display_amounts(fact) for fact in own_evidence or []]
    else:
        current_own_facts = {"evidence_id": current_id, **own_state(state)}
        if storage:
            current_own_facts["storage_capacity"] = storage_capacity(state["needs"])
    value = {
        "stage": "revise_notebook",
        "country": country,
        "round": trigger["round"],
        "trigger": deepcopy(trigger),
        "previous_notebook": deepcopy(previous),
        "recent_interactions": recent,
        "current_own_facts": current_own_facts,
        "own_observed_facts": deepcopy(own_evidence or []),
        "observable_evidence_ids": available,
        "notebook_policy": NOTEBOOK_POLICY,
        **({} if real_world else {"reserve_objective": public_reserve_objective(state)}),
        "word_limit": 200,
        "reference_limit": 12,
    }
    if storage:
        value["storage_rule"] = REAL_STORAGE_RULE if real_world else STORAGE_RULE
    if public_events is not None:
        value["public_events"] = deepcopy(public_events)
    return value


def with_notebook(observation: dict[str, Any], notebook: dict[str, Any] | None) -> dict[str, Any]:
    value = {
        **deepcopy(observation),
        "strategy_notebook": deepcopy(notebook),
        "notebook_policy": NOTEBOOK_POLICY,
    }
    # Version 11 has no reserve term (ADR 0041), so its own state has no weights.
    if "reserve_weights" in observation["own_state"]:
        value["reserve_objective"] = public_reserve_objective(observation["own_state"])
    return value


def round_feedback_trigger(number: int, country: str) -> dict[str, Any]:
    return {"evidence_id": f"round-end:{number}:{country}", "kind": "round_end",
            "round": number, "actor": country, "action_id": "ROUND_END"}


def own_round_evidence(
    round_record: dict[str, Any], country: str, *, storage: bool = False
) -> dict[str, Any]:
    """Own round-end outcome; ``storage`` (version 9 only) requires ``discarded``."""
    outcome = round_record["countries"][country]
    keys = ("opening_reserves", "produced", "consumed", "needs", "shortfall") + (
        ("discarded",) if storage else ()
    ) + ("closing_reserves", "credits")
    return {"evidence_id": f"round-end:{round_record['round']}:{country}",
            "round": round_record["round"],
            **{key: deepcopy(outcome[key]) for key in keys}}


def observed_own_facts(
    state: dict[str, Any], rounds: list[dict[str, Any]], country: str, *, storage: bool = False
) -> list[dict[str, Any]]:
    result = deepcopy(state.get("condition_changes", []))
    if rounds:
        result.append(own_round_evidence(rounds[-1], country, storage=storage))
    return result
