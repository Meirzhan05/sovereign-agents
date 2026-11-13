"""Schema 10 (ADR 0040) trace validation by API-free replay through the engine.

A version 10 recording is accepted only if the engine, fed the recorded
model results in order and never a model, reaches exactly the recorded state
at one of its own checkpoints. The replay rebuilds the phase and country
orders from the seed and round, the passes from the recorded choices, every
observation, schema, menu, comparator, settlement, notebook queue and
attempt lifecycle, so any other slot sequence or edited value is rejected.

Recorded provider outputs (results, usage, failures, provider parameters) are
replayed as data; everything the engine derives from them is recomputed and
compared. Engine diagnostics the engine itself writes (validation failures,
settlement errors) are reproduced by the replay. Preflight refusals and
interruptions are injected at the request index where they were recorded.

Independent checks then confirm, without the engine, the slot schedule, the
per-partner offer limit, the round-trip rule, credit conservation and
non-negative balances. Versions 1-9 keep their own validators unchanged.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any, NoReturn

from .config import M4PhasesEpisodeConfig, RealWorldEpisodeConfig, config_from_dict
from .contracts import ModelFailure, ModelResult, Usage
from .episode import EpisodeController
from .m1_inputs import _exact
from .market_rules import market_flows
from .message_policy import MESSAGE_POLICY_KEY, MESSAGE_POLICY_VERSION
from .phases import iterate_slots, phase_order
from .versions import M4_PROMPT_KEYS, PROMPT_VERSIONS

SCHEMA_VERSION = 10
# Version 11 (Milestone 6) keeps the commodity phases and is validated the
# same way: by replay through the engine plus engine-independent checks.
REAL_WORLD_SCHEMA_VERSION = 11
SCHEMA_VERSIONS = (SCHEMA_VERSION, REAL_WORLD_SCHEMA_VERSION)
_STAGES = ("forecast", "select", "respond", "revise_notebook")
# Version 11 adds the world-market request (ADR 0042).
_REAL_WORLD_STAGES = (*_STAGES, "market")
_SAFE_FAILURE_MESSAGE = "Model request failed safely."
# Metadata a resume may add at a request boundary; validated by the caller's
# provider-provenance checks, so the replay leaves them out of its comparison.
_TRANSITION_KEYS = ("output_limit_transition", "input_limit_transition", "timeout_transition")
# Snapshot fields the replay cannot reproduce: wall-clock times, the spending
# ledger view, operation guards, the adapter mode and derived metrics.
_UNREPLAYED_KEYS = (
    "created_at", "completed_at", "budget", "operation_ids", "source_mode", "mode", "metrics",
    "metadata",
)


def _fail(message: str) -> NoReturn:
    raise ValueError(f"M4 commodity-phase trace {message}")


class _Mismatch(BaseException):
    """The replay diverged from the recording (BaseException: never an engine error)."""


class _Matched(BaseException):
    """The replay reached the recorded state at an engine checkpoint."""


class _Interrupted(BaseException):
    """An interruption was injected at its recorded request index."""


def _engine_record(record: dict[str, Any]) -> bool:
    return (
        record.get("observation") is None
        and record.get("schema") is None
        and record.get("result") is None
    )


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _usage(value: Any) -> Usage | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {
        "input_tokens", "output_tokens", "cached_input_tokens", "cache_write_tokens"
    }:
        raise _Mismatch("request usage is invalid")
    return Usage(**value)


class _RecordedAdapter:
    """Return recorded results in order; never contacts a model."""

    mode = "scripted-test"
    prompt_version = None

    def __init__(self, snapshot: dict[str, Any], policy_start: int | None) -> None:
        self.model_id = snapshot.get("model_id") or "recorded"
        self._records: list[dict[str, Any]] = snapshot["requests"]
        self._policy_start = policy_start
        self._current: dict[str, Any] = {}
        self.controller: Any = None

    @property
    def bilateral_message_policy_version(self) -> int | None:
        if self._policy_start is None or self.controller is None:
            return None
        return MESSAGE_POLICY_VERSION if len(self.controller.requests) >= self._policy_start else None

    def _parameter(self, name: str) -> Any:
        parameters = self._current.get("provider_parameters")
        return parameters.get(name) if isinstance(parameters, dict) else None

    @property
    def max_output_tokens(self) -> Any:
        return self._parameter("max_output_tokens")

    @property
    def timeout_seconds(self) -> Any:
        return self._parameter("timeout_seconds")

    @property
    def max_input_bytes(self) -> Any:
        return self._parameter("max_input_bytes")

    def response_provenance(self) -> dict[str, Any]:
        value = self._current.get("provider_response")
        return deepcopy(value) if isinstance(value, dict) else {}

    def _next(self) -> dict[str, Any]:
        index = len(self.controller.requests)
        if index >= len(self._records):
            raise _Mismatch("ends before a request the run would send")
        record = self._records[index]
        if not isinstance(record, dict):
            raise _Mismatch("request record is invalid")
        return record

    def validate_request(
        self, observation: dict[str, Any], schema: dict[str, Any], repair_hint: str | None = None
    ) -> None:
        del observation, schema, repair_hint
        record = self._next()
        if not _engine_record(record):
            return
        if record.get("preflight") is not True or record.get("origin") != "engine":
            raise _Mismatch("has an engine record where a request is sent")
        raise ModelFailure(
            _text(record.get("message")),
            usage=_usage(record.get("usage")),
            category=record.get("category", "unknown"),
            retry_after_seconds=record.get("retry_after_seconds"),
            provider_diagnostics=deepcopy(record.get("provider_diagnostics")),
        )

    def request(
        self,
        stage: str,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
    ) -> ModelResult:
        del repair_hint
        record = self._next()
        if (
            _engine_record(record)
            or record.get("stage") != stage
            or not _exact(record.get("observation"), observation)
            or not _exact(record.get("schema"), schema)
        ):
            raise _Mismatch("request does not match the replayed observation")
        self._current = record
        if record.get("status") == "ok":
            if not isinstance(record.get("result"), dict):
                raise _Mismatch("request result is invalid")
            return ModelResult(
                deepcopy(record["result"]), usage=_usage(record.get("usage")),
                model=_text(record.get("model")) or "unknown",
            )
        if record.get("status") != "error":
            raise _Mismatch("request status is invalid")
        if record.get("message") == _SAFE_FAILURE_MESSAGE and record.get("category") == "unknown":
            raise RuntimeError("recorded unsafe adapter failure")
        raise ModelFailure(
            _text(record.get("message")),
            usage=_usage(record.get("usage")),
            model=record.get("model"),
            invalid_output=record.get("invalid_output") is True,
            category=record.get("category", "unknown"),
            retryable=record.get("retryable") is True,
            retry_after_seconds=record.get("retry_after_seconds"),
            diagnostics=deepcopy(record.get("parse_diagnostics")),
            provider_diagnostics=deepcopy(record.get("provider_diagnostics")),
        )

    def reserve_cost(self, observation: dict[str, Any], schema: dict[str, Any]) -> float:
        return 0.0

    def usage_cost(self, usage: Any) -> float:
        return 0.0


def _projection(snapshot: dict[str, Any]) -> dict[str, Any]:
    value = {key: item for key, item in snapshot.items() if key not in _UNREPLAYED_KEYS}
    metadata = snapshot.get("metadata")
    value["metadata"] = (
        {key: item for key, item in metadata.items() if key not in _TRANSITION_KEYS}
        if isinstance(metadata, dict)
        else metadata
    )
    return value


def _encoded(value: Any) -> str:
    """The comparison form ``_exact`` uses: JSON types and values, keys sorted."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _counters(value: Any) -> tuple[Any, ...]:
    return (
        value["round"], value["stage"], value["status"], len(value["requests"]),
        len(value["turns"]), len(value["events"]), len(value["rounds"]),
        len(value["notebook_revisions"]), len(value["notebook_queue"]),
    )


