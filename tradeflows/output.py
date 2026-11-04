"""Writing built tables: number formatting, CSV, atomic output and the code commit."""

from __future__ import annotations

import csv
import io
import subprocess
from pathlib import Path
from typing import Any


def fmt(value: Any) -> str:
    """Blank for None; floats to at most four decimals, without trailing zeros."""
    if value is None:
        return ""
    if isinstance(value, float):
        text = f"{value:.4f}".rstrip("0").rstrip(".")
        return "0" if text in ("", "-0") else text
    return str(value)


def to_csv(columns: list[str], records: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for record in records:
        writer.writerow({k: fmt(record[k]) for k in columns})
    return buffer.getvalue()


MANIFEST = "manifest.json"


def write_outputs(out: Path, outputs: dict[str, str]) -> None:
    """Write every file beside its target, then move them all into place.

    The old manifest is removed before any file is replaced and the new one is moved
    in last, so a crash part-way leaves a folder with no manifest (an interrupted
    build) rather than one whose manifest describes files it no longer holds.
    """
    out.mkdir(parents=True, exist_ok=True)
    for name, text in outputs.items():
        (out / (name + ".part")).write_text(text, encoding="utf-8")
    if MANIFEST in outputs:
        (out / MANIFEST).unlink(missing_ok=True)
    for name in sorted(outputs, key=lambda name: name == MANIFEST):
        (out / (name + ".part")).replace(out / name)


def git_commit() -> tuple[str, bool | None]:
    """HEAD and whether the tradeflows code has uncommitted changes (None when unknown)."""
    here = Path(__file__).parent

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True, cwd=here
        ).stdout.strip()

    try:
        return git("rev-parse", "HEAD"), bool(git("status", "--porcelain", "--", "."))
    except (OSError, subprocess.CalledProcessError):
        return "unknown", None
