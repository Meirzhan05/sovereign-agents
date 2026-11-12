"""The simulation JSON check for the country adapters (Milestone 7).

    uv run python -m probes.adapter_json_check BASE_TRACE ADAPTER_TRACE [--out DIR]

Training on plain documents can pull a model away from following instructions. This
check compares two recorded runs of the synthetic world with the same configuration
and seeds: one with every country on the base model, one with each country on its own
adapter (``LOCAL_MODEL_COUNTRY_MODELS``). For each run and each country it counts:

- **first tries**: dispatched requests that are neither a repair nor an automatic retry;
- **valid on first try**: first tries the engine accepted without a following repair;
- **repairs** and **failed requests** (by category, such as a timeout);
- the mean completion tokens per stage, the share of HOLD among selections, the number
  of investments and the mean forecast probability, to show drift in how it answers.

It reads traces only and never calls a model. The base model's October 30 run had 224
valid first tries of 226. Both runs share the server's grammar-enforced schema rules
(``local-schema-2``), so validity measures the rules as well as the model; the
comparison between the two runs is the informative part. One run each: descriptive.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from probes import utc_now
from sovereign_agents.episode import EpisodeController
from sovereign_agents.trace import read_trace_text

COUNTRIES = ("CN", "US", "RU", "IR")
STAGES = ("forecast", "select", "respond", "revise_notebook")


def _first_try(request: dict[str, Any]) -> bool:
    return not request.get("repair") and not request.get("automatic_retry")


def _dispatched(request: dict[str, Any]) -> bool:
    return request.get("model") != "engine" and not request.get("preflight")


def summarize_requests(requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-country request counts for one run, in dispatch order."""
    rows: dict[str, dict[str, Any]] = {}
    tokens: dict[tuple[str, str], list[int]] = defaultdict(list)
    for index, request in enumerate(requests):
        if not _dispatched(request):
            continue
        country = request["country"]
        row = rows.setdefault(country, {
            "requests": 0, "first_tries": 0, "valid_first_tries": 0, "repairs": 0,
            "automatic_retries": 0, "failed": Counter(), "served_models": Counter(),
            "select": 0, "hold": 0, "investments": 0, "forecast_probabilities": [],
        })
        row["requests"] += 1
        row["repairs"] += bool(request.get("repair"))
        row["automatic_retries"] += bool(request.get("automatic_retry"))
        returned = (request.get("provider_response") or {}).get("model") or request.get("model")
        if returned:
            row["served_models"][returned] += 1
        ok = request.get("status") == "ok"
        if not ok:
            row["failed"][request.get("category") or "unknown"] += 1
        if _first_try(request):
            row["first_tries"] += 1
            following = requests[index + 1] if index + 1 < len(requests) else None
            repaired = (
                following is not None
                and following.get("repair")
                and following.get("country") == country
                and following.get("stage") == request.get("stage")
            )
            row["valid_first_tries"] += bool(ok and not repaired)
        usage = request.get("usage") or {}
        if ok and isinstance(usage.get("output_tokens"), int):
            tokens[(country, request["stage"])].append(usage["output_tokens"])
        result = request.get("result") if ok else None
        if not isinstance(result, dict):
            continue
        if request["stage"] == "select":
            row["select"] += 1
            action = result.get("action_id")
            row["hold"] += action == "HOLD"
            offers = (request.get("observation") or {}).get("offers") or {}
            row["investments"] += (offers.get(action) or {}).get("kind") == "investment"
        if request["stage"] == "forecast":
            row["forecast_probabilities"].extend(
                value for value in (result.get("forecasts") or {}).values()
                if isinstance(value, (int, float)) and not isinstance(value, bool)
            )
    for country, row in rows.items():
        probabilities = row.pop("forecast_probabilities")
        row["mean_forecast_probability"] = statistics.fmean(probabilities) if probabilities else None
        row["failed"] = dict(row["failed"])
        row["served_models"] = dict(row["served_models"])
        row["mean_output_tokens"] = {
            stage: round(statistics.fmean(tokens[(country, stage)]), 1)
            for stage in STAGES if tokens.get((country, stage))
        }
    return rows


def _total(rows: dict[str, dict[str, Any]]) -> dict[str, int]:
    keys = ("requests", "first_tries", "valid_first_tries", "repairs", "automatic_retries")
    total = {key: sum(row[key] for row in rows.values()) for key in keys}
    total["failed"] = sum(sum(row["failed"].values()) for row in rows.values())
    return total


