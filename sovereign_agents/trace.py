"""Durable JSON trace helpers used by the controller and the dashboard."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


class TraceStore:
    """Persist one snapshot atomically and enumerate saved snapshots."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def save(self, run_id: str, snapshot: dict[str, Any]) -> Path:
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{run_id}.json"
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{run_id}.", suffix=".tmp", dir=self.directory
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(snapshot, handle, sort_keys=True, indent=2)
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
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        if value.get("schema_version") not in (1, 2) or not isinstance(value.get("run_id"), str):
            raise ValueError("unsupported or invalid trace")
        return value

    def list(self) -> list[Path]:
        if not self.directory.exists():
            return []
        return sorted(self.directory.glob("*.json"))
