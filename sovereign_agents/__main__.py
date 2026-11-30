"""Explicit headless execution and API-free replay for the local demonstration."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .budget import ZERO_COST_LEDGER_NAME, open_application_ledger, open_zero_cost_ledger
from .config import (
    DEFAULT_NEW_RUN_CONFIG_VERSION,
    NEW_RUN_CONFIG_VERSIONS,
    REAL_WORLD_VERSION,
    M4FullNotebookEpisodeConfig,
    current_m4_config,
    load_config,
    require_current_m4_config,
)
from .contracts import ModelAdapter
from .episode import EpisodeController, progress_marker
from .local_provider import (
    LOCAL_PROVIDER,
    adapter_from_recording,
    local_adapter_from_environment,
    recorded_provider,
)
from .providers import OpenAIAdapter, extend_country_request_timeout
from .recovery_guidance import recovery_guidance
from .trace import (
    REPO_ROOT,
    RunInUseError,
    StaleRunError,
    ensure_not_ahead_of_disk,
    read_trace_text,
    resolve_runs_dir,
    run_lock,
)
from .versions import (
    NEGOTIATION_SCHEMA_VERSIONS,
    REAL_WORLD_SCHEMA_VERSIONS,
    ROUND_FEEDBACK_SCHEMA_VERSIONS,
)
from .world_loader import WORLD_INPUTS_ENV, load_world_file


def _feedback_progress(snapshot: dict[str, Any]) -> dict[str, Any]:
    if snapshot.get("schema_version") not in ROUND_FEEDBACK_SCHEMA_VERSIONS:
        return {}
    return {"economic_rounds_completed": snapshot["economic_rounds_completed"],
            "notebook_rounds_completed": snapshot["notebook_rounds_completed"],
            "remaining_notebook_revisions": len(snapshot["notebook_queue"]),
            "pending_notebook_revisions": snapshot["notebook_queue"]}


def _negotiation_details(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Present recorded M3 exchanges without stepping or adding an outcome."""
    if snapshot.get("schema_version") not in NEGOTIATION_SCHEMA_VERSIONS:
        return {}
    from .m3_inputs import public_terms

    turns = list(snapshot["turns"])
    if current := (snapshot.get("pending") or {}).get("current_turn"):
        turns.append(current)
    rows = []
    for turn in turns:
        if not turn.get("original_offer"):
            continue
        rows.append(
            {
                "round": turn["round"],
                "actor": turn["actor"],
                "original_offer": public_terms(turn["original_offer"]),
                "counter_offer": public_terms(turn["counter_offer"])
                if turn.get("counter_offer")
                else None,
                "final_offer": public_terms(turn["final_offer"])
                if turn.get("final_offer")
                else None,
                "choice": turn["choice"],
                "response": turn["response"],
                "counter_response": turn["counter_response"],
                "messages": turn["messages"],
                "chosen_probability": turn["chosen_probability"],
                "original_executed": turn["original_executed"],
                "executed": turn["executed"],
                "numerical_reference": turn["comparator"],
            }
        )
    return {
        "selection_reference_scope": "original menu and forecast vector only",
        "negotiations": rows,
    }


