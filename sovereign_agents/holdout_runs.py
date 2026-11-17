"""Run the holdout grid: three conditions x two modes x five seeds (holdout plan ME5).

    uv run python -m sovereign_agents.holdout_runs --world-inputs FILE --out DIR [--only base]

Each run is the product CLI on the local model (``--provider vllm --allow-local-model``),
so it records and replays like any other run. Owner decision, November 17, 2026: a run
that stops with an error is resumed once (the CLI's resume retries the failed stage); if
it stops again it is recorded as a failure. Every attempt is kept in ``runs.json``.
Owner decision, November 17, 2026 (option A, extended to the notebook): a failed run that
stopped at a notebook update is resumed once more under that rule (``--resume-failed``);
those attempts go to ``resumed.json`` beside ``runs.json``.
Conditions (plan 1.5): the untuned base model in every seat, the neutral adapter in every
seat, and each country on its own adapter. The same seeds are used in both modes.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SEEDS = (1, 2, 3, 4, 5)
MODES = ("free_running", "re_anchored")
COUNTRIES = ("CN", "US", "RU", "IR")
ADAPTER_OF = {"CN": "china", "US": "united_states", "RU": "russia", "IR": "iran"}


def country_models(condition: str, run: str = "m7-run1") -> str:
    """``LOCAL_MODEL_COUNTRY_MODELS`` for one condition; empty means the base model."""
    if condition == "base":
        return ""
    if condition == "neutral":
        return ",".join(f"{c}={run}-neutral" for c in COUNTRIES)
    if condition == "country":
        return ",".join(f"{c}={run}-{ADAPTER_OF[c]}" for c in COUNTRIES)
    raise ValueError(f"unknown condition {condition!r}")


def grid(conditions: Sequence[str]) -> list[dict[str, Any]]:
    """Seed first: every condition and mode gets seed 1 before any gets seed 2."""
    return [{"condition": c, "mode": m, "seed": s}
            for s in SEEDS for c in conditions for m in MODES]


def last_result(output: str) -> dict[str, Any]:
    """The CLI's final JSON object (the one naming the trace), or an empty dict."""
    decoder = json.JSONDecoder()
    found: dict[str, Any] = {}
    i = 0
    while (start := output.find("{", i)) != -1:
        try:
            value, end = decoder.raw_decode(output, start)
        except json.JSONDecodeError:
            i = start + 1
            continue
        if isinstance(value, dict) and "trace" in value:
            found = value
        i = end
    return found


Runner = Callable[[list[str], Mapping[str, str]], tuple[int, str]]


def subprocess_runner(argv: list[str], env: Mapping[str, str]) -> tuple[int, str]:
    done = subprocess.run(argv, env=dict(env), capture_output=True, text=True, check=False)
    return done.returncode, done.stdout + done.stderr


def run_one(cell: Mapping[str, Any], world: Path, runner: Runner,
            env: Mapping[str, str]) -> dict[str, Any]:
    """One grid cell: a run, and one resume if it stops with an error."""
    base = [sys.executable, "-m", "sovereign_agents", "--provider", "vllm", "--allow-local-model"]
    cell_env = {**env, "LOCAL_MODEL_COUNTRY_MODELS": country_models(cell["condition"])}
    attempts = []
    argv = [*base, "--seed", str(cell["seed"]), "--world-inputs", str(world),
            "--anchoring", cell["mode"]]
    for attempt in (1, 2):
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        code, output = runner(argv, cell_env)
        result = last_result(output)
        attempts.append({"attempt": attempt, "kind": "start" if attempt == 1 else "resume",
                         "started": started,
                         "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "exit_code": code, "status": result.get("status"),
                         "trace": result.get("trace"), "error": result.get("error")})
        if code == 0 and result.get("status") != "error":
            return {**cell, "outcome": "completed", "attempts": attempts}
        trace = result.get("trace")
        if not trace:
            break  # nothing to resume: the run never wrote a recording
        argv = [*base, "--resume", trace]
    return {**cell, "outcome": "failed", "attempts": attempts}


def resume_failed_one(record: Mapping[str, Any], runner: Runner,
                      env: Mapping[str, str]) -> dict[str, Any]:
    """One more resume of a failed cell's recording, appended to its attempts."""
    base = [sys.executable, "-m", "sovereign_agents", "--provider", "vllm", "--allow-local-model"]
    cell_env = {**env, "LOCAL_MODEL_COUNTRY_MODELS": country_models(record["condition"])}
    attempts = list(record["attempts"])
    trace = attempts[-1]["trace"]
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    code, output = runner([*base, "--resume", trace], cell_env)
    result = last_result(output)
    attempts.append({"attempt": len(attempts) + 1, "kind": "resume_notebook_rule",
                     "started": started,
                     "finished": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "exit_code": code, "status": result.get("status"),
                     "trace": result.get("trace") or trace, "error": result.get("error")})
    done = code == 0 and result.get("status") not in (None, "error")
    return {**record, "outcome": "completed" if done else "failed", "attempts": attempts}


def resume_failed(out: Path, runner: Runner, env: Mapping[str, str], workers: int) -> int:
    """Resume, once, every failed cell in ``runs.json`` that stopped at a notebook update."""
    ledger = json.loads((out / "runs.json").read_text())
    resumed_path = out / "resumed.json"
    resumed = json.loads(resumed_path.read_text()) if resumed_path.exists() else {"runs": []}
    seen = {(r["condition"], r["mode"], r["seed"]) for r in resumed["runs"]}
    todo = [r for r in ledger["runs"]
            if r["outcome"] == "failed" and r["attempts"] and r["attempts"][-1].get("trace")
            and (r["attempts"][-1].get("error") or {}).get("stage") == "revise_notebook"
            and (r["condition"], r["mode"], r["seed"]) not in seen]
    lock = threading.Lock()

    def one(record: dict[str, Any]) -> None:
        new = resume_failed_one(record, runner, env)
        with lock:
            resumed["runs"].append(new)
            resumed_path.write_text(json.dumps(resumed, indent=2) + "\n")
            print(f"{new['condition']} {new['mode']} seed {new['seed']}: resumed, "
                  f"{new['outcome']}", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(one, todo))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--world-inputs", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", choices=("base", "neutral", "country"), action="append")
    parser.add_argument("--workers", type=int, default=1,
                        help="runs at the same time against the one model server")
    parser.add_argument("--resume-failed", action="store_true",
                        help="resume once more each run that stopped at a notebook update")
    args = parser.parse_args(argv)
    out = args.out.expanduser()
    if args.resume_failed:
        return resume_failed(out, subprocess_runner, os.environ, args.workers)
    if args.world_inputs is None:
        parser.error("--world-inputs is required to run the grid")
    out.mkdir(parents=True, exist_ok=True)
    ledger_path = out / "runs.json"
    ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {"runs": []}
    done = {(r["condition"], r["mode"], r["seed"]) for r in ledger["runs"]}
    todo = [c for c in grid(args.only or ("base", "neutral", "country"))
            if (c["condition"], c["mode"], c["seed"]) not in done]
    lock = threading.Lock()

    def one(cell: dict[str, Any]) -> None:
        record = run_one(cell, args.world_inputs.expanduser(), subprocess_runner, os.environ)
        with lock:
            ledger["runs"].append(record)
            ledger_path.write_text(json.dumps(ledger, indent=2) + "\n")
            print(f"{cell['condition']} {cell['mode']} seed {cell['seed']}: "
                  f"{record['outcome']}", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        list(pool.map(one, todo))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