class _Replay(EpisodeController):
    """The engine with checkpoints that compare against the recording instead of saving."""

    _target: str
    _target_counters: tuple[Any, ...]
    _records: list[dict[str, Any]]
    _recorded_events: int

    def matches(self) -> bool:
        if (
            self.round, self.stage, self.status, len(self.requests), len(self.turns),
            len(self.events), len(self.rounds), len(self.notebook_revisions),
            len(self.notebook_queue),
        ) != self._target_counters:
            return False
        return _encoded(_projection(self._snapshot_without_metrics())) == self._target

    def snapshot(self) -> dict[str, Any]:
        # ``_advance_round`` and ``_retry`` return a snapshot the replay never reads.
        return {}

    def _persist_checkpoint(self) -> None:
        self._recompute_pending()
        if self.matches():
            raise _Matched
        if len(self.requests) > len(self._records) or len(self.events) > self._recorded_events:
            raise _Mismatch("replay runs past the recording")
        self._inject_interruption()

    def _inject_interruption(self) -> None:
        """Flag an interruption at the first checkpoint that reproduces its record."""
        index = len(self.requests)
        if self.status != "ready" or index >= len(self._records):
            return
        record = self._records[index]
        if (
            not isinstance(record, dict)
            or not _engine_record(record)
            or record.get("category") != "interruption"
            or record.get("preflight") is not None
        ):
            return
        slot, order = self._slot, list(self._turn_order)
        if self.notebook_queue:
            stage, country = "revise_notebook", self.notebook_queue[0]["country"]
        else:
            found = self._phase_interruption_target() if self._round_started else None
            self._slot, self._turn_order = slot, order
            if found is None:
                return
            stage, country = found[0], found[1]
        if (record.get("stage"), record.get("country")) != (stage, country):
            return
        if not self._flag_interruption():
            raise _Mismatch("interruption could not be replayed")
        raise _Interrupted


