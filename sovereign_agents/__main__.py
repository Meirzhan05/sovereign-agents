"""Explicit headless execution and API-free replay for the local demonstration."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from dataclasses import replace
from pathlib import Path

from dotenv import load_dotenv

from .budget import BudgetLedger
from .config import EpisodeConfig, M1EpisodeConfig, load_config, preset_config
from .contracts import ModelAdapter
from .episode import EpisodeController
from .providers import OpenAIAdapter


def main() -> int:
    parser = argparse.ArgumentParser(description="Synthetic sovereign-country trading demo")
    parser.add_argument(
        "--live", action="store_true", help="Compatibility flag; live mode is the default"
    )
    parser.add_argument(
        "--allow-paid", action="store_true", help="Explicit opt-in to paid requests"
    )
    parser.add_argument("--rounds", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    scenario = parser.add_mutually_exclusive_group()
    scenario.add_argument("--config", type=Path, help="Load a validated JSON scenario")
    scenario.add_argument("--preset", choices=("m1", "v1"), default=None)
    recorded = parser.add_mutually_exclusive_group()
    recorded.add_argument("--replay", type=Path, help="Read a saved trace without any API calls")
    recorded.add_argument(
        "--resume", type=Path, help="Continue an interrupted run with matching mode"
    )
    args = parser.parse_args()
    if (args.replay or args.resume) and (
        args.config is not None
        or args.preset is not None
        or args.rounds is not None
        or args.seed is not None
    ):
        parser.error("Replay and resume use the recorded configuration; overrides are not allowed.")
    retained: EpisodeController | None = None
    resume_text: str | None = None
    if args.replay or args.resume:
        try:
            path = args.replay or args.resume
            resume_text = path.read_text(encoding="utf-8")
            retained = EpisodeController.load_replay(resume_text)
        except (ValueError, OSError, KeyError, TypeError):
            parser.error("Invalid recorded run. Check the file, versions and retained evidence.")
        if retained.source_mode != "live":
            parser.error(
                "Only recorded live-model traces can be replayed or resumed by the product CLI."
            )
    if args.replay:
        assert retained is not None
        print(
            json.dumps(
                {
                    "mode": "replay",
                    "status": retained.snapshot()["status"],
                    "metrics": retained.snapshot()["metrics"],
                },
                indent=2,
            )
        )
        return 0
    config: EpisodeConfig | M1EpisodeConfig | None = None
    if not args.resume:
        try:
            config = load_config(args.config) if args.config else preset_config(args.preset or "m1")
            overrides = {
                name: value
                for name, value in (("rounds", args.rounds), ("seed", args.seed))
                if value is not None
            }
            config = replace(config, **overrides)
        except (ValueError, TypeError, OSError):
            parser.error("Invalid configuration. Check the scenario JSON and economic rules.")
    if not args.allow_paid:
        parser.error("Live inference requires --allow-paid.")
    # Replay has returned above, before loading local configuration or looking
    # at credentials. Resuming and starting a run are explicit paid actions.
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error(
            "Set OPENAI_API_KEY in local environment configuration; do not paste it into chat."
        )
    runs_dir = Path(os.environ.get("SOVEREIGN_RUNS_DIR", "runs"))
    ledger = BudgetLedger(
        runs_dir / "budget.json", ceiling=float(os.environ.get("SOVEREIGN_BUDGET_USD", "5"))
    )
    adapter: ModelAdapter
    adapter = (
        OpenAIAdapter.from_recording(retained.snapshot())
        if retained is not None
        else OpenAIAdapter(
            model_id=os.environ.get("OPENAI_MODEL", "gpt-6-luna"),
            rules_version="M1" if isinstance(config, M1EpisodeConfig) else "v1",
        )
    )
    if args.resume:
        assert resume_text is not None
        episode = EpisodeController.resume(resume_text, adapter, ledger, runs_dir / "traces")
        if episode.snapshot()["status"] == "error":
            episode.retry(f"cli-resume:{uuid.uuid4().hex}")
    else:
        assert config is not None
        episode = EpisodeController(
            config,
            adapter,
            trace_dir=runs_dir / "traces",
            ledger=ledger,
        )
    while episode.snapshot()["status"] == "ready":
        snapshot = episode.snapshot()
        episode.advance_round(f"{snapshot['run_id']}:round:{snapshot['round']}")
        result = episode.snapshot()
        print(
            json.dumps(
                {
                    "completed_rounds": len(result["rounds"]),
                    "status": result["status"],
                    "estimated_spend_usd": result["budget"].get("spent_estimate"),
                    "unconfirmed_reservations_usd": result["budget"].get("reserved"),
                }
            ),
            flush=True,
        )
    episode.export()
    snapshot = episode.snapshot()
    print(
        json.dumps(
            {
                "trace": str(runs_dir / "traces" / f"{snapshot['run_id']}.json"),
                "source_mode": snapshot["source_mode"],
                "status": snapshot["status"],
                "error": snapshot["error"],
                "metrics": snapshot["metrics"],
            },
            indent=2,
        )
    )
    return 0 if snapshot["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
