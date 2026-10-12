"""Durable JSON trace helpers used by the controller and the dashboard."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

MAX_TRACE_BYTES = 25_000_000


def encode_trace(value: Any) -> str:
    """Encode a trace compactly while rejecting non-JSON numeric values."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def read_trace_bytes(path: Path) -> bytes:
    """Read a trace with a bounded allocation.

    Reading one byte beyond the limit lets callers distinguish an exactly
    bounded file from an oversized one without loading an attacker-controlled
    recording into memory.
    """
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_TRACE_BYTES + 1)
    if len(raw) > MAX_TRACE_BYTES:
        raise ValueError("trace is missing or exceeds the 25 MB limit")
    return raw


def read_trace_text(path: Path) -> str:
    """Read and decode a bounded trace file."""
    return read_trace_bytes(path).decode("utf-8")


class TraceStore:
    """Persist one snapshot atomically and enumerate saved snapshots."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def save(self, run_id: str, snapshot: dict[str, Any]) -> Path:
        encoded = encode_trace(snapshot)
        if len(encoded.encode("utf-8")) > MAX_TRACE_BYTES:
            raise ValueError("trace is missing or exceeds the 25 MB limit")
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{run_id}.json"
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{run_id}.", suffix=".tmp", dir=self.directory
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, path)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise
        return path

    def load(self, path: Path) -> dict[str, Any]:
        def reject_constant(value: str) -> None:
            raise ValueError(f"invalid numeric constant {value}")

        value = json.loads(
            read_trace_bytes(Path(path)).decode("utf-8"), parse_constant=reject_constant
        )
        if (
            not isinstance(value, dict)
            or type(value.get("schema_version")) is not int
            or value.get("schema_version") not in (1, 2, 3, 4)
            or not isinstance(value.get("run_id"), str)
        ):
            raise ValueError("unsupported or invalid trace")
        return value

    def list(self) -> list[Path]:
        if not self.directory.exists():
            return []
        return sorted(self.directory.glob("*.json"))