def _real_world_report(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Version 11's own report (ADR 0041 Decision 6), never pooled with earlier versions."""
    if snapshot.get("schema_version") not in REAL_WORLD_SCHEMA_VERSIONS:
        return {}
    from .report_v11 import build_real_world_report

    return {"real_world_report": build_real_world_report(snapshot)}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sovereign Agents: a monthly trade simulation of four countries, "
        "each played by a language model"
    )
    parser.add_argument(
        "--live", action="store_true", help="Compatibility flag; live mode is the default"
    )
    parser.add_argument(
        "--allow-paid", action="store_true", help="Explicit opt-in to paid requests"
    )
    parser.add_argument(
        "--provider", choices=("openai", LOCAL_PROVIDER), default=None,
        help="Model provider for a new run: openai (default) or vllm, the self-hosted model",
    )
    parser.add_argument(
        "--allow-local-model", action="store_true",
        help="Explicit opt-in to requests to the self-hosted model server",
    )
    parser.add_argument("--rounds", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument("--config", type=Path, help="Load a validated current-version JSON scenario")
    scenario.add_argument(
        "--conditions", choices=("stable", "changing"), default=None,
        help="External conditions for a new run (default: changing)",
    )
    parser.add_argument("--event-seed", type=int, default=None)
    parser.add_argument(
        "--config-version", type=int, choices=NEW_RUN_CONFIG_VERSIONS, default=None,
        help=(
            "Configuration version for a new run (default: "
            f"{DEFAULT_NEW_RUN_CONFIG_VERSION}); 9 is the real-shaped world with storage capacity; "
            "10 adds commodity phases (ADR 0040); 11 is the real-data world built from a "
            "world-inputs file (ADRs 0041-0045)"
        ),
    )
    parser.add_argument(
        "--world-inputs", type=Path, default=None,
        help=(
            "World-inputs file for a version 11 run (implies --config-version 11; default: "
            f"${WORLD_INPUTS_ENV}). Check a file for free with "
            "python -m sovereign_agents.world_loader FILE"
        ),
    )
    parser.add_argument(
        "--anchoring", choices=("free_running", "re_anchored"), default=None,
        help=("Version 11 only: free_running (default) or re_anchored, which empties both "
              "stocks at each round start (holdout plan 1.6)"),
    )
    recorded = parser.add_mutually_exclusive_group()
    recorded.add_argument("--replay", type=Path, help="Read a saved trace without any API calls")
    recorded.add_argument(
        "--resume", type=Path, help="Continue an interrupted run with matching mode"
    )
    args = parser.parse_args()
    if (args.replay or args.resume) and (
        args.config is not None
        or args.conditions is not None
        or args.rounds is not None
        or args.seed is not None
        or args.event_seed is not None
        or args.config_version is not None
        or args.world_inputs is not None
        or args.anchoring is not None
    ):
        parser.error("Replay and resume use the recorded configuration; overrides are not allowed.")
    if args.replay and (args.provider is not None or args.allow_local_model):
        parser.error("Replay makes no model requests; --provider and --allow-local-model do not apply.")
    retained: EpisodeController | None = None
    resume_text: str | None = None
    if args.replay or args.resume:
        try:
            path = args.replay or args.resume
            resume_text = read_trace_text(path)
            retained = EpisodeController.load_replay(resume_text)
        except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError):
            parser.error("Invalid recorded run. Check the file, versions and retained evidence.")
        if retained.source_mode != "live":
            parser.error(
                "Only recorded live-model traces can be replayed or resumed by the product CLI."
            )
    if args.replay:
        assert retained is not None
        replay_snapshot = retained.snapshot()
        print(
            json.dumps(
                {
                    "mode": "replay",
                    "status": replay_snapshot["status"],
                    "metrics": replay_snapshot["metrics"],
                    **_negotiation_details(replay_snapshot),
                    **_feedback_progress(replay_snapshot),
                    **_real_world_report(replay_snapshot),
                },
                indent=2,
            )
        )
        return 0
    config: M4FullNotebookEpisodeConfig | None = None
    if not args.resume:
        version = args.config_version
        if args.world_inputs is not None:
            if version not in (None, REAL_WORLD_VERSION):
                parser.error("--world-inputs builds a version 11 run; it does not apply to "
                             f"version {version}.")
            version = REAL_WORLD_VERSION
        if args.anchoring is not None and version != REAL_WORLD_VERSION:
            parser.error("--anchoring applies only to a version 11 run from a world-inputs file.")
        if args.config and (version is not None):
            parser.error("--config-version and --world-inputs apply to new runs without --config; "
                         "a scenario file records its own version.")
        if version == REAL_WORLD_VERSION:
            # Version 11 follows its file's window: one round per month, stable conditions
            # (no random events, ADR 0043).
            if args.conditions == "changing" or args.event_seed is not None:
                parser.error("Version 11 has no random events (ADR 0043): changing conditions "
                             "and --event-seed do not apply.")
            if args.rounds is not None:
                parser.error("A version 11 run has one round per month of its world-inputs "
                             "window; --rounds does not apply.")
            world_file = args.world_inputs or (
                Path(os.environ[WORLD_INPUTS_ENV]) if os.environ.get(WORLD_INPUTS_ENV) else None
            )
            if world_file is None:
                parser.error(f"A version 11 run needs a world-inputs file: --world-inputs FILE "
                             f"or {WORLD_INPUTS_ENV}.")
            try:
                loaded = load_world_file(world_file, seed=42 if args.seed is None else args.seed,
                                         anchoring=args.anchoring or "free_running")
            except ValueError as error:
                parser.error(f"Cannot load the world-inputs file {world_file}: {error}")
            # Shown before any credential check or request, so the file's notice and its
            # provisional count are read before anything is spent.
            print(json.dumps({"world_inputs": loaded.as_dict()}, indent=2), flush=True)
            config = require_current_m4_config(loaded.config)
        try:
            if config is None:
                config = (
                    require_current_m4_config(load_config(args.config))
                    if args.config
                    else current_m4_config(
                        scenario=args.conditions or "changing",
                        version=version or DEFAULT_NEW_RUN_CONFIG_VERSION,
                    )
                )
            overrides = {
                name: value
                for name, value in (("rounds", args.rounds), ("seed", args.seed))
                if value is not None
            }
            if args.event_seed is not None:
                if getattr(config, "scenario", None) != "changing":
                    parser.error("--event-seed is only valid for changing conditions")
                overrides.update(event_seed=args.event_seed, external_events=())
                if isinstance(config, M4FullNotebookEpisodeConfig):
                    overrides["event_seed_reuse"] = True
            config = replace(config, **overrides)
        except (ValueError, TypeError, OSError) as error:
            parser.error(
                f"Invalid configuration: {error}. New runs require a current "
                "configuration (version 8), or the selectable version 9, 10 or 11; check the scenario JSON "
                "and economic rules."
            )
    if retained is not None:
        provider = recorded_provider(retained.snapshot()) or "openai"
        if args.provider is not None and args.provider != provider:
            parser.error("Resume uses the recorded provider; --provider does not match it.")
    else:
        provider = args.provider or "openai"
    # Replay has returned above, before loading local configuration or looking
    # at credentials. Resuming and starting a run are explicit actions: paid for
    # OpenAI, and a separate opt-in for the self-hosted model server.
    if provider == LOCAL_PROVIDER:
        if not args.allow_local_model:
            parser.error("Requests to the self-hosted model require --allow-local-model.")
        if args.allow_paid:
            parser.error("The self-hosted model is not paid; use --allow-local-model, not --allow-paid.")
        load_dotenv(REPO_ROOT / ".env", override=False)
        if not os.environ.get("LOCAL_MODEL_API_KEY"):
            parser.error(
                "Set LOCAL_MODEL_API_KEY in local environment configuration; "
                "do not paste it into chat."
            )
    else:
        if args.allow_local_model:
            parser.error("--allow-local-model applies only to the self-hosted model (--provider vllm).")
        if not args.allow_paid:
            parser.error("Live inference requires --allow-paid.")
        load_dotenv(REPO_ROOT / ".env", override=False)
        if not os.environ.get("OPENAI_API_KEY"):
            parser.error(
                "Set OPENAI_API_KEY in local environment configuration; do not paste it into chat."
            )
    runs_dir = resolve_runs_dir(REPO_ROOT)
    traces = runs_dir / "traces"
    with contextlib.ExitStack() as held:
        if retained is not None:
            # Resuming writes traces/<run_id>.json. Refuse a run another process is
            # driving and any copy that is behind the saved one, before spending anything.
            try:
                held.enter_context(run_lock(traces, retained.run_id))
                ensure_not_ahead_of_disk(
                    traces, retained.run_id, retained.snapshot()["requests"]
                )
            except (RunInUseError, StaleRunError) as error:
                parser.error(str(error))
        adapter: ModelAdapter
        rules_version = config.as_dict().get("rules_version", "v1") if config else "v1"
        contract_version = (
            config.as_dict()["version"]
            if config and config.as_dict().get("rules_version") == "M4"
            else None
        )
        if retained is not None:
            adapter = adapter_from_recording(
                retained.snapshot(), openai_adapter=OpenAIAdapter,
                remove_output_limit=True, remove_input_limit=True,
                upgrade_bilateral_message_policy=True,
            )
        elif provider == LOCAL_PROVIDER:
            try:
                adapter = local_adapter_from_environment(
                    rules_version=rules_version, contract_version=contract_version
                )
            except ValueError as error:
                parser.error(f"Invalid self-hosted model settings: {error}.")
        else:
            adapter = OpenAIAdapter(
                model_id=os.environ.get("OPENAI_MODEL", "gpt-6-luna"),
                rules_version=rules_version,
                **({"contract_version": contract_version} if contract_version is not None else {}),
            )
        # Opened after the adapter, so invalid model settings create no ledger file.
        # The self-hosted model's zero-cost entries never enter the shared paid ledger.
        ledger = (
            open_zero_cost_ledger(runs_dir / ZERO_COST_LEDGER_NAME)
            if provider == LOCAL_PROVIDER
            else open_application_ledger(runs_dir / "budget.json")
        )
        if args.resume:
            assert resume_text is not None
            # A resumed run uses the current longer request timeout from its next
            # request onward; resume records the boundary (ADR 0019).
            extend_country_request_timeout(adapter)
            episode = EpisodeController.resume(resume_text, adapter, ledger, traces)
            if episode.snapshot()["status"] == "error":
                episode.retry(f"cli-resume:{uuid.uuid4().hex}")
        else:
            assert config is not None
            episode = EpisodeController(
                config,
                adapter,
                trace_dir=traces,
                ledger=ledger,
            )
            held.enter_context(run_lock(traces, episode.run_id))
        return _drive(episode, runs_dir)


