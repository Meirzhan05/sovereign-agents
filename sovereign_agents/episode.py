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

from . import trace as trace_limits
from .config import (
    EpisodeConfig,
    M1CountryConfig,
    M1EpisodeConfig,
    M2EpisodeConfig,
    M3EpisodeConfig,
    M4EpisodeConfig,
    M4FullNotebookEpisodeConfig,
    M4NotebookEpisodeConfig,
    M4PhasesEpisodeConfig,
    M4WorldEpisodeConfig,
    RealWorldEpisodeConfig,
    config_from_dict,
    validate_reproducible_external_events,
)
from .contracts import ModelAdapter, ModelFailure, ModelResult, Stage
from .m1_rules import legal_offers, selection_reference
from .m2_inputs import (
    OBSERVATION_POLICY_KEY,
    OBSERVATION_POLICY_VERSION,
    apply_observation_policy,
    condition_evidence_map,
)
from .message_policy import (
    MESSAGE_POLICY_KEY,
    MESSAGE_POLICY_VERSION,
    REQUEST_POLICY_KEY,
    validate_message_result,
    validate_snapshot_policy,
)
from .providers import (
    COUNTRY_REQUEST_TIMEOUT_SECONDS,
    _positive_seconds,
    _valid_timeout_transition,
)
from .recovery import automatic_retry_delay, validate_provider_diagnostics
from .trace import MAX_TRACE_BYTES, TraceStore, encode_trace, read_trace_text
from .versions import (
    M4_PROMPT_KEYS,
    NOTEBOOK_SCHEMA_VERSIONS,
    PHASE_SCHEMA_VERSIONS,
    PROMPT_VERSIONS,
)

# Room kept in the trace for a dispatched request's response before the request
# is sent, so that its paid result can still be checkpointed under the limit.
CHECKPOINT_RESPONSE_RESERVE_BYTES = 1_000_000
CHECKPOINT_FAILURE_MESSAGE = (
    "The run checkpoint could not be saved within the 25 MB trace limit. "
    "No further model request is sent; earlier saved progress and spending are preserved."
)
PHASE_CHECKPOINT_FAILURE_MESSAGE = (
    "The run checkpoint could not be saved within the 320 MB version 10 trace limit. "
    "No further model request is sent; earlier saved progress and spending are preserved."
)
UNSAVABLE_TEXT_MESSAGE = (
    "The run contains text that cannot be saved (an unpaired surrogate character). "
    "No further model request is sent; earlier saved progress and spending are preserved."
)
# A JSON escape of a UTF-16 surrogate code unit (D800-DFFF).
_ESCAPED_SURROGATE = re.compile(r"\\u[dD][89a-fA-F]")
# Exceptions a malformed recording can raise inside validation; callers receive
# a ValueError instead.
_MALFORMED_TRACE_ERRORS = (
    TypeError,
    AttributeError,
    KeyError,
    IndexError,
    OverflowError,
    RecursionError,
    AssertionError,
)

# Version 10 (ADR 0040) observation text. Earlier versions keep their own.
SKIPPED_SLOT_EXPLANATION = "Engine skip: the slot's only legal action was HOLD; no request was sent."
PHASE_ROUND_PROTOCOL = (
    "production once; one phase per commodity in the round's phase order, then a domestic phase; "
    "in a commodity phase countries take slots in passes in the phase's country order, and an "
    "offer earns another slot in the next pass while HOLD ends the country's phase; responses "
    "settle immediately; then consumption"
)
PHASE_OFFER_LIMIT = "at most one offer per partner per commodity per round"
PHASE_ROUND_TRIP_RULE = (
    "after a settled trade with a partner in a commodity this round, neither country may start "
    "a trade on the opposite side with the other in that commodity this round"
)
PHASE_HISTORY_SCOPE = (
    "commodity slots and their responses: last six own interactions in the slot's commodity, "
    "plus own interactions earlier this round in other commodities; domestic slot: last six "
    "own interactions overall"
)
COMMODITY_SLOT_OBJECTIVE = (
    "Choose one offer in this commodity or HOLD. Evaluate trades by expected immediate payoff "
    "relative to HOLD using the exact forecasts. An offer earns another slot in this commodity "
    "in the next pass; HOLD ends your turns in this commodity this round."
)
DOMESTIC_SLOT_OBJECTIVE = (
    "Choose one domestic investment or HOLD. Evaluate investment over the remaining finite "
    "episode horizon; it no longer replaces a trade."
)


def progress_marker(snapshot: dict[str, Any]) -> tuple[Any, ...]:
    """Summarize durable progress so a stepping loop can stop when nothing changed."""
    return (
        snapshot.get("round"),
        snapshot.get("status"),
        snapshot.get("stage"),
        len(snapshot.get("requests") or ()),
        len(snapshot.get("turns") or ()),
        len(snapshot.get("events") or ()),
        len(snapshot.get("notebook_revisions") or ()),
    )


class _CheckpointError(ValueError):
    """A checkpoint could not be durably saved."""


class UnsettleableMarketReply(ModelFailure):
    """A market reply whose orders cannot be settled (ADR 0042), e.g. overspending."""


class UnplayableSelection(ModelFailure):
    """A selection reply that cannot be played, e.g. a combination not on the legal menu."""


