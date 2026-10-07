"""Explicit headless execution and API-free replay for the local demonstration."""

from __future__ import annotations

import argparse
import json
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv

from .budget import BudgetLedger
from .config import EpisodeConfig
from .contracts import ModelAdapter
from .episode import EpisodeController
from .providers import OpenAIAdapter


def main() -> int:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    parser = argparse.ArgumentParser(description="Synthetic four-country energy-trading demo")
    parser.add_argument(
        "--live", action="store_true", help="Compatibility flag; live mode is the default"
    )
    parser.add_argument(
        "--allow-paid", action="store_true", help="Explicit opt-in to paid requests"
    )
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--replay", type=Path, help="Read a saved trace without any API calls")
    parser.add_argument(
        "--resume", type=Path, help="Continue an interrupted run with matching mode"
    )
    args = parser.parse_args()
    if args.replay:
        episode = EpisodeController.load_replay(args.replay.read_text(encoding="utf-8"))
        if episode.source_mode != "live":
            parser.error("Only recorded live-model traces can be replayed by the product CLI.")
        print(
            json.dumps(
                {
                    "mode": "replay",
                    "status": episode.snapshot()["status"],
                    "metrics": episode.snapshot()["metrics"],
                },
                indent=2,
            )
        )
        return 0
    if not args.allow_paid:
        parser.error("Live inference requires --allow-paid.")
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error(
            "Set OPENAI_API_KEY in local environment configuration; do not paste it into chat."
        )
    runs_dir = Path(os.environ.get("SOVEREIGN_RUNS_DIR", "runs"))
    ledger = BudgetLedger(
        runs_dir / "budget.json", ceiling=float(os.environ.get("SOVEREIGN_BUDGET_USD", "5"))
    )
    resume_text = args.resume.read_text(encoding="utf-8") if args.resume else None
    if resume_text is not None:
        recorded_episode = EpisodeController.load_replay(resume_text)
        if recorded_episode.source_mode != "live":
            parser.error("Only interrupted live-model traces can be resumed by the product CLI.")
    adapter: ModelAdapter
    adapter = (
        OpenAIAdapter.from_recording(EpisodeController.load_replay(resume_text).snapshot())
        if resume_text is not None
        else OpenAIAdapter(model_id=os.environ.get("OPENAI_MODEL", "gpt-6-luna"))
    )
    if args.resume:
        assert resume_text is not None
        episode = EpisodeController.resume(resume_text, adapter, ledger, runs_dir / "traces")
        if episode.snapshot()["status"] == "error":
            episode.retry(f"cli-resume:{uuid.uuid4().hex}")
    else:
        episode = EpisodeController(
            EpisodeConfig(rounds=args.rounds, seed=args.seed),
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