def _replay(snapshot: dict[str, Any], config: M4PhasesEpisodeConfig) -> None:
    records = snapshot["requests"]
    metadata = snapshot["metadata"]
    policy = metadata.get(MESSAGE_POLICY_KEY)
    policy_start = policy["start_request_index"] if isinstance(policy, dict) else None
    adapter = _RecordedAdapter(snapshot, policy_start)
    replay = _Replay(config, adapter, sleep=lambda _delay: None, _restore_recording=True)
    replay._target = _encoded(_projection(snapshot))
    replay._target_counters = _counters(snapshot)
    replay._records = records
    replay._recorded_events = len(snapshot["events"])
    adapter.controller = replay
    replay.run_id = snapshot["run_id"]
    replay.trace_metadata = {key: deepcopy(item) for key, item in metadata.items()
                             if key != MESSAGE_POLICY_KEY}
    events = snapshot["events"]
    if events and events[0] == {"type": "reset", "run_id": snapshot["run_id"]}:
        replay.events.append(deepcopy(events[0]))
    if replay.matches():
        return
    # Each step either matches, consumes recorded requests or events, or fails.
    for _step in range(2 * (len(records) + len(events)) + 8):
        try:
            if replay.status == "complete":
                break
            if replay.status == "error":
                replay._retry()
            else:
                replay._advance_round()
        except _Matched:
            return
        except _Interrupted:
            if replay.matches():
                return
            continue
        except _Mismatch as exc:
            _fail(f"does not replay: {exc}")
    _fail("does not replay to its recorded state")


def _check_shape(snapshot: Any) -> M4PhasesEpisodeConfig:
    if not isinstance(snapshot, dict) or type(snapshot.get("schema_version")) is not int:
        _fail("is not an object")
    version = snapshot["schema_version"]
    if version not in SCHEMA_VERSIONS:
        _fail("schema version is invalid")
    raw = snapshot.get("config")
    config = config_from_dict(raw) if isinstance(raw, dict) else None
    if (
        not isinstance(config, M4PhasesEpisodeConfig)
        or isinstance(config, RealWorldEpisodeConfig) != (version == REAL_WORLD_SCHEMA_VERSION)
        or not _exact(config.as_dict(), raw)
    ):
        _fail("configuration is invalid")
    metadata = snapshot.get("metadata")
    if not isinstance(metadata, dict):
        _fail("metadata is invalid")
    for key, expected in {
        "config_version": version,
        "rules_version": "M4",
        "observation_version": version + 1,
        "schemas_version": version,
        "action_version": version,
        "prompt_version": PROMPT_VERSIONS[M4_PROMPT_KEYS[version]],
    }.items():
        if not _exact(metadata.get(key), expected):
            _fail(f"metadata {key} is invalid")
    if not isinstance(snapshot.get("run_id"), str) or not re.fullmatch(r"[0-9a-f]{32}", snapshot["run_id"]):
        _fail("run identity is invalid")
    if snapshot.get("source_mode") not in {"live", "scripted-test"} or snapshot.get("mode") not in {
        "live", "scripted-test", "replay"
    }:
        _fail("mode is invalid")
    if snapshot.get("status") not in {"ready", "error", "complete"}:
        _fail("status is invalid")
    if not isinstance(snapshot.get("created_at"), str):
        _fail("creation time is invalid")
    completed_at = snapshot.get("completed_at")
    if (snapshot["status"] == "complete") != isinstance(completed_at, str) or (
        completed_at is not None and not isinstance(completed_at, str)
    ):
        _fail("completion time is inconsistent")
    operations = snapshot.get("operation_ids")
    if (
        not isinstance(operations, list)
        or any(not isinstance(item, str) for item in operations)
        or len(set(operations)) != len(operations)
    ):
        _fail("operation guards are invalid")
    for key in ("turns", "rounds", "requests", "events", "notebook_revisions", "notebook_queue"):
        value = snapshot.get(key)
        if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
            _fail(f"{key} are invalid")
    codes = [country.code for country in config.countries]
    for request in snapshot["requests"]:
        stages = _REAL_WORLD_STAGES if version == REAL_WORLD_SCHEMA_VERSION else _STAGES
        if request.get("stage") not in stages or request.get("country") not in codes:
            _fail("request identity is invalid")
    for key in ("countries", "histories", "notebooks"):
        if not isinstance(snapshot.get(key), dict):
            _fail(f"{key} are invalid")
    if not isinstance(snapshot.get("round"), int) or not isinstance(snapshot.get("stage"), str):
        _fail("progress is invalid")
    return config


