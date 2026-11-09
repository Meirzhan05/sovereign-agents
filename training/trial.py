"""Run a grid of training configs one after another on one free GPU.

    python -m training.trial --grid training/configs/<grid>.toml --gpu 1

The grid file names a base config and a list of runs, each with dotted-key overrides:

    base = "trial-base.toml"          # relative to the grid file
    [[runs]]
    name = "r16-lr1e-4"
    set = { "lora.r" = 16, "cpt.learning_rate" = 1e-4 }

Each run's merged config is written to ``<output_dir>/configs/<name>.toml`` and run as a
separate process (so GPU memory is released between runs). Before each run the GPU must
be free (``gpu.why_busy``); otherwise the grid stops. Finished runs (with a training
record) are skipped, so the grid resumes after an interruption, but only when the
recorded config matches the grid's; a changed config stops the grid instead of being
reported under an old run. Each run's output is appended to ``<output_dir>/<name>/train.log``
(and echoed); a failed run's summary entry keeps its exception and the log's last lines.
``summary.json`` collects each run's validation losses, memory and speed.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import os
import re
import subprocess
import sys
import tomllib
import typing
from pathlib import Path
from typing import Any

from training import gpu
from training.config import TrainConfig, parse_config
from training.record import RECORD_NAME

TAIL_LINES = 20
_EXCEPTION = re.compile(r"^(?:[A-Za-z_][\w.]*\.)?[A-Za-z_]\w*(?:Error|Exception|Exit)\b.*")


def merge(base: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for dotted, value in overrides.items():
        section, _, key = dotted.partition(".")
        if not key:
            raise ValueError(f"override {dotted!r} must be section.key")
        merged.setdefault(section, {})[key] = value
    return merged


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    raise TypeError(f"cannot write {type(value).__name__} to TOML")


def to_toml(data: dict[str, Any]) -> str:
    """Write the config's two-level tables (enough for ``config.parse_config``)."""
    lines = []
    for section, table in data.items():
        lines.append(f"[{section}]")
        lines += [f"{key} = {_toml_value(value)}" for key, value in table.items()]
        lines.append("")
    return "\n".join(lines)


def plan(grid_path: Path) -> list[tuple[str, dict[str, Any]]]:
    grid = tomllib.loads(grid_path.read_text(encoding="utf-8"))
    base = tomllib.loads((grid_path.parent / grid["base"]).read_text(encoding="utf-8"))
    runs = []
    names = set()
    for run in grid["runs"]:
        name = run["name"]
        if name in names:
            raise ValueError(f"duplicate run name {name}")
        names.add(name)
        merged = merge(base, {**run.get("set", {}), "run.name": name})
        parse_config(merged)  # refuse a bad config before anything starts
        runs.append((name, merged))
    return runs


def _defaults() -> dict[str, Any]:
    """Each config key's default, for keys a record from older code does not have."""
    out: dict[str, Any] = {}
    hints = typing.get_type_hints(TrainConfig)
    for top in dataclasses.fields(TrainConfig):
        if top.default is not dataclasses.MISSING:
            out[top.name] = top.default
            continue
        if top.default_factory is not dataclasses.MISSING:
            section = top.default_factory()
            out.update({f"{top.name}.{f.name}": getattr(section, f.name)
                        for f in dataclasses.fields(section)})
            continue
        for f in dataclasses.fields(hints[top.name]):
            if f.default is not dataclasses.MISSING:
                out[f"{top.name}.{f.name}"] = f.default
    return out


