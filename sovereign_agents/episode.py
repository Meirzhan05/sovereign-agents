"""Engine-owned state machine for the bounded v1 country-trading episode."""

from __future__ import annotations

import json
import math
import random
import re
import time
import uuid
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .config import (
    EpisodeConfig,
    M1CountryConfig,
    M1EpisodeConfig,
    M2EpisodeConfig,
    M3EpisodeConfig,
    M4EpisodeConfig,
    M4FullNotebookEpisodeConfig,
    M4NotebookEpisodeConfig,
    config_from_dict,
    validate_reproducible_external_events,
)
from .contracts import ModelAdapter, ModelFailure, ModelResult, Stage
from .m1_rules import legal_offers, selection_reference
from .recovery import automatic_retry_delay
from .trace import MAX_TRACE_BYTES, TraceStore, encode_trace
from .versions import PROMPT_VERSIONS


class EpisodeController:
    """Public seam for starting, advancing, recovering, and replaying an episode."""

    def __init__(
        self,
        config: EpisodeConfig | M1EpisodeConfig | None = None,
        adapter: ModelAdapter | None = None,
        *,
        trace_dir: Path | None = None,
        ledger: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
        _restore_recording: bool = False,
    ) -> None:
        self.config = config or EpisodeConfig()
        if isinstance(self.config, M4FullNotebookEpisodeConfig) and self.config.scenario == "changing" and not self.config.event_seed_reuse and not _restore_recording:
            self.config = replace(self.config, event_seed=None, external_events=(), event_seed_reuse=False)
        self.is_m1 = isinstance(self.config, M1EpisodeConfig)
        self.is_m2 = isinstance(self.config, M2EpisodeConfig)
        self.is_m3 = isinstance(self.config, M3EpisodeConfig)
        self.is_m4 = isinstance(self.config, M4EpisodeConfig)
        self.has_notebooks = isinstance(self.config, M4NotebookEpisodeConfig)
        self.has_round_feedback = isinstance(self.config, M4FullNotebookEpisodeConfig)
        self.schema_version = (
            8 if self.has_round_feedback else 7 if self.has_notebooks
            else 6 if isinstance(self.config, M4EpisodeConfig) and self.config.scenario == "changing"
            else 5 if self.is_m4
            else 4 if self.is_m3
            else 3 if self.is_m2
            else 2 if self.is_m1
            else 1
        )
        if adapter is None:
            raise ValueError("EpisodeController requires an explicit model adapter")
        if self.is_m2:
            rules = self.config.as_dict()["rules_version"]
            configured_rules = getattr(adapter, "rules_version", None)
            if configured_rules is not None:
                if configured_rules != rules:
                    raise ValueError("configured model adapter rules do not match the episode")
                expected_prompt = PROMPT_VERSIONS[
                    "M4-full-notebooks" if self.has_round_feedback else "M4-notebooks" if self.has_notebooks
                    else "M4-changing"
                    if isinstance(self.config, M4EpisodeConfig) and self.config.scenario == "changing"
                    else rules
                ]
                if getattr(adapter, "prompt_version", None) != expected_prompt:
                    raise ValueError("configured model adapter prompt does not match the episode")
        self.adapter: ModelAdapter = adapter
        if self.is_m3:
            declared_prompt = getattr(adapter, "prompt_version", None)
            expected_prompt = PROMPT_VERSIONS[
                "M4-full-notebooks" if self.has_round_feedback else "M4-notebooks" if self.has_notebooks else "M4-changing" if isinstance(self.config, M4EpisodeConfig) and self.config.scenario == "changing" else "M4" if self.is_m4 else "M3"
            ]
            if declared_prompt is not None and declared_prompt != expected_prompt:
                raise ValueError(
                    f"{'M4' if self.is_m4 else 'M3'} adapter prompt version does not match the episode contract"
                )
        self.trace_dir = Path(trace_dir) if trace_dir else None
        self.ledger = ledger
        self._sleep = sleep
        if self.adapter.mode == "live" and self.trace_dir is None:
            ledger_path = getattr(ledger, "path", None)
            if ledger_path is not None:
                self.trace_dir = Path(ledger_path).parent / "runs"
        self.run_id = uuid.uuid4().hex
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.completed_at: str | None = None
        self.source_mode = self.adapter.mode
        self.mode = self.source_mode
        if self.source_mode == "live" and isinstance(self.config, M4EpisodeConfig):
            validate_reproducible_external_events(self.config)
        self.trace_metadata = self._build_trace_metadata()
        self._initialize_state()

    def _initialize_state(self) -> None:
        self.countries: dict[str, dict[str, Any]] = {}
        for country in self.config.countries:
            if isinstance(country, M1CountryConfig):
                state = {
                    "name": country.name,
                    "credits": country.initial_credits,
                    "reserves": dict(country.initial_reserves),
                    "production": dict(country.production),
                    "needs": dict(country.needs),
                }
            else:
                state = {
                    "name": country.name,
                    "energy": country.initial_energy,
                    "credits": country.initial_credits,
                    "production": country.production,
                    "need": country.need,
                }
            self.countries[country.code] = state
            if self.is_m2:
                state["investments"] = []
            if self.is_m4:
                assert isinstance(self.config, M4EpisodeConfig)
                assert isinstance(country, M1CountryConfig)
                state["underlying_production"] = dict(country.production)
                state["investment_production"] = {resource: 0 for resource in ("food", "energy")}
                if self.config.scenario == "changing" or self.has_notebooks:
                    state["reserve_weights"] = {resource: 0 for resource in ("food", "energy")}
                    state["condition_changes"] = []
        self.histories: dict[str, list[dict[str, Any]]] = {
            country: [] for country in self.countries
        }
        self.round = 1
        self.stage: str = "ready"
        self.status = "ready"
        self.error: dict[str, Any] | None = None
        self.turns: list[dict[str, Any]] = []
        self.rounds: list[dict[str, Any]] = []
        self.requests: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.pending: dict[str, Any] | None = None
        self._seen_operations: set[str] = set()
        self._round_started = False
        self._turn_index = 0
        self._turn_order: list[str] = []
        self._current_turn: dict[str, Any] | None = None
        self._budget_snapshot: dict[str, Any] = {}
        self._request_country: str | None = None
        self._progress_callback: Callable[[dict[str, Any]], None] | None = None
        self._round_opening: dict[str, dict[str, int]] = {}
        self._failed_request_recorded = False
        self.notebooks: dict[str, dict[str, Any] | None] = {code: None for code in self.countries}
        self.notebook_revisions: list[dict[str, Any]] = []
        self.notebook_queue: list[dict[str, Any]] = []

    def _build_trace_metadata(self) -> dict[str, Any]:
        provider_metadata = getattr(self.adapter, "metadata", None)
        m4 = self.is_m4
        m4_prompt = (
            "M4-full-notebooks" if self.has_round_feedback else "M4-notebooks" if self.has_notebooks else "M4-changing" if isinstance(self.config, M4EpisodeConfig) and self.config.scenario == "changing" else "M4"
        ) if m4 else "M3"
        return {
            "config_version": self.schema_version if self.is_m1 else "v1-autonomous-2",
            "prompt_version": (
                PROMPT_VERSIONS[m4_prompt]
                if m4
                else PROMPT_VERSIONS[self.config.as_dict()["rules_version"]]
                if self.is_m2
                else getattr(self.adapter, "prompt_version", "v1")
            ),
            "observation_version": self.schema_version + 1 if self.is_m1 else 2,
            "schemas_version": self.schema_version,
            **(
                {
                    "rules_version": self.config.as_dict()["rules_version"],
                    "action_version": self.schema_version,
                }
                if self.is_m1
                else {}
            ),
            "provider": deepcopy(provider_metadata)
            if isinstance(provider_metadata, dict)
            else None,
            "provider_pricing": deepcopy(getattr(self.adapter, "pricing", None)),
            "model_parameters": {
                key: getattr(self.adapter, key)
                for key in ("timeout_seconds", "max_output_tokens", "max_input_bytes")
                if hasattr(self.adapter, key)
            },
        }

    def snapshot(self) -> dict[str, Any]:
        metrics: dict[str, Any] = {}
        try:
            from .evaluation import measure

            metrics = measure(self._snapshot_without_metrics())
        except (ImportError, AttributeError):
            metrics = {}
        value = self._snapshot_without_metrics()
        value["metrics"] = metrics
        return value

    def _snapshot_without_metrics(self) -> dict[str, Any]:
        budget = (
            self.ledger.snapshot()
            if self.ledger is not None and hasattr(self.ledger, "snapshot")
            else self._budget_snapshot
        )
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "source_mode": self.source_mode,
            "mode": self.mode,
            "model_id": getattr(self.adapter, "model_id", None),
            "metadata": deepcopy(self.trace_metadata),
            "config": self.config.as_dict(),
            "countries": deepcopy(self.countries),
            "histories": deepcopy(self.histories),
            "round": self.round,
            "stage": self.stage,
            "status": self.status,
            "error": deepcopy(self.error),
            "turns": deepcopy(self.turns),
            "rounds": deepcopy(self.rounds),
            "requests": deepcopy(self.requests),
            "events": deepcopy(self.events),
            "pending": deepcopy(self.pending),
            "budget": deepcopy(budget),
            "turn_order": list(self._turn_order),
            "operation_ids": sorted(self._seen_operations),
            **({
                "notebooks": deepcopy(self.notebooks),
                "notebook_revisions": deepcopy(self.notebook_revisions),
                "notebook_queue": deepcopy(self.notebook_queue),
            } if self.has_notebooks else {}),
            **({"economic_rounds_completed": len(self.rounds),
                "notebook_rounds_completed": sum(event["type"] == "round_feedback_completed" for event in self.events)}
               if self.has_round_feedback else {}),
        }

    def advance_round(
        self,
        operation_id: str | None = None,
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        self._progress_callback = on_progress
        try:
            return self._advance_round(operation_id)
        finally:
            self._progress_callback = None

    def _advance_round(self, operation_id: str | None = None) -> dict[str, Any]:
        if self.mode == "replay":
            return self.snapshot()
        if operation_id and operation_id in self._seen_operations:
            return self.snapshot()
        if operation_id:
            self._seen_operations.add(operation_id)
        if self.status == "complete":
            return self.snapshot()
        if self.status == "error":
            return self.snapshot()
        try:
            self._run_round()
        except ModelFailure as failure:
            self._set_error(failure)
            self._notify_progress()
        except Exception as failure:  # keep a user-visible state for engine violations
            self._set_error(self._safe_failure(failure))
            self._notify_progress()
        self._persist_checkpoint()
        return self.snapshot()

    def retry(
        self,
        operation_id: str | None = None,
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        self._progress_callback = on_progress
        try:
            return self._retry(operation_id)
        finally:
            self._progress_callback = None

    def _retry(self, operation_id: str | None = None) -> dict[str, Any]:
        if self.mode == "replay":
            return self.snapshot()
        if operation_id and operation_id in self._seen_operations:
            return self.snapshot()
        if operation_id:
            self._seen_operations.add(operation_id)
        if self.status != "error":
            return self.snapshot()
        if self.is_m1:
            self.events.append(
                {
                    "type": "stage_retry",
                    "round": self.round,
                    "actor": (self._current_turn or {}).get("actor"),
                    "stage": self.stage,
                    "country": (self.error or {}).get("country"),
                    "request_count": len(self.requests),
                    **self._notebook_operation_fields(self.stage),
                }
            )
        self.status = "ready"
        self.error = None
        try:
            self._run_round()
        except ModelFailure as failure:
            self._set_error(failure)
            self._notify_progress()
        except Exception as failure:
            self._set_error(self._safe_failure(failure))
            self._notify_progress()
        self._persist_checkpoint()
        return self.snapshot()

    def _notify_progress(self) -> None:
        """Send a defensive phase snapshot to the current operation's observer."""
        callback = self._progress_callback
        if callback is None:
            return
        try:
            value = self.snapshot()
            if self._round_started:
                value["pending"] = {
                    "round_started": True,
                    "turn_index": self._turn_index,
                    "current_turn": deepcopy(self._current_turn),
                    **({"round_opening": deepcopy(self._round_opening)} if self.is_m1 else {}),
                }
            else:
                value["pending"] = None
            callback(deepcopy(value))
        except Exception:
            # Progress is presentation-only. An observer must never alter execution.
            return

    def reset(self) -> dict[str, Any]:
        if self.mode == "replay":
            return self.snapshot()
        self.export()
        if isinstance(self.config, M4FullNotebookEpisodeConfig) and self.config.scenario == "changing" and not self.config.event_seed_reuse:
            self.config = replace(self.config, event_seed=None, external_events=(), event_seed_reuse=False)
        self.run_id = uuid.uuid4().hex
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.completed_at = None
        self._initialize_state()
        self.events.append({"type": "reset", "run_id": self.run_id})
        self._persist_checkpoint()
        return self.snapshot()

    def export(self) -> str:
        snapshot = self.snapshot()
        text = encode_trace(snapshot)
        if self.trace_dir is not None:
            TraceStore(self.trace_dir).save(self.run_id, snapshot)
        return text

    @classmethod
    def load_replay(cls, text: str) -> "EpisodeController":
        snapshot = cls._validated_snapshot(text)
        controller = cls(
            config=config_from_dict(snapshot["config"]),
            adapter=_ReplayAdapter(snapshot.get("model_id")),
            _restore_recording=True,
        )
        controller._restore_snapshot(snapshot)
        controller.source_mode = snapshot["source_mode"]
        controller.mode = "replay"
        controller.adapter = _ReplayAdapter(snapshot.get("model_id"))
        return controller

    @classmethod
    def resume(
        cls,
        text: str,
        adapter: ModelAdapter,
        ledger: Any | None = None,
        trace_dir: Path | None = None,
    ) -> "EpisodeController":
        snapshot = cls._validated_snapshot(text)
        original_mode = snapshot.get("source_mode", snapshot.get("mode"))
        if snapshot.get("mode") == "replay":
            raise ValueError("replay traces cannot be resumed with a model adapter")
        observation_version = snapshot.get("metadata", {}).get("observation_version")
        if observation_version != snapshot["schema_version"] + 1:
            raise ValueError("trace observation version is not supported for resume")
        if original_mode != getattr(adapter, "mode", None):
            raise ValueError("resume adapter mode does not match the recorded run")
        recorded_model = snapshot.get("model_id")
        if recorded_model and recorded_model != getattr(adapter, "model_id", None):
            raise ValueError("resume adapter model does not match the recorded run")
        recorded_provider = snapshot.get("metadata", {}).get("provider")
        current_provider = getattr(adapter, "metadata", None)
        if (
            original_mode == "live"
            and isinstance(recorded_provider, dict)
            and isinstance(current_provider, dict)
        ):
            for key in (
                "max_output_tokens",
                "max_input_bytes",
                "timeout_seconds",
                "reasoning_effort",
                "service_tier",
                "instructions_template",
                "pricing",
            ):
                if (
                    key in recorded_provider
                    and key in current_provider
                    and recorded_provider[key] != current_provider[key]
                ):
                    raise ValueError(f"resume provider configuration differs for {key}")
        controller = cls(
            config=config_from_dict(snapshot["config"]),
            adapter=adapter,
            ledger=ledger,
            trace_dir=trace_dir,
            _restore_recording=True,
        )
        controller._restore_snapshot(snapshot)
        controller.mode = getattr(adapter, "mode", "live")
        controller.source_mode = controller.mode
        if controller.has_notebooks and controller.status == "ready" and controller.notebook_queue:
            from .m1_inputs import INTERRUPTION_MESSAGE

            controller.stage = "revise_notebook"
            controller._request_country = controller.notebook_queue[0]["country"]
            controller._set_error(
                ModelFailure(INTERRUPTION_MESSAGE, model="engine", category="interruption"),
                interrupted=True,
            )
            controller._persist_checkpoint()
        if controller.is_m1 and controller.status == "ready" and controller._current_turn:
            from .m1_inputs import INTERRUPTION_MESSAGE

            current = controller._current_turn
            next_stage = None
            country = current["actor"]
            if not current.get("forecast_committed"):
                from .m2_rules import trade_actions

                if any(action != "HOLD" for action in trade_actions(current["offers"])):
                    next_stage = "forecast"
                elif controller.is_m2:
                    current["forecast_committed"] = True
                    current["forecasts"] = {}
                    controller.events.append(
                        {
                            "type": "forecast_committed",
                            "round": controller.round,
                            "actor": country,
                            "source": "engine-no-candidates",
                        }
                    )
                    next_stage = "select"
            elif current.get("choice") is None:
                next_stage = "select"
            elif (
                current["choice"]["action_id"] != "HOLD"
                and not current["choice"]["action_id"].startswith("INVEST_")
                and current.get("executed") is None
            ):
                next_stage = "respond"
                if controller.is_m3 and (current.get("response") or {}).get("decision") == "COUNTER":
                    # The initiator owns both the counter-response request and
                    # the retained settlement boundary after that response.
                    country = current["actor"]
                else:
                    country = current["offers"][current["choice"]["action_id"]]["partner"]
            if next_stage is not None:
                controller.stage = next_stage
                controller._request_country = country
                controller._failed_request_recorded = False
                controller._set_error(
                    ModelFailure(INTERRUPTION_MESSAGE, model="engine", category="interruption"),
                    interrupted=True,
                )
                controller._persist_checkpoint()
        return controller

    @classmethod
    def _validated_snapshot(cls, text: str) -> dict[str, Any]:
        if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_TRACE_BYTES:
            raise ValueError("trace is missing or exceeds the 25 MB limit")

        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid numeric constant {value}")

        try:
            snapshot = json.loads(text, parse_constant=reject_constant)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise ValueError("trace is not valid JSON") from exc
        if isinstance(snapshot, dict) and snapshot.get("schema_version") in {7, 8}:
            from .notebook_trace import validate_notebook_snapshot

            validated = validate_notebook_snapshot(snapshot)
            if validated.get("source_mode") == "live":
                notebook_config = config_from_dict(validated["config"])
                assert isinstance(notebook_config, M4NotebookEpisodeConfig)
                validate_reproducible_external_events(notebook_config)
            return validated
        if isinstance(snapshot, dict) and snapshot.get("schema_version") in {5, 6}:
            from .m3_trace import validate_m3_snapshot

            validated = validate_m3_snapshot(snapshot)
            if validated.get("source_mode") == "live":
                raw_config = validated.get("config")
                if isinstance(raw_config, dict):
                    config = config_from_dict(raw_config)
                    if isinstance(config, M4EpisodeConfig):
                        validate_reproducible_external_events(config)
            return validated
        if isinstance(snapshot, dict) and snapshot.get("schema_version") == 4:
            from .m3_trace import validate_m3_snapshot

            return validate_m3_snapshot(snapshot)
        if isinstance(snapshot, dict) and snapshot.get("schema_version") == 3:
            from .m2_trace import validate_m2_snapshot

            return validate_m2_snapshot(snapshot)
        if isinstance(snapshot, dict) and snapshot.get("schema_version") == 2:
            from .m1_trace import validate_m1_snapshot

            return validate_m1_snapshot(snapshot)
        if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
            raise ValueError("unsupported trace schema")
        run_id = snapshot.get("run_id")
        if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise ValueError("trace run_id is invalid")
        if not isinstance(snapshot.get("config"), dict):
            raise ValueError("trace configuration is missing")
        if not isinstance(snapshot.get("metadata", {}), dict):
            raise ValueError("trace metadata is invalid")
        try:
            config = EpisodeConfig.from_dict(snapshot["config"])
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError("trace configuration is invalid") from exc
        countries = snapshot.get("countries")
        if not isinstance(countries, dict) or set(countries) != {
            country.code for country in config.countries
        }:
            raise ValueError("trace country state is invalid")
        for code, state in countries.items():
            if not isinstance(state, dict) or state.get("name") != next(
                country.name for country in config.countries if country.code == code
            ):
                raise ValueError("trace country state is invalid")
            for field in ("energy", "credits", "production", "need"):
                value = state.get(field)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or value < 0
                    or not math.isfinite(float(value))
                ):
                    raise ValueError("trace country state contains a negative or invalid value")
            expected = next(country for country in config.countries if country.code == code)
            if (
                state["production"] != expected.production
                or state["need"] != expected.need
                or state["need"] <= 0
            ):
                raise ValueError("trace country state does not match configuration")
        source_mode = snapshot.get("source_mode")
        mode = snapshot.get("mode")
        if source_mode not in {"live", "scripted-test"} or mode not in {
            "live",
            "scripted-test",
            "replay",
        }:
            raise ValueError("trace source mode is invalid")
        status = snapshot.get("status")
        if status not in {"ready", "error", "complete"}:
            raise ValueError("trace status is invalid")
        if snapshot.get("stage") not in {"ready", "forecast", "select", "respond"}:
            raise ValueError("trace stage is invalid")
        round_number = snapshot.get("round")
        if (
            isinstance(round_number, bool)
            or not isinstance(round_number, int)
            or not 1 <= round_number <= config.rounds + 1
        ):
            raise ValueError("trace round is invalid")
        for collection in ("histories", "turns", "rounds", "requests", "events"):
            if not isinstance(
                snapshot.get(collection), (dict if collection == "histories" else list)
            ):
                raise ValueError(f"trace {collection} is invalid")
        histories = snapshot["histories"]
        if set(histories) != set(countries) or any(
            not isinstance(value, list) or len(value) > config.max_history
            for value in histories.values()
        ):
            raise ValueError("trace histories are invalid")
        if snapshot.get("pending") is not None and not isinstance(snapshot["pending"], dict):
            raise ValueError("trace pending state is invalid")
        if snapshot.get("error") is not None and not isinstance(snapshot["error"], dict):
            raise ValueError("trace error state is invalid")
        if not isinstance(snapshot.get("operation_ids", []), list) or any(
            not isinstance(item, str) for item in snapshot.get("operation_ids", [])
        ):
            raise ValueError("trace operation IDs are invalid")
        for collection in ("turns", "rounds", "requests", "events"):
            if any(not isinstance(item, dict) for item in snapshot[collection]):
                raise ValueError(f"trace {collection} contains an invalid record")
        if any(
            any(not isinstance(item, dict) for item in entries) for entries in histories.values()
        ):
            raise ValueError("trace histories contain an invalid record")
        for code, entries in histories.items():
            for entry in entries:
                if (
                    entry.get("role") not in {"initiator", "recipient"}
                    or not isinstance(entry.get("partner"), str)
                    or entry["partner"] not in countries
                ):
                    raise ValueError("trace history participant is invalid")
                if entry.get("action_id") == "HOLD" or entry.get("forecast") is None:
                    continue
                forecast = entry.get("forecast")
                if (
                    isinstance(forecast, bool)
                    or not isinstance(forecast, (int, float))
                    or not math.isfinite(float(forecast))
                    or not 0 <= forecast <= 1
                ):
                    raise ValueError("trace history forecast is invalid")
        for record in snapshot["rounds"]:
            if (
                not isinstance(record.get("round"), int)
                or not isinstance(record.get("countries"), dict)
                or set(record["countries"]) != set(countries)
            ):
                raise ValueError("trace round record is invalid")
            for outcome in record["countries"].values():
                if not isinstance(outcome, dict) or any(
                    not isinstance(outcome.get(field), int) or outcome[field] < 0
                    for field in ("consumed", "need", "shortfall")
                ):
                    raise ValueError("trace round outcome is invalid")
        for turn in snapshot["turns"]:
            if (
                not isinstance(turn.get("actor"), str)
                or turn["actor"] not in countries
                or not isinstance(turn.get("round"), int)
            ):
                raise ValueError("trace turn record is invalid")
            if not isinstance(turn.get("forecasts", {}), dict) or any(
                isinstance(probability, bool)
                or not isinstance(probability, (int, float))
                or not math.isfinite(float(probability))
                or not 0 <= probability <= 1
                for probability in turn.get("forecasts", {}).values()
            ):
                raise ValueError("trace turn forecast is invalid")
            choice = turn.get("choice")
            if choice is not None and (
                not isinstance(choice, dict) or not isinstance(choice.get("action_id"), str)
            ):
                raise ValueError("trace turn choice is invalid")
        for request in snapshot["requests"]:
            if (
                request.get("stage") not in {"forecast", "select", "respond"}
                or request.get("country") not in countries
            ):
                raise ValueError("trace request record is invalid")
        for event in snapshot["events"]:
            if not isinstance(event.get("type"), str):
                raise ValueError("trace event record is invalid")
        return snapshot

    def _restore_snapshot(self, snapshot: dict[str, Any]) -> None:
        self.run_id = snapshot.get("run_id", self.run_id)
        self.created_at = snapshot.get("created_at", self.created_at)
        self.completed_at = snapshot.get("completed_at")
        self.trace_metadata = deepcopy(snapshot["metadata"]) if "metadata" in snapshot else {}
        self.countries = deepcopy(snapshot["countries"])
        self.histories = {
            code: [self._restore_history_entry(entry) for entry in entries]
            for code, entries in snapshot["histories"].items()
        }
        self.round = int(snapshot["round"])
        self.stage = snapshot.get("stage", "ready")
        self.status = snapshot.get("status", "ready")
        self.error = deepcopy(snapshot.get("error"))
        self.turns = deepcopy(snapshot.get("turns", []))
        self.rounds = deepcopy(snapshot.get("rounds", []))
        self.requests = deepcopy(snapshot.get("requests", []))
        self.events = deepcopy(snapshot.get("events", []))
        self.pending = deepcopy(snapshot.get("pending"))
        self._budget_snapshot = deepcopy(snapshot.get("budget", {}))
        self._turn_order = list(snapshot.get("turn_order", []))
        self._seen_operations = set(snapshot.get("operation_ids", []))
        pending = self.pending or {}
        self._round_started = bool(pending.get("round_started", False))
        self._turn_index = int(pending.get("turn_index", 0))
        self._current_turn = deepcopy(pending.get("current_turn"))
        self._round_opening = deepcopy(pending.get("round_opening", {}))
        if self.has_notebooks:
            self.notebooks = deepcopy(snapshot["notebooks"])
            self.notebook_revisions = deepcopy(snapshot["notebook_revisions"])
            self.notebook_queue = deepcopy(snapshot["notebook_queue"])
        if self._current_turn is not None:
            self._current_turn.setdefault(
                "forecast_committed", bool(self._current_turn.get("forecasts"))
            )

    @staticmethod
    def _project_history_entry(entry: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "round",
            "action_id",
            "partner",
            "role",
            "direction",
            "quantity",
            "unit_price",
            "payment",
            "executed",
            "forecast",
            "forecasts",
            "decision",
            "response",
            "balance_before",
            "balance_after",
            "resource",
        }
        return {key: deepcopy(value) for key, value in entry.items() if key in allowed}

    def _restore_history_entry(self, entry: dict[str, Any]) -> dict[str, Any]:
        if self.is_m3:
            from .m3_inputs import history_entry

            return history_entry(entry)
        if self.is_m2:
            from .m2_inputs import history_entry

            return history_entry(entry)
        return self._project_history_entry(entry)

    def _run_round(self) -> None:
        finishing_feedback = bool(self.has_round_feedback and self.notebook_queue
                                  and self.notebook_queue[0]["trigger"]["kind"] == "round_end")
        self._revise_pending_notebooks()
        if finishing_feedback:
            return
        if self.round > self.config.rounds:
            self.status = "complete"
            self.completed_at = datetime.now(timezone.utc).isoformat()
            return
        if not self._round_started:
            self._start_round()
        while self._turn_index < len(self._turn_order):
            actor = self._turn_order[self._turn_index]
            if self._current_turn is None or self._current_turn.get("actor") != actor:
                self._current_turn = self._new_turn(actor)
            self._run_turn(self._current_turn)
            self.turns.append(deepcopy(self._current_turn))
            self._append_histories(self._current_turn)
            if self.has_notebooks:
                from .notebooks import interaction_trigger, revision_participants

                trigger = interaction_trigger(self._current_turn, len(self.turns) - 1)
                if trigger is not None:
                    self.notebook_queue = [
                        {"country": code, "trigger": deepcopy(trigger),
                         "operation_id": f"notebook:{trigger['evidence_id']}:{code}"}
                        for code in revision_participants(self._current_turn)
                    ]
            self._current_turn = None
            self._turn_index += 1
            self._persist_checkpoint()
            self._revise_pending_notebooks()
        self._consume_and_complete_round()
        if self.has_round_feedback:
            from .notebooks import round_feedback_trigger

            self.notebook_queue = [
                {"country": country.code, "trigger": round_feedback_trigger(self.round - 1, country.code),
                 "operation_id": f"notebook:round-end:{self.round - 1}:{country.code}:{country.code}"}
                for country in self.config.countries
            ]
            self._persist_checkpoint()
            self._revise_pending_notebooks()
        self._notify_progress()

    def _notebook_operation_fields(self, stage: str) -> dict[str, Any]:
        if stage != "revise_notebook" or not self.notebook_queue:
            return {}
        item = self.notebook_queue[0]
        return {"actor": item["trigger"]["actor"], "operation_id": item["operation_id"],
                **({"round": item["trigger"]["round"]} if self.has_round_feedback else {})}

    def _revise_pending_notebooks(self) -> None:
        if not self.has_notebooks:
            return
        from .notebooks import (
            NOTEBOOK_LABEL,
            notebook_schema,
            observed_own_facts,
            revision_observation,
            validate_notebook,
        )

        while self.notebook_queue:
            item = self.notebook_queue[0]
            country = item["country"]
            self.stage = "revise_notebook"
            observation = revision_observation(
                country, self.countries[country], self.notebooks[country], self.turns,
                item["trigger"],
                own_evidence=observed_own_facts(self.countries[country], self.rounds, country)
                if self.has_round_feedback else None,
            )
            self._notify_progress()
            _result, notebook = self._validated_stage(
                "revise_notebook", country, observation, notebook_schema(),
                lambda result: validate_notebook(result.data, observation["observable_evidence_ids"]),
            )
            self.notebooks[country] = notebook
            self.notebook_revisions.append({
                **deepcopy(item), "label": NOTEBOOK_LABEL,
                "version": sum(update["country"] == country for update in self.notebook_revisions) + 1,
                "request_index": len(self.requests) - 1, "notebook": deepcopy(notebook),
            })
            self.notebook_queue.pop(0)
            self.stage = "ready"
            # The final accepted revision and its bookkeeping share one atomic
            # trace save; no durable empty-queue state lacks the completion marker.
            if self.has_round_feedback and not self.notebook_queue and item["trigger"]["kind"] == "round_end":
                self.events.append({"type": "round_feedback_completed", "round": item["trigger"]["round"],
                                    "countries": [country.code for country in self.config.countries]})
                if self.round > self.config.rounds:
                    self.status = "complete"
                    self.completed_at = datetime.now(timezone.utc).isoformat()
            self._persist_checkpoint()
            self._notify_progress()

    def _start_round(self) -> None:
        if self.is_m4:
            self._apply_scenario_events(self.round)
        if self.is_m2:
            from .m2_rules import mature_projects

            self.events.extend(mature_projects(self.countries, self.round))
        if self.is_m1:
            self._round_opening = {
                code: dict(state["reserves"]) for code, state in self.countries.items()
            }
            for state in self.countries.values():
                for resource in ("food", "energy"):
                    state["reserves"][resource] += state["production"][resource]
        else:
            for state in self.countries.values():
                state["energy"] += state["production"]
        order = [country.code for country in self.config.countries]
        random.Random(self.config.seed).shuffle(order)
        offset = (self.round - 1) % len(order)
        self._turn_order = order[offset:] + order[:offset]
        self._round_started = True
        self._turn_index = 0
        self.events.append(
            {"type": "production", "round": self.round, "order": list(self._turn_order)}
        )

    def _apply_scenario_events(self, round_number: int) -> None:
        """Apply the already-sampled M4 schedule exactly once at round start."""
        if not self.is_m4:
            return
        assert isinstance(self.config, M4EpisodeConfig)
        for event in self.config.external_events:
            if event["round"] != round_number:
                continue
            state = self.countries[event["country"]]
            resource = event["resource"]
            event_type = event["type"]
            if event_type == "production":
                state["underlying_production"][resource] = event["after"]
                state["production"][resource] = (
                    event["after"] + state["investment_production"][resource]
                )
            elif event_type == "need":
                state["needs"][resource] = event["after"]
            else:
                state["reserve_weights"][resource] = event["after"]
            state["condition_changes"].append(
                {
                    "evidence_id": event["id"],
                    "round": round_number,
                    "type": event_type,
                    "resource": resource,
                    "before": event["before"],
                    "after": event["after"],
                    "current_need": state["needs"][resource],
                    "current_production": state["production"][resource],
                    "current_weight": state["reserve_weights"][resource],
                }
            )
            self.events.append(
                {
                    "type": "scenario_event",
                    "event_id": event["id"],
                    "round": round_number,
                    "country": event["country"],
                    "resource": resource,
                    "change_type": event_type,
                    "before": event["before"],
                    "after": event["after"],
                    "delta": event["delta"],
                }
            )

    def _new_turn(self, actor: str) -> dict[str, Any]:
        return {
            "round": self.round,
            "actor": actor,
            "offers": {},
            "forecasts": {},
            "forecast_committed": False,
            "choice": None,
            "response": None,
            "executed": None,
            "chosen_probability": None,
            "before": deepcopy(self.countries),
            "after": None,
            "comparator": None,
            **({"investment": None} if self.is_m2 else {}),
            **(
                {
                    "counter_offers": {},
                    "counter_offer": None,
                    "counter_response": None,
                    "final_offer": None,
                    "original_offer": None,
                    "original_executed": None,
                    "messages": [],
                }
                if self.is_m3
                else {}
            ),
        }

    def _run_turn(self, turn: dict[str, Any]) -> None:
        actor = turn["actor"]
        legal = turn["offers"] if turn.get("forecast_committed") else self._legal_offers(actor)
        turn["offers"] = legal
        from .m2_rules import trade_actions

        trade_menu = trade_actions(legal)
        if not turn.get("forecast_committed", False):
            self.stage = "forecast"
            self._notify_progress()
            if any(action != "HOLD" for action in trade_menu):
                forecast_result, forecasts = self._validated_stage(
                    "forecast",
                    actor,
                    self._forecast_observation(actor, trade_menu),
                    self._forecast_schema(trade_menu),
                    lambda result: self._validate_forecast(result.data, trade_menu),
                )
                turn["forecasts"] = forecasts
            else:
                turn["forecasts"] = {}
                self.events.append(
                    {
                        "type": "forecast_committed",
                        "round": self.round,
                        "actor": actor,
                        "source": "engine-no-candidates",
                    }
                )
            turn["forecast_committed"] = True
            if any(action != "HOLD" for action in trade_menu):
                self.events.append(
                    {"type": "forecast_committed", "round": self.round, "actor": actor}
                )
            self._persist_checkpoint()
            self._notify_progress()
        if not turn["choice"]:
            self.stage = "select"
            self._notify_progress()
            selection_result, choice = self._validated_stage(
                "select",
                actor,
                self._selection_observation(actor, legal, turn["forecasts"]),
                self._selection_schema(legal),
                lambda result: self._validate_selection(result.data, legal),
            )
            turn["choice"] = choice
            chosen = choice["action_id"]
            turn["comparator"] = (
                None
                if legal[chosen].get("kind") == "investment"
                else selection_reference(trade_menu, turn["forecasts"], chosen)
            )
            turn["chosen_probability"] = turn["forecasts"].get(chosen)
            if self.is_m3 and legal[chosen].get("kind") not in {"investment"} and chosen != "HOLD":
                from .m3_inputs import public_terms
                from .m3_rules import counter_options, project_messages
                assert isinstance(self.config, M3EpisodeConfig)

                offer = {
                    **legal[chosen],
                    "buyer": actor if legal[chosen]["direction"] == "BUY" else legal[chosen]["partner"],
                    "seller": legal[chosen]["partner"] if legal[chosen]["direction"] == "BUY" else actor,
                }
                recipient = offer["partner"]
                turn["counter_offers"] = counter_options(
                    offer, recipient, self.countries[recipient], self.config
                )
                turn["messages"] = [
                    project_messages(actor, recipient, "initial_offer", choice.get("message", ""))
                ]
                turn["original_offer"] = public_terms(offer)
            self._persist_checkpoint()
            self._notify_progress()
        chosen = turn["choice"]["action_id"]
        if chosen == "HOLD":
            turn["executed"] = False
            turn["response"] = {"decision": "HOLD", "explanation": "No offer was made."}
        elif legal[chosen].get("kind") == "investment":
            if not turn.get("investment"):
                from .m2_rules import purchase

                assert isinstance(self.config, M2EpisodeConfig)
                project = purchase(actor, self.countries[actor], chosen, self.round, self.config)
                turn["investment"] = {**project, "applied": True}
                self.events.append(
                    {
                        "type": "investment_purchased",
                        "round": self.round,
                        "actor": actor,
                        "project": deepcopy(project),
                        "credit_sink": project["cost"],
                    }
                )
            turn["executed"] = False
            self._persist_checkpoint()
            self._notify_progress()
        elif self.is_m3:
            self._run_negotiated_trade(turn, legal, chosen)
        elif turn["response"] is None:
            offer = legal[chosen]
            recipient = offer["partner"]
            self.stage = "respond"
            self._notify_progress()
            response_result, response = self._validated_stage(
                "respond",
                recipient,
                self._response_observation(recipient, offer, actor),
                self._response_schema(recipient, offer),
                lambda result: self._validate_response(result.data, recipient, offer),
            )
            turn["response"] = response
            self._persist_checkpoint()
            self._notify_progress()
            if response["decision"] == "ACCEPT":
                self._settle(actor, offer)
                turn["executed"] = True
                self._persist_checkpoint()
                self._notify_progress()
            else:
                turn["executed"] = False
        elif (
            turn["response"] is not None
            and turn["response"]["decision"] == "ACCEPT"
            and turn["executed"] is None
        ):
            self._settle(actor, legal[chosen])
            turn["executed"] = True
            self._notify_progress()
        elif (
            self.is_m1
            and turn["response"] is not None
            and turn["response"]["decision"] == "REJECT"
            and turn["executed"] is None
        ):
            turn["executed"] = False
        turn["after"] = deepcopy(self.countries)
        self.stage = "ready"
        self._notify_progress()

    def _run_negotiated_trade(
        self, turn: dict[str, Any], legal: dict[str, dict[str, Any]], chosen: str
    ) -> None:
        """Run one initial response and, at most, one final counter response."""
        from .m3_inputs import response_observation
        from .m3_rules import copy_terms, final_accept_legal, project_messages
        assert isinstance(self.config, M3EpisodeConfig)

        initiator = turn["actor"]
        raw_offer = legal[chosen]
        offer = {
            **raw_offer,
            "buyer": initiator if raw_offer["direction"] == "BUY" else raw_offer["partner"],
            "seller": raw_offer["partner"] if raw_offer["direction"] == "BUY" else initiator,
        }
        recipient = offer["partner"]
        if turn.get("response") is None:
            self.stage = "respond"
            self._notify_progress()
            counter_ids = list(turn.get("counter_offers", {}))
            accept_legal = "ACCEPT" in self._response_options(recipient, offer)
            options = ["REJECT"] + (["ACCEPT"] if accept_legal else [])
            if counter_ids:
                options.append("COUNTER")
            observation = response_observation(
                self.config,
                recipient,
                self.countries[recipient],
                self.histories[recipient],
                self.round,
                self._turn_index,
                self._turn_order,
                phase="initial",
                original_offer=offer,
                initiator=initiator,
                incoming_message=(turn.get("choice") or {}).get("message", ""),
                response_options=options,
                conditional_payoff=self._conditional_payoff(recipient, offer),
                counter_offers=turn.get("counter_offers"),
                prior_messages=turn.get("messages"),
            )
            result, response = self._validated_stage(
                "respond",
                recipient,
                observation,
                self._negotiation_response_schema(options, turn.get("counter_offers", {})),
                lambda value: self._validate_negotiation_response(
                    value.data, options, turn.get("counter_offers", {})
                ),
            )
            del result
            turn["response"] = response
            turn["messages"].append(
                project_messages(recipient, initiator, "initial_response", response["message"])
            )
            if response["decision"] == "COUNTER":
                turn["counter_offer"] = copy_terms(turn["counter_offers"][response["counter_id"]])
                turn["original_executed"] = False
                turn["executed"] = None
                self._persist_checkpoint()
                self._notify_progress()
            else:
                turn["final_offer"] = copy_terms(offer)
                turn["original_executed"] = None
                turn["executed"] = None
                self._persist_checkpoint()
                self._notify_progress()
                if response["decision"] == "ACCEPT":
                    self._settle(initiator, offer)
                    turn["original_executed"] = True
                    turn["executed"] = True
                else:
                    turn["original_executed"] = False
                    turn["executed"] = False
                self._persist_checkpoint()
                self._notify_progress()
                return
        if turn.get("response", {}).get("decision") != "COUNTER":
            if (
                turn.get("response", {}).get("decision") == "ACCEPT"
                and turn.get("executed") is None
            ):
                self._settle(initiator, turn["final_offer"] or offer)
                turn["original_executed"] = True
                turn["executed"] = True
                self._persist_checkpoint()
                self._notify_progress()
            elif turn.get("response", {}).get("decision") == "REJECT" and turn.get("executed") is None:
                turn["original_executed"] = False
                turn["executed"] = False
                self._persist_checkpoint()
                self._notify_progress()
            return
        if turn.get("counter_response") is not None:
            if turn.get("executed") is None:
                if turn["counter_response"]["decision"] == "ACCEPT":
                    self._settle(initiator, turn["final_offer"] or turn["counter_offer"])
                    turn["executed"] = True
                else:
                    turn["executed"] = False
                self._persist_checkpoint()
                self._notify_progress()
            return
        counter = turn["counter_offer"]
        options = ["REJECT"]
        if final_accept_legal(self.countries[initiator], counter, initiator):
            options.insert(0, "ACCEPT")
        observation = response_observation(
            self.config,
            initiator,
            self.countries[initiator],
            self.histories[initiator],
            self.round,
            self._turn_index,
            self._turn_order,
            phase="counter",
            original_offer=offer,
            initiator=initiator,
            incoming_message=turn["messages"][-1]["text"],
            response_options=options,
            conditional_payoff=self._conditional_payoff(initiator, counter),
            counter_offer=counter,
            prior_messages=turn.get("messages"),
        )
        result, final_response = self._validated_stage(
            "respond",
            initiator,
            observation,
            self._negotiation_response_schema(options, {}),
            lambda value: self._validate_negotiation_response(value.data, options, {}),
        )
        del result
        turn["counter_response"] = final_response
        turn["final_offer"] = copy_terms(counter)
        turn["messages"].append(
            project_messages(initiator, recipient, "counter_response", final_response["message"])
        )
        turn["executed"] = None
        self._persist_checkpoint()
        self._notify_progress()
        if final_response["decision"] == "ACCEPT":
            self._settle(initiator, counter)
            turn["executed"] = True
        else:
            turn["executed"] = False
        self._persist_checkpoint()
        self._notify_progress()

    def _response_options(self, recipient: str, offer: dict[str, Any]) -> list[str]:
        options = ["REJECT"]
        if self._response_observation(recipient, offer).get("accept_legal"):
            options.insert(0, "ACCEPT")
        return options

    def _conditional_payoff(self, actor: str, offer: dict[str, Any]) -> float:
        from .m3_rules import conditional_payoff

        return conditional_payoff(self.countries[actor], offer, actor)

    @staticmethod
    def _negotiation_response_schema(
        options: list[str], counter_offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        from .m3_inputs import response_schema

        return response_schema(options, counter_offers)

    @staticmethod
    def _validate_negotiation_response(
        data: dict[str, Any], options: list[str], counter_offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        if not isinstance(data, dict) or set(data) != {
            "decision",
            "counter_id",
            "message",
            "explanation",
        }:
            raise ModelFailure("Negotiation response must contain decision, counter_id, message, and explanation.")
        decision, counter_id, message = data["decision"], data["counter_id"], data["message"]
        if decision not in options or not isinstance(message, str) or len(message) > 280:
            raise ModelFailure("Negotiation response contains an invalid decision or message.")
        if decision == "COUNTER" and (
            not isinstance(counter_id, str) or counter_id not in counter_offers
        ):
            raise ModelFailure("Negotiation counter must select a canonical counter offer.")
        if decision != "COUNTER" and counter_id is not None:
            raise ModelFailure("Only a counter response may include counter_id.")
        explanation = data["explanation"]
        if not isinstance(explanation, str) or len(explanation) > 500:
            raise ModelFailure("Negotiation explanation must be a short string.")
        return deepcopy(data)

    def _legal_offers(self, actor: str) -> dict[str, dict[str, Any]]:
        if isinstance(self.config, M1EpisodeConfig):
            resource_offers = legal_offers(
                actor, self.countries[actor], self.countries, self.config
            )
            if isinstance(self.config, M2EpisodeConfig):
                from .m2_rules import investment_options

                resource_offers.update(
                    investment_options(self.countries[actor], self.round, self.config)
                )
            return dict(sorted(resource_offers.items()))
        assert isinstance(self.config, EpisodeConfig)
        state = self.countries[actor]
        offers: dict[str, dict[str, Any]] = {"HOLD": {"action_id": "HOLD", "payoff": 0.0}}
        for partner in self.countries:
            if partner == actor:
                continue
            for price_name, unit_price in (("LOW", 2), ("HIGH", 4)):
                payment = self.config.quantity * unit_price
                action = f"BUY_{partner}_{price_name}"
                if state["credits"] >= payment:
                    deficit = max(0, state["need"] - state["energy"])
                    offers[action] = {
                        "action_id": action,
                        "partner": partner,
                        "direction": "BUY",
                        "quantity": 3,
                        "unit_price": unit_price,
                        "payment": payment,
                        "payoff": float(10 * min(3, deficit) - payment),
                    }
                action = f"SELL_{partner}_{price_name}"
                if state["energy"] >= state["need"] + self.config.quantity:
                    offers[action] = {
                        "action_id": action,
                        "partner": partner,
                        "direction": "SELL",
                        "quantity": 3,
                        "unit_price": unit_price,
                        "payment": payment,
                        "payoff": float(payment),
                    }
        return offers

    def _stock(self, state: dict[str, Any], resource: str) -> int:
        return int(state["reserves"][resource] if self.is_m1 else state["energy"])

    def _need(self, state: dict[str, Any], resource: str) -> int:
        return int(state["needs"][resource] if self.is_m1 else state["need"])

    def _transfer_stock(self, state: dict[str, Any], resource: str, quantity: int) -> None:
        if self.is_m1:
            state["reserves"][resource] += quantity
        else:
            state["energy"] += quantity

    def _forecast_observation(
        self, actor: str, offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        return self._base_observation(
            actor,
            "forecast",
            {
                "legal_offers": [action for action in offers if action != "HOLD"],
                "offers": offers,
                "forecast_task": "Estimate the probability that each proposed offer will execute as an accepted and feasible atomic settlement, not merely receive a verbal acceptance.",
            },
        )

    def _selection_observation(
        self, actor: str, offers: dict[str, dict[str, Any]], forecasts: dict[str, float]
    ) -> dict[str, Any]:
        return self._base_observation(
            actor,
            "select",
            {
                "legal_actions": list(offers),
                "offers": offers,
                "forecasts": deepcopy(forecasts),
                "objective": "maximize expected immediate payoff relative to HOLD",
            },
        )

    def _response_observation(
        self, recipient: str, offer: dict[str, Any], initiator: str | None = None
    ) -> dict[str, Any]:
        if isinstance(self.config, M1EpisodeConfig):
            from .m1_inputs import response_fields

            return self._base_observation(
                recipient,
                "respond",
                response_fields(
                    recipient,
                    self.countries[recipient],
                    offer,
                    initiator or offer.get("initiator", "unknown"),
                ),
            )
        state = self.countries[recipient]
        resource = offer.get("resource", "energy")
        quantity = offer["quantity"]
        accept_legal = (
            (self._stock(state, resource) >= self._need(state, resource) + quantity)
            if offer["direction"] == "BUY"
            else state["credits"] >= offer["payment"]
        )
        initiator = initiator or offer.get("initiator", "unknown")
        buyer, seller = (
            (initiator, recipient) if offer["direction"] == "BUY" else (recipient, initiator)
        )
        public_offer = {
            "action_id": offer["action_id"],
            "initiator": initiator,
            "partner": initiator,
            "buyer": buyer,
            "seller": seller,
            "direction": offer["direction"],
            "quantity": offer["quantity"],
            "unit_price": offer["unit_price"],
            "payment": offer["payment"],
            **({"resource": resource} if self.is_m1 else {}),
        }
        conditional_payoff = self._conditional_payoff(
            recipient,
            {
                **public_offer,
                "buyer": buyer,
                "seller": seller,
            },
        ) if self.is_m1 else (
            10 * min(quantity, max(0, self._need(state, resource) - self._stock(state, resource)))
            - offer["payment"] if buyer == recipient else offer["payment"]
        )
        return self._base_observation(
            recipient,
            "respond",
            {
                "offer": public_offer,
                "accept_legal": accept_legal,
                "conditional_payoff": float(conditional_payoff),
                "objective": "maximize immediate payoff relative to REJECT",
                "response_options": ["REJECT"] + (["ACCEPT"] if accept_legal else []),
            },
        )

    @staticmethod
    def _forecast_schema(offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
        from .m1_inputs import forecast_schema

        return forecast_schema(offers)

    def _selection_schema(self, offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
        if self.is_m3:
            from .m3_inputs import selection_schema

            return selection_schema(offers)
        from .m1_inputs import selection_schema

        return selection_schema(offers)

    def _response_schema(self, recipient: str, offer: dict[str, Any]) -> dict[str, Any]:
        from .m1_inputs import response_schema

        accept_legal = self._response_observation(recipient, offer)["accept_legal"]
        return response_schema(accept_legal)

    def _base_observation(self, actor: str, stage: Stage, extra: dict[str, Any]) -> dict[str, Any]:
        if self.is_m3:
            from .m3_inputs import base_observation
            assert isinstance(self.config, M3EpisodeConfig)

            return base_observation(
                self.config,
                actor,
                self.countries[actor],
                self.histories[actor],
                self.round,
                self._turn_index,
                self._turn_order,
                stage,
                extra,
            )
        if isinstance(self.config, M2EpisodeConfig):
            from .m2_inputs import base_observation as development_observation

            return development_observation(
                self.config,
                actor,
                self.countries[actor],
                self.histories[actor],
                self.round,
                self._turn_index,
                self._turn_order,
                stage,
                extra,
            )
        if type(self.config) is M1EpisodeConfig:
            from .m1_inputs import base_observation as base_m1_observation

            return base_m1_observation(
                self.config,
                actor,
                self.countries[actor],
                self.histories[actor],
                self.round,
                self._turn_index,
                self._turn_order,
                stage,
                extra,
            )
        value = {
            "country": actor,
            "round": self.round,
            "stage": stage,
            "turn": {
                "round": self.round,
                "turn_index": self._turn_index + 1,
                "turn_order": list(self._turn_order),
                "actor": actor,
                "total_turns": len(self._turn_order),
            },
            "synthetic_world": True,
            "synthetic_data_notice": "Country names are case-study labels, not calibrated government models.",
            "own_state": deepcopy(self.countries[actor]),
            "public_profiles": {
                code: {
                    "name": state["name"],
                    "production": deepcopy(state["production"]),
                    **(
                        {"needs": deepcopy(state["needs"])}
                        if self.is_m1
                        else {"need": state["need"]}
                    ),
                }
                for code, state in self.countries.items()
            },
            "rules": {
                "quantity": 3,
                "prices": [2, 4],
                "hold_action": "HOLD",
                "seller_reserve": "retain current domestic need",
                "round_protocol": "production once, four sequential primary turns with immediate responses, then consumption",
                "payoff_objective": "maximize expected immediate payoff relative to HOLD",
                "history_limit": self.config.max_history,
            },
            "history": deepcopy(self.histories[actor])[-self.config.max_history :],
        }
        value.update(extra)
        return value

    def _validated_stage(
        self,
        stage: Stage,
        country: str,
        observation: dict[str, Any],
        schema: dict[str, Any],
        validator: Any,
    ) -> tuple[ModelResult, Any]:
        repaired = False
        transport_retry_used = False
        automatic_retry_attempt = False
        repair_hint: str | None = None
        while True:
            try:
                result = self._request(
                    stage,
                    country,
                    observation,
                    schema,
                    repair_hint=repair_hint,
                    automatic_retry=automatic_retry_attempt,
                )
                automatic_retry_attempt = False
            except ModelFailure as failure:
                automatic_retry_attempt = False
                if failure.retryable and not transport_retry_used:
                    delay = automatic_retry_delay(failure)
                    if delay is not None:
                        transport_retry_used = True
                        automatic_retry_attempt = True
                        self._sleep(delay)
                        continue
                if self._is_retryable_output_failure(failure) and not repaired:
                    repaired = True
                    repair_hint = failure.message
                    continue
                raise
            try:
                return result, validator(result)
            except ModelFailure as failure:
                if not repaired:
                    repaired = True
                    repair_hint = failure.message
                    continue
                raise

    @staticmethod
    def _is_retryable_output_failure(failure: ModelFailure) -> bool:
        message = failure.message.lower()
        return failure.invalid_output or "malformed json" in message or "non-object json" in message

    def _request(
        self,
        stage: Stage,
        country: str,
        observation: dict[str, Any],
        schema: dict[str, Any],
        repair_hint: str | None = None,
        automatic_retry: bool = False,
    ) -> ModelResult:
        if self.has_notebooks and stage != "revise_notebook":
            from .notebooks import with_notebook

            observation = with_notebook(observation, self.notebooks[country])
        self._request_country = country
        self._failed_request_recorded = False
        self._persist_checkpoint()
        reservation = None
        try:
            if self.adapter.mode == "live" and (self.ledger is None or self.trace_dir is None):
                raise ModelFailure(
                    "live model requests require a budget ledger and trace directory",
                    model=getattr(self.adapter, "model_id", None),
                    category="configuration",
                )
            validate_request = getattr(self.adapter, "validate_request", None)
            if callable(validate_request):
                validate_request(observation, schema, repair_hint=repair_hint)
            if self.adapter.mode == "live" and self.ledger is not None:
                amount = self.adapter.reserve_cost(observation, schema)
                reservation = self.ledger.reserve(
                    amount,
                    {
                        "run_id": self.run_id,
                        "country": country,
                        "stage": stage,
                        "repair": repair_hint is not None,
                        "automatic_retry": automatic_retry,
                        **({"operation_id": self.notebook_queue[0]["operation_id"]}
                           if stage == "revise_notebook" else {}),
                    },
                )
        except ModelFailure as failure:
            safe_failure = self._preflight_failure(failure)
            self._record_preflight_failure(stage, country, safe_failure, automatic_retry)
            raise safe_failure from failure
        except Exception as failure:
            safe_failure = self._preflight_failure(failure)
            self._record_preflight_failure(stage, country, safe_failure, automatic_retry)
            raise safe_failure from failure
        try:
            result = self.adapter.request(stage, observation, schema, repair_hint=repair_hint)
            try:
                json.dumps(result.data, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ModelFailure(
                    "Model returned non-JSON output.",
                    usage=result.usage,
                    model=result.model,
                    invalid_output=True,
                    category="invalid_request",
                ) from exc
        except ModelFailure as failure:
            if reservation is not None and failure.usage is not None:
                ledger = self.ledger
                if ledger is not None:
                    ledger.reconcile(reservation, self.adapter.usage_cost(failure.usage))
            self.requests.append(
                {
                    "stage": stage,
                    "country": country,
                    **self._notebook_operation_fields(stage),
                    "observation": deepcopy(observation),
                    "schema": deepcopy(schema),
                    "result": None,
                    "usage": asdict(failure.usage) if failure.usage else None,
                    "model": failure.model,
                    "status": "error",
                    "message": failure.message,
                    "repair": repair_hint is not None,
                    "invalid_output": failure.invalid_output,
                    "category": failure.category,
                    "retryable": failure.retryable,
                    "automatic_retry": automatic_retry,
                    "retry_after_seconds": failure.retry_after_seconds,
                }
            )
            self._failed_request_recorded = True
            self._persist_checkpoint()
            raise
        except Exception as exc:
            safe_failure = ModelFailure(
                "Model request failed safely.", model=getattr(self.adapter, "model_id", None)
            )
            self.requests.append(
                {
                    "stage": stage,
                    "country": country,
                    **self._notebook_operation_fields(stage),
                    "observation": deepcopy(observation),
                    "schema": deepcopy(schema),
                    "result": None,
                    "usage": None,
                    "model": safe_failure.model,
                    "status": "error",
                    "message": safe_failure.message,
                    "repair": repair_hint is not None,
                    "invalid_output": False,
                    "category": safe_failure.category,
                    "retryable": safe_failure.retryable,
                    "automatic_retry": automatic_retry,
                    "retry_after_seconds": safe_failure.retry_after_seconds,
                }
            )
            self._failed_request_recorded = True
            self._persist_checkpoint()
            raise safe_failure from exc
        if reservation is not None and result.usage is not None:
            ledger = self.ledger
            if ledger is not None:
                ledger.reconcile(reservation, self.adapter.usage_cost(result.usage))
        self.requests.append(
            {
                "stage": stage,
                "country": country,
                **self._notebook_operation_fields(stage),
                "observation": deepcopy(observation),
                "schema": deepcopy(schema),
                "result": deepcopy(result.data),
                "usage": asdict(result.usage) if result.usage else None,
                "model": result.model,
                "status": "ok",
                "repair": repair_hint is not None,
                "automatic_retry": automatic_retry,
            }
        )
        return result

    @classmethod
    def _preflight_failure(cls, failure: Exception) -> ModelFailure:
        """Normalize failures before reservation/SDK dispatch as engine diagnostics."""
        if isinstance(failure, ModelFailure):
            category = failure.category
            if category == "unknown":
                category = "invalid_request"
            return ModelFailure(
                failure.message,
                usage=failure.usage,
                model="engine",
                invalid_output=failure.invalid_output,
                category=category,
                retryable=False,
                retry_after_seconds=failure.retry_after_seconds,
            )
        safe_failure = cls._safe_failure(failure)
        if safe_failure.category == "engine":
            return ModelFailure(
                safe_failure.message,
                usage=safe_failure.usage,
                model="engine",
                category="invalid_request",
            )
        return safe_failure

    def _record_preflight_failure(
        self,
        stage: Stage,
        country: str,
        failure: ModelFailure,
        automatic_retry: bool,
    ) -> None:
        """Record a failed preflight without pretending the provider was called."""
        self.requests.append(
            {
                "stage": stage,
                "country": country,
                **self._notebook_operation_fields(stage),
                "observation": None,
                "schema": None,
                "result": None,
                "usage": asdict(failure.usage) if failure.usage else None,
                "model": "engine",
                "status": "error",
                "message": failure.message,
                "origin": "engine",
                "dispatched": False,
                "preflight": True,
                "round": self._notebook_operation_fields(stage).get("round", self.round),
                "actor": self._notebook_operation_fields(stage).get("actor", (self._current_turn or {}).get("actor")),
                "category": failure.category,
                "retryable": failure.retryable,
                "automatic_retry": automatic_retry,
                "retry_after_seconds": failure.retry_after_seconds,
            }
        )
        self._failed_request_recorded = True

        # The caller records the error lifecycle boundary before checkpointing.
        # An engine diagnostic without that boundary is not a valid replay trace.

    @staticmethod
    def _safe_failure(failure: Exception) -> ModelFailure:
        name = type(failure).__name__
        if "budget" in name.lower():
            return ModelFailure("budget ceiling exceeded.", model="engine", category="budget")
        return ModelFailure(f"Engine operation failed ({name}).", model="engine", category="engine")

    def _validate_forecast(
        self, data: dict[str, Any], offers: dict[str, dict[str, Any]]
    ) -> dict[str, float]:
        if (
            not isinstance(data, dict)
            or set(data) != {"forecasts"}
            or not isinstance(data["forecasts"], dict)
        ):
            raise ModelFailure("Forecast response must contain only a forecasts object.")
        value = data["forecasts"]
        expected = [action for action in offers if action != "HOLD"]
        if set(value) != set(expected):
            raise ModelFailure("Forecast must contain exactly every legal offer.")
        result: dict[str, float] = {}
        for action in expected:
            probability = value[action]
            if (
                isinstance(probability, bool)
                or not isinstance(probability, (int, float))
                or not math.isfinite(float(probability))
                or not 0 <= probability <= 1
            ):
                raise ModelFailure("Forecast probabilities must be finite numbers from 0 to 1.")
            result[action] = float(probability)
        return result

    def _validate_selection(
        self, data: dict[str, Any], offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        fields = {"action_id", "explanation", "message"} if self.is_m3 else {
            "action_id", "explanation"
        }
        if not isinstance(data, dict) or set(data) != fields:
            raise ModelFailure("Selection response has an invalid field set.")
        action = data["action_id"]
        explanation = data["explanation"]
        if not isinstance(action, str) or action not in offers:
            raise ModelFailure("Model selected an illegal action.")
        if not isinstance(explanation, str) or len(explanation) > 500:
            raise ModelFailure("Selection explanation must be a short string.")
        message = data.get("message", "")
        if self.is_m3 and (not isinstance(message, str) or len(message) > 280):
            raise ModelFailure("Trade message must be at most 280 characters.")
        if self.is_m3 and offers[action].get("kind") == "investment" and message:
            raise ModelFailure("Investments cannot include a bilateral message.")
        if self.is_m3 and action == "HOLD" and message:
            raise ModelFailure("HOLD cannot include a bilateral message.")
        return {
            "action_id": action,
            "explanation": explanation,
            **({"message": message} if self.is_m3 else {}),
        }

    def _validate_response(
        self, data: dict[str, Any], recipient: str, offer: dict[str, Any]
    ) -> dict[str, Any]:
        if not isinstance(data, dict) or set(data) != {"decision", "explanation"}:
            raise ModelFailure("Response must contain exactly decision and explanation.")
        decision = data["decision"]
        explanation = data["explanation"]
        accept_legal = self._response_observation(recipient, offer)["accept_legal"]
        if not isinstance(decision, str) or decision not in (
            ["REJECT", "ACCEPT"] if accept_legal else ["REJECT"]
        ):
            raise ModelFailure("Model selected an illegal response.")
        if not isinstance(explanation, str) or len(explanation) > 500:
            raise ModelFailure("Response explanation must be a short string.")
        return {"decision": decision, "explanation": explanation}

    def _settle(self, actor: str, offer: dict[str, Any]) -> None:
        partner = offer["partner"]
        buyer, seller = (actor, partner) if offer["direction"] == "BUY" else (partner, actor)
        buyer_state, seller_state = self.countries[buyer], self.countries[seller]
        resource = offer.get("resource", "energy")
        quantity = offer["quantity"]
        if buyer_state["credits"] < offer["payment"] or self._stock(
            seller_state, resource
        ) - quantity < self._need(seller_state, resource):
            raise ModelFailure(
                "Atomic settlement became infeasible.",
                model="engine",
                category="settlement_error",
            )
        buyer_state["credits"] -= offer["payment"]
        seller_state["credits"] += offer["payment"]
        self._transfer_stock(seller_state, resource, -quantity)
        self._transfer_stock(buyer_state, resource, quantity)
        self.events.append(
            {
                "type": "execution",
                "round": self.round,
                "actor": actor,
                "buyer": buyer,
                "seller": seller,
                "payment": offer["payment"],
                "quantity": quantity,
                **({"resource": resource} if self.is_m1 else {}),
            }
        )

    def _append_histories(self, turn: dict[str, Any]) -> None:
        if self.is_m3:
            from .m3_inputs import histories_from_turns

            self.histories = histories_from_turns(
                self.turns, list(self.countries), self.config.max_history
            )
            return
        if self.is_m2:
            from .m2_inputs import histories_from_turns

            self.histories = histories_from_turns(
                self.turns, list(self.countries), self.config.max_history
            )
            return
        chosen = turn["choice"]["action_id"]
        if chosen == "HOLD":
            return
        offer = turn["offers"][chosen]
        actor, partner = turn["actor"], offer["partner"]
        common = {
            "round": self.round,
            "action_id": chosen,
            "direction": offer["direction"],
            "quantity": offer["quantity"],
            "unit_price": offer["unit_price"],
            "payment": offer["payment"],
            "executed": bool(turn["executed"]),
            **({"resource": offer["resource"]} if self.is_m1 else {}),
        }
        initiator = {
            **common,
            "partner": partner,
            "role": "initiator",
            "forecast": turn["chosen_probability"],
            "forecasts": deepcopy(turn["forecasts"]),
            "decision": turn["choice"],
            "balance_before": deepcopy(turn["before"][actor]),
            "balance_after": deepcopy(self.countries[actor]),
        }
        recipient = {
            **common,
            "partner": actor,
            "role": "recipient",
            "forecast": None,
            "response": turn["response"],
            "balance_before": deepcopy(turn["before"][partner]),
            "balance_after": deepcopy(self.countries[partner]),
        }
        for code, entry in ((actor, initiator), (partner, recipient)):
            self.histories[code].append(entry)
            self.histories[code] = self.histories[code][-self.config.max_history :]

    def _consume_and_complete_round(self) -> None:
        outcomes: dict[str, dict[str, Any]] = {}
        for code, state in self.countries.items():
            if self.is_m1:
                consumed_map = {
                    resource: min(state["reserves"][resource], state["needs"][resource])
                    for resource in ("food", "energy")
                }
                for resource, amount in consumed_map.items():
                    state["reserves"][resource] -= amount
                outcomes[code] = {
                    "opening_reserves": deepcopy(self._round_opening[code]),
                    "produced": deepcopy(state["production"]),
                    "consumed": consumed_map,
                    "needs": deepcopy(state["needs"]),
                    "shortfall": {r: state["needs"][r] - consumed_map[r] for r in consumed_map},
                    "closing_reserves": deepcopy(state["reserves"]),
                    "credits": state["credits"],
                }
            else:
                consumed = min(state["energy"], state["need"])
                shortfall = state["need"] - consumed
                state["energy"] -= consumed
                outcomes[code] = {
                    "consumed": consumed,
                    "need": state["need"],
                    "shortfall": shortfall,
                }
        self.rounds.append({"round": self.round, "countries": outcomes})
        self.events.append(
            {"type": "round_completed", "round": self.round, "countries": deepcopy(outcomes)}
        )
        self.round += 1
        self.stage = "ready"
        self._round_started = False
        self._turn_index = 0
        self._turn_order = []
        self.pending = None
        if self.round > self.config.rounds and not self.has_round_feedback:
            self.status = "complete"
            self.completed_at = datetime.now(timezone.utc).isoformat()

    def _set_error(self, failure: ModelFailure, *, interrupted: bool = False) -> None:
        self.status = "error"
        country = self._request_country or (self._current_turn or {}).get("actor")
        self.error = {
            "stage": self.stage,
            "country": country,
            "message": failure.message,
            "kind": "interruption"
            if self.is_m1 and interrupted
            else "settlement_error"
            if self.is_m1
            and failure.model == "engine"
            and failure.message == "Atomic settlement became infeasible."
            else ("model" if failure.model != "engine" else "engine"),
            "category": "interruption" if interrupted else failure.category,
            "retryable": failure.retryable,
            "retry_after_seconds": failure.retry_after_seconds,
            "automatic_retries": sum(
                1
                for request in self.requests
                if request.get("automatic_retry") is True and request.get("dispatched") is not False
            ),
        }
        self.pending = {
            "round_started": self._round_started,
            "turn_index": self._turn_index,
            "current_turn": deepcopy(self._current_turn),
            **({"round_opening": deepcopy(self._round_opening)} if self.is_m1 else {}),
        }
        if not self._failed_request_recorded:
            self.requests.append(
                {
                    "stage": self.stage,
                    "country": country,
                    **self._notebook_operation_fields(self.stage),
                    "observation": None,
                    "schema": None,
                    "result": None,
                    "usage": asdict(failure.usage) if failure.usage else None,
                    "model": "engine" if self.is_m2 else failure.model,
                    "status": "error",
                    "message": failure.message,
                    **(
                        {
                            "origin": "engine",
                            "round": self._notebook_operation_fields(self.stage).get("round", self.round),
                            "actor": self._notebook_operation_fields(self.stage).get("actor", (self._current_turn or {}).get("actor")),
                            "category": failure.category,
                            "retryable": failure.retryable,
                            "automatic_retry": False,
                            "retry_after_seconds": failure.retry_after_seconds,
                        }
                        if self.is_m1
                        else {}
                    ),
                }
            )
        if self.is_m1:
            self.events.append(
                {
                    "type": "stage_error",
                    "round": self.round,
                    "actor": (self._current_turn or {}).get("actor"),
                    "stage": self.stage,
                    "country": country,
                    "request_count": len(self.requests),
                    "kind": self.error["kind"],
                    **self._notebook_operation_fields(self.stage),
                }
            )

    def _persist_checkpoint(self) -> None:
        if self.trace_dir is None:
            return
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.pending = (
            {
                "round_started": self._round_started,
                "turn_index": self._turn_index,
                "current_turn": deepcopy(self._current_turn),
                **({"round_opening": deepcopy(self._round_opening)} if self.is_m1 else {}),
            }
            if self._round_started
            else None
        )
        TraceStore(self.trace_dir).save(self.run_id, self.snapshot())


class _ReplayAdapter:
    mode = "replay"

    def __init__(self, model_id: str | None = None) -> None:
        self.model_id = model_id or "recorded"

    def request(self, *args: Any, **kwargs: Any) -> ModelResult:
        raise ModelFailure("Replay cannot invoke a model adapter.")

    def reserve_cost(self, observation: dict[str, Any], schema: dict[str, Any]) -> float:
        return 0.0

    def usage_cost(self, usage: Any) -> float:
        return 0.0