def _check_invariants(snapshot: dict[str, Any], config: M4PhasesEpisodeConfig) -> None:
    """Engine-independent rule checks on the recorded slots and balances."""
    codes = [country.code for country in config.countries]
    by_round: dict[int, list[dict[str, Any]]] = {}
    for turn in snapshot["turns"]:
        by_round.setdefault(turn["round"], []).append(turn)
    for number, turns in by_round.items():
        slots = list(iterate_slots(config, number, turns))
        complete = number < snapshot["round"]
        if complete and len(slots) != len(turns):
            _fail("completed round does not end its slot schedule")
        if not complete and len(slots) not in (len(turns), len(turns) + 1):
            _fail("slot sequence is invalid")
        offered: set[tuple[str, str, str]] = set()
        settled: dict[tuple[str, str, str], set[str]] = {}
        for turn, slot in zip(turns, slots):
            if (turn.get("phase"), turn.get("pass"), turn.get("actor")) != (
                slot.phase, slot.pass_number, slot.actor
            ):
                _fail("slot fields do not match the schedule")
            if turn.get("skipped") is not None:
                if turn["skipped"] not in ("no_legal_trade", "no_affordable_investment") or (
                    turn.get("choice") or {}
                ).get("action_id") != "HOLD" or turn.get("comparator") is not None:
                    _fail("skipped slot is invalid")
                continue
            choice = (turn.get("choice") or {}).get("action_id")
            if choice in (None, "HOLD"):
                continue
            terms = turn["offers"][choice]
            if slot.domestic:
                if terms.get("kind") != "investment" or turn.get("comparator") is not None:
                    _fail("domestic slot action is invalid")
                continue
            if terms.get("kind") == "investment" or terms.get("resource") != slot.phase:
                _fail("commodity slot action is outside its commodity")
            key = (turn["actor"], terms["partner"], slot.phase)
            if key in offered:
                _fail("country offered one partner twice in one commodity")
            offered.add(key)
            buyer = turn["actor"] if terms["direction"] == "BUY" else terms["partner"]
            pair = tuple(sorted((turn["actor"], terms["partner"])))
            pair_key = (pair[0], pair[1], slot.phase)
            if settled.get(pair_key, set()) - {buyer}:
                _fail("round trip in one commodity and round")
            if turn.get("executed") is True:
                settled.setdefault(pair_key, set()).add(buyer)
        if slots and complete and slots[0].phase_order != tuple(phase_order(config, number)):
            _fail("phase order is invalid")
    initial = sum(country.initial_credits for country in config.countries)
    countries = snapshot["countries"]
    if set(countries) != set(codes):
        _fail("country state is invalid")
    invested = sum(
        project["cost"] for state in countries.values() for project in state["investments"]
    )
    # Version 11: the world market and duties are explicit sources and sinks (ADR 0042).
    flows = market_flows(snapshot["events"], ())
    if (sum(state["credits"] for state in countries.values()) + invested
            != initial + flows["received"] - flows["paid"] - flows["duties"]):
        _fail("credits are not conserved")
    for state in countries.values():
        stocks = [*state["reserves"].values(), *state.get("sell_stock", {}).values()]
        if state["credits"] < 0 or any(value < 0 for value in stocks):
            _fail("a balance is negative")


def validate_phases_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Validate a schema 10 recording; any malformed input raises ``ValueError``."""
    try:
        config = _check_shape(snapshot)
        _replay(snapshot, config)
        _check_invariants(snapshot, config)
    except ValueError:
        raise
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise ValueError("M4 commodity-phase trace structure is invalid") from exc
    return snapshot