def _drive(episode: EpisodeController, runs_dir: Path) -> int:
    """Advance a prepared run to a stop, then print its recording summary."""
    while episode.snapshot()["status"] == "ready":
        snapshot = episode.snapshot()
        # A fresh ID per invocation: a resumed run may already hold this round's ID.
        episode.advance_round(f"{snapshot['run_id']}:round:{snapshot['round']}:{uuid.uuid4().hex}")
        result = episode.snapshot()
        print(
            json.dumps(
                {
                    "completed_rounds": len(result["rounds"]),
                    **_feedback_progress(result),
                    "status": result["status"],
                    "estimated_spend_usd": result["budget"].get("spent_estimate"),
                    "unconfirmed_reservations_usd": result["budget"].get("reserved"),
                }
            ),
            flush=True,
        )
        if progress_marker(result) == progress_marker(snapshot):
            break
    episode.export()
    snapshot = episode.snapshot()
    print(
        json.dumps(
            {
                "trace": str(runs_dir / "traces" / f"{snapshot['run_id']}.json"),
                "source_mode": snapshot["source_mode"],
                "status": snapshot["status"],
                "error": snapshot["error"],
                "recovery": recovery_guidance(snapshot),
                "metrics": snapshot["metrics"],
                **_negotiation_details(snapshot),
                **_feedback_progress(snapshot),
            },
            indent=2,
        )
    )
    return 0 if snapshot["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
