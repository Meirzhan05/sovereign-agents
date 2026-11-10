"""Durable JSON trace helpers used by the controller and the dashboard."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import dotenv

if sys.platform == "win32":  # pragma: no cover - the owner's platform is POSIX
    import msvcrt
else:
    import fcntl

# Versions 1-9 keep the 25 MB limit.
MAX_TRACE_BYTES = 25_000_000
# Version 10 (ADR 0040) records about four times the requests per round, and a
# 26-round run with five commodities and maximum-length model text is projected
# at about 210 MB; 320 MB adds about half again. STATUS.md has the arithmetic.
MAX_PHASE_TRACE_BYTES = 320_000_000
_PHASE_SCHEMA_VERSIONS = (10, 11)


def trace_limit(schema_version: Any) -> int:
    """Size limit of a recording of this schema version (read at call time)."""
    return MAX_PHASE_TRACE_BYTES if schema_version in _PHASE_SCHEMA_VERSIONS else MAX_TRACE_BYTES


def read_limit() -> int:
    """Readers cannot know a file's version before parsing it, so they accept the
    largest limit; validation then applies the recording's own limit."""
    return max(MAX_TRACE_BYTES, MAX_PHASE_TRACE_BYTES)


def limit_message(limit: int) -> str:
    return f"trace is missing or exceeds the {limit // 1_000_000} MB limit"
REPO_ROOT = Path(__file__).resolve().parents[1]


def encode_trace(value: Any) -> str:
    """Encode a trace compactly while rejecting non-JSON numeric values."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def resolve_runs_dir(repo_root: Path | None = None) -> Path:
    """Choose the runs directory once, before any ledger, trace or report is opened.

    The process environment wins, then only the ``SOVEREIGN_RUNS_DIR`` key of the
    repository ``.env``. Other values in that file, including credentials, are
    neither returned nor placed in the environment. A relative directory is
    anchored at the repository root, where the CLI and the dashboard both load
    ``.env``, so the working directory cannot change where a run is stored.
    """
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    configured = os.environ.get("SOVEREIGN_RUNS_DIR")
    if not configured:
        try:
            values = dotenv.dotenv_values(root / ".env", interpolate=False)
        except OSError:
            values = {}
        configured = values.get("SOVEREIGN_RUNS_DIR")
    path = Path(configured) if configured else Path("runs")
    return path if path.is_absolute() else root / path


def read_trace_bytes(path: Path) -> bytes:
    """Read a trace with a bounded allocation.

    Reading one byte beyond the limit lets callers distinguish an exactly
    bounded file from an oversized one without loading an attacker-controlled
    recording into memory.
    """
    bound = read_limit()
    with Path(path).open("rb") as handle:
        raw = handle.read(bound + 1)
    if len(raw) > bound:
        raise ValueError(limit_message(bound))
    return raw


def read_trace_text(path: Path) -> str:
    """Read and decode a bounded trace file."""
    return read_trace_bytes(path).decode("utf-8")


class TraceStore:
    """Persist one snapshot atomically and enumerate saved snapshots."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def save(self, run_id: str, snapshot: dict[str, Any]) -> Path:
        return self.save_encoded(
            run_id, encode_trace(snapshot), limit=trace_limit(snapshot.get("schema_version"))
        )

    def save_encoded(self, run_id: str, encoded: str, *, limit: int | None = None) -> Path:
        """Atomically write an already encoded snapshot within the size limit.

        ``limit`` defaults to the version 1-9 limit; version 10 passes its own.
        """
        limit = MAX_TRACE_BYTES if limit is None else limit
        if len(encoded.encode("utf-8")) > limit:
            raise ValueError(limit_message(limit))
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


class RunInUseError(RuntimeError):
    """Another session or process is driving this run right now."""


class StaleRunError(RuntimeError):
    """The saved copy of this run holds evidence that this copy does not."""


_RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _lock_descriptor(descriptor: int) -> None:
    if sys.platform == "win32":  # pragma: no cover
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_descriptor(descriptor: int) -> None:
    if sys.platform == "win32":  # pragma: no cover
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(descriptor, fcntl.LOCK_UN)


@contextmanager
def run_lock(trace_dir: Path, run_id: str) -> Iterator[None]:
    """Hold an exclusive per-run lock while this caller may write the run's trace.

    The lock is an operating-system advisory lock on ``.<run_id>.lock`` in the
    trace directory. The operating system drops it when the holder closes the
    descriptor or its process dies, so a crash cannot leave a lock behind and the
    leftover file is simply reused. Two sessions in one server and two processes
    exclude each other alike. The call never waits: a held lock raises
    ``RunInUseError`` so the caller can report it instead of freezing a session.
    """
    if not _RUN_ID_PATTERN.fullmatch(run_id):
        raise ValueError("run identifier is not a safe file name")
    directory = Path(trace_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f".{run_id}.lock"
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            _lock_descriptor(descriptor)
        except OSError as error:
            raise RunInUseError(
                "Another session or process is running this run right now. "
                "Wait for it to finish, or close it, then try again."
            ) from error
        try:
            yield
        finally:
            _unlock_descriptor(descriptor)
    finally:
        os.close(descriptor)


def ensure_not_ahead_of_disk(trace_dir: Path, run_id: str, requests: Sequence[Any]) -> None:
    """Refuse to write a run whose saved copy holds requests this copy lacks.

    ``requests`` is the request list of the copy that is about to write (an
    in-memory controller or a loaded file). The saved trace may be absent or an
    earlier prefix of it. If it holds anything else, a later write would replace
    recorded paid requests, so this raises ``StaleRunError`` and writes nothing.
    """
    path = Path(trace_dir) / f"{run_id}.json"
    try:
        saved = json.loads(read_trace_bytes(path).decode("utf-8"))
    except FileNotFoundError:
        return
    except (ValueError, OSError):
        raise StaleRunError(
            "The saved copy of this run cannot be read, so it will not be overwritten. "
            "Download this run's JSON, then repair or remove the saved file."
        ) from None
    saved_requests = saved.get("requests") if isinstance(saved, dict) else None
    if not isinstance(saved_requests, list):
        raise StaleRunError(
            "The saved copy of this run has no readable request record, so it will not be "
            "overwritten. Download this run's JSON, then repair or remove the saved file."
        )
    try:
        same_prefix = encode_trace(list(requests)[: len(saved_requests)]) == encode_trace(
            saved_requests
        )
    except ValueError:
        same_prefix = False
    if len(saved_requests) > len(requests) or not same_prefix:
        raise StaleRunError(
            f"The saved copy of this run differs from this one: {len(saved_requests)} "
            f"requests are saved, and this copy holds {len(requests)}. Writing would replace "
            "recorded requests, so nothing was changed. Continue from the newer saved copy "
            "(in the dashboard, open it from Recordings)."
        )