# Owner decision, November 17, 2026 (option A, extended to the notebook): in version 11 a
# notebook revision still invalid after its one repair keeps the country's previous
# notebook; the run goes on and the failure is recorded. The rule applies from this
# request index on, so recordings made before it still replay with their recorded stop.
NOTEBOOK_HOLD_KEY = "notebook_hold"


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
        self.has_world_rules = isinstance(self.config, M4WorldEpisodeConfig)
        # ADR 0040: commodity phases replace the single primary turn (version 10).
        self.has_phases = isinstance(self.config, M4PhasesEpisodeConfig)
        # The real-data world (ADRs 0041-0045): real units, band, F2 and P2 (version 11).
        self.has_real_world = isinstance(self.config, RealWorldEpisodeConfig)
        self.schema_version = (
            11 if self.has_real_world
            else 10 if self.has_phases
            else 9 if self.has_world_rules
            else 8 if self.has_round_feedback else 7 if self.has_notebooks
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
                expected_prompt = PROMPT_VERSIONS[self._m4_prompt_key() if self.is_m4 else rules]
                if getattr(adapter, "prompt_version", None) != expected_prompt:
                    raise ValueError("configured model adapter prompt does not match the episode")
        self.adapter: ModelAdapter = adapter
        if self.is_m3:
            declared_prompt = getattr(adapter, "prompt_version", None)
            expected_prompt = PROMPT_VERSIONS[self._m4_prompt_key() if self.is_m4 else "M3"]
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
            if self.has_real_world:
                # ADR 0043 (S2): the sell amount goes to a stock that is never consumed.
                state["sell_stock"] = {resource: 0 for resource in self._resources}
                state["input_labels"] = {}
            if self.is_m2:
                state["investments"] = []
            if self.is_m4:
                assert isinstance(self.config, M4EpisodeConfig)
                assert isinstance(country, M1CountryConfig)
                state["underlying_production"] = dict(country.production)
                state["investment_production"] = {resource: 0 for resource in self._resources}
                if self.config.scenario == "changing" or self.has_notebooks:
                    state["reserve_weights"] = {resource: 0 for resource in self._resources}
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
        # Version 10: the slot being run, rebuilt from the recorded turns.
        self._slot: Any | None = None
        self._reset_phase_caches()
        self._budget_snapshot: dict[str, Any] = {}
        self._request_country: str | None = None
        self._progress_callback: Callable[[dict[str, Any]], None] | None = None
        self._round_opening: dict[str, dict[str, int]] = {}
        self._failed_request_recorded = False
        self._checkpoint_bytes: int | None = None
        self.notebooks: dict[str, dict[str, Any] | None] = {code: None for code in self.countries}
        self.notebook_revisions: list[dict[str, Any]] = []
        self.notebook_queue: list[dict[str, Any]] = []

    def _m4_prompt_key(self) -> str:
        """Prompt identifier of this M4 contract version."""
        return M4_PROMPT_KEYS[self.schema_version]

    @property
    def _resources(self) -> tuple[str, ...]:
        """Traded resources of this configuration (food/energy before version 11)."""
        if isinstance(self.config, M1EpisodeConfig):
            return tuple(type(self.config).RESOURCE_NAMES)
        return ("energy",)

    def _month(self, round_number: int | None = None) -> str:
        """Calendar month of a round (version 11): one round is one month."""
        from .real_units import month_range

        assert isinstance(self.config, RealWorldEpisodeConfig)
        number = self.round if round_number is None else round_number
        return month_range(self.config.start_month, number)[-1]

    def _band(self, series: str, round_number: int | None = None) -> Any:
        """Public band of one series in a round (ADR 0041)."""
        from .band_rules import SeriesBand

        assert isinstance(self.config, RealWorldEpisodeConfig)
        return SeriesBand(
            series,
            self._month(round_number),
            self.config.reference(series, self._month(round_number)),
            tuple(self.config.trade_grids[series].quantities),
            self.config.mmbtu_factor,
            tuple(self.config.trade_grids[series].prices),
        )

    @property
    def _access_table(self) -> tuple[Any, ...]:
        """The configuration's access rows (ADR 0042), validated once."""
        cached = getattr(self, "_access_cache", None)
        if cached is None:
            assert isinstance(self.config, RealWorldEpisodeConfig)
            cached = self._access_cache = self.config.access_table
        return cached

    def _pair_access(self, series: str) -> Callable[[str, str], tuple[bool, Any]]:
        """``(exporter, importer) -> (closed, tariff rate)`` for one series this round."""
        from .market_rules import access_state

        month = self._month()

        def lookup(exporter: str, importer: str) -> tuple[bool, Any]:
            found = access_state(self._access_table, exporter, importer, series, month)
            return found.closed, found.tariff_rate

        return lookup

    def _market_terms(self, actor: str, series: str) -> Any:
        from .market_rules import market_terms

        assert isinstance(self.config, RealWorldEpisodeConfig)
        return market_terms(actor, self._band(series), self.config.tau(series), self._access_table)

    def _market_alternative(self, actor: str, series: str) -> Any:
        """The actor's own market outside option for P2 (ADR 0041 Decision 6)."""
        from .band_rules import MarketAlternative
        from .market_rules import landed_with_duty

        terms = self._market_terms(actor, series)
        return MarketAlternative(
            landed_with_duty(terms), terms.sell_cents, terms.buy_limit, terms.sell_limit
        )

    def _real_world_menu(self, actor: str) -> dict[str, dict[str, Any]]:
        """Every legal cell over every series; phases restrict it to the slot."""
        from .band_rules import legal_cells

        menu: dict[str, dict[str, Any]] = {"HOLD": {"action_id": "HOLD", "payoff": 0.0}}
        for series in self._resources:
            menu.update(legal_cells(
                actor, self.countries[actor], self.countries, self._band(series),
                self._market_alternative(actor, series), self._pair_access(series),
            ))
        return dict(sorted(menu.items()))

    def _comparator(
        self, menu: dict[str, dict[str, Any]], forecasts: dict[str, float], chosen: str
    ) -> dict[str, Any]:
        if self.has_real_world:
            from .band_rules import selection_reference_f2

            return selection_reference_f2(menu, forecasts, chosen)
        return selection_reference(menu, forecasts, chosen)

    def _chosen_probability(self, turn: dict[str, Any], chosen: str) -> float | None:
        if self.has_real_world:
            if chosen == "HOLD" or chosen not in turn["offers"]:
                return None
            from .band_rules import forecast_key

            cell = turn["offers"][chosen]
            return turn["forecasts"].get(forecast_key(cell["partner"], cell["direction"], cell["point"]))
        return turn["forecasts"].get(chosen)

    def _slot_band(self) -> Any:
        slot = self._slot
        assert slot is not None and not slot.domestic
        return self._band(slot.phase)

    def _build_trace_metadata(self) -> dict[str, Any]:
        provider_metadata = getattr(self.adapter, "metadata", None)
        m4 = self.is_m4
        m4_prompt = self._m4_prompt_key() if m4 else "M3"
        policy_version = getattr(self.adapter, "bilateral_message_policy_version", None)
        metadata = {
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
        if self.is_m3 and policy_version == MESSAGE_POLICY_VERSION:
            metadata[MESSAGE_POLICY_KEY] = {
                "version": MESSAGE_POLICY_VERSION,
                "start_request_index": 0,
            }
        if m4:
            # New M4 runs never show global scenario-event IDs to countries
            # (ADR 0017). Restored runs keep their recorded metadata instead.
            metadata[OBSERVATION_POLICY_KEY] = {
                "version": OBSERVATION_POLICY_VERSION,
                "start_request_index": 0,
            }
        if self.has_real_world:
            metadata[NOTEBOOK_HOLD_KEY] = {"start_request_index": 0}
        return metadata

    def _notebook_hold_applies(self, request_index: int) -> bool:
        hold = self.trace_metadata.get(NOTEBOOK_HOLD_KEY)
        start = hold.get("start_request_index") if isinstance(hold, dict) else None
        return (self.has_real_world and type(start) is int
                and request_index >= start)

    def _apply_observation_policy(self, observation: dict[str, Any]) -> dict[str, Any]:
        """Project a participant observation under the run's recorded policy."""
        policy = self.trace_metadata.get(OBSERVATION_POLICY_KEY)
        if not isinstance(policy, dict) or policy.get("version") != OBSERVATION_POLICY_VERSION:
            return observation
        return apply_observation_policy(
            observation, condition_evidence_map(getattr(self.config, "external_events", ()))
        )

    def _provider_request_parameters(self) -> dict[str, Any]:
        """Capture the provider settings used by a newly dispatched request."""
        return {
            "max_output_tokens": getattr(self.adapter, "max_output_tokens", None),
            "timeout_seconds": getattr(self.adapter, "timeout_seconds", None),
            "max_input_bytes": getattr(self.adapter, "max_input_bytes", None),
        }

    def _provider_response_fields(self) -> dict[str, Any]:
        """Server identity a live adapter reported for this dispatch, if it reports one.

        Only adapters with ``response_provenance`` (the self-hosted model) add
        the field, so other recordings keep their request shape.
        """
        provenance = getattr(self.adapter, "response_provenance", None)
        if not callable(provenance):
            return {}
        value = provenance()
        return {"provider_response": deepcopy(value)} if isinstance(value, dict) and value else {}

    def _message_policy_request_fields(self) -> dict[str, int]:
        if self._bilateral_messages_active():
            return {REQUEST_POLICY_KEY: MESSAGE_POLICY_VERSION}
        return {}

    def _ensure_bilateral_message_policy(self) -> None:
        """Attach the current speaking policy at the first request boundary."""
        if not self.is_m3 or getattr(self.adapter, "bilateral_message_policy_version", None) != MESSAGE_POLICY_VERSION:
            return
        policy = self.trace_metadata.get(MESSAGE_POLICY_KEY)
        if policy is None:
            self.trace_metadata[MESSAGE_POLICY_KEY] = {
                "version": MESSAGE_POLICY_VERSION,
                "start_request_index": len(self.requests),
            }
        elif (
            not isinstance(policy, dict)
            or type(policy.get("version")) is not int
            or policy.get("version") != MESSAGE_POLICY_VERSION
        ):
            raise ValueError("recorded bilateral message policy cannot be downgraded")

    def _mark_output_limit_removed(self, recorded_limit: int | None) -> None:
        if (
            isinstance(recorded_limit, int)
            and not isinstance(recorded_limit, bool)
            and self.adapter.mode == "live"
            and getattr(self.adapter, "max_output_tokens", None) is None
        ):
            transition = self.trace_metadata.get("output_limit_transition")
            if transition is not None:
                if transition != {
                    "from": recorded_limit,
                    "to": None,
                    "starting_request_index": transition.get("starting_request_index"),
                }:
                    raise ValueError("output-limit transition is inconsistent")
                return
            self.trace_metadata["output_limit_transition"] = {
                "from": recorded_limit,
                "to": None,
                "starting_request_index": len(self.requests),
            }

    def _mark_input_limit_removed(self, recorded_limit: int | None) -> None:
        """Record a finite-to-uncapped input policy transition at a new request boundary."""
        if (
            isinstance(recorded_limit, int)
            and not isinstance(recorded_limit, bool)
            and self.adapter.mode == "live"
            and getattr(self.adapter, "max_input_bytes", None) is None
        ):
            transition = self.trace_metadata.get("input_limit_transition")
            expected = {
                "from": recorded_limit,
                "to": None,
                "starting_request_index": transition.get("starting_request_index")
                if isinstance(transition, dict)
                else len(self.requests),
            }
            if transition is not None:
                if transition != expected:
                    raise ValueError("input-limit transition is inconsistent")
                return
            self.trace_metadata["input_limit_transition"] = {
                "from": recorded_limit,
                "to": None,
                "starting_request_index": len(self.requests),
            }

    def _mark_timeout_extended(self, recorded_timeout: Any) -> None:
        """Record a lengthened request timeout at a new request boundary (ADR 0019)."""
        current = getattr(self.adapter, "timeout_seconds", None)
        if (
            self.adapter.mode != "live"
            or not _positive_seconds(recorded_timeout)
            or not _positive_seconds(current)
            or current <= recorded_timeout
        ):
            return
        transition = self.trace_metadata.get("timeout_transition")
        expected = {
            "from": recorded_timeout,
            "to": current,
            "starting_request_index": transition.get("starting_request_index")
            if isinstance(transition, dict)
            else len(self.requests),
        }
        if transition is not None:
            if transition != expected:
                raise ValueError("timeout transition is inconsistent")
            return
        self.trace_metadata["timeout_transition"] = expected

    @staticmethod
    def _recorded_timeout(metadata: Any) -> Any:
        """The run's baseline timeout, resolved as the replay validator does."""
        if not isinstance(metadata, dict):
            return None
        parameters = metadata.get("model_parameters")
        if isinstance(parameters, dict) and "timeout_seconds" in parameters:
            return parameters["timeout_seconds"]
        provider = metadata.get("provider")
        if isinstance(provider, dict):
            return provider.get("timeout_seconds")
        return None

    @staticmethod
    def _recorded_output_limit(provider: Any) -> int | None:
        if not isinstance(provider, dict):
            return None
        value = provider.get("max_output_tokens")
        return value if isinstance(value, int) and not isinstance(value, bool) else None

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

    def _encoded_snapshot(self) -> str:
        """Encode the snapshot ``snapshot()`` would return, without copying state.

        Checkpoints only read the state, so they encode a view of it. The bytes
        are the same; skipping the two deep copies matters for long version 10
        runs, whose checkpoints otherwise cost time proportional to the trace.
        """
        view = self._snapshot_without_metrics(copy=False)
        metrics: dict[str, Any] = {}
        try:
            from .evaluation import measure

            metrics = measure(view)
        except (ImportError, AttributeError):
            metrics = {}
        return encode_trace({**view, "metrics": metrics})

    def _snapshot_without_metrics(self, *, copy: bool = True) -> dict[str, Any]:
        clone: Callable[[Any], Any] = deepcopy if copy else (lambda value: value)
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
            "metadata": clone(self.trace_metadata),
            "config": self.config.as_dict(),
            "countries": clone(self.countries),
            "histories": clone(self.histories),
            "round": self.round,
            "stage": self.stage,
            "status": self.status,
            "error": clone(self.error),
            "turns": clone(self.turns),
            "rounds": clone(self.rounds),
            "requests": clone(self.requests),
            "events": clone(self.events),
            "pending": clone(self.pending),
            "budget": clone(budget),
            "turn_order": list(self._turn_order),
            **({"slot_sequence": self._slot_sequence()} if self.has_phases else {}),
            "operation_ids": sorted(self._seen_operations),
            **({
                "notebooks": clone(self.notebooks),
                "notebook_revisions": clone(self.notebook_revisions),
                "notebook_queue": clone(self.notebook_queue),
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
        claimed = self._claimable(operation_id)
        try:
            return self._advance_round(operation_id)
        except Exception:
            raise
        except BaseException:
            # Streamlit reruns/stops and KeyboardInterrupt arrive mid-stage.
            self._progress_callback = None
            self._record_interruption(operation_id if claimed else None)
            raise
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
        except _CheckpointError:
            self._set_checkpoint_error()
        except Exception as failure:  # keep a user-visible state for engine violations
            self._set_error(self._safe_failure(failure))
            self._notify_progress()
        self._persist_final_checkpoint()
        return self.snapshot()

    def retry(
        self,
        operation_id: str | None = None,
        *,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        self._progress_callback = on_progress
        claimed = self._claimable(operation_id)
        try:
            return self._retry(operation_id)
        except Exception:
            raise
        except BaseException:
            self._progress_callback = None
            self._record_interruption(operation_id if claimed else None)
            raise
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
        except _CheckpointError:
            self._set_checkpoint_error()
        except Exception as failure:
            self._set_error(self._safe_failure(failure))
            self._notify_progress()
        self._persist_final_checkpoint()
        return self.snapshot()

    def _set_checkpoint_error(self) -> None:
        self._set_error(ModelFailure(self._checkpoint_failure_message(), model="engine", category="engine"))

    def _trace_limit(self) -> int:
        """This run's trace size limit: 25 MB, or the version 10 limit."""
        return trace_limits.MAX_PHASE_TRACE_BYTES if self.has_phases else MAX_TRACE_BYTES

    def _checkpoint_failure_message(self) -> str:
        return PHASE_CHECKPOINT_FAILURE_MESSAGE if self.has_phases else CHECKPOINT_FAILURE_MESSAGE

    def _persist_final_checkpoint(self) -> None:
        """Save the operation's final state; a failed save becomes an error state."""
        try:
            self._persist_checkpoint()
        except _CheckpointError:
            if self.status != "error":
                self._set_checkpoint_error()
            elif self.error is not None:
                self.error["message"] = self._checkpoint_failure_message()
        except UnicodeEncodeError:
            # Text outside the model results (a configuration field) cannot be encoded.
            # Nothing was saved; keep the engine error already shown, or add one.
            if self.status != "error":
                self._set_error(
                    ModelFailure(UNSAVABLE_TEXT_MESSAGE, model="engine", category="engine")
                )

    def _claimable(self, operation_id: str | None) -> bool:
        return (
            self.mode != "replay"
            and operation_id is not None
            and operation_id not in self._seen_operations
        )

    def _record_interruption(self, operation_id: str | None = None) -> None:
        """Leave a consistent, retryable checkpoint after a BaseException mid-stage.

        An unfinished operation releases the ID it claimed, so reissuing it
        continues from the checkpoint instead of becoming a silent no-op. The
        durable checkpoint is replaced only by a trace that validates. If the
        in-memory progress cannot validate (an interrupt landed between an
        effect and its bookkeeping), the controller falls back to the last
        durable checkpoint, which the ledger and trace both still describe.
        """
        if self.mode == "replay":
            return
        try:
            if self.status not in {"error", "complete"}:
                self._flag_interruption()
            if operation_id is not None and self.status == "ready":
                self._seen_operations.discard(operation_id)
            if self.trace_dir is None or self._save_if_valid():
                return
            path = self.trace_dir / f"{self.run_id}.json"
            if not path.exists():
                return
            self._restore_snapshot(self._validated_snapshot(read_trace_text(path)))
            if self.status not in {"error", "complete"}:
                self._flag_interruption()
            self._save_if_valid()
        except Exception:
            # The caller re-raises the interruption; the earlier checkpoint remains.
            return

    def _flag_interruption(self) -> bool:
        """Mark the next unfinished model stage as an explicit, retryable interruption."""
        from .m1_inputs import INTERRUPTION_MESSAGE

        if self.has_notebooks and self.notebook_queue:
            self.stage = "revise_notebook"
            self._request_country = self.notebook_queue[0]["country"]
            self._failed_request_recorded = False
            self._set_error(
                ModelFailure(INTERRUPTION_MESSAGE, model="engine", category="interruption"),
                interrupted=True,
            )
            return True
        if not self.is_m1 or not self._round_started:
            return False
        if self.has_phases:
            target = self._phase_interruption_target()
            if target is None:
                return False
            self.stage, self._request_country, self._current_turn = target
            self._failed_request_recorded = False
            self._set_error(
                ModelFailure(INTERRUPTION_MESSAGE, model="engine", category="interruption"),
                interrupted=True,
            )
            return True
        if self._current_turn is None and self._turn_index < len(self._turn_order):
            # A turn-boundary interruption resumes at the next actor's first stage.
            self._current_turn = self._new_turn(self._turn_order[self._turn_index])
        current = self._current_turn
        if not current:
            return False
        next_stage = None
        country = current["actor"]
        if not current.get("forecast_committed"):
            from .m2_rules import trade_actions

            current["offers"] = current["offers"] or self._legal_offers(country)
            if any(action != "HOLD" for action in trade_actions(current["offers"])):
                next_stage = "forecast"
            elif self.is_m2:
                current["forecast_committed"] = True
                current["forecasts"] = {}
                self.events.append(
                    {
                        "type": "forecast_committed",
                        "round": self.round,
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
            if self.is_m3 and (current.get("response") or {}).get("decision") == "COUNTER":
                # The initiator owns both the counter-response request and
                # the retained settlement boundary after that response.
                country = current["actor"]
            else:
                country = current["offers"][current["choice"]["action_id"]]["partner"]
        if next_stage is None:
            return False
        self.stage = next_stage
        self._request_country = country
        self._failed_request_recorded = False
        self._set_error(
            ModelFailure(INTERRUPTION_MESSAGE, model="engine", category="interruption"),
            interrupted=True,
        )
        return True

    def _phase_interruption_target(self) -> tuple[str, str, dict[str, Any] | None] | None:
        """Version 10: the next model stage to flag, without changing state when none.

        Returns ``(stage, country, current_turn)`` and enters the slot. A slot
        that would be skipped has no model stage, so an interruption before it
        records nothing and leaves the controller unchanged.
        """
        slot = self._next_slot()
        current = self._current_turn
        if self.has_real_world and current is None and (slot is None or slot.domestic):
            pending = self._market_pending(self._market_order(slot))
            if pending is not None:
                return "market", pending, None
        if slot is None or (current is not None and current.get("slot_id") != slot.slot_id):
            return None
        if current is None:
            current = self._new_slot_turn(slot)
        target: tuple[str, str] | None
        if not current.get("forecast_committed"):
            offers = current["offers"] or self._turn_menu(current)
            if not any(action != "HOLD" for action in offers):
                return None
            current = {**current, "offers": offers}
            target = ("select" if current["phase"] == "domestic" else "forecast"), current["actor"]
        elif current.get("choice") is None:
            target = "select", current["actor"]
        else:
            action = current["choice"]["action_id"]
            if (
                action == "HOLD"
                or current["offers"][action].get("kind") == "investment"
                or current.get("executed") is not None
            ):
                return None
            if (current.get("response") or {}).get("decision") == "COUNTER":
                target = "respond", current["actor"]
            else:
                target = "respond", current["offers"][action]["partner"]
        self._enter_slot(slot)
        return target[0], target[1], current

    def _save_if_valid(self) -> bool:
        """Persist the current snapshot only when it validates as a recording."""
        if self.trace_dir is None:
            return False
        self._recompute_pending()
        snapshot = self.snapshot()
        try:
            self._validated_snapshot(encode_trace(snapshot))
        except ValueError:
            return False
        TraceStore(self.trace_dir).save(self.run_id, snapshot)
        return True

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
        self.trace_metadata = self._build_trace_metadata()
        self._initialize_state()
        self.events.append({"type": "reset", "run_id": self.run_id})
        self._persist_checkpoint()
        return self.snapshot()

    def export(self) -> str:
        if self.mode != "replay":
            self._recompute_pending()
        snapshot = self.snapshot()
        text = encode_trace(snapshot)
        if self.trace_dir is not None:
            try:
                self._validated_snapshot(text)
            except ValueError:
                # Never replace a durable checkpoint with an unloadable trace.
                return text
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
        recorded_parameters = snapshot.get("metadata", {}).get("model_parameters")
        recorded_input_limit = (
            recorded_provider.get("max_input_bytes")
            if isinstance(recorded_provider, dict)
            else None
        )
        if recorded_input_limit is None and isinstance(recorded_parameters, dict):
            recorded_input_limit = recorded_parameters.get("max_input_bytes")
        active_output_transition = snapshot.get("metadata", {}).get("output_limit_transition")
        active_input_transition = snapshot.get("metadata", {}).get("input_limit_transition")
        if original_mode == "live" and active_output_transition is not None:
            if (
                not isinstance(current_provider, dict)
                or current_provider.get("max_output_tokens") is not None
                or getattr(adapter, "max_output_tokens", None) is not None
            ):
                raise ValueError(
                    "resume adapter must keep the active uncapped output policy"
                )
        if original_mode == "live" and active_input_transition is not None:
            if (
                not isinstance(current_provider, dict)
                or current_provider.get("max_input_bytes") is not None
                or getattr(adapter, "max_input_bytes", None) is not None
            ):
                raise ValueError("resume adapter must keep the active uncapped input policy")
        recorded_timeout = cls._recorded_timeout(snapshot.get("metadata"))
        active_timeout_transition = snapshot.get("metadata", {}).get("timeout_transition")
        current_timeout = getattr(adapter, "timeout_seconds", None)
        if original_mode == "live" and active_timeout_transition is not None:
            # The validator has checked the transition's shape and baseline.
            if (
                not isinstance(current_provider, dict)
                or current_provider.get("timeout_seconds") != active_timeout_transition["to"]
                or current_timeout != active_timeout_transition["to"]
            ):
                raise ValueError("resume adapter must keep the active request timeout")
        output_limit_removed = False
        input_limit_removed = False
        timeout_extended = False
        if (
            original_mode == "live"
            and _positive_seconds(recorded_timeout)
            and _positive_seconds(current_timeout)
            and current_timeout != recorded_timeout
        ):
            # Judged against the baseline the validator resolves, not against
            # metadata.provider, which older recordings may not carry (ADR 0019).
            if current_timeout > recorded_timeout and current_timeout == (
                active_timeout_transition["to"]
                if active_timeout_transition is not None
                else COUNTRY_REQUEST_TIMEOUT_SECONDS
            ):
                timeout_extended = True
            else:
                raise ValueError("resume provider configuration differs for timeout_seconds")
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
                    if key == "max_output_tokens" and (
                        isinstance(recorded_provider[key], int)
                        and not isinstance(recorded_provider[key], bool)
                        and current_provider[key] is None
                    ):
                        output_limit_removed = True
                        continue
                    if key == "max_input_bytes" and (
                        isinstance(recorded_provider[key], int)
                        and not isinstance(recorded_provider[key], bool)
                        and current_provider[key] is None
                    ):
                        input_limit_removed = True
                        continue
                    if key == "timeout_seconds" and (
                        timeout_extended
                        and recorded_provider[key] == recorded_timeout
                        and current_provider[key] == current_timeout
                    ):
                        continue
                    raise ValueError(f"resume provider configuration differs for {key}")
        if (
            original_mode == "live"
            and isinstance(recorded_input_limit, int)
            and not isinstance(recorded_input_limit, bool)
            and getattr(adapter, "max_input_bytes", None) is None
            and (
                not isinstance(recorded_provider, dict)
                or recorded_provider.get("max_input_bytes") is None
            )
        ):
            input_limit_removed = True
        controller = cls(
            config=config_from_dict(snapshot["config"]),
            adapter=adapter,
            ledger=ledger,
            trace_dir=trace_dir,
            _restore_recording=True,
        )
        controller._restore_snapshot(snapshot)
        current_policy = getattr(adapter, "bilateral_message_policy_version", None)
        recorded_policy = controller.trace_metadata.get(MESSAGE_POLICY_KEY)
        if current_policy == MESSAGE_POLICY_VERSION:
            if recorded_policy is None:
                controller.trace_metadata[MESSAGE_POLICY_KEY] = {
                    "version": MESSAGE_POLICY_VERSION,
                    "start_request_index": len(controller.requests),
                }
            elif (
                not isinstance(recorded_policy, dict)
                or type(recorded_policy.get("version")) is not int
                or recorded_policy.get("version") != MESSAGE_POLICY_VERSION
            ):
                raise ValueError("recorded bilateral message policy cannot be downgraded")
        elif (
            isinstance(recorded_policy, dict)
            and type(recorded_policy.get("version")) is int
            and recorded_policy.get("version") == MESSAGE_POLICY_VERSION
        ):
            raise ValueError("resume adapter must keep the active bilateral message policy")
        if output_limit_removed:
            controller._mark_output_limit_removed(recorded_provider["max_output_tokens"])
        if input_limit_removed:
            controller._mark_input_limit_removed(recorded_input_limit)
        if timeout_extended:
            controller._mark_timeout_extended(recorded_timeout)
        if controller.has_real_world and NOTEBOOK_HOLD_KEY not in controller.trace_metadata:
            # A version 11 recording made before the notebook rule: it applies from here.
            controller.trace_metadata[NOTEBOOK_HOLD_KEY] = {
                "start_request_index": len(controller.requests)}
        controller.mode = getattr(adapter, "mode", "live")
        controller.source_mode = controller.mode
        if controller.status == "ready" and controller._flag_interruption():
            controller._persist_checkpoint()
        return controller

    @classmethod
    def _validate_provider_provenance(cls, snapshot: dict[str, Any]) -> dict[str, Any]:
        """Validate optional output-limit transition metadata added in v2.

        Older traces have neither field and remain valid. New request records
        carry the parameters used for that dispatch so a resumed run cannot
        silently rewrite its historical provider settings.
        """
        metadata = snapshot.get("metadata")
        if not isinstance(metadata, dict):
            return snapshot
        requests = snapshot.get("requests", [])
        if not isinstance(requests, list):
            return snapshot

        provider_metadata = metadata.get("provider")
        parameters_metadata = metadata.get("model_parameters")

        def limit_baseline(key: str) -> tuple[bool, Any]:
            """Resolve a recorded limit without treating explicit null as missing."""
            provider_has = isinstance(provider_metadata, dict) and key in provider_metadata
            parameters_has = isinstance(parameters_metadata, dict) and key in parameters_metadata
            provider_value = (
                provider_metadata.get(key) if isinstance(provider_metadata, dict) and provider_has else None
            )
            parameters_value = (
                parameters_metadata.get(key)
                if isinstance(parameters_metadata, dict) and parameters_has
                else None
            )
            if provider_has and parameters_has and provider_value != parameters_value:
                raise ValueError(f"trace provider {key} baseline is inconsistent")
            if provider_has:
                return True, provider_value
            if parameters_has:
                return True, parameters_value
            return False, None

        # Resolve both policies up front so a provider/model contradiction is
        # rejected even for a trace with no requests or active transition.
        limit_baseline("max_output_tokens")
        limit_baseline("max_input_bytes")

        def validate_limit_transition(name: str, maximum: int | None) -> int | None:
            transition = metadata.get(name)
            if transition is None:
                return None
            if not isinstance(transition, dict):
                raise ValueError(f"trace {name.replace('_', '-')} is invalid")
            if set(transition) != {"from", "to", "starting_request_index"}:
                raise ValueError(f"trace {name.replace('_', '-')} is invalid")
            old = transition.get("from")
            key = "max_output_tokens" if name.startswith("output") else "max_input_bytes"
            baseline_known, baseline = limit_baseline(key)
            if not baseline_known or baseline != old:
                raise ValueError(f"trace {name.replace('_', '-')} baseline is invalid")
            if (
                isinstance(old, bool)
                or not isinstance(old, int)
                or old < 1
                or (maximum is not None and old > maximum)
                or transition.get("to") is not None
                or isinstance(transition.get("starting_request_index"), bool)
                or not isinstance(transition.get("starting_request_index"), int)
            ):
                raise ValueError(f"trace {name.replace('_', '-')} is invalid")
            start = transition["starting_request_index"]
            if not 0 <= start <= len(requests):
                raise ValueError(f"trace {name.replace('_', '-')} index is invalid")
            return start

        output_transition_start = validate_limit_transition(
            "output_limit_transition", 128_000
        )
        timeout_transition = metadata.get("timeout_transition")
        timeout_transition_start: int | None = None
        timeout_transition_to: Any = None
        input_transition_start = validate_limit_transition(
            "input_limit_transition", None
        )

        def validate_parse_diagnostics(value: Any) -> None:
            if not isinstance(value, dict):
                raise ValueError("trace parse diagnostics are invalid")
            reason = value.get("reason")
            if not isinstance(reason, str) or reason not in {
                "json_decode_error",
                "invalid_numeric_constant",
            }:
                raise ValueError("trace parse diagnostic reason is invalid")
            required = {"reason", "response_chars", "output_items", "text_parts"}
            if reason == "json_decode_error":
                required |= {"line", "column", "offset"}
            if set(value) != required:
                raise ValueError("trace parse diagnostic fields are invalid")
            for key in ("response_chars", "output_items", "text_parts"):
                number = value.get(key)
                minimum = 1 if key == "response_chars" else 0
                if type(number) is not int or number < minimum or number > MAX_TRACE_BYTES:
                    raise ValueError("trace parse diagnostic count is invalid")
            if reason == "json_decode_error":
                response_chars = value["response_chars"]
                for key, minimum in (("line", 1), ("column", 1), ("offset", 0)):
                    number = value.get(key)
                    maximum = response_chars + 1 if key in {"line", "column"} else response_chars
                    if type(number) is not int or number < minimum or number > maximum:
                        raise ValueError("trace parse diagnostic position is invalid")

        def validate_provider_response(request: dict[str, Any]) -> None:
            # Recorded only for the self-hosted model: the model name and server
            # fingerprint it returned for that dispatch, bounded strings. Later
            # recordings add the local schema version and the max_tokens sent.
            value = request["provider_response"]
            dispatch_keys = {"local_schema", "max_tokens"}
            if (
                not isinstance(provider_metadata, dict)
                or provider_metadata.get("provider") != "vllm"
                or not isinstance(value, dict)
                or set(value) not in ({"model", "server"}, {"model", "server"} | dispatch_keys)
                or (
                    dispatch_keys <= set(value)
                    and not (
                        isinstance(value["local_schema"], str)
                        and 0 < len(value["local_schema"]) <= 64
                        and type(value["max_tokens"]) is int
                        and value["max_tokens"] > 0
                    )
                )
                or not isinstance(value["model"], str)
                or not 0 < len(value["model"]) <= 256
                or value["model"] != request.get("model")
                or not (
                    value["server"] is None
                    or isinstance(value["server"], str) and 0 < len(value["server"]) <= 256
                )
            ):
                raise ValueError("trace request provider response is invalid")

        strict_transport = snapshot.get("source_mode") == "live" and (
            isinstance(provider_metadata, dict)
            and provider_metadata.get("provider") in {"openai", "vllm"}
        )
        transport_keys = {"max_output_tokens", "timeout_seconds", "max_input_bytes"}
        timeout_baseline: Any = None
        if isinstance(parameters_metadata, dict) and "timeout_seconds" in parameters_metadata:
            timeout_baseline = parameters_metadata["timeout_seconds"]
        elif isinstance(provider_metadata, dict) and "timeout_seconds" in provider_metadata:
            timeout_baseline = provider_metadata["timeout_seconds"]
        if timeout_transition is not None:
            # A resumed run may lengthen, never shorten, its recorded timeout
            # from one request boundary onward (ADR 0019).
            if not _valid_timeout_transition(timeout_transition, timeout_baseline):
                raise ValueError("trace timeout transition is invalid")
            timeout_transition_start = timeout_transition["starting_request_index"]
            timeout_transition_to = timeout_transition["to"]
            if not 0 <= timeout_transition_start <= len(requests):
                raise ValueError("trace timeout transition index is invalid")
        if strict_transport and isinstance(parameters_metadata, dict):
            if set(parameters_metadata) != transport_keys:
                raise ValueError("trace model parameters are invalid")
            timeout_value = parameters_metadata["timeout_seconds"]
            if (
                isinstance(timeout_value, bool)
                or not isinstance(timeout_value, (int, float))
                or not math.isfinite(float(timeout_value))
                or timeout_value <= 0
            ):
                raise ValueError("trace provider timeout is invalid")
        baseline_known, baseline = limit_baseline("max_output_tokens")
        if baseline_known and baseline is not None and (
            isinstance(baseline, bool)
            or not isinstance(baseline, int)
            or not 1 <= baseline <= 128_000
        ):
            raise ValueError("trace provider output limit is invalid")
        for index, request in enumerate(requests):
            if not isinstance(request, dict):
                continue
            if "parse_diagnostics" in request:
                validate_parse_diagnostics(request["parse_diagnostics"])
            if "provider_diagnostics" in request:
                validate_provider_diagnostics(request["provider_diagnostics"])
            if "provider_response" in request:
                validate_provider_response(request)
            if "provider_parameters" not in request:
                if (
                    (
                        (
                            output_transition_start is not None
                            and index >= output_transition_start
                        )
                        or (
                            input_transition_start is not None
                            and index >= input_transition_start
                        )
                        or (
                            timeout_transition_start is not None
                            and index >= timeout_transition_start
                        )
                    )
                    and request.get("dispatched") is not False
                    and request.get("observation") is not None
                ):
                    raise ValueError("trace request provider parameters are missing")
                continue
            parameters = request["provider_parameters"]
            if not isinstance(parameters, dict):
                raise ValueError("trace request provider parameters are invalid")
            if strict_transport and set(parameters) != transport_keys:
                raise ValueError("trace request provider parameters are invalid")
            timeout = parameters.get("timeout_seconds")
            expected_timeout = (
                timeout_transition_to
                if timeout_transition_start is not None and index >= timeout_transition_start
                else timeout_baseline
            )
            if timeout_transition_start is not None and timeout != expected_timeout:
                raise ValueError("trace request timeout differs from its transition")
            if strict_transport and (
                isinstance(timeout, bool)
                or not isinstance(timeout, (int, float))
                or not math.isfinite(float(timeout))
                or timeout <= 0
                or (
                    expected_timeout is not None
                    and timeout != expected_timeout
                )
            ):
                raise ValueError("trace request timeout differs from baseline")
            output = parameters.get("max_output_tokens")
            if output is not None and (
                isinstance(output, bool)
                or not isinstance(output, int)
                or not 1 <= output <= 128_000
            ):
                raise ValueError("trace request output limit is invalid")
            if (
                output_transition_start is not None
                and index >= output_transition_start
                and output is not None
            ):
                raise ValueError("trace output-limit transition is inconsistent")
            if baseline_known and output_transition_start is None and output != baseline:
                raise ValueError("trace request output limit differs from baseline")
            if (
                baseline_known
                and output_transition_start is not None
                and index < output_transition_start
                and output != baseline
            ):
                raise ValueError("trace request output limit differs before transition")
            input_value = parameters.get("max_input_bytes")
            if input_value is not None and (
                isinstance(input_value, bool)
                or not isinstance(input_value, int)
                or input_value <= 0
            ):
                raise ValueError("trace request input limit is invalid")
            input_baseline_known, input_baseline = limit_baseline("max_input_bytes")
            if input_baseline_known and input_baseline is not None and (
                isinstance(input_baseline, bool)
                or not isinstance(input_baseline, int)
                or input_baseline <= 0
            ):
                raise ValueError("trace provider input limit is invalid")
            if input_transition_start is not None and index >= input_transition_start:
                if input_value is not None:
                    raise ValueError("trace input-limit transition is inconsistent")
            elif input_baseline_known and input_value != input_baseline:
                raise ValueError("trace request input limit differs from baseline")
        return snapshot

    @classmethod
    def _validated_snapshot(cls, text: str) -> dict[str, Any]:
        """Validate a recording; any malformed input raises ``ValueError``."""
        try:
            return cls._validated_snapshot_unchecked(text)
        except ValueError:
            raise
        except _MALFORMED_TRACE_ERRORS as exc:
            raise ValueError("trace is malformed") from exc

    @classmethod
    def _validated_snapshot_unchecked(cls, text: str) -> dict[str, Any]:
        size = len(text.encode("utf-8")) if isinstance(text, str) else None
        if size is None or size > trace_limits.read_limit():
            raise ValueError(trace_limits.limit_message(trace_limits.read_limit()))

        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid numeric constant {value}")

        try:
            snapshot = json.loads(text, parse_constant=reject_constant)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise ValueError("trace is not valid JSON") from exc
        # Each version keeps its own limit: 25 MB for versions 1-9.
        version = snapshot.get("schema_version") if isinstance(snapshot, dict) else None
        limit = trace_limits.MAX_PHASE_TRACE_BYTES if version in PHASE_SCHEMA_VERSIONS else MAX_TRACE_BYTES
        if size > limit:
            raise ValueError(trace_limits.limit_message(limit))
        if _ESCAPED_SURROGATE.search(text):
            # An escaped lone surrogate parses, but the recording could never be saved
            # or downloaded. A valid escaped pair decodes to one character and passes.
            try:
                encode_trace(snapshot).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise ValueError("trace contains text that cannot be saved") from exc
        if isinstance(snapshot, dict) and snapshot.get("schema_version") in PHASE_SCHEMA_VERSIONS:
            validate_snapshot_policy(snapshot)
            from .phases_trace import validate_phases_snapshot

            validated = validate_phases_snapshot(snapshot)
            if validated.get("source_mode") == "live":
                phases_config = config_from_dict(validated["config"])
                assert isinstance(phases_config, M4PhasesEpisodeConfig)
                validate_reproducible_external_events(phases_config)
            return cls._validate_provider_provenance(validated)
        if isinstance(snapshot, dict) and snapshot.get("schema_version") in NOTEBOOK_SCHEMA_VERSIONS:
            validate_snapshot_policy(snapshot)
            from .notebook_trace import validate_notebook_snapshot

            validated = validate_notebook_snapshot(snapshot)
            if validated.get("source_mode") == "live":
                notebook_config = config_from_dict(validated["config"])
                assert isinstance(notebook_config, M4NotebookEpisodeConfig)
                validate_reproducible_external_events(notebook_config)
            return cls._validate_provider_provenance(validated)
        if isinstance(snapshot, dict) and snapshot.get("schema_version") in {5, 6}:
            validate_snapshot_policy(snapshot)
            from .m3_trace import validate_m3_snapshot

            validated = validate_m3_snapshot(snapshot)
            if validated.get("source_mode") == "live":
                raw_config = validated.get("config")
                if isinstance(raw_config, dict):
                    config = config_from_dict(raw_config)
                    if isinstance(config, M4EpisodeConfig):
                        validate_reproducible_external_events(config)
            return cls._validate_provider_provenance(validated)
        if isinstance(snapshot, dict) and snapshot.get("schema_version") == 4:
            validate_snapshot_policy(snapshot)
            from .m3_trace import validate_m3_snapshot

            return cls._validate_provider_provenance(validate_m3_snapshot(snapshot))
        if isinstance(snapshot, dict) and snapshot.get("schema_version") == 3:
            from .m2_trace import validate_m2_snapshot

            return cls._validate_provider_provenance(validate_m2_snapshot(snapshot))
        if isinstance(snapshot, dict) and snapshot.get("schema_version") == 2:
            from .m1_trace import validate_m1_snapshot

            return cls._validate_provider_provenance(validate_m1_snapshot(snapshot))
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
        cls._validate_v1_progress(snapshot, config)
        return cls._validate_provider_provenance(snapshot)

    @classmethod
    def _validate_v1_progress(cls, snapshot: dict[str, Any], config: EpisodeConfig) -> None:
        """Bind a schema-1 pending turn and turn order to the recorded rules.

        Resume settles a retained accepted offer, so its terms, forecasts and
        balances must be exactly what the engine would have produced.
        """
        turn_order = snapshot.get("turn_order", [])
        if not isinstance(turn_order, list) or any(not isinstance(code, str) for code in turn_order):
            raise ValueError("trace turn order is invalid")
        pending = snapshot.get("pending")
        if pending is None:
            return
        if (
            not set(pending) <= {"round_started", "turn_index", "current_turn"}
            or type(pending.get("round_started")) is not bool
            or type(pending.get("turn_index")) is not int
        ):
            raise ValueError("trace pending state is invalid")
        current = pending.get("current_turn")
        if not pending["round_started"]:
            if pending["turn_index"] != 0 or current is not None:
                raise ValueError("trace pending state is invalid")
            return
        round_number = snapshot["round"]
        order = [country.code for country in config.countries]
        random.Random(config.seed).shuffle(order)
        offset = (round_number - 1) % len(order)
        if round_number > config.rounds or turn_order != order[offset:] + order[:offset]:
            raise ValueError("trace turn order does not follow the recorded rotation")
        index = pending["turn_index"]
        completed = [turn.get("actor") for turn in snapshot["turns"] if turn.get("round") == round_number]
        if not 0 <= index <= len(turn_order) or completed != turn_order[:index]:
            raise ValueError("trace pending turn index is invalid")
        if current is None:
            return
        countries = snapshot["countries"]
        if (
            not isinstance(current, dict)
            or index >= len(turn_order)
            or current.get("actor") != turn_order[index]
            or current.get("round") != round_number
            or not isinstance(current.get("before"), dict)
            or set(current["before"]) != set(countries)
        ):
            raise ValueError("trace pending turn is invalid")
        actor, before = current["actor"], current["before"]
        legal = cls._v1_legal_offers(config, before, actor)
        committed = current.get("forecast_committed", bool(current.get("forecasts")))
        offers, forecasts = current.get("offers"), current.get("forecasts")
        candidates = [action for action in legal if action != "HOLD"]
        if (
            type(committed) is not bool
            or offers not in ({}, legal)
            or (committed and offers != legal)
            or not isinstance(forecasts, dict)
            or (not committed and forecasts != {})
            or (committed and set(forecasts) != set(candidates))
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not 0 <= value <= 1
                for value in forecasts.values()
            )
        ):
            raise ValueError("trace pending turn offers or forecasts are invalid")
        choice, response, executed = (
            current.get("choice"), current.get("response"), current.get("executed")
        )
        after = before
        if choice is None:
            if response is not None or executed is not None:
                raise ValueError("trace pending turn response precedes its choice")
        else:
            chosen = choice.get("action_id") if isinstance(choice, dict) else None
            if (
                not committed
                or not isinstance(chosen, str)
                or chosen not in legal
                or not isinstance(choice.get("explanation"), str)
                or current.get("chosen_probability") != forecasts.get(chosen)
            ):
                raise ValueError("trace pending turn choice is invalid")
            if chosen == "HOLD":
                if response is not None or executed is not None:
                    raise ValueError("trace pending HOLD turn is invalid")
            else:
                offer = legal[chosen]
                partner = offer["partner"]
                recipient = before[partner]
                accept_legal = (
                    recipient["energy"] >= recipient["need"] + offer["quantity"]
                    if offer["direction"] == "BUY"
                    else recipient["credits"] >= offer["payment"]
                )
                decision = response.get("decision") if isinstance(response, dict) else None
                if response is not None and (
                    decision not in ({"ACCEPT", "REJECT"} if accept_legal else {"REJECT"})
                    or not isinstance(response.get("explanation"), str)
                ):
                    raise ValueError("trace pending turn response is invalid")
                if executed not in (None, True, False) or (
                    executed is not None and decision != ("ACCEPT" if executed else "REJECT")
                ):
                    raise ValueError("trace pending turn execution is invalid")
                if executed is True:
                    buyer, seller = (
                        (actor, partner) if offer["direction"] == "BUY" else (partner, actor)
                    )
                    after = deepcopy(before)
                    after[buyer]["credits"] -= offer["payment"]
                    after[seller]["credits"] += offer["payment"]
                    after[seller]["energy"] -= offer["quantity"]
                    after[buyer]["energy"] += offer["quantity"]
        if countries != after:
            raise ValueError("trace pending turn balances do not match its retained progress")

    def _restore_snapshot(self, snapshot: dict[str, Any]) -> None:
        self.run_id = snapshot.get("run_id", self.run_id)
        self.created_at = snapshot.get("created_at", self.created_at)
        self.completed_at = snapshot.get("completed_at")
        self.trace_metadata = deepcopy(snapshot["metadata"]) if "metadata" in snapshot else {}
        country_order = [country.code for country in self.config.countries]
        raw_countries = snapshot["countries"]
        self.countries = {
            code: deepcopy(raw_countries[code]) for code in country_order
        }
        raw_histories = snapshot["histories"]
        self.histories = {
            code: [self._restore_history_entry(entry) for entry in raw_histories[code]]
            for code in country_order
        }
        self.round = int(snapshot["round"])
        self.stage = snapshot.get("stage", "ready")
        self.status = snapshot.get("status", "ready")
        self.error = deepcopy(snapshot.get("error"))
        self.turns = deepcopy(snapshot.get("turns", []))
        self._reset_phase_caches()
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
        if self.has_real_world:
            # Version 11 histories are already display projections built by
            # ``real_inputs.histories_from_turns``; replay rebuilds and compares them.
            return deepcopy(entry)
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
        if self.has_phases:
            self._run_phase_slots()
        while not self.has_phases and self._turn_index < len(self._turn_order):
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
            real_world: dict[str, Any] = {}
            if self.has_real_world:
                from .event_notices import public_events

                assert isinstance(self.config, RealWorldEpisodeConfig)
                real_world = {
                    "resources": self._resources,
                    "capacity": self._capacity(country),
                    "public_events": public_events(
                        self.config.event_texts, self._month(item["trigger"]["round"])
                    ),
                }
            observation = self._apply_observation_policy(revision_observation(
                country, self.countries[country], self.notebooks[country], self.turns,
                item["trigger"],
                own_evidence=observed_own_facts(
                    self.countries[country], self.rounds, country, storage=self.has_world_rules
                )
                if self.has_round_feedback else None,
                storage=self.has_world_rules,
                **real_world,
            ))
            self._notify_progress()
            first_request = len(self.requests)
            try:
                _result, notebook = self._validated_stage(
                    "revise_notebook", country, observation, notebook_schema(),
                    lambda result: validate_notebook(
                        result.data,
                        observation["observable_evidence_ids"],
                        observation.get("character_limit"),
                    ),
                )
            except ModelFailure as failure:
                # NOTEBOOK_HOLD_KEY: invalid output after the repair keeps the old
                # notebook; transport and engine failures still stop the run.
                if not (self._notebook_hold_applies(first_request)
                        and self._is_retryable_output_failure(failure)):
                    raise
                notebook = None
                self.events.append({"type": "notebook_failed",
                                    "round": item["trigger"]["round"], "country": country,
                                    "operation_id": item["operation_id"],
                                    "failure": failure.message})
            if notebook is not None:
                self.notebooks[country] = notebook
                self.notebook_revisions.append({
                    **deepcopy(item), "label": NOTEBOOK_LABEL,
                    "version": sum(update["country"] == country
                                   for update in self.notebook_revisions) + 1,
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
        month_inputs: dict[str, Any] = {}
        if self.has_real_world:
            month_inputs = self._apply_month_inputs()
        elif self.is_m1:
            self._round_opening = {
                code: dict(state["reserves"]) for code, state in self.countries.items()
            }
            for state in self.countries.values():
                for resource in self._resources:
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
        if self.has_phases:
            from .phases import phase_order

            assert isinstance(self.config, M4PhasesEpisodeConfig)
            self.events.append(
                {"type": "production", "round": self.round, "order": list(self._turn_order),
                 "phase_order": phase_order(self.config, self.round), **month_inputs}
            )
            return
        self.events.append(
            {"type": "production", "round": self.round, "order": list(self._turn_order)}
        )

    def _apply_month_inputs(self) -> dict[str, Any]:
        """Version 11 round start (ADRs 0043, 0045): the month's inputs, applied once.

        A re-anchored run first empties both stocks (plan 1.6, RF1). Each
        country's need and sell amount then follow the month's inputs, and the
        sell amount enters its sell-only stock. The round's ``production``
        event records the openings, the inputs and any reset, so the round end
        and a resumed run read them from the recording. The opening consumable
        stock is ``_round_opening`` (recorded as ``opening_reserves``); the event
        records only the opening sell-only stock.
        """
        assert isinstance(self.config, RealWorldEpisodeConfig)
        month = self._month()
        inputs = self.config.month_inputs
        removed: dict[str, Any] = {}
        if self.config.anchoring == "re_anchored":
            for code, state in self.countries.items():
                removed[code] = {"reserves": dict(state["reserves"]),
                                 "sell_stock": dict(state["sell_stock"])}
                for resource in self._resources:
                    state["reserves"][resource] = 0
                    state["sell_stock"][resource] = 0
        self._round_opening = {
            code: dict(state["reserves"]) for code, state in self.countries.items()
        }
        opening_sell_stock = {
            code: dict(state["sell_stock"]) for code, state in self.countries.items()
        }
        applied: dict[str, dict[str, Any]] = {}
        for code, state in self.countries.items():
            applied[code] = {}
            for resource in self._resources:
                cell = inputs[code][resource][month]
                state["needs"][resource] = cell["need"]
                state["production"][resource] = cell["sell"]
                state["sell_stock"][resource] += cell["sell"]
                state["input_labels"][resource] = cell["label"]
                applied[code][resource] = dict(cell)
        return {"month": month, "inputs": applied, "opening_sell_stock": opening_sell_stock,
                **({"reanchored": removed} if removed else {})}

    def _capacity(self, code: str) -> dict[str, Any]:
        """A country's fixed storage capacity per cell (version 11, ADR 0045)."""
        assert isinstance(self.config, RealWorldEpisodeConfig)
        return self.config.capacities[code]

    def _round_inputs_event(self) -> dict[str, Any]:
        """This round's ``production`` event (version 11 records its inputs there)."""
        return next(event for event in self._this_round_events() if event["type"] == "production")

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

    # Version 10 commodity phases (ADR 0040) ---------------------------------

    def _round_turns(self) -> list[dict[str, Any]]:
        """Completed turns of the current round, in order."""
        index = len(self.turns)
        while index > 0 and self.turns[index - 1]["round"] == self.round:
            index -= 1
        return self.turns[index:]

    def _reset_phase_caches(self) -> None:
        """Derived version 10 lookups; rebuilt lazily from ``self.turns``."""
        # (round, completed slots this round, last slot ID) -> next slot.
        self._slot_cache: dict[tuple[int, int, str | None], Any] = {}
        # (country, commodity) -> indices of its trade turns in ``self.turns``.
        self._history_index: dict[tuple[str, str], list[int]] = {}
        self._history_indexed = 0

    def _next_slot(self) -> Any:
        from .phases import next_slot

        assert isinstance(self.config, M4PhasesEpisodeConfig)
        done = self._round_turns()
        key = (self.round, len(done), done[-1]["slot_id"] if done else None)
        if key not in self._slot_cache:
            if len(self._slot_cache) > 64:
                self._slot_cache.clear()
            self._slot_cache[key] = next_slot(self.config, self.round, done)
        return self._slot_cache[key]

    def _enter_slot(self, slot: Any) -> None:
        self._slot = slot
        self._turn_order = list(slot.country_order)

    def _slot_sequence(self) -> list[str]:
        """Slot IDs of the current round: completed slots, then the pending one."""
        if not self._round_started:
            return []
        sequence = [turn["slot_id"] for turn in self._round_turns()]
        if self._current_turn is not None and self._current_turn.get("slot_id") not in sequence:
            sequence.append(self._current_turn["slot_id"])
        return sequence

    def _new_slot_turn(self, slot: Any) -> dict[str, Any]:
        return {
            **self._new_turn(slot.actor),
            "slot_id": slot.slot_id,
            "phase": slot.phase,
            "phase_index": slot.phase_index,
            "pass": slot.pass_number,
            "skipped": None,
        }

    def _slot_event_fields(self, turn: dict[str, Any]) -> dict[str, Any]:
        return {"slot_id": turn["slot_id"]} if self.has_phases else {}

    def _turn_menu(self, turn: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """The legal menu of a turn; version 10 restricts it to the slot."""
        offers = self._legal_offers(turn["actor"])
        if not self.has_phases:
            return offers
        from .phases import DOMESTIC_PHASE, domestic_menu, slot_menu

        if turn["phase"] == DOMESTIC_PHASE:
            return domestic_menu(offers)
        return slot_menu(turn["actor"], turn["phase"], offers, self._round_turns())

    def _skip_slot(self, turn: dict[str, Any]) -> bool:
        """Record a slot whose only legal action is HOLD as skipped (no request)."""
        from .phases import DOMESTIC_PHASE, SKIP_NO_AFFORDABLE_INVESTMENT, SKIP_NO_LEGAL_TRADE

        if any(action != "HOLD" for action in turn["offers"]):
            return False
        reason = (
            SKIP_NO_AFFORDABLE_INVESTMENT if turn["phase"] == DOMESTIC_PHASE else SKIP_NO_LEGAL_TRADE
        )
        turn.update(
            skipped=reason,
            forecasts={},
            forecast_committed=True,
            choice={"action_id": "HOLD", "explanation": SKIPPED_SLOT_EXPLANATION,
                    **({"message": ""} if self.is_m3 else {})},
            response={"decision": "HOLD", "explanation": "No offer was made."},
            executed=False,
            comparator=None,
            chosen_probability=None,
            after=deepcopy(self.countries),
        )
        self.events.append({"type": "slot_skipped", "round": self.round, "actor": turn["actor"],
                            "slot_id": turn["slot_id"], "reason": reason})
        self.stage = "ready"
        self._notify_progress()
        return True

    def _run_phase_slots(self) -> None:
        """Run the round's remaining slots, revising notebooks at each phase end.

        Version 11 runs the world-market step (ADR 0042, MA) after the
        commodity phases and before the domestic phase.
        """
        while (slot := self._next_slot()) is not None:
            if self.has_real_world and slot.domestic:
                self._run_market_step(self._market_order(slot))
            self._enter_slot(slot)
            if self._current_turn is None or self._current_turn.get("slot_id") != slot.slot_id:
                self._current_turn = self._new_slot_turn(slot)
            self._run_turn(self._current_turn)
            self.turns.append(deepcopy(self._current_turn))
            self._append_histories(self._current_turn)
            following = self._next_slot()
            if self.has_notebooks and (following is None or following.phase != slot.phase):
                self.notebook_queue = self._phase_end_queue(slot)
            self._current_turn = None
            self._turn_index += 1
            self._persist_checkpoint()
            self._revise_pending_notebooks()
        if self.has_real_world:
            self._run_market_step(self._market_order(None))

    # --- the world-market step (version 11, ADR 0042) ---------------------------------

    def _market_order(self, slot: Any) -> list[str]:
        """Country order of the market step: the domestic slot's, else the configuration's.

        The step, its resume and interruption flagging all use this one order.
        """
        if slot is not None:
            return list(slot.country_order)
        return [country.code for country in self.config.countries]

    def _this_round_events(self) -> list[dict[str, Any]]:
        """The current round's events (recorded last, so read from the end)."""
        found = []
        for event in reversed(self.events):
            if event.get("round", self.round) < self.round:
                break
            if event.get("round") == self.round:
                found.append(event)
        found.reverse()
        return found

    def _market_event(self, code: str) -> dict[str, Any] | None:
        for event in reversed(self.events):
            if event.get("round", self.round) < self.round:
                return None
            if event["type"] == "market" and event["round"] == self.round and event["country"] == code:
                return event
        return None

    def _market_inputs(self, code: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, tuple[int, int]]]:
        from .market_rules import order_bounds

        bands = {series: self._band(series) for series in self._resources}
        terms = {series: self._market_terms(code, series) for series in self._resources}
        bounds = {
            series: order_bounds(bands[series], terms[series], self.countries[code])
            for series in self._resources
        }
        return bands, terms, bounds

    def _market_pending(self, order: list[str]) -> str | None:
        """The next country whose market step needs a request, without changing state."""
        for code in order:
            if self._market_event(code) is not None:
                continue
            _bands, _terms, bounds = self._market_inputs(code)
            if any(bound != (0, 0) for bound in bounds.values()):
                return code
        return None

    def _run_market_step(self, order: list[str]) -> None:
        """One market request per country per round; each reply settles atomically.

        The request shows the country's last six interactions overall, as the
        domestic slot does: it spans every series, and it must not depend on the
        commodity slot that happened to run last, which a resumed controller
        does not have.
        """
        from .market_rules import buy_capacity, settle_orders, validate_orders
        from .real_inputs import base_observation, market_extra, market_rows, market_schema

        for index, code in enumerate(order):
            if self._market_event(code) is not None:
                continue
            bands, terms, bounds = self._market_inputs(code)
            credits = int(self.countries[code]["credits"])
            event: dict[str, Any] = {
                "type": "market", "round": self.round, "country": code, "month": self._month(),
                # What the market could have supplied at the step, for the
                # needs-met upper bound (ADR 0032, ADR 0042).
                "capacity": {series: buy_capacity(bands[series], terms[series], bounds[series][0])
                             for series in sorted(bands)},
            }
            if all(bound == (0, 0) for bound in bounds.values()):
                self.events.append({**event, "orders": [], "skipped": "no_legal_order",
                                    "explanation": ""})
                self._persist_checkpoint()
                continue
            self.stage = "market"
            observation = self._apply_observation_policy(base_observation(
                self.config, code, self.countries[code], self.histories[code],
                self.round, self._month(), index, order, "market",
                market_extra(market_rows(bands, terms, self.countries[code], bounds), credits),
            ))
            self._notify_progress()

            def validate(result: ModelResult, code: str = code) -> tuple[list[dict[str, Any]], str]:
                try:
                    priced = validate_orders(result.data, bands, terms, bounds, credits)
                except ValueError as error:
                    raise UnsettleableMarketReply(
                        f"Market reply is not settleable: {error}",
                        repair_hint=getattr(error, "repair_hint", None),
                    ) from None
                return priced, result.data["explanation"]

            try:
                _result, (priced, explanation) = self._validated_stage(
                    "market", code, observation, market_schema(bounds), validate
                )
            except UnsettleableMarketReply as failure:
                # Owner decision, November 17, 2026 (option A): a market reply that is
                # still not settleable after its one repair places no market order this
                # month; the run goes on and the failure is recorded and counted.
                self.events.append({**event, "orders": [], "skipped": "invalid_after_repair",
                                    "explanation": "", "failure": failure.message})
                self.stage = "ready"
                self._persist_checkpoint()
                self._notify_progress()
                continue
            state = deepcopy(self.countries[code])
            try:
                reexported = settle_orders(state, priced)
            except ValueError:
                raise ModelFailure(
                    "Atomic settlement became infeasible.", model="engine", category="settlement_error"
                ) from None
            self.countries[code] = state
            self.events.append({**event, "orders": priced, "reexported": reexported,
                                "skipped": None, "explanation": explanation})
            self.stage = "ready"
            self._persist_checkpoint()
            self._notify_progress()

    def _phase_end_queue(self, slot: Any) -> list[dict[str, Any]]:
        """ADR 0040: one revision per participant at the end of each phase."""
        from .phases import phase_participants

        phase_turns = [turn for turn in self._round_turns() if turn["phase"] == slot.phase]
        queue = []
        for code in phase_participants(phase_turns, slot.country_order):
            evidence_id = f"phase-end:{self.round}:{slot.phase}:{code}"
            trigger = {"evidence_id": evidence_id, "kind": "phase_end", "round": self.round,
                       "actor": code, "action_id": "PHASE_END", "phase": slot.phase}
            queue.append({"country": code, "trigger": trigger,
                          "operation_id": f"notebook:{evidence_id}:{code}"})
        return queue

    def _observation_history(self, country: str) -> list[dict[str, Any]]:
        """History shown in an economic request.

        Version 10 commodity slots show the country's last six interactions in
        the slot's commodity (ADR 0040); every other request shows the last six
        overall, as before.
        """
        slot = self._slot
        if not self.has_phases or slot is None or slot.domestic:
            return self.histories[country]

        for index in range(self._history_indexed, len(self.turns)):
            terms = self._initiated_terms(self.turns[index])
            if terms is not None:
                for code in (self.turns[index]["actor"], terms["partner"]):
                    self._history_index.setdefault((code, terms["resource"]), []).append(index)
        self._history_indexed = len(self.turns)
        selected = self._history_index.get((country, slot.phase), [])[-self.config.max_history:]
        codes = list(self.countries)
        project = self._history_projection()
        return [
            project([self.turns[index]], codes, self.config.max_history)[country][0]
            for index in selected
        ]

    def _history_projection(self) -> Callable[..., dict[str, list[dict[str, Any]]]]:
        if self.has_real_world:
            from .real_inputs import histories_from_turns as real_histories

            return real_histories
        from .m3_inputs import histories_from_turns

        return histories_from_turns

    def _recent_histories(self) -> dict[str, list[dict[str, Any]]]:
        """``m3_inputs.histories_from_turns`` over all turns, built from the end.

        Each country keeps its last ``max_history`` entries, so scanning back
        until every country is full gives the same result in time independent
        of the run's length (version 10 has many slots per round).
        """
        histories_from_turns = self._history_projection()
        codes = list(self.countries)
        limit = self.config.max_history
        collected: dict[str, list[dict[str, Any]]] = {code: [] for code in codes}
        for turn in reversed(self.turns):
            if all(len(entries) >= limit for entries in collected.values()):
                break
            for code, entries in histories_from_turns([turn], codes, limit).items():
                if entries and len(collected[code]) < limit:
                    collected[code].append(entries[0])
        return {code: list(reversed(entries)) for code, entries in collected.items()}

    @staticmethod
    def _initiated_terms(turn: dict[str, Any]) -> dict[str, Any] | None:
        from .phases import initiated_offer

        return initiated_offer(turn)

    def _same_round_interactions(self, country: str, commodity: str) -> list[dict[str, Any]]:
        """Own interactions earlier this round in other commodities, compact (ADR 0040)."""
        result = []
        for turn in self._round_turns():
            terms = self._initiated_terms(turn)
            if terms is None or terms["resource"] == commodity:
                continue
            initiator, partner = turn["actor"], terms["partner"]
            if country not in (initiator, partner):
                continue
            # The last terms the country saw: settled terms, else a counter, else the offer.
            if turn.get("executed") is True and turn.get("final_offer"):
                used, shown = turn["final_offer"], "settled"
            elif turn.get("counter_offer"):
                used, shown = turn["counter_offer"], "counter_offer"
            else:
                used, shown = terms, "original_offer"
            buyer = initiator if terms["direction"] == "BUY" else partner
            if self.has_real_world:
                from .real_inputs import public_terms

                shown_terms = public_terms(used)
                amounts = {key: shown_terms[key] for key in ("amount", "unit_price", "payment_million_usd")}
            else:
                amounts = {key: used[key] for key in ("quantity", "unit_price", "payment")}
            result.append({
                "commodity": terms["resource"],
                "partner": partner if country == initiator else initiator,
                "role": "initiator" if country == initiator else "recipient",
                "side": "buyer" if buyer == country else "seller",
                **amounts,
                "terms": shown,
                "executed": turn.get("executed") is True,
            })
        return result

    def _decorate_slot_observation(
        self, value: dict[str, Any], country: str, stage: str
    ) -> dict[str, Any]:
        """Add the version 10 slot, history-scope and protocol fields to an observation."""
        slot = self._slot
        if not self.has_phases or slot is None:
            return value
        value["turn"] = {
            "round": self.round,
            "phase": slot.phase,
            "phase_number": slot.phase_index + 1,
            "phase_order": [*slot.phase_order, "domestic"],
            "country_order": list(slot.country_order),
            "position": slot.country_order.index(slot.actor) + 1,
            "actor": slot.actor,
        }
        if country == slot.actor:
            # The pass number tells how many offers the slot's actor already made
            # in this commodity, so only the actor sees it (and the slot ID).
            value["turn"].update(**{"pass": slot.pass_number, "slot_id": slot.slot_id})
        rules = value["rules"]
        rules["action_policy"] = "commodity_phases"
        rules["round_protocol"] = PHASE_ROUND_PROTOCOL
        rules["offer_limit"] = PHASE_OFFER_LIMIT
        rules["round_trip_rule"] = PHASE_ROUND_TRIP_RULE
        rules["history_scope"] = PHASE_HISTORY_SCOPE
        if slot.domestic:
            if stage == "select":
                value["objective"] = DOMESTIC_SLOT_OBJECTIVE
                value["investment_objective"]["action_budget"] = (
                    "one investment in the domestic slot; trade offers use the commodity phases"
                )
            return value
        value["same_round_interactions"] = self._same_round_interactions(country, slot.phase)
        if stage == "select":
            value["objective"] = COMMODITY_SLOT_OBJECTIVE
            value.pop("investment_objective", None)
        return value

    def _run_turn(self, turn: dict[str, Any]) -> None:
        actor = turn["actor"]
        legal = turn["offers"] if turn.get("forecast_committed") else self._turn_menu(turn)
        turn["offers"] = legal
        from .m2_rules import trade_actions

        trade_menu = trade_actions(legal)
        if self.has_phases and not turn.get("forecast_committed") and self._skip_slot(turn):
            return
        domestic = self.has_phases and turn.get("phase") == "domestic"
        if domestic and not turn.get("forecast_committed", False):
            # ADR 0040: the domestic slot has no forecast and no comparator.
            turn["forecasts"] = {}
            turn["forecast_committed"] = True
            self._persist_checkpoint()
            self._notify_progress()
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
                    {"type": "forecast_committed", "round": self.round, "actor": actor,
                     **self._slot_event_fields(turn)}
                )
            self._persist_checkpoint()
            self._notify_progress()
        if not turn["choice"]:
            self.stage = "select"
            self._notify_progress()
            def validate_selection(result: ModelResult) -> dict[str, Any]:
                try:
                    return self._validate_selection(result.data, legal)
                except UnplayableSelection:
                    raise
                except ModelFailure as failure:
                    if not self.has_real_world:
                        raise  # earlier versions keep the stop
                    raise UnplayableSelection(failure.message) from None

            try:
                selection_result, choice = self._validated_stage(
                    "select",
                    actor,
                    self._selection_observation(actor, legal, turn["forecasts"]),
                    self._selection_schema(legal),
                    validate_selection,
                )
            except UnplayableSelection as failure:
                # Owner decision, November 17, 2026 (option A, extended to the selection):
                # a selection still not playable after its one repair holds this month;
                # the run goes on and the failure is recorded and counted.
                choice = {"action_id": "HOLD", "explanation": "", "message": ""}
                self.events.append({"type": "selection_failed", "round": self.round,
                                    "actor": actor, "failure": failure.message})
            turn["choice"] = choice
            chosen = choice["action_id"]
            turn["comparator"] = (
                None
                if legal[chosen].get("kind") == "investment" or domestic
                else self._comparator(trade_menu, turn["forecasts"], chosen)
            )
            turn["chosen_probability"] = self._chosen_probability(turn, chosen)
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
                if self.has_real_world:
                    from .band_rules import counter_cells

                    turn["counter_offers"] = counter_cells(
                        offer, recipient, self.countries[recipient], self._band(offer["resource"]),
                        self._market_alternative(recipient, offer["resource"]),
                    )
                else:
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
            observation = self._negotiation_observation(
                self.config,
                recipient,
                self.countries[recipient],
                self._observation_history(recipient),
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
            observation = self._decorate_slot_observation(observation, recipient, "respond")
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
        if self.has_real_world:
            from .band_rules import terms_feasible

            if terms_feasible(self.countries[initiator], counter, initiator):
                options.insert(0, "ACCEPT")
        elif final_accept_legal(self.countries[initiator], counter, initiator):
            options.insert(0, "ACCEPT")
        observation = self._negotiation_observation(
            self.config,
            initiator,
            self.countries[initiator],
            self._observation_history(initiator),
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
        observation = self._decorate_slot_observation(observation, initiator, "respond")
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

    def _negotiation_observation(self, config: Any, actor: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
        """M3 response observation; version 11 builds it in real units without payoffs."""
        if not self.has_real_world:
            from .m3_inputs import response_observation

            return response_observation(config, actor, *args, **kwargs)
        from .real_inputs import base_observation, response_extra

        kwargs.pop("conditional_payoff", None)
        offer = kwargs["original_offer"]
        extra = response_extra(band=self._band(offer["resource"]), **kwargs)
        return base_observation(
            self.config, actor, self.countries[actor], self._observation_history(actor),
            self.round, self._month(), self._turn_index, self._turn_order, "respond", extra,
        )

    def _response_options(self, recipient: str, offer: dict[str, Any]) -> list[str]:
        options = ["REJECT"]
        if self.has_real_world:
            from .band_rules import terms_feasible

            if terms_feasible(self.countries[recipient], offer, recipient):
                options.insert(0, "ACCEPT")
            return options
        if self._response_observation(recipient, offer).get("accept_legal"):
            options.insert(0, "ACCEPT")
        return options

    def _conditional_payoff(self, actor: str, offer: dict[str, Any]) -> float:
        if self.has_real_world:
            from .band_rules import terms_payoff

            return float(terms_payoff(
                self.countries[actor], offer, actor, self._band(offer["resource"]),
                self._market_alternative(actor, offer["resource"]),
            ))
        from .m3_rules import conditional_payoff

        return conditional_payoff(self.countries[actor], offer, actor)

    @staticmethod
    def _negotiation_response_schema(
        options: list[str], counter_offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        from .m3_inputs import response_schema

        return response_schema(options, counter_offers)

    def _validate_negotiation_response(
        self,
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
        if self._bilateral_messages_active() and not message.strip():
            raise ModelFailure("Negotiation message must contain non-whitespace text.")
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
        if self.has_real_world:
            # ADR 0043: no investment in real-data versions; the domestic slot is skipped.
            return self._real_world_menu(actor)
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
        return self._v1_legal_offers(self.config, self.countries, actor)

    @staticmethod
    def _v1_legal_offers(
        config: EpisodeConfig, countries: dict[str, dict[str, Any]], actor: str
    ) -> dict[str, dict[str, Any]]:
        state = countries[actor]
        offers: dict[str, dict[str, Any]] = {"HOLD": {"action_id": "HOLD", "payoff": 0.0}}
        for partner in countries:
            if partner == actor:
                continue
            for price_name, unit_price in (("LOW", 2), ("HIGH", 4)):
                payment = config.quantity * unit_price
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
                if state["energy"] >= state["need"] + config.quantity:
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

    def _spare(self, state: dict[str, Any], resource: str) -> int:
        """What a seller may deliver while keeping its own need in stock."""
        if self.has_real_world:
            from .series_rules import spare_stock

            return spare_stock(state, resource)
        stock = self._stock(state, resource)
        return min(stock, stock - self._need(state, resource))

    def _transfer_stock(self, state: dict[str, Any], resource: str, quantity: int) -> None:
        if self.is_m1:
            state["reserves"][resource] += quantity
        else:
            state["energy"] += quantity

    def _forecast_observation(
        self, actor: str, offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        if self.has_real_world:
            from .band_rules import forecast_keys
            from .real_inputs import forecast_extra

            return self._real_observation(actor, "forecast", {
                **forecast_extra(offers, self._slot_band(), forecast_keys(offers)),
                **self._route_view(actor),
            })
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
        if self.has_real_world:
            from .real_inputs import selection_extra

            return self._real_observation(actor, "select", {
                **selection_extra(offers, self._slot_band(), forecasts),
                **self._route_view(actor),
            })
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

    def _forecast_schema(self, offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
        if self.has_real_world:
            from .band_rules import forecast_keys
            from .real_inputs import forecast_schema as real_forecast_schema

            return real_forecast_schema(forecast_keys(offers))
        from .m1_inputs import forecast_schema

        return forecast_schema(offers)

    def _route_view(self, actor: str) -> dict[str, Any]:
        """The actor's own access row and market prices for the slot's series."""
        from .market_rules import access_state
        from .real_inputs import route_view

        series = self._slot_band().series
        month = self._month()

        def access(exporter: str, importer: str) -> Any:
            return access_state(self._access_table, exporter, importer, series, month)

        return route_view(
            actor, list(self.countries), series, access, self._market_terms(actor, series),
        )

    def _real_observation(self, actor: str, stage: Stage, extra: dict[str, Any]) -> dict[str, Any]:
        """Version 11 observation: real units, own state and slot terms only."""
        from .real_inputs import base_observation

        value = base_observation(
            self.config, actor, self.countries[actor], self._observation_history(actor),
            self.round, self._month(), self._turn_index, self._turn_order, stage, extra,
        )
        return self._apply_observation_policy(self._decorate_slot_observation(value, actor, stage))

    def _selection_schema(self, offers: dict[str, dict[str, Any]]) -> dict[str, Any]:
        if self.has_real_world:
            from .real_inputs import selection_schema as real_selection_schema

            return real_selection_schema(offers, self._slot_band())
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

            return self._apply_observation_policy(self._decorate_slot_observation(base_observation(
                self.config,
                actor,
                self.countries[actor],
                self._observation_history(actor),
                self.round,
                self._turn_index,
                self._turn_order,
                stage,
                extra,
            ), actor, stage))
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
                    repair_hint = getattr(failure, "repair_hint", None) or failure.message
                    continue
                raise
            try:
                return result, validator(result)
            except ModelFailure as failure:
                if not repaired:
                    repaired = True
                    repair_hint = getattr(failure, "repair_hint", None) or failure.message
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
        self._ensure_bilateral_message_policy()
        observation = self._apply_observation_policy(observation)
        if self.has_notebooks and stage != "revise_notebook":
            from .notebooks import with_notebook

            observation = with_notebook(observation, self.notebooks[country])
        self._request_country = country
        self._failed_request_recorded = False
        self._persist_checkpoint()
        reservation = None
        try:
            self._check_checkpoint_room(observation, schema)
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
                        # Version 10: economic dispatches name their slot (ADR 0040).
                        **({"slot_id": self._current_turn["slot_id"]}
                           if self.has_phases and stage != "revise_notebook"
                           and self._current_turn is not None else {}),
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
                # The trace keeps non-ASCII text unescaped, so the data must also encode as
                # UTF-8. An escaped lone surrogate (JSON "\ud83d") passes the check above and
                # then cannot be saved; as invalid output it is repaired, not dropped.
                encode_trace(result.data).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise ModelFailure(
                    "Model returned non-JSON output.",
                    usage=result.usage,
                    model=result.model,
                    invalid_output=True,
                    category="invalid_request",
                ) from exc
            if self._bilateral_messages_active() and stage in {"select", "respond"}:
                try:
                    validate_message_result(
                        stage=stage,
                        result=result.data,
                        observation=observation,
                    )
                except (ValueError, TypeError, AttributeError) as exc:
                    raise ModelFailure(
                        str(exc),
                        usage=result.usage,
                        model=result.model,
                        invalid_output=True,
                        category="invalid_request",
                        repair_hint=(
                            "For a trade or negotiation response, include a concise non-whitespace "
                            "message to the partner. Empty message is valid only for HOLD or investment."
                        ),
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
                    **self._message_policy_request_fields(),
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
                    **(
                        {"parse_diagnostics": deepcopy(failure.diagnostics)}
                        if isinstance(getattr(failure, "diagnostics", None), dict)
                        else {}
                    ),
                    **(
                        {"provider_diagnostics": deepcopy(failure.provider_diagnostics)}
                        if isinstance(getattr(failure, "provider_diagnostics", None), dict)
                        else {}
                    ),
                    "provider_parameters": self._provider_request_parameters(),
                    **self._provider_response_fields(),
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
                    **self._message_policy_request_fields(),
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
                    **(
                        {"parse_diagnostics": deepcopy(safe_failure.diagnostics)}
                        if isinstance(getattr(safe_failure, "diagnostics", None), dict)
                        else {}
                    ),
                    "provider_parameters": self._provider_request_parameters(),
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
                **self._message_policy_request_fields(),
                **self._notebook_operation_fields(stage),
                "observation": deepcopy(observation),
                "schema": deepcopy(schema),
                "result": deepcopy(result.data),
                "usage": asdict(result.usage) if result.usage else None,
                "model": result.model,
                "status": "ok",
                "repair": repair_hint is not None,
                "automatic_retry": automatic_retry,
                "provider_parameters": self._provider_request_parameters(),
                **self._provider_response_fields(),
            }
        )
        return result

    def _check_checkpoint_room(self, observation: dict[str, Any], schema: dict[str, Any]) -> None:
        """Refuse a dispatch whose request record and response could not be checkpointed."""
        if self.trace_dir is None or self._checkpoint_bytes is None:
            return
        record_bytes = len(
            encode_trace({"observation": observation, "schema": schema}).encode("utf-8")
        )
        projected = self._checkpoint_bytes + record_bytes + CHECKPOINT_RESPONSE_RESERVE_BYTES
        if projected > self._trace_limit():
            raise ModelFailure(self._checkpoint_failure_message(), model="engine", category="engine")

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
                provider_diagnostics=failure.provider_diagnostics,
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
                **self._message_policy_request_fields(),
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
                **(
                    {"provider_diagnostics": deepcopy(failure.provider_diagnostics)}
                    if isinstance(getattr(failure, "provider_diagnostics", None), dict)
                    else {}
                ),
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
        if self.has_real_world:
            from .band_rules import validate_forecast

            if not isinstance(data, dict) or set(data) != {"forecasts"}:
                raise ModelFailure("Forecast response must contain only a forecasts object.")
            try:
                return validate_forecast(offers, data["forecasts"])
            except ValueError as error:
                raise ModelFailure(f"Forecast is invalid: {error}.") from None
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
                # The range check precedes float() so a huge integer cannot overflow.
                or not 0 <= probability <= 1
                or not math.isfinite(float(probability))
            ):
                raise ModelFailure("Forecast probabilities must be finite numbers from 0 to 1.")
            result[action] = float(probability)
        return result

    def _validate_selection(
        self, data: dict[str, Any], offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        if self.has_real_world:
            return self._validate_real_selection(data, offers)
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
        if self._bilateral_messages_active() and self.is_m3 and action != "HOLD" and offers[action].get("kind") != "investment" and not message.strip():
            raise ModelFailure("Trade message must contain non-whitespace text.")
        if self.is_m3 and offers[action].get("kind") == "investment" and message:
            raise ModelFailure("Investments cannot include a bilateral message.")
        if self.is_m3 and action == "HOLD" and message:
            raise ModelFailure("HOLD cannot include a bilateral message.")
        return {
            "action_id": action,
            "explanation": explanation,
            **({"message": message} if self.is_m3 else {}),
        }

    def _validate_real_selection(
        self, data: dict[str, Any], offers: dict[str, dict[str, Any]]
    ) -> dict[str, Any]:
        """Factored version 11 selection: one of each factor, or HOLD (ADR 0041)."""
        from .band_rules import resolve_selection

        fields = {"action", "partner", "direction", "size", "price_point", "explanation", "message"}
        if not isinstance(data, dict) or set(data) != fields:
            raise ModelFailure("Selection response has an invalid field set.")
        explanation, message = data["explanation"], data["message"]
        if not isinstance(explanation, str) or len(explanation) > 500:
            raise ModelFailure("Selection explanation must be a short string.")
        if not isinstance(message, str) or len(message) > 280:
            raise ModelFailure("Trade message must be at most 280 characters.")
        factors = ("partner", "direction", "size", "price_point")
        if data["action"] == "HOLD":
            if any(data[key] is not None for key in factors):
                raise ModelFailure("HOLD must leave partner, direction, size and price_point null.")
            if message:
                raise ModelFailure("HOLD cannot include a bilateral message.")
            return {"action_id": "HOLD", "explanation": explanation, "message": message}
        if data["action"] != "OFFER":
            raise ModelFailure("Selection action must be OFFER or HOLD.")
        try:
            action = resolve_selection(offers, {key: data[key] for key in factors})
        except ValueError:
            raise ModelFailure("Model selected a combination that is not on the legal menu.") from None
        if self._bilateral_messages_active() and not message.strip():
            raise ModelFailure("Trade message must contain non-whitespace text.")
        return {"action_id": action, "explanation": explanation, "message": message}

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

    def _bilateral_messages_active(self) -> bool:
        policy = self.trace_metadata.get(MESSAGE_POLICY_KEY)
        return (
            isinstance(policy, dict)
            and type(policy.get("version")) is int
            and policy.get("version") == MESSAGE_POLICY_VERSION
        )

    def _settle(self, actor: str, offer: dict[str, Any]) -> None:
        partner = offer["partner"]
        buyer, seller = (actor, partner) if offer["direction"] == "BUY" else (partner, actor)
        buyer_state, seller_state = self.countries[buyer], self.countries[seller]
        resource = offer.get("resource", "energy")
        # Version 11 moves the stored volume (crude kb/d x days); others the quantity.
        quantity = offer["volume"] if self.has_real_world else offer["quantity"]
        payment = offer["payment"]
        # ADR 0042 (T-a): the importer also pays any duty, to an explicit sink.
        paid_duty = offer.get("duty", 0) if self.has_real_world else 0
        closed = self.has_real_world and self._pair_access(resource)(seller, buyer)[0]
        if (
            type(quantity) is not int
            or type(payment) is not int
            or type(paid_duty) is not int
            or quantity <= 0
            or payment <= 0
            or paid_duty < 0
            or closed
            or buyer == seller
            or buyer_state["credits"] < payment + paid_duty
            or quantity > self._spare(seller_state, resource)
        ):
            raise ModelFailure(
                "Atomic settlement became infeasible.",
                model="engine",
                category="settlement_error",
            )
        buyer_state["credits"] -= offer["payment"] + paid_duty
        seller_state["credits"] += offer["payment"]
        reexported = 0
        if self.has_real_world:
            from .series_rules import withdraw

            reexported = withdraw(seller_state, resource, quantity)
        else:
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
                "quantity": offer["quantity"] if self.has_real_world else quantity,
                # Version 11: the part of the sale taken from the seller's
                # consumable stock, its exact re-export (ADR 0043, S2).
                **({"volume": quantity, "month": self._month(), "duty": paid_duty,
                    "reexported": reexported}
                   if self.has_real_world else {}),
                **({"resource": resource} if self.is_m1 else {}),
            }
        )

    def _append_histories(self, turn: dict[str, Any]) -> None:
        if self.has_phases:
            self.histories = self._recent_histories()
            return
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
                    for resource in self._resources
                }
                for resource, amount in consumed_map.items():
                    state["reserves"][resource] -= amount
                discarded: dict[str, int] | None = None
                streams: dict[str, Any] = {}
                if self.has_real_world:
                    # ADR 0045: fixed capacity per storage cell, sell-only stock first.
                    from .series_rules import apply_storage

                    discarded, from_sell_only = apply_storage(
                        state, self._capacity(code), self._resources
                    )
                    inputs = self._round_inputs_event()
                    streams = {
                        "opening_sell_stock": deepcopy(inputs["opening_sell_stock"][code]),
                        "discarded_sell_only": from_sell_only,
                        "closing_sell_stock": deepcopy(state["sell_stock"]),
                        **({"reanchored": deepcopy(inputs["reanchored"][code])}
                           if "reanchored" in inputs else {}),
                    }
                elif self.has_world_rules:
                    # ADR 0033: after consumption, stock above capacity is an explicit sink.
                    from .world_rules import storage_capacity

                    capacity = storage_capacity(state["needs"], self._resources)
                    discarded = {
                        resource: max(0, state["reserves"][resource] - capacity[resource])
                        for resource in self._resources
                    }
                    for resource, amount in discarded.items():
                        state["reserves"][resource] -= amount
                outcomes[code] = {
                    "opening_reserves": deepcopy(self._round_opening[code]),
                    "produced": deepcopy(state["production"]),
                    "consumed": consumed_map,
                    "needs": deepcopy(state["needs"]),
                    "shortfall": {r: state["needs"][r] - consumed_map[r] for r in consumed_map},
                    **({"discarded": discarded} if discarded is not None else {}),
                    **({"market": self._round_market_flows(code)} if self.has_real_world else {}),
                    **streams,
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
        self._slot = None
        self.pending = None
        if self.round > self.config.rounds and not self.has_round_feedback:
            self.status = "complete"
            self.completed_at = datetime.now(timezone.utc).isoformat()

    def _round_market_flows(self, code: str) -> dict[str, Any]:
        """ADR 0042: the market and duties as explicit sources and sinks, per round."""
        from .market_rules import market_flows

        return market_flows(self._this_round_events(), self._resources, code)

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
                    **self._message_policy_request_fields(),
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
        self._recompute_pending()
        encoded = self._encoded_snapshot()
        try:
            TraceStore(self.trace_dir).save_encoded(self.run_id, encoded, limit=self._trace_limit())
        except UnicodeEncodeError:
            raise  # unsaveable text is not a size failure; do not report it as one
        except ValueError as exc:
            raise _CheckpointError(str(exc)) from exc
        self._checkpoint_bytes = len(encoded.encode("utf-8"))

    def _recompute_pending(self) -> None:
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