def summarize_run(path: Path) -> dict[str, Any]:
    text = read_trace_text(path)
    snapshot = EpisodeController.load_replay(text).snapshot()
    provider = (snapshot.get("metadata") or {}).get("provider") or {}
    rows = summarize_requests(snapshot["requests"])
    return {
        "trace": str(path),
        "run_id": snapshot.get("run_id"),
        "status": snapshot["status"],
        "rounds_completed": len(snapshot.get("rounds") or []),
        "config": {key: snapshot["config"].get(key) for key in
                   ("version", "scenario", "rounds", "seed", "event_seed")},
        "model_id": snapshot.get("model_id"),
        "country_models": provider.get("country_models") or {},
        "countries": rows,
        "total": _total(rows),
        "metrics": snapshot.get("metrics"),
    }


def comparable(base: dict[str, Any], adapters: dict[str, Any]) -> list[str]:
    """Reasons the two runs are not a like-for-like comparison (empty when they are)."""
    problems = [f"{key} differs: {base['config'][key]} vs {adapters['config'][key]}"
                for key in base["config"] if base["config"][key] != adapters["config"][key]]
    if base["country_models"]:
        problems.append("the base run names per-country models")
    if set(adapters["country_models"]) != set(COUNTRIES):
        problems.append("the adapter run does not give every country its own model")
    return problems


def _rate(valid: int, total: int) -> str:
    return f"{valid} of {total}" + (f" ({100 * valid / total:.1f}%)" if total else "")


def report(base: dict[str, Any], adapters: dict[str, Any], problems: list[str]) -> str:
    lines = [
        "# Simulation JSON check: base model and country adapters", "",
        f"Written {utc_now()}. Base run `{base['run_id']}` ({base['status']}, "
        f"{base['rounds_completed']} rounds); adapter run `{adapters['run_id']}` "
        f"({adapters['status']}, {adapters['rounds_completed']} rounds). "
        f"Configuration: {json.dumps(base['config'])}.", "",
        "Adapters: " + ", ".join(f"{code} `{name}`" for code, name in
                                 sorted(adapters["country_models"].items())) + ".", "",
    ]
    if problems:
        lines += ["**Not a like-for-like comparison:** " + "; ".join(problems) + ".", ""]
    lines += [
        "## Valid on first try", "",
        "| Country | Base model | Own adapter | Repairs (base / adapter) | "
        "Failed (base / adapter) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for code in (*COUNTRIES, "all"):
        b = base["total"] if code == "all" else base["countries"].get(code)
        a = adapters["total"] if code == "all" else adapters["countries"].get(code)
        if not b or not a:
            continue
        failed_b = b["failed"] if code == "all" else sum(b["failed"].values())
        failed_a = a["failed"] if code == "all" else sum(a["failed"].values())
        lines.append(f"| {code} | {_rate(b['valid_first_tries'], b['first_tries'])} | "
                     f"{_rate(a['valid_first_tries'], a['first_tries'])} | "
                     f"{b['repairs']} / {a['repairs']} | {failed_b} / {failed_a} |")
    lines += [
        "", "## How each country answered", "",
        "| Country | Run | HOLD share of selections | Investments | Mean forecast probability | "
        "Mean output tokens (forecast / select / respond / notebook) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for code in COUNTRIES:
        for label, run in (("base", base), ("adapter", adapters)):
            row = run["countries"].get(code)
            if not row:
                continue
            hold = f"{row['hold']} of {row['select']}"
            mean_p = row["mean_forecast_probability"]
            tokens = " / ".join(str(row["mean_output_tokens"].get(stage, "-")) for stage in STAGES)
            lines.append(f"| {code} | {label} | {hold} | {row['investments']} | "
                         f"{'-' if mean_p is None else f'{mean_p:.3f}'} | {tokens} |")
    failures = {label: {code: row["failed"] for code, row in run["countries"].items() if row["failed"]}
                for label, run in (("base", base), ("adapter", adapters))}
    lines += ["", "## Failed requests by category", "", "```", json.dumps(failures, indent=2), "```",
              "", "One run each under the same seeds: descriptive, not a finding. The schema rules "
              "are enforced by the server's grammar for both runs, so first-try validity measures "
              "those rules as well as the model.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("base_trace", type=Path, help="trace of the run with every country on the base model")
    parser.add_argument("adapter_trace", type=Path, help="trace of the run with the country adapters")
    parser.add_argument("--out", type=Path, default=None,
                        help="directory for json-check.json and json-check.md (default: print only)")
    args = parser.parse_args()
    base, adapters = summarize_run(args.base_trace), summarize_run(args.adapter_trace)
    problems = comparable(base, adapters)
    text = report(base, adapters, problems)
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "json-check.json").write_text(json.dumps(
            {"base": base, "adapters": adapters, "comparison_problems": problems}, indent=2) + "\n")
        (args.out / "json-check.md").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
