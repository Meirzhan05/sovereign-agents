"""Strict validation for M4 interaction-level strategy notebook traces."""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, NoReturn

from .config import (
    STORAGE_CAPACITY_MULTIPLIER,
    M4EpisodeConfig,
    M4FullNotebookEpisodeConfig,
    M4NotebookEpisodeConfig,
    M4PhasesEpisodeConfig,
    M4WorldEpisodeConfig,
    config_from_dict,
)
from .m1_inputs import _exact, _validate_attempt_lifecycle
from .m2_inputs import apply_observation_policy, recorded_observation_policy
from .m2_trace import normalize_maturity_order
from .m3_trace import validate_m3_snapshot
from .notebooks import (
    NOTEBOOK_LABEL,
    NOTEBOOK_POLICY,
    interaction_trigger,
    notebook_schema,
    observed_own_facts,
    public_reserve_objective,
    revision_observation,
    revision_participants,
    validate_notebook,
)
from .versions import M4_PROMPT_KEYS, PROMPT_VERSIONS
from .world_rules import strip_world_observation

# Schema 10 (ADR 0040) has its own validator, ``phases_trace``.
_FULL_NOTEBOOK_VERSIONS = (8, 9)

_ECONOMIC_STAGES = {"forecast", "select", "respond"}
_ECONOMIC_EVENTS = {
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


def _fail(message: str) -> NoReturn:
    raise ValueError(message)


def _integer(value: Any, minimum: int = 0) -> bool:
    return type(value) is int and value >= minimum


def _valid_run_id(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def _with_policy(snapshot: dict[str, Any], observation: dict[str, Any]) -> dict[str, Any]:
    """Apply the trace's recorded participant-observation policy (ADR 0017)."""
    policy_map = recorded_observation_policy(snapshot)
    return observation if policy_map is None else apply_observation_policy(observation, policy_map)


def _notebook_operation_id(trigger: dict[str, Any], country: str) -> str:
    return f"notebook:{trigger['evidence_id']}:{country}"


def _copy_without_notebook(value: Any) -> Any:
    if not isinstance(value, dict):
        return deepcopy(value)
    result = deepcopy(value)
    result.pop("strategy_notebook", None)
    result.pop("notebook_policy", None)
    result.pop("operation_id", None)
    return result


def _base_m4_config(config: M4NotebookEpisodeConfig) -> dict[str, Any]:
    legacy = config.as_dict()
    legacy.pop("notebook_policy", None)
    legacy.pop("event_seed_reuse", None)
    legacy.pop("world_rules", None)
    legacy.pop("storage_capacity_multiplier", None)
    legacy["version"] = 6 if config.scenario == "changing" else 5
    return M4EpisodeConfig.from_dict(legacy).as_dict()


def _event_operation_id(event: dict[str, Any]) -> str | None:
    value = event.get("operation_id")
    return value if isinstance(value, str) else None


def _validate_metadata(snapshot: dict[str, Any]) -> None:
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict):
        _fail("M4 notebook trace metadata is invalid")
    assert isinstance(metadata, dict)
    expected = {
        "config_version": 7,
        "rules_version": "M4",
        "observation_version": 8,
        "schemas_version": 7,
        "action_version": 7,
        "prompt_version": PROMPT_VERSIONS["M4-notebooks"],
    }
    for key, value in expected.items():
        if not _exact(metadata.get(key), value):
            _fail(f"M4 notebook trace metadata {key} is invalid")


def _validate_revision_shape(
    revision: Any,
    operation: dict[str, Any],
    request_count: int,
    country_versions: dict[str, int],
) -> dict[str, Any]:
    if not isinstance(revision, dict) or set(revision) != {
        "country",
        "trigger",
        "operation_id",
        "label",
        "version",
        "request_index",
        "notebook",
    }:
        _fail("M4 notebook revision fields are invalid")
    if revision["country"] != operation["country"]:
        _fail("M4 notebook revision country is out of FIFO order")
    if not _exact(revision["trigger"], operation["trigger"]):
        _fail("M4 notebook revision trigger is not canonical")
    if revision["operation_id"] != operation["operation_id"]:
        _fail("M4 notebook revision operation guard is invalid")
    if revision["label"] != NOTEBOOK_LABEL:
        _fail("M4 notebook revision label is invalid")
    expected_version = country_versions.get(revision["country"], 0) + 1
    if type(revision["version"]) is not int or revision["version"] != expected_version:
        _fail("M4 notebook revision version is invalid")
    request_index = revision["request_index"]
    if type(request_index) is not int or not 0 <= request_index < request_count:
        _fail("M4 notebook revision request index is invalid")
    if not isinstance(revision["notebook"], dict):
        _fail("M4 notebook revision content is invalid")
    try:
        notebook = validate_notebook(
            revision["notebook"],
            operation["observation"]["observable_evidence_ids"],
            operation["observation"].get("character_limit"),
        )
    except Exception as exc:
        raise ValueError("M4 notebook revision content is invalid") from exc
    if not _exact(notebook, revision["notebook"]):
        _fail("M4 notebook revision content is not canonical")
    return deepcopy(revision["notebook"])


def _canonical_operations(
    snapshot: dict[str, Any],
    config: M4NotebookEpisodeConfig,
) -> tuple[list[dict[str, Any]], dict[tuple[int, str], int]]:
    """Build observations while carrying the accepted private notebook prefix."""
    turns = snapshot["turns"]
    operations: list[dict[str, Any]] = []
    accepted: dict[str, dict[str, Any] | None] = {}
    turn_indices: dict[tuple[int, str], int] = {}
    for index, turn in enumerate(turns):
        if not isinstance(turn, dict):
            _fail("M4 notebook turn is invalid")
        try:
            turn_indices[(turn["round"], turn["actor"])] = index
            trigger = interaction_trigger(turn, index)
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("M4 notebook interaction trigger is invalid") from exc
        if trigger is None:
            continue
        try:
            participants = revision_participants(turn)
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("M4 notebook participant set is invalid") from exc
        for country in participants:
            state = turn.get("after", {}).get(country)
            if not isinstance(state, dict):
                _fail("M4 notebook revision lacks the participant after-state")
            try:
                observation = _with_policy(snapshot, revision_observation(
                    country,
                    state,
                    accepted.get(country),
                    turns[: index + 1],
                    trigger,
                    own_evidence=state.get("condition_changes", []),
                ))
            except (KeyError, TypeError, IndexError) as exc:
                raise ValueError("M4 notebook revision observation cannot be reconstructed") from exc
            opid = _notebook_operation_id(trigger, country)
            operations.append(
                {
                    "ordinal": len(operations),
                    "turn_index": index,
                    "country": country,
                    "trigger": deepcopy(trigger),
                    "operation_id": opid,
                    "observation": observation,
                    "schema": notebook_schema(),
                }
            )
            accepted.setdefault(country, None)
    return operations, turn_indices


def _validate_notebook_records(
    snapshot: dict[str, Any],
    operations: list[dict[str, Any]],
    countries: list[str],
) -> tuple[dict[str, dict[str, Any] | None], set[int]]:
    revisions = snapshot.get("notebook_revisions")
    requests = snapshot.get("requests")
    if not isinstance(revisions, list) or not isinstance(requests, list):
        _fail("M4 notebook revision records are invalid")
    assert isinstance(revisions, list)
    assert isinstance(requests, list)
    if len(revisions) > len(operations):
        _fail("M4 notebook revisions exceed the completed interaction prefix")

    # Rebuild canonical observations with the exact accepted revision prefix.
    accepted: dict[str, dict[str, Any] | None] = {country: None for country in countries}
    for operation in operations:
        country = operation["country"]
        turn = snapshot["turns"][operation["turn_index"]]
        state = turn["after"][country]
        try:
            operation["observation"] = _with_policy(snapshot, revision_observation(
                country,
                state,
                accepted[country],
                snapshot["turns"][: operation["turn_index"] + 1],
                operation["trigger"],
                own_evidence=state.get("condition_changes", []),
            ))
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("M4 notebook revision observation cannot be reconstructed") from exc
        operation["schema"] = notebook_schema()
        operation["previous_notebook"] = deepcopy(accepted[country])
        if operation["ordinal"] < len(revisions):
            revision = revisions[operation["ordinal"]]
            content = _validate_revision_shape(
                revision, operation, len(requests),
                {key: sum(1 for item in revisions[: operation["ordinal"]] if item.get("country") == key)
                 for key in countries},
            )
            accepted[country] = content

    # A revision request index is a unique pointer to the successful raw
    # request.  The request itself is checked below after all observations are
    # available.
    indices = [revision["request_index"] for revision in revisions]
    if len(indices) != len(set(indices)):
        _fail("M4 notebook revisions reuse a request index")
    return accepted, set(range(len(revisions)))


def _request_operation(request: dict[str, Any], opids: dict[str, dict[str, Any]]) -> dict[str, Any]:
    operation_id = request.get("operation_id")
    if not isinstance(operation_id, str) or operation_id not in opids:
        _fail("M4 notebook request has an unknown operation guard")
    operation = opids[operation_id]
    if request.get("country") != operation["country"]:
        _fail("M4 notebook request country is invalid")
    return operation


def _request_is_engine(request: dict[str, Any]) -> bool:
    return all(request.get(key) is None for key in ("observation", "schema", "result"))


def _request_records(
    snapshot: dict[str, Any],
    operations: list[dict[str, Any]],
    revisions: set[int],
) -> list[dict[str, Any]]:
    requests = snapshot["requests"]
    opids = {operation["operation_id"]: operation for operation in operations}
    notebook_records: list[dict[str, Any]] = []
    accepted_ordinals: set[int] = set()
    next_ordinal = 0
    for raw_index, request in enumerate(requests):
        if not isinstance(request, dict):
            _fail("M4 request record is invalid")
        stage = request.get("stage")
        if stage not in _ECONOMIC_STAGES | {"revise_notebook"}:
            _fail("M4 notebook request stage is invalid")
        if stage != "revise_notebook":
            continue
        operation = _request_operation(request, opids)
        ordinal = operation["ordinal"]
        if ordinal > next_ordinal or ordinal in accepted_ordinals:
            _fail("M4 notebook requests are not FIFO")
        if request.get("status") not in {"ok", "error"}:
            _fail("M4 notebook request status is invalid")
        if request.get("operation_id") != operation["operation_id"]:
            _fail("M4 notebook request operation guard is invalid")
        if _request_is_engine(request):
            if (
                request.get("status") != "error"
                or request.get("origin") != "engine"
                or request.get("model") != "engine"
                or not isinstance(request.get("message"), str)
                or not request["message"]
                or request.get("round") != operation["trigger"]["round"]
                or request.get("actor") != operation["trigger"]["actor"]
            ):
                _fail("M4 notebook engine diagnostic is invalid")
            valid = False
            repairable = False
        else:
            observation = request.get("observation")
            schema = request.get("schema")
            if not isinstance(observation, dict) or not isinstance(schema, dict):
                _fail("M4 notebook request observation/schema is invalid")
            if not _exact(observation, operation["observation"]):
                _fail("M4 notebook request observation is not canonical")
            if not _exact(schema, operation["schema"]):
                _fail("M4 notebook request schema is not canonical")
            if request.get("status") == "error":
                if request.get("result") is not None or not isinstance(request.get("message"), str):
                    _fail("M4 notebook failed request is invalid")
                if not isinstance(request.get("invalid_output"), bool):
                    _fail("M4 notebook failed request classification is invalid")
                message = request["message"].lower()
                repairable = request["invalid_output"] or "malformed json" in message or "non-object json" in message
                valid = False
            else:
                if request.get("result") is None:
                    _fail("M4 notebook successful request lacks its result")
                try:
                    validate_notebook(
                        request["result"],
                        observation["observable_evidence_ids"],
                        observation.get("character_limit"),
                    )
                except Exception:
                    valid = False
                    repairable = True
                else:
                    valid = True
                    repairable = False
                    if ordinal not in revisions:
                        _fail("M4 notebook valid output was not committed")
                    revision = snapshot["notebook_revisions"][ordinal]
                    if revision["request_index"] != raw_index:
                        _fail("M4 notebook valid output has the wrong request provenance")
                    if not _exact(request["result"], revision["notebook"]):
                        _fail("M4 notebook valid output does not match its revision")
        if valid:
            accepted_ordinals.add(ordinal)
            next_ordinal += 1
        notebook_records.append(
            {
                "raw_index": raw_index,
                "key": (ordinal, "revise_notebook"),
                "request": request,
                "engine": _request_is_engine(request),
                "valid": valid,
                "repairable": repairable,
            }
        )
    if accepted_ordinals != revisions:
        _fail("M4 notebook revision lacks a unique successful request")
    return notebook_records


def _validate_notebook_lifecycle(
    snapshot: dict[str, Any],
    operations: list[dict[str, Any]],
    records: list[dict[str, Any]],
) -> None:
    if not records and any(
        isinstance(event, dict)
        and event.get("stage") == "revise_notebook"
        for event in snapshot.get("events", [])
    ):
        _fail("M4 notebook lifecycle has no request records")
    opids = {operation["operation_id"]: operation for operation in operations}
    synthetic_turns: dict[tuple[int, str], int] = {}
    synthetic_expected: dict[tuple[int, str], tuple[dict[str, Any], dict[str, Any]]] = {}
    for operation in operations:
        identity = (operation["ordinal"] + 1, f"notebook:{operation['operation_id']}")
        synthetic_turns[identity] = operation["ordinal"]
        synthetic_expected[operation["ordinal"], "revise_notebook"] = (
            operation["observation"], operation["schema"]
        )
    raw_to_notebook_count: dict[int, int] = {}
    count = 0
    record_by_raw_index = {record["raw_index"]: record for record in records}
    for raw_index in range(len(snapshot["requests"]) + 1):
        raw_to_notebook_count[raw_index] = count
        if raw_index in record_by_raw_index:
            count += 1
    projected_events: list[dict[str, Any]] = []
    for event in snapshot.get("events", []):
        if not isinstance(event, dict) or event.get("stage") != "revise_notebook":
            continue
        operation_id = _event_operation_id(event)
        if operation_id is None or operation_id not in opids:
            _fail("M4 notebook lifecycle event operation guard is invalid")
        operation = opids[operation_id]
        fields = {"type", "round", "actor", "stage", "country", "operation_id", "request_count"}
        if event.get("type") == "stage_error":
            fields.add("kind")
        if set(event) != fields:
            _fail("M4 notebook lifecycle event fields are invalid")
        if event["country"] != operation["country"] or event["actor"] != operation["trigger"]["actor"]:
            _fail("M4 notebook lifecycle event participant is invalid")
        if event["round"] != operation["trigger"]["round"]:
            _fail("M4 notebook lifecycle event round is invalid")
        if type(event["request_count"]) is not int or not 1 <= event["request_count"] <= len(snapshot["requests"]):
            _fail("M4 notebook lifecycle event request count is invalid")
        if event["type"] not in {"stage_error", "stage_retry"}:
            _fail("M4 notebook lifecycle event type is invalid")
        if event["type"] == "stage_error" and event.get("kind") not in {
            "model", "engine", "settlement_error", "interruption"
        }:
            _fail("M4 notebook lifecycle error kind is invalid")
        synthetic = {
            key: value
            for key, value in event.items()
            if key != "operation_id"
        }
        synthetic["round"] = operation["ordinal"] + 1
        synthetic["actor"] = f"notebook:{operation_id}"
        synthetic["request_count"] = raw_to_notebook_count[event["request_count"]]
        projected_events.append(synthetic)
    lifecycle_snapshot = {
        "events": projected_events,
        "status": "error"
        if snapshot.get("status") == "error" and snapshot.get("stage") == "revise_notebook"
        else "ready",
        "error": deepcopy(snapshot.get("error")),
        "round": snapshot.get("round"),
    }
    if lifecycle_snapshot["status"] == "error":
        raw_error = lifecycle_snapshot["error"]
        error: dict[str, Any] = raw_error if isinstance(raw_error, dict) else {}
        operation_id = error.get("operation_id")
        if operation_id is None:
            queue = snapshot.get("notebook_queue")
            operation_id = queue[0].get("operation_id") if isinstance(queue, list) and queue else None
        if operation_id not in opids:
            _fail("M4 notebook retained error operation guard is invalid")
        operation = opids[operation_id]
        lifecycle_snapshot["error"] = {
            **error,
            "stage": "revise_notebook",
            "country": operation["country"],
            "round": operation["ordinal"] + 1,
        }
    projected_records: list[dict[str, Any]] = []
    for record in records:
        projected = deepcopy(record)
        projected["key"] = record["key"]
        projected_records.append(projected)
    _validate_attempt_lifecycle(
        lifecycle_snapshot,
        projected_records,
        synthetic_expected,
        synthetic_turns,
    )


def _validate_notebook_queue(
    snapshot: dict[str, Any],
    operations: list[dict[str, Any]],
    countries: list[str],
) -> None:
    revisions = snapshot["notebook_revisions"]
    queue = snapshot["notebook_queue"]
    if not isinstance(queue, list):
        _fail("M4 notebook queue is invalid")
    _validate_queue_suffix(queue, operations, len(revisions), countries, "M4 notebook")


def _validate_queue_suffix(
    queue: list[Any],
    operations: list[dict[str, Any]],
    revision_count: int,
    countries: list[str],
    label: str,
) -> None:
    expected = operations[revision_count:]
    if len(queue) != len(expected):
        _fail(f"{label} queue is not the exact missing suffix")
    for item, operation in zip(queue, expected):
        if not isinstance(item, dict) or set(item) != {"country", "trigger", "operation_id"}:
            _fail(f"{label} queue item fields are invalid")
        if item["country"] not in countries or item["country"] != operation["country"]:
            _fail(f"{label} queue country is invalid")
        if not _exact(item["trigger"], operation["trigger"]):
            _fail(f"{label} queue trigger is not canonical")
        if item["operation_id"] != operation["operation_id"]:
            _fail(f"{label} queue operation guard is invalid")


def _validate_notebook_requests_follow_their_trigger(
    requests: list[Any],
    operations: list[dict[str, Any]],
    economic_turns: dict[int, int],
) -> None:
    """Every notebook request follows the last economic request of its trigger.

    ``economic_turns`` maps a raw economic-request index to the index of the
    primary turn it belongs to.  A revision (or its failed attempt) is dispatched
    only after its triggering turn, or the round outcome built from the round's
    turns, is complete, so no request of that turn or an earlier one may follow it.
    """
    last_by_turn: dict[int, int] = {}
    for raw_index, turn_index in economic_turns.items():
        last_by_turn[turn_index] = max(last_by_turn.get(turn_index, -1), raw_index)
    by_operation = {operation["operation_id"]: operation for operation in operations}
    for raw_index, request in enumerate(requests):
        if not isinstance(request, dict) or request.get("stage") != "revise_notebook":
            continue
        operation = by_operation.get(request.get("operation_id"))
        if operation is None:
            continue
        floor = max(
            (last for turn, last in last_by_turn.items() if turn <= operation["turn_index"]),
            default=-1,
        )
        if raw_index <= floor:
            _fail("M4 notebook request precedes the economic requests of its trigger")


def _validate_economic_notebook_use(
    snapshot: dict[str, Any],
    operations: list[dict[str, Any]],
    turn_indices: dict[tuple[int, str], int],
) -> None:
    revisions = snapshot["notebook_revisions"]
    completed = {revision["request_index"]: revision for revision in revisions}
    accepted_before: dict[str, dict[str, Any] | None] = {}
    pending = snapshot.get("pending")
    pending_current = pending.get("current_turn") if isinstance(pending, dict) else None
    pending_identity = None
    if isinstance(pending_current, dict):
        pending_identity = (pending_current.get("round"), pending_current.get("actor"))
    economic_turns: dict[int, int] = {}
    for index, request in enumerate(snapshot["requests"]):
        if not isinstance(request, dict) or request.get("stage") not in _ECONOMIC_STAGES:
            continue
        for revision_index, revision in completed.items():
            if revision_index < index:
                accepted_before[revision["country"]] = deepcopy(revision["notebook"])
        observation = request.get("observation")
        if isinstance(observation, dict):
            if "conditions_baseline" in observation.get("rules", {}):
                _fail("M4 notebook request reveals stable baseline conditions")
            request_country = request.get("country")
            if not isinstance(request_country, str):
                _fail("M4 economic request country is invalid")
            expected_notebook = accepted_before.get(request_country)
            if "strategy_notebook" not in observation or "notebook_policy" not in observation:
                _fail("M4 economic request omits its private notebook context")
            if not _exact(observation["strategy_notebook"], expected_notebook):
                _fail("M4 economic request uses a stale or foreign notebook")
            if observation["notebook_policy"] != NOTEBOOK_POLICY:
                _fail("M4 economic request notebook policy is invalid")
            if not _exact(observation.get("reserve_objective"), public_reserve_objective(observation["own_state"])):
                _fail("M4 economic request public reserve objective is invalid")
            round_number = observation.get("round")
            initiator = request_country
            if request.get("stage") == "respond":
                offer = observation.get("offer")
                candidate = offer.get("initiator") if isinstance(offer, dict) else None
                if not isinstance(candidate, str):
                    _fail("M4 economic request turn identity is invalid")
                initiator = candidate
        elif observation is None:
            round_number = request.get("round")
            candidate = request.get("actor")
            if not isinstance(candidate, str):
                _fail("M4 economic request turn identity is invalid")
            initiator = candidate
        else:
            _fail("M4 economic request observation is invalid")
        if not isinstance(round_number, int) or not isinstance(initiator, str):
            _fail("M4 economic request turn identity is invalid")
        turn_index = turn_indices.get((round_number, initiator))
        if turn_index is None:
            if pending_identity != (round_number, initiator):
                _fail("M4 economic request turn identity is not canonical")
            turn_index = len(snapshot["turns"])
        economic_turns[index] = turn_index
        for operation in operations:
            if operation["turn_index"] < turn_index:
                needed = operation["ordinal"] + 1
                if len([revision for revision in revisions if revision["request_index"] < index]) < needed:
                    _fail("M4 economic request follows an incomplete notebook trigger")
    _validate_notebook_requests_follow_their_trigger(snapshot["requests"], operations, economic_turns)


def _automatic_retry_count(requests: list[Any]) -> int:
    """Count recorded transport retries without collapsing notebook requests."""
    count = 0
    for request in requests:
        if not isinstance(request, dict):
            _fail("M4 request record is invalid")
        automatic_retry = request.get("automatic_retry", False)
        if type(automatic_retry) is not bool:
            _fail("M4 request automatic retry classification is invalid")
        if automatic_retry and request.get("dispatched") is not False:
            count += 1
    return count


def _validate_retained_automatic_retry_count(snapshot: dict[str, Any]) -> None:
    """Validate the raw global retry count before projecting away notebooks."""
    if snapshot.get("status") != "error":
        return
    error = snapshot.get("error")
    requests = snapshot.get("requests")
    if not isinstance(error, dict) or not isinstance(requests, list):
        _fail("M4 retained error retry count is invalid")
    count = _automatic_retry_count(requests)
    if type(error.get("automatic_retries")) is not int or error["automatic_retries"] != count:
        _fail("M4 retained automatic retry failure count is inconsistent")


def _project_economic_snapshot(snapshot: dict[str, Any], config: M4NotebookEpisodeConfig) -> dict[str, Any]:
    projected = deepcopy(snapshot)
    schema_version = 6 if config.scenario == "changing" else 5
    projected["schema_version"] = schema_version
    projected["config"] = _base_m4_config(config)
    metadata = projected.get("metadata", {})
    metadata.update(
        {
            "config_version": schema_version,
            "rules_version": "M4",
            "observation_version": schema_version + 1,
            "schemas_version": schema_version,
            "action_version": schema_version,
            "prompt_version": PROMPT_VERSIONS["M4-changing" if config.scenario == "changing" else "M4"],
        }
    )
    projected["metadata"] = metadata
    projected.pop("notebooks", None)
    projected.pop("notebook_revisions", None)
    projected.pop("notebook_queue", None)
    raw_requests = snapshot.get("requests", [])
    projected_requests: list[dict[str, Any]] = []
    raw_to_projected: dict[int, int] = {}
    for raw_index, request in enumerate(raw_requests):
        if request.get("stage") not in _ECONOMIC_STAGES:
            continue
        value = deepcopy(request)
        value.pop("operation_id", None)
        if isinstance(value.get("observation"), dict):
            value["observation"] = _copy_without_notebook(value["observation"])
            value["observation"].pop("reserve_objective", None)
            if config.scenario == "stable":
                # Version 5 advertised its stable baseline; version 7 supplies
                # the same general briefing as changing runs. This projection
                # restores only the legacy field for economic reconstruction.
                value["observation"]["rules"]["conditions_baseline"] = (
                    "The stable M4 episode keeps the initial condition profiles unchanged."
                )
        raw_to_projected[raw_index] = len(projected_requests)
        projected_requests.append(value)
    projected["requests"] = projected_requests
    if isinstance(projected.get("error"), dict):
        projected["error"]["automatic_retries"] = _automatic_retry_count(projected_requests)
    if config.scenario == "stable":
        _project_stable_preferences(projected)
    events: list[dict[str, Any]] = []
    for event in snapshot.get("events", []):
        if not isinstance(event, dict):
            _fail("M4 notebook event record is invalid")
        if event.get("stage") == "revise_notebook":
            continue
        if event.get("type") not in _ECONOMIC_EVENTS:
            _fail("M4 notebook event type is invalid")
        value = deepcopy(event)
        value.pop("operation_id", None)
        if value.get("type") in {"stage_error", "stage_retry"}:
            raw_count_value = value.get("request_count")
            if type(raw_count_value) is not int:
                _fail("M4 economic lifecycle request count is invalid")
            raw_count = raw_count_value
            value["request_count"] = sum(
                1 for raw_index in raw_to_projected if raw_index < raw_count
            )
        events.append(value)
    projected["events"] = normalize_maturity_order(
        events, [country.code for country in config.countries]
    )
    if snapshot.get("status") == "error" and snapshot.get("stage") == "revise_notebook":
        projected["status"] = "ready"
        projected["stage"] = "ready"
        projected["error"] = None
    elif snapshot.get("stage") == "revise_notebook":
        projected["stage"] = "ready"
    return projected


def _project_stable_preferences(value: Any) -> None:
    """Check new stable own fields before restoring the historical state shape."""
    if isinstance(value, dict):
        if {"name", "credits", "reserves", "production", "needs", "investments"}.issubset(value):
            if not _exact(value.get("reserve_weights"), {"food": 0, "energy": 0}) or not _exact(value.get("condition_changes"), []):
                _fail("M4 stable notebook preference state is invalid")
            value.pop("reserve_weights")
            value.pop("condition_changes")
        for child in value.values():
            _project_stable_preferences(child)
    elif isinstance(value, list):
        for child in value:
            _project_stable_preferences(child)


def _validate_notebook_snapshot_v7(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate a schema 7 notebook trace and return its original raw snapshot."""
    try:
        if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 7:
            _fail("M4 notebook trace schema version is invalid")
        _validate_metadata(snapshot)
        raw_config = snapshot.get("config")
        config = config_from_dict(raw_config) if isinstance(raw_config, dict) else None
        if not isinstance(config, M4NotebookEpisodeConfig) or not _exact(config.as_dict(), raw_config):
            _fail("M4 notebook trace configuration is invalid")
        assert isinstance(config, M4NotebookEpisodeConfig)
        countries = [country.code for country in config.countries]
        for key in ("notebooks", "notebook_revisions", "notebook_queue"):
            if key not in snapshot:
                _fail(f"M4 notebook trace {key} is missing")
        notebooks = snapshot["notebooks"]
        if not isinstance(notebooks, dict) or set(notebooks) != set(countries):
            _fail("M4 notebook state is invalid")
        if not _valid_run_id(snapshot.get("run_id")):
            _fail("M4 notebook trace identity is invalid")
        if snapshot.get("source_mode") not in {"live", "scripted-test"} or snapshot.get("mode") not in {
            "live", "scripted-test", "replay"
        }:
            _fail("M4 notebook trace mode is invalid")
        if snapshot.get("status") not in {"ready", "error", "complete"} or snapshot.get("stage") not in {
            "ready", "forecast", "select", "respond", "revise_notebook"
        }:
            _fail("M4 notebook trace stage/status is invalid")
        if not _integer(snapshot.get("round"), 1) or snapshot["round"] > config.rounds + 1:
            _fail("M4 notebook trace round progress is invalid")
        if snapshot.get("status") == "complete" and snapshot["round"] != config.rounds + 1:
            _fail("M4 notebook completion is inconsistent")
        if (snapshot.get("status") == "error") != isinstance(snapshot.get("error"), dict):
            _fail("M4 notebook error state is inconsistent")
        operations, turn_indices = _canonical_operations(snapshot, config)
        accepted, revision_request_indices = _validate_notebook_records(
            snapshot, operations, countries
        )
        _validate_notebook_queue(snapshot, operations, countries)
        if snapshot["notebook_queue"]:
            pending = snapshot.get("pending")
            if not isinstance(pending, dict) or pending.get("current_turn") is not None:
                _fail("M4 notebook queue cannot coexist with a pending primary turn")
        for country in countries:
            if not _exact(notebooks[country], accepted[country]):
                _fail("M4 notebook private state does not match its latest revision")
        records = _request_records(snapshot, operations, revision_request_indices)
        _validate_notebook_lifecycle(snapshot, operations, records)
        _validate_economic_notebook_use(snapshot, operations, turn_indices)
        _validate_retained_automatic_retry_count(snapshot)
        if snapshot.get("status") == "error" and snapshot.get("stage") == "revise_notebook":
            error = snapshot["error"]
            last = snapshot["requests"][-1]
            for field in ("stage", "country", "message", "category", "retryable", "retry_after_seconds"):
                if not _exact(error.get(field), last.get(field)):
                    _fail(f"M4 notebook retained failure {field} is inconsistent")
            failures = [event for event in snapshot["events"] if event.get("type") == "stage_error"]
            if not failures or error.get("kind") != failures[-1].get("kind"):
                _fail("M4 notebook retained failure kind is inconsistent")
            opid = error.get("operation_id")
            if opid is not None and opid != snapshot["notebook_queue"][0]["operation_id"]:
                _fail("M4 notebook retained error operation is not the queue head")
        projected = _project_economic_snapshot(snapshot, config)
        validate_m3_snapshot(projected)
        return snapshot
    except ValueError:
        raise
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise ValueError("M4 notebook trace structure is invalid") from exc


def _validate_metadata_v8(snapshot: dict[str, Any], schema_version: int = 8) -> None:
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict):
        _fail("M4 full notebook trace metadata is invalid")
    expected = {
        "config_version": schema_version,
        "rules_version": "M4",
        "observation_version": schema_version + 1,
        "schemas_version": schema_version,
        "action_version": schema_version,
        "prompt_version": PROMPT_VERSIONS[M4_PROMPT_KEYS[schema_version]],
    }
    for key, value in expected.items():
        if not _exact(metadata.get(key), value):
            _fail(f"M4 full notebook trace metadata {key} is invalid")


def _round_end_state(
    snapshot: dict[str, Any], round_number: int, country: str
) -> dict[str, Any]:
    """Reconstruct the private state observed at round end.

    The last economic turn contains the post-settlement world.  Consumption is
    recorded separately in the round outcome, so only the closing reserves and
    credits are overlaid here; production, needs, investments and condition
    notices remain the engine's state from the final turn.
    """
    rounds = snapshot.get("rounds")
    turns = snapshot.get("turns")
    if not isinstance(rounds, list) or not isinstance(turns, list):
        _fail("M4 round-end evidence is incomplete")
    matching = [item for item in rounds if isinstance(item, dict) and item.get("round") == round_number]
    if len(matching) != 1:
        _fail("M4 round-end evidence has no unique economic outcome")
    outcome = matching[0].get("countries", {}).get(country)
    if not isinstance(outcome, dict):
        _fail("M4 round-end country outcome is invalid")
    final_turns = [turn for turn in turns if isinstance(turn, dict) and turn.get("round") == round_number]
    if not final_turns or not isinstance(final_turns[-1].get("after"), dict):
        _fail("M4 round-end evidence lacks a final turn state")
    state = final_turns[-1]["after"].get(country)
    if not isinstance(state, dict):
        _fail("M4 round-end evidence lacks the country state")
    closing = outcome.get("closing_reserves")
    credits = outcome.get("credits")
    if not isinstance(closing, dict) or not isinstance(credits, int) or isinstance(credits, bool):
        _fail("M4 round-end closing state is invalid")
    result = deepcopy(state)
    result["reserves"] = deepcopy(closing)
    result["credits"] = credits
    return result


def _canonical_operations_v8(
    snapshot: dict[str, Any], config: M4FullNotebookEpisodeConfig
) -> tuple[list[dict[str, Any]], dict[tuple[int, str], int]]:
    """Interleave interaction and round-end notebook operations chronologically."""
    turns = snapshot.get("turns")
    rounds = snapshot.get("rounds")
    if not isinstance(turns, list) or not isinstance(rounds, list):
        _fail("M4 full notebook economic records are invalid")
    countries = [country.code for country in config.countries]
    storage = isinstance(config, M4WorldEpisodeConfig)
    turn_indices: dict[tuple[int, str], int] = {}
    last_by_round: dict[int, int] = {}
    for index, turn in enumerate(turns):
        if not isinstance(turn, dict):
            _fail("M4 full notebook turn is invalid")
        round_number = turn.get("round")
        actor = turn.get("actor")
        if type(round_number) is not int or not isinstance(actor, str):
            _fail("M4 full notebook turn identity is invalid")
        key = (round_number, actor)
        if key in turn_indices:
            _fail("M4 full notebook turn identity is duplicated")
        turn_indices[key] = index
        if round_number < 1:
            _fail("M4 full notebook turn round is invalid")
        last_by_round[round_number] = index

    operations: list[dict[str, Any]] = []

    def add_operation(
        *,
        turn_index: int,
        country: str,
        trigger: dict[str, Any],
        state: dict[str, Any],
        turn_prefix: list[dict[str, Any]],
        own_evidence: list[dict[str, Any]],
    ) -> None:
        operations.append(
            {
                "ordinal": len(operations),
                "turn_index": turn_index,
                "turn_prefix": deepcopy(turn_prefix),
                "country": country,
                "trigger": deepcopy(trigger),
                "operation_id": _notebook_operation_id(trigger, country),
                "state": deepcopy(state),
                "own_evidence": deepcopy(own_evidence),
                "observation": None,
                "schema": notebook_schema(),
            }
        )

    completed_by_round = {
        item.get("round"): item for item in rounds if isinstance(item, dict)
    }
    for index, turn in enumerate(turns):
        try:
            trigger = interaction_trigger(turn, index)
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("M4 full notebook interaction trigger is invalid") from exc
        if trigger is not None:
            try:
                participants = revision_participants(turn)
            except (KeyError, TypeError, IndexError) as exc:
                raise ValueError("M4 full notebook participant set is invalid") from exc
            state_by_country = turn.get("after")
            if not isinstance(state_by_country, dict):
                _fail("M4 full notebook interaction lacks the participant after-state")
            prior_rounds = [
                deepcopy(record)
                for number, record in completed_by_round.items()
                if isinstance(number, int) and number < trigger["round"]
            ]
            for country in participants:
                state = state_by_country.get(country)
                if not isinstance(state, dict):
                    _fail("M4 full notebook interaction lacks the participant after-state")
                add_operation(
                    turn_index=index,
                    country=country,
                    trigger=trigger,
                    state=state,
                    turn_prefix=turns[: index + 1],
                    own_evidence=observed_own_facts(state, prior_rounds, country, storage=storage),
                )
        round_number = turn.get("round")
        if (
            round_number in completed_by_round
            and last_by_round.get(round_number) == index
        ):
            trigger_base = {
                "evidence_id": f"round-end:{round_number}:{{country}}",
                "kind": "round_end",
                "round": round_number,
                "action_id": "ROUND_END",
            }
            for country in countries:
                trigger = {
                    **trigger_base,
                    "evidence_id": f"round-end:{round_number}:{country}",
                    "actor": country,
                }
                state = _round_end_state(snapshot, round_number, country)
                add_operation(
                    turn_index=index,
                    country=country,
                    trigger=trigger,
                    state=state,
                    turn_prefix=turns[: index + 1],
                    own_evidence=observed_own_facts(
                        state, [deepcopy(completed_by_round[round_number])], country,
                        storage=storage,
                    ),
                )
    return operations, turn_indices


def _validate_notebook_records_v8(
    snapshot: dict[str, Any],
    operations: list[dict[str, Any]],
    countries: list[str],
) -> tuple[dict[str, dict[str, Any] | None], list[dict[str, Any]]]:
    revisions = snapshot.get("notebook_revisions")
    requests = snapshot.get("requests")
    if not isinstance(revisions, list) or not isinstance(requests, list):
        _fail("M4 full notebook revision records are invalid")
    if len(revisions) > len(operations):
        _fail("M4 full notebook revisions exceed the completed operation prefix")
    accepted: dict[str, dict[str, Any] | None] = {country: None for country in countries}
    operation_records: list[dict[str, Any]] = []
    revision_request_indices: set[int] = set()
    opids = {operation["operation_id"]: operation for operation in operations}

    for ordinal, operation in enumerate(operations):
        country = operation["country"]
        try:
            operation["observation"] = _with_policy(snapshot, revision_observation(
                country,
                operation["state"],
                accepted[country],
                operation["turn_prefix"],
                operation["trigger"],
                own_evidence=operation["own_evidence"],
                storage=snapshot.get("schema_version") == 9,
            ))
        except (KeyError, TypeError, IndexError) as exc:
            raise ValueError("M4 full notebook revision observation cannot be reconstructed") from exc
        operation["schema"] = notebook_schema()
        if ordinal >= len(revisions):
            continue
        revision = revisions[ordinal]
        content = _validate_revision_shape(
            revision,
            operation,
            len(requests),
            {
                key: sum(
                    1
                    for item in revisions[:ordinal]
                    if isinstance(item, dict) and item.get("country") == key
                )
                for key in countries
            },
        )
        accepted[country] = content
        request_index = revision["request_index"]
        revision_request_indices.add(request_index)

    if len(revision_request_indices) != len(revisions):
        _fail("M4 full notebook revisions reuse a request index")

    next_ordinal = 0
    accepted_ordinals: set[int] = set()
    for raw_index, request in enumerate(requests):
        if not isinstance(request, dict):
            _fail("M4 full notebook request record is invalid")
        if request.get("stage") not in _ECONOMIC_STAGES | {"revise_notebook"}:
            _fail("M4 full notebook request stage is invalid")
        if request.get("stage") != "revise_notebook":
            continue
        operation_id = request.get("operation_id")
        if not isinstance(operation_id, str) or operation_id not in opids:
            _fail("M4 full notebook request has an unknown operation guard")
        operation = opids[operation_id]
        ordinal = operation["ordinal"]
        if ordinal > next_ordinal or ordinal in accepted_ordinals:
            _fail("M4 full notebook requests are not FIFO")
        if request.get("country") != operation["country"]:
            _fail("M4 full notebook request country is invalid")
        if request.get("status") not in {"ok", "error"}:
            _fail("M4 full notebook request status is invalid")
        engine = _request_is_engine(request)
        valid = False
        repairable = False
        if engine:
            if (
                request.get("status") != "error"
                or request.get("origin") != "engine"
                or request.get("model") != "engine"
                or not isinstance(request.get("message"), str)
                or not request["message"]
                or request.get("round") != operation["trigger"]["round"]
                or request.get("actor") != operation["trigger"]["actor"]
            ):
                _fail("M4 full notebook engine diagnostic is invalid")
        else:
            if not isinstance(request.get("observation"), dict) or not isinstance(request.get("schema"), dict):
                _fail("M4 full notebook request observation/schema is invalid")
            if not _exact(request["observation"], operation["observation"]):
                _fail("M4 full notebook request observation is not canonical")
            if not _exact(request["schema"], operation["schema"]):
                _fail("M4 full notebook request schema is not canonical")
            if request.get("status") == "error":
                if request.get("result") is not None or not isinstance(request.get("message"), str):
                    _fail("M4 full notebook failed request is invalid")
                if not isinstance(request.get("invalid_output"), bool):
                    _fail("M4 full notebook failed request classification is invalid")
                message = request["message"].lower()
                repairable = request["invalid_output"] or "malformed json" in message or "non-object json" in message
            else:
                try:
                    result = validate_notebook(
                        request.get("result"),
                        operation["observation"]["observable_evidence_ids"],
                        operation["observation"].get("character_limit"),
                    )
                except Exception:
                    repairable = True
                else:
                    valid = True
                    if ordinal >= len(revisions):
                        _fail("M4 full notebook valid output was not committed")
                    revision = revisions[ordinal]
                    if revision.get("request_index") != raw_index:
                        _fail("M4 full notebook valid output has the wrong request provenance")
                    if not _exact(result, revision.get("notebook")):
                        _fail("M4 full notebook valid output does not match its revision")
        if valid:
            accepted_ordinals.add(ordinal)
            next_ordinal += 1
        operation_records.append(
            {
                "raw_index": raw_index,
                "key": (ordinal, "revise_notebook"),
                "request": request,
                "engine": engine,
                "valid": valid,
                "repairable": repairable,
            }
        )
    if accepted_ordinals != set(range(len(revisions))):
        _fail("M4 full notebook revision lacks a unique successful request")
    return accepted, operation_records


def _validate_notebook_lifecycle_v8(
    snapshot: dict[str, Any], operations: list[dict[str, Any]], records: list[dict[str, Any]]
) -> None:
    if not records and any(
        isinstance(event, dict) and event.get("stage") == "revise_notebook"
        for event in snapshot.get("events", [])
    ):
        _fail("M4 full notebook lifecycle has no request records")
    opids = {operation["operation_id"]: operation for operation in operations}
    synthetic_expected = {
        (operation["ordinal"], "revise_notebook"): (
            operation["observation"], operation["schema"]
        )
        for operation in operations
    }
    synthetic_turns = {
        (operation["trigger"]["round"], f"notebook:{operation['operation_id']}"): operation["ordinal"]
        for operation in operations
    }
    record_by_raw = {record["raw_index"]: record for record in records}
    raw_to_notebook: dict[int, int] = {}
    count = 0
    for raw_index in range(len(snapshot.get("requests", [])) + 1):
        raw_to_notebook[raw_index] = count
        if raw_index in record_by_raw:
            count += 1
    projected_events: list[dict[str, Any]] = []
    for event in snapshot.get("events", []):
        if not isinstance(event, dict) or event.get("stage") != "revise_notebook":
            continue
        operation_id = event.get("operation_id")
        if not isinstance(operation_id, str) or operation_id not in opids:
            _fail("M4 full notebook lifecycle event operation guard is invalid")
        operation = opids[operation_id]
        fields = {"type", "round", "actor", "stage", "country", "operation_id", "request_count"}
        if event.get("type") == "stage_error":
            fields.add("kind")
        if set(event) != fields:
            _fail("M4 full notebook lifecycle event fields are invalid")
        if (
            event.get("country") != operation["country"]
            or event.get("actor") != operation["trigger"]["actor"]
            or event.get("round") != operation["trigger"]["round"]
        ):
            _fail("M4 full notebook lifecycle event participant is invalid")
        request_count = event.get("request_count")
        if type(request_count) is not int or not 1 <= request_count <= len(snapshot.get("requests", [])):
            _fail("M4 full notebook lifecycle event request count is invalid")
        if event.get("type") not in {"stage_error", "stage_retry"}:
            _fail("M4 full notebook lifecycle event type is invalid")
        if event.get("type") == "stage_error" and event.get("kind") not in {
            "model", "engine", "settlement_error", "interruption"
        }:
            _fail("M4 full notebook lifecycle error kind is invalid")
        projected = {key: value for key, value in event.items() if key != "operation_id"}
        projected["actor"] = f"notebook:{operation_id}"
        projected["round"] = operation["trigger"]["round"]
        projected["request_count"] = raw_to_notebook[request_count]
        projected_events.append(projected)
    status = snapshot.get("status")
    error = deepcopy(snapshot.get("error"))
    lifecycle_snapshot: dict[str, Any] = {
        "events": projected_events,
        "status": "error" if status == "error" and snapshot.get("stage") == "revise_notebook" else "ready",
        "error": error,
        "round": snapshot.get("round"),
    }
    if lifecycle_snapshot["status"] == "error":
        error_dict = error if isinstance(error, dict) else {}
        operation_id = error_dict.get("operation_id")
        queue = snapshot.get("notebook_queue")
        if operation_id is None and isinstance(queue, list) and queue:
            operation_id = queue[0].get("operation_id")
        if operation_id not in opids:
            _fail("M4 full notebook retained error operation guard is invalid")
        operation = opids[operation_id]
        lifecycle_snapshot["round"] = operation["trigger"]["round"]
        lifecycle_snapshot["error"] = {
            **error_dict,
            "stage": "revise_notebook",
            "country": operation["country"],
        }
    _validate_attempt_lifecycle(
        lifecycle_snapshot, records, synthetic_expected, synthetic_turns
    )


def _validate_notebook_queue_v8(
    snapshot: dict[str, Any], operations: list[dict[str, Any]], countries: list[str]
) -> None:
    revisions = snapshot.get("notebook_revisions")
    queue = snapshot.get("notebook_queue")
    if not isinstance(revisions, list) or not isinstance(queue, list):
        _fail("M4 full notebook queue is invalid")
    _validate_queue_suffix(queue, operations, len(revisions), countries, "M4 full notebook")
    if queue:
        pending = snapshot.get("pending")
        if isinstance(pending, dict) and pending.get("current_turn") is not None:
            _fail("M4 full notebook queue cannot coexist with a pending primary turn")


def _validate_economic_notebook_use_v8(
    snapshot: dict[str, Any],
    operations: list[dict[str, Any]],
    turn_indices: dict[tuple[int, str], int],
) -> None:
    revisions = snapshot.get("notebook_revisions", [])
    requests = snapshot.get("requests", [])
    if not isinstance(revisions, list) or not isinstance(requests, list):
        _fail("M4 full notebook request records are invalid")
    accepted_before: dict[str, dict[str, Any] | None] = {}
    pending = snapshot.get("pending")
    pending_current = pending.get("current_turn") if isinstance(pending, dict) else None
    pending_identity = None
    if isinstance(pending_current, dict):
        pending_identity = (pending_current.get("round"), pending_current.get("actor"))
    economic_turns: dict[int, int] = {}
    for index, request in enumerate(requests):
        if not isinstance(request, dict) or request.get("stage") not in _ECONOMIC_STAGES:
            continue
        initiator: Any = None
        for revision in revisions:
            if not isinstance(revision, dict) or revision.get("request_index", -1) >= index:
                continue
            country = revision.get("country")
            if isinstance(country, str):
                accepted_before[country] = deepcopy(revision.get("notebook"))
        observation = request.get("observation")
        if isinstance(observation, dict):
            if "conditions_baseline" in observation.get("rules", {}):
                _fail("M4 full notebook request reveals stable baseline conditions")
            request_country = request.get("country")
            if not isinstance(request_country, str):
                _fail("M4 full notebook economic request country is invalid")
            expected_notebook = accepted_before.get(request_country)
            if "strategy_notebook" not in observation or "notebook_policy" not in observation:
                _fail("M4 full notebook economic request omits its private notebook context")
            if not _exact(observation["strategy_notebook"], expected_notebook):
                _fail("M4 full notebook economic request uses a stale or foreign notebook")
            if observation["notebook_policy"] != NOTEBOOK_POLICY:
                _fail("M4 full notebook economic request notebook policy is invalid")
            if not _exact(
                observation.get("reserve_objective"),
                public_reserve_objective(observation["own_state"]),
            ):
                _fail("M4 full notebook economic request public reserve objective is invalid")
            round_number = observation.get("round")
            initiator = request_country
            if request.get("stage") == "respond":
                offer = observation.get("offer")
                candidate = offer.get("initiator") if isinstance(offer, dict) else None
                if not isinstance(candidate, str):
                    _fail("M4 full notebook economic request turn identity is invalid")
                initiator = candidate
        elif observation is None:
            round_number = request.get("round")
            actor_value = request.get("actor")
            initiator = actor_value if isinstance(actor_value, str) else None
            if not isinstance(initiator, str):
                _fail("M4 full notebook economic request turn identity is invalid")
        else:
            _fail("M4 full notebook economic request observation is invalid")
        if not isinstance(round_number, int) or not isinstance(initiator, str):
            _fail("M4 full notebook economic request turn identity is invalid")
        turn_index = turn_indices.get((round_number, initiator))
        if turn_index is None:
            if pending_identity != (round_number, initiator):
                _fail("M4 full notebook economic request turn identity is not canonical")
            turn_index = len(snapshot.get("turns", []))
        economic_turns[index] = turn_index
        needed = sum(
            1
            for operation in operations
            if operation["turn_index"] < turn_index
        )
        accepted_count = sum(
            1
            for revision in revisions
            if isinstance(revision, dict) and revision.get("request_index", -1) < index
        )
        if accepted_count < needed:
            _fail("M4 full notebook economic request follows an incomplete notebook trigger")
    _validate_notebook_requests_follow_their_trigger(requests, operations, economic_turns)


def _project_economic_snapshot_v8(
    snapshot: dict[str, Any], config: M4FullNotebookEpisodeConfig
) -> dict[str, Any]:
    projected = deepcopy(snapshot)
    schema_version = 6 if config.scenario == "changing" else 5
    projected["schema_version"] = schema_version
    projected["config"] = _base_m4_config(config)
    metadata = projected.get("metadata", {})
    metadata.update(
        {
            "config_version": schema_version,
            "rules_version": "M4",
            "observation_version": schema_version + 1,
            "schemas_version": schema_version,
            "action_version": schema_version,
            "prompt_version": PROMPT_VERSIONS[
                "M4-changing" if config.scenario == "changing" else "M4"
            ],
        }
    )
    projected["metadata"] = metadata
    for key in (
        "notebooks",
        "notebook_revisions",
        "notebook_queue",
        "economic_rounds_completed",
        "notebook_rounds_completed",
    ):
        projected.pop(key, None)
    projected.pop("event_seed_reuse", None)
    raw_requests = projected.get("requests", [])
    projected_requests: list[dict[str, Any]] = []
    raw_to_projected: dict[int, int] = {}
    for raw_index, request in enumerate(raw_requests):
        if not isinstance(request, dict) or request.get("stage") not in _ECONOMIC_STAGES:
            continue
        value = deepcopy(request)
        value.pop("operation_id", None)
        if isinstance(value.get("observation"), dict):
            value["observation"] = _copy_without_notebook(value["observation"])
            value["observation"].pop("reserve_objective", None)
            if isinstance(config, M4WorldEpisodeConfig):
                # Version 9 fields are checked here; the economic projection
                # reconstructs the remaining observation exactly.
                value["observation"] = strip_world_observation(value["observation"])
            if config.scenario == "stable":
                value["observation"]["rules"]["conditions_baseline"] = (
                    "The stable M4 episode keeps the initial condition profiles unchanged."
                )
        raw_to_projected[raw_index] = len(projected_requests)
        projected_requests.append(value)
    projected["requests"] = projected_requests
    if isinstance(projected.get("error"), dict):
        projected["error"]["automatic_retries"] = _automatic_retry_count(projected_requests)
    if config.scenario == "stable":
        _project_stable_preferences(projected)
    events: list[dict[str, Any]] = []
    for event in snapshot.get("events", []):
        if not isinstance(event, dict):
            _fail("M4 full notebook event record is invalid")
        if event.get("stage") == "revise_notebook" or event.get("type") == "round_feedback_completed":
            continue
        if event.get("type") not in _ECONOMIC_EVENTS:
            _fail("M4 full notebook event type is invalid")
        value = deepcopy(event)
        value.pop("operation_id", None)
        if value.get("type") in {"stage_error", "stage_retry"}:
            raw_count_value = value.get("request_count")
            if type(raw_count_value) is not int:
                _fail("M4 economic lifecycle request count is invalid")
            value["request_count"] = sum(
                1 for raw_index in raw_to_projected if raw_index < raw_count_value
            )
        events.append(value)
    # A trace resumed after JSON serialization may record simultaneous maturities
    # in serialized country order; only the comparison copy is normalized.
    events = normalize_maturity_order(events, [country.code for country in config.countries])
    projected["events"] = events
    queue = snapshot.get("notebook_queue")
    current_notebook_trigger = (
        queue[0].get("trigger")
        if isinstance(queue, list) and queue and isinstance(queue[0], dict)
        else None
    )
    round_feedback_checkpoint = (
        snapshot.get("stage") == "revise_notebook"
        and isinstance(current_notebook_trigger, dict)
        and current_notebook_trigger.get("kind") == "round_end"
    )
    feedback_state = round_feedback_checkpoint or (
        snapshot.get("stage") != "revise_notebook"
        and config.rounds == len(snapshot.get("rounds", []))
    )
    interaction_notebook_checkpoint = (
        snapshot.get("stage") == "revise_notebook" and not round_feedback_checkpoint
    )
    if interaction_notebook_checkpoint:
        # The notebook failure is between primary turns.  Replay/resume of the
        # economic projection must expose a ready checkpoint while retaining
        # the turn cursor, order and round state that the engine saved.
        projected["status"] = "ready"
        projected["stage"] = "ready"
        projected["error"] = None
    elif feedback_state:
        projected["status"] = "complete" if len(snapshot.get("rounds", [])) == config.rounds else "ready"
        projected["stage"] = "ready"
        projected["error"] = None
        projected["pending"] = None
        projected["turn_order"] = []
        projected["round"] = len(snapshot.get("rounds", [])) + 1
    return projected


def _validate_full_notebook_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate schema 8 or 9, including the post-consumption notebook phase.

    Schema 9 is schema 8 in the ADR 0032 world with ADR 0033 storage capacity.
    """
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") not in _FULL_NOTEBOOK_VERSIONS:
        _fail("M4 full notebook trace schema version is invalid")
    schema_version = snapshot["schema_version"]
    if type(schema_version) is not int:
        _fail("M4 full notebook trace schema version is invalid")
    _validate_metadata_v8(snapshot, schema_version)
    raw_config = snapshot.get("config")
    config = config_from_dict(raw_config) if isinstance(raw_config, dict) else None
    if (
        not isinstance(config, M4FullNotebookEpisodeConfig)
        or isinstance(config, M4WorldEpisodeConfig) != (schema_version == 9)
        or isinstance(config, M4PhasesEpisodeConfig)
        or not _exact(config.as_dict(), raw_config)
    ):
        _fail("M4 full notebook trace configuration is invalid")
    countries = [country.code for country in config.countries]
    for key in ("notebooks", "notebook_revisions", "notebook_queue"):
        if key not in snapshot:
            _fail(f"M4 full notebook trace {key} is missing")
    notebooks = snapshot["notebooks"]
    if not isinstance(notebooks, dict) or set(notebooks) != set(countries):
        _fail("M4 full notebook state is invalid")
    if not _valid_run_id(snapshot.get("run_id")):
        _fail("M4 full notebook trace identity is invalid")
    if snapshot.get("source_mode") not in {"live", "scripted-test"} or snapshot.get("mode") not in {
        "live", "scripted-test", "replay"
    }:
        _fail("M4 full notebook trace mode is invalid")
    if snapshot.get("status") not in {"ready", "error", "complete"} or snapshot.get("stage") not in {
        "ready", "forecast", "select", "respond", "revise_notebook"
    }:
        _fail("M4 full notebook trace stage/status is invalid")
    if not _integer(snapshot.get("round"), 1) or snapshot["round"] > config.rounds + 1:
        _fail("M4 full notebook trace round progress is invalid")
    if snapshot.get("status") == "error" and not isinstance(snapshot.get("error"), dict):
        _fail("M4 full notebook error state is inconsistent")
    if snapshot.get("status") != "error" and snapshot.get("error") is not None:
        _fail("M4 full notebook error state is inconsistent")
    if type(snapshot.get("economic_rounds_completed")) is not int or snapshot["economic_rounds_completed"] != len(snapshot.get("rounds", [])):
        _fail("M4 economic round count is invalid")
    done_events = [
        event for event in snapshot.get("events", [])
        if isinstance(event, dict) and event.get("type") == "round_feedback_completed"
    ]
    if type(snapshot.get("notebook_rounds_completed")) is not int or snapshot["notebook_rounds_completed"] != len(done_events):
        _fail("M4 notebook round count is invalid")
    for number, event in enumerate(done_events, 1):
        if set(event) != {"type", "round", "countries"} or event["round"] != number or event["countries"] != countries:
            _fail("M4 round feedback completion chronology is invalid")
    if snapshot["notebook_rounds_completed"] > snapshot["economic_rounds_completed"]:
        _fail("M4 notebook rounds exceed economic rounds")
    if snapshot.get("status") == "complete" and snapshot["notebook_rounds_completed"] != config.rounds:
        _fail("M4 completion requires final round feedback")
    if snapshot.get("status") == "complete" and snapshot.get("round") != config.rounds + 1:
        _fail("M4 full notebook completion round is invalid")
    if snapshot.get("status") == "complete" and snapshot.get("stage") != "ready":
        _fail("M4 full notebook completion stage is invalid")
    if (
        snapshot["economic_rounds_completed"] == config.rounds
        and snapshot.get("status") != "complete"
        and snapshot.get("stage") != "revise_notebook"
        and not snapshot.get("notebook_queue")
    ):
        _fail("M4 final economic round must finish notebook feedback")

    operations, turn_indices = _canonical_operations_v8(snapshot, config)
    accepted, records = _validate_notebook_records_v8(snapshot, operations, countries)
    _validate_notebook_queue_v8(snapshot, operations, countries)
    if snapshot.get("status") == "complete":
        if snapshot.get("notebook_queue"):
            _fail("M4 full notebook completion retains a pending operation")
        if len(snapshot.get("notebook_revisions", [])) != len(operations):
            _fail("M4 full notebook completion lacks an accepted operation")
    # Completion events are valid only after every country in that round has a
    # committed revision.  This is checked after canonical operations exist.
    for event in done_events:
        required_ordinals = {
            operation["ordinal"]
            for operation in operations
            if operation["trigger"]["kind"] == "round_end"
            and operation["trigger"]["round"] == event["round"]
        }
        if any(ordinal >= len(snapshot["notebook_revisions"]) for ordinal in required_ordinals):
            _fail("M4 round feedback completion precedes accepted revisions")
        event_position = next(
            index
            for index, candidate in enumerate(snapshot.get("events", []))
            if candidate is event
        )
        preceding_feedback_events = [
            index
            for index, candidate in enumerate(snapshot.get("events", []))
            if isinstance(candidate, dict)
            and candidate.get("stage") == "revise_notebook"
            and candidate.get("round") == event["round"]
        ]
        if preceding_feedback_events and event_position <= max(preceding_feedback_events):
            _fail("M4 round feedback completion event is out of order")
    for country in countries:
        if not _exact(notebooks[country], accepted[country]):
            _fail("M4 full notebook private state does not match its latest revision")
    _validate_notebook_lifecycle_v8(snapshot, operations, records)
    _validate_economic_notebook_use_v8(snapshot, operations, turn_indices)
    _validate_retained_automatic_retry_count(snapshot)
    if snapshot.get("status") == "error" and snapshot.get("stage") == "revise_notebook":
        error = snapshot["error"]
        requests = snapshot.get("requests", [])
        if not requests or not isinstance(requests[-1], dict):
            _fail("M4 full notebook retained failure has no final request")
        last = requests[-1]
        for field in (
            "stage",
            "country",
            "message",
            "category",
            "retryable",
            "retry_after_seconds",
        ):
            if not _exact(error.get(field), last.get(field)):
                _fail(f"M4 full notebook retained failure {field} is inconsistent")
        failures = [
            event
            for event in snapshot.get("events", [])
            if isinstance(event, dict) and event.get("type") == "stage_error"
        ]
        if not failures or not _exact(error.get("kind"), failures[-1].get("kind")):
            _fail("M4 full notebook retained failure kind is inconsistent")
        operation_id = error.get("operation_id")
        queue = snapshot.get("notebook_queue")
        if operation_id is not None:
            if not isinstance(queue, list) or not queue or operation_id != queue[0].get("operation_id"):
                _fail("M4 full notebook retained error operation is not the queue head")
    projected = _project_economic_snapshot_v8(snapshot, config)
    validate_m3_snapshot(
        projected,
        storage_multiplier=(
            STORAGE_CAPACITY_MULTIPLIER if isinstance(config, M4WorldEpisodeConfig) else None
        ),
    )
    return snapshot


def validate_notebook_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate schema 7, 8 or 9 notebook traces."""
    if isinstance(snapshot, dict) and snapshot.get("schema_version") in _FULL_NOTEBOOK_VERSIONS:
        try:
            return _validate_full_notebook_snapshot(snapshot)
        except ValueError:
            raise
        except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
            raise ValueError("M4 full notebook trace structure is invalid") from exc
    return _validate_notebook_snapshot_v7(snapshot)