def config_changes(stored: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Dotted keys whose value differs between a recorded config and the grid's.

    A key missing from the record (added to the config later) counts as its default.
    """
    stored = json.loads(json.dumps(stored))
    current = json.loads(json.dumps(current))
    defaults = json.loads(json.dumps(_defaults()))
    changes = []
    for key, value in current.items():
        pairs = ([(f"{key}.{sub}", stored.get(key, {}), sub, cur) for sub, cur in value.items()]
                 if isinstance(value, dict) else [(key, stored, key, value)])
        for dotted, table, name, cur in pairs:
            old = table[name] if name in table else defaults.get(dotted, cur)
            if old != cur:
                changes.append(f"{dotted}: {old!r} -> {cur!r}")
    return changes


def failure_detail(log_text: str, code: int) -> dict[str, Any]:
    """A failed run's summary entry: exit code, last exception line and the log's tail."""
    lines = [ln.rstrip() for ln in re.split(r"[\r\n]+", log_text) if ln.strip()]
    errors = [ln for ln in lines if _EXCEPTION.match(ln)]
    return {"failed": f"exit code {code}", "error": errors[-1] if errors else None,
            "log_tail": lines[-TAIL_LINES:]}


def run_logged(command: list[str], env: dict[str, str], log_path: Path) -> int:
    """Run a command, appending its output to ``log_path`` and echoing it."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log, subprocess.Popen(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    ) as proc:
        assert proc.stdout is not None
        fd = proc.stdout.fileno()
        for chunk in iter(lambda: os.read(fd, 65536), b""):
            sys.stdout.buffer.write(chunk)
            sys.stdout.flush()
            log.write(chunk)
            log.flush()
    return proc.returncode


def _tail(path: Path, size: int = 65536) -> str:
    with path.open("rb") as handle:
        handle.seek(max(0, path.stat().st_size - size))
        return handle.read().decode("utf-8", errors="replace")


def summarize(record: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {"adapter_sha256": record["weights"]["adapter_sha256"],
                           "lora": record["config"]["lora"]}
    for name, stage in record["stages"].items():
        evals = [(e["step"], e["eval_loss"]) for e in stage["log_history"] if "eval_loss" in e]
        row[name] = {k: stage[k] for k in (
            "val_loss_before", "val_loss_after", "train_loss", "optimizer_steps",
            "train_runtime_s", "tokens_seen", "tokens_per_second", "peak_memory_gib")}
        row[name]["learning_rate"] = record["config"][name]["learning_rate"]
        row[name]["passes"] = record["config"][name]["passes"]
        row[name]["max_length"] = record["config"][name]["max_length"]
        row[name]["eval_curve"] = evals
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--grid", type=Path, required=True)
    parser.add_argument("--gpu", type=int, required=True, help="nvidia-smi GPU index")
    parser.add_argument("--only", nargs="*", default=None, help="run only these names")
    args = parser.parse_args(argv)
    runs = plan(args.grid)
    if args.only is not None:
        runs = [r for r in runs if r[0] in set(args.only)]
    out_root = Path(runs[0][1]["run"]["output_dir"]).expanduser()
    (out_root / "configs").mkdir(parents=True, exist_ok=True)
    summary_path = out_root / "summary.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    env = {**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": str(args.gpu)}
    for name, merged in runs:
        record_path = out_root / name / "adapter" / RECORD_NAME
        if record_path.exists():
            stored = json.loads(record_path.read_text())["config"]
            changes = config_changes(stored, parse_config(merged).to_dict())
            if changes:
                print(f"stopping at {name}: its recorded config differs from the grid's "
                      f"({'; '.join(changes)}); rename the run", file=sys.stderr)
                return 4
        else:
            reason = gpu.why_busy(gpu.query().get(args.gpu))
            if reason:
                print(f"stopping before {name}: {reason}", file=sys.stderr)
                return 3
            config_path = out_root / "configs" / f"{name}.toml"
            config_path.write_text(to_toml(merged), encoding="utf-8")
            print(f"=== {name}", flush=True)
            log_path = out_root / name / "train.log"
            code = run_logged([sys.executable, "-m", "training.train", "--config",
                               str(config_path)], env, log_path)
            if code != 0:
                summary[name] = {**failure_detail(_tail(log_path), code), "log": str(log_path)}
                summary_path.write_text(json.dumps(summary, indent=2) + "\n")
                print(f"{name} failed with exit code {code}", file=sys.stderr)
                continue
        summary[name] = summarize(json.loads(record_path.read_text()))
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
