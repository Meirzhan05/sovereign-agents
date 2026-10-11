"""Engine-owned state machine for the bounded v1 country-trading episode."""

from __future__ import annotations

import json
import math
import random
import re
import uuid
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .config import EpisodeConfig, M1CountryConfig, M1EpisodeConfig, config_from_dict
from .contracts import ModelAdapter, ModelFailure, ModelResult, Stage
from .m1_rules import legal_offers, selection_reference
from .trace import TraceStore


class EpisodeController:
    """Public seam for starting, advancing, recovering, and replaying an episode."""

    def __init__(
        self,
        config: EpisodeConfig | M1EpisodeConfig | None = None,
        adapter: ModelAdapter | None = None,
        *,
        trace_dir: Path | None = None,
        ledger: Any | None = None,
    ) -> None:
        self.config = config or EpisodeConfig()
        self.is_m1 = isinstance(self.config, M1EpisodeConfig)
        if adapter is None:
            raise ValueError("EpisodeController requires an explicit model adapter")
        self.adapter: ModelAdapter = adapter
        self.trace_dir = Path(trace_dir) if trace_dir else None
        self.ledger = ledger
        if self.adapter.mode == "live" and self.trace_dir is None:
            ledger_path = getattr(ledger, "path", None)
            if ledger_path is not None:
                self.trace_dir = Path(ledger_path).parent / "runs"
        self.run_id = uuid.uuid4().hex
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.completed_at: str | None = None
        self.source_mode = self.adapter.mode
        self.mode = self.source_mode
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

    def _build_trace_metadata(self) -> dict[str, Any]:
        provider_metadata = getattr(self.adapter, "metadata", None)
        return {
            "config_version": 2 if self.is_m1 else "v1-autonomous-2",
            "prompt_version": getattr(self.adapter, "prompt_version", "v1"),
            "observation_version": 3 if self.is_m1 else 2,
            "schemas_version": 2 if self.is_m1 else 1,
            **({"rules_version": "M1", "action_version": 2} if self.is_m1 else {}),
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
            "schema_version": 2 if self.is_m1 else 1,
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
        self.run_id = uuid.uuid4().hex
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.completed_at = None
        self._initialize_state()
        self.events.append({"type": "reset", "run_id": self.run_id})
        self._persist_checkpoint()
        return self.snapshot()

    def export(self) -> str:
        snapshot = self.snapshot()
        text = json.dumps(snapshot, sort_keys=True, indent=2)
        if self.trace_dir is not None:
            TraceStore(self.trace_dir).save(self.run_id, snapshot)
        return text

    @classmethod
    def load_replay(cls, text: str) -> "EpisodeController":
        snapshot = cls._validated_snapshot(text)
        controller = cls(
            config=config_from_dict(snapshot["config"]),
            adapter=_ReplayAdapter(snapshot.get("model_id")),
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
        if observation_version != (3 if snapshot["schema_version"] == 2 else 2):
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
        )
        controller._restore_snapshot(snapshot)
        controller.mode = getattr(adapter, "mode", "live")
        controller.source_mode = controller.mode
        if controller.is_m1 and controller.status == "ready" and controller._current_turn:
            from .m1_inputs import INTERRUPTION_MESSAGE

            current = controller._current_turn
            next_stage = None
            country = current["actor"]
            if not current.get("forecast_committed"):
                if any(action != "HOLD" for action in current["offers"]):
                    next_stage = "forecast"
            elif current.get("choice") is None:
                next_stage = "select"
            elif current["choice"]["action_id"] != "HOLD" and current.get("executed") is None:
                next_stage = "respond"
                country = current["offers"][current["choice"]["action_id"]]["partner"]
            if next_stage is not None:
                controller.stage = next_stage
                controller._request_country = country
                controller._failed_request_recorded = False
                controller._set_error(
                    ModelFailure(INTERRUPTION_MESSAGE, model="engine"), interrupted=True
                )
                controller._persist_checkpoint()
        return controller

    @classmethod
    def _validated_snapshot(cls, text: str) -> dict[str, Any]:
        if not isinstance(text, str) or len(text.encode("utf-8")) > 5_000_000:
            raise ValueError("trace is missing or exceeds the 5 MB limit")

        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid numeric constant {value}")

        try:
            snapshot = json.loads(text, parse_constant=reject_constant)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise ValueError("trace is not valid JSON") from exc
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
            code: [self._project_history_entry(entry) for entry in entries]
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

    def _run_round(self) -> None:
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
            self._current_turn = None
            self._turn_index += 1
            self._persist_checkpoint()
        self._consume_and_complete_round()
        self._notify_progress()

    def _start_round(self) -> None:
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
        }

    def _run_turn(self, turn: dict[str, Any]) -> None:
        actor = turn["actor"]
        legal = turn["offers"] if turn.get("forecast_committed") else self._legal_offers(actor)
        turn["offers"] = legal
        if not turn.get("forecast_committed", False):
            self.stage = "forecast"
            self._notify_progress()
            if any(action != "HOLD" for action in legal):
                forecast_result, forecasts = self._validated_stage(
                    "forecast",
                    actor,
                    self._forecast_observation(actor, legal),
                    self._forecast_schema(legal),
                    lambda result: self._validate_forecast(result.data, legal),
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
            if any(action != "HOLD" for action in legal):
                self.events.append(
                    {"type": "forecast_committed", "round": self.round, "actor": actor}
                )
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
            turn["comparator"] = selection_reference(legal, turn["forecasts"], chosen)
            turn["chosen_probability"] = turn["forecasts"].get(chosen)
            self._notify_progress()
        chosen = turn["choice"]["action_id"]
        if chosen == "HOLD":
            turn["executed"] = False
            turn["response"] = {"decision": "HOLD", "explanation": "No offer was made."}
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
            self._notify_progress()
            if response["decision"] == "ACCEPT":
                self._settle(actor, offer)
                turn["executed"] = True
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

    def _legal_offers(self, actor: str) -> dict[str, dict[str, Any]]:
        if isinstance(self.config, M1EpisodeConfig):
            return legal_offers(actor, self.countries[actor], self.countries, self.config)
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
        conditional_payoff = (
            (
                10
                * min(quantity, max(0, self._need(state, resource) - self._stock(state, resource)))
                - offer["payment"]
            )
            if buyer == recipient
            else offer["payment"]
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

    @staticmethod
    def _selection_schema(offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
        from .m1_inputs import selection_schema

        return selection_schema(offers)

    def _response_schema(self, recipient: str, offer: dict[str, Any]) -> dict[str, Any]:
        from .m1_inputs import response_schema

        accept_legal = self._response_observation(recipient, offer)["accept_legal"]
        return response_schema(accept_legal)

    def _base_observation(self, actor: str, stage: Stage, extra: dict[str, Any]) -> dict[str, Any]:
        if isinstance(self.config, M1EpisodeConfig):
            from .m1_inputs import base_observation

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
        try:
            result = self._request(stage, country, observation, schema)
        except ModelFailure as failure:
            if not self._is_retryable_output_failure(failure):
                raise
            repaired = True
            result = self._request(stage, country, observation, schema, repair_hint=failure.message)
        try:
            return result, validator(result)
        except ModelFailure as failure:
            if repaired:
                raise
            repaired_result = self._request(
                stage, country, observation, schema, repair_hint=failure.message
            )
            return repaired_result, validator(repaired_result)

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
    ) -> ModelResult:
        self._request_country = country
        self._failed_request_recorded = False
        self._persist_checkpoint()
        if self.adapter.mode == "live" and (self.ledger is None or self.trace_dir is None):
            raise ModelFailure(
                "live model requests require a budget ledger and trace directory",
                model=getattr(self.adapter, "model_id", None),
            )
        reservation = None
        validate_request = getattr(self.adapter, "validate_request", None)
        if callable(validate_request):
            validate_request(observation, schema, repair_hint=repair_hint)
        if self.adapter.mode == "live" and self.ledger is not None:
            amount = self.adapter.reserve_cost(observation, schema)
            reservation = self.ledger.reserve(
                amount, {"run_id": self.run_id, "country": country, "stage": stage}
            )
        try:
            result = self.adapter.request(stage, observation, schema, repair_hint=repair_hint)
        except ModelFailure as failure:
            if reservation is not None and failure.usage is not None:
                ledger = self.ledger
                if ledger is not None:
                    ledger.reconcile(reservation, self.adapter.usage_cost(failure.usage))
            self.requests.append(
                {
                    "stage": stage,
                    "country": country,
                    "observation": deepcopy(observation),
                    "schema": deepcopy(schema),
                    "result": None,
                    "usage": asdict(failure.usage) if failure.usage else None,
                    "model": failure.model,
                    "status": "error",
                    "message": failure.message,
                    **(
                        {
                            "repair": repair_hint is not None,
                            "invalid_output": failure.invalid_output,
                        }
                        if self.is_m1
                        else {}
                    ),
                }
            )
            self._failed_request_recorded = True
            raise
        except Exception as exc:
            safe_failure = ModelFailure(
                "Model request failed safely.", model=getattr(self.adapter, "model_id", None)
            )
            self.requests.append(
                {
                    "stage": stage,
                    "country": country,
                    "observation": deepcopy(observation),
                    "schema": deepcopy(schema),
                    "result": None,
                    "usage": None,
                    "model": safe_failure.model,
                    "status": "error",
                    "message": safe_failure.message,
                    **(
                        {"repair": repair_hint is not None, "invalid_output": False}
                        if self.is_m1
                        else {}
                    ),
                }
            )
            self._failed_request_recorded = True
            raise safe_failure from exc
        if reservation is not None and result.usage is not None:
            ledger = self.ledger
            if ledger is not None:
                ledger.reconcile(reservation, self.adapter.usage_cost(result.usage))
        self.requests.append(
            {
                "stage": stage,
                "country": country,
                "observation": deepcopy(observation),
                "schema": deepcopy(schema),
                "result": deepcopy(result.data),
                "usage": asdict(result.usage) if result.usage else None,
                "model": result.model,
                "status": "ok",
                **({"repair": repair_hint is not None} if self.is_m1 else {}),
            }
        )
        return result

    @staticmethod
    def _safe_failure(failure: Exception) -> ModelFailure:
        name = type(failure).__name__
        if "budget" in name.lower():
            return ModelFailure("budget ceiling exceeded.", model="engine")
        return ModelFailure(f"Engine operation failed ({name}).", model="engine")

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
        if not isinstance(data, dict) or set(data) != {"action_id", "explanation"}:
            raise ModelFailure("Selection response must contain exactly action_id and explanation.")
        action = data["action_id"]
        explanation = data["explanation"]
        if not isinstance(action, str) or action not in offers:
            raise ModelFailure("Model selected an illegal action.")
        if not isinstance(explanation, str) or len(explanation) > 500:
            raise ModelFailure("Selection explanation must be a short string.")
        return {"action_id": action, "explanation": explanation}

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
            raise ModelFailure("Atomic settlement became infeasible.", model="engine")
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
        if self.round > self.config.rounds:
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
                    "observation": None,
                    "schema": None,
                    "result": None,
                    "usage": asdict(failure.usage) if failure.usage else None,
                    "model": failure.model,
                    "status": "error",
                    "message": failure.message,
                    **(
                        {
                            "origin": "engine",
                            "round": self.round,
                            "actor": (self._current_turn or {}).get("actor"),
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
