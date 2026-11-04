"""Raw-file snapshots: each downloaded file gets a ``<file>.source.json`` sidecar.

The sidecar records the source URL, the publisher page that documents it, the UTC
retrieval time, the size and the SHA-256 of the saved bytes. The data file is written
first and the sidecar last, both atomically, so a file without a sidecar is an
interrupted download. Existing snapshots are never fetched again.

A sidecar without a size fails verification unless the caller names its sha256 as a
known exception (the November 1 Pink Sheet's sidecar, written outside this module).
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Collection
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

USER_AGENT = "sovereign-agents-tradeflows/0.1 (academic research)"
SIDECAR_SUFFIX = ".source.json"

Fetcher = Callable[[str], bytes]
Validator = Callable[[bytes], None]


class SnapshotError(Exception):
    """A snapshot is missing, incomplete or does not match its recorded hash."""


@dataclass(frozen=True)
class SnapshotRecord:
    file: str
    source_url: str
    page: str
    retrieved: str
    sha256: str
    bytes: int | None = None  # None only in sidecars written outside this module


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sidecar_path(target: Path) -> Path:
    return target.with_name(target.name + SIDECAR_SUFFIX)


def fetch_bytes(url: str, retries: int = 3) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data: bytes = response.read()
                return data
        except urllib.error.HTTPError as error:
            if error.code < 500 and error.code != 429 or attempt == retries:
                raise
        except urllib.error.URLError:
            if attempt == retries:
                raise
        time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def _write_atomic(target: Path, data: bytes) -> None:
    partial = target.with_name(target.name + ".part")
    partial.write_bytes(data)
    partial.replace(target)


def snapshot(
    url: str,
    target: Path,
    page: str,
    *,
    fetch: Fetcher = fetch_bytes,
    validate: Validator | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    unsized: Collection[str] = frozenset(),
) -> tuple[SnapshotRecord, bool]:
    """Save ``url`` to ``target`` with its sidecar; returns (record, fetched_now)."""
    if target.exists() and sidecar_path(target).exists():
        return read_record(target, unsized), False
    data = fetch(url)
    if validate is not None:
        validate(data)  # raises before anything is written
    target.parent.mkdir(parents=True, exist_ok=True)
    _write_atomic(target, data)
    record = SnapshotRecord(
        file=target.name,
        source_url=url,
        page=page,
        retrieved=now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        sha256=sha256_hex(data),
        bytes=len(data),
    )
    _write_atomic(sidecar_path(target), (json.dumps(asdict(record), indent=2) + "\n").encode())
    return record, True


def read_record(target: Path, unsized: Collection[str] = frozenset()) -> SnapshotRecord:
    """The sidecar's record; one without a size only if ``unsized`` names its sha256."""
    try:
        fields = json.loads(sidecar_path(target).read_text(encoding="utf-8"))
        record = SnapshotRecord(**fields)
    except (OSError, ValueError, TypeError) as error:
        raise SnapshotError(f"unreadable sidecar for {target}: {error}") from error
    if record.bytes is None and record.sha256 not in unsized:
        raise SnapshotError(f"the sidecar for {target} records no size")
    return record


def read_verified(
    target: Path, unsized: Collection[str] = frozenset()
) -> tuple[SnapshotRecord, bytes]:
    """The record and the bytes, after checking that the file matches its hash and size.

    ``unsized`` lists the sha256 values whose sidecars are known to lack a size; any
    other sidecar without one is refused.
    """
    if not target.exists():
        raise SnapshotError(f"missing snapshot file {target}")
    record = read_record(target, unsized)
    data = target.read_bytes()
    if sha256_hex(data) != record.sha256:
        raise SnapshotError(f"{target} does not match its recorded sha256")
    if record.bytes is not None and record.bytes != len(data):
        raise SnapshotError(f"{target} does not match its recorded size")
    return record, data


def verify(target: Path, unsized: Collection[str] = frozenset()) -> SnapshotRecord:
    """Return the record after checking that the file still matches its hash and size."""
    return read_verified(target, unsized)[0]


def data_files(folder: Path) -> list[str]:
    """Relative paths of the data files under ``folder``, without hashing them.

    An interrupted download (``.part``) or a file without a sidecar is an error.
    """
    paths = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if path.name.endswith(SIDECAR_SUFFIX) or path == folder / "manifest.json":
            continue
        if path.name.endswith(".part"):
            raise SnapshotError(f"interrupted download {path}")
        if not sidecar_path(path).exists():
            raise SnapshotError(f"{path} has no sidecar")
        paths.append(path.relative_to(folder).as_posix())
    return paths


def verify_folder(folder: Path) -> dict[str, SnapshotRecord]:
    """Verify every data file under ``folder``, keyed by relative path."""
    return {relative: verify(folder / relative) for relative in data_files(folder)}
