"""Durable, fail-closed accounting for paid model requests."""

from __future__ import annotations

import fcntl
import json
import math
import os
import tempfile
import threading
import uuid
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterator


class BudgetError(RuntimeError):
    """Base error for invalid or unavailable budget state."""


class BudgetExceededError(BudgetError):
    """Raised when a new reservation would exceed the configured ceiling."""


class BudgetStateError(BudgetError):
    """Raised when a persisted ledger cannot be trusted."""


def _finite_number(value: Any, *, name: str, allow_zero: bool = True) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BudgetStateError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or (not allow_zero and number <= 0) or (allow_zero and number < 0):
        raise BudgetStateError(f"{name} must be finite and non-negative")
    return number


class BudgetLedger:
    """An atomic JSON ledger whose reservations survive episode resets.

    A pending reservation is intentionally kept when its provider call has no
    usage information.  This makes the ledger conservative: retrying creates a
    second reservation rather than silently returning the unknown amount.
    """

    _VERSION = 1

    def __init__(self, path: Path | str | None = None, ceiling: float = 5.0) -> None:
        self.path = Path(path) if path is not None else None
        self._lock = threading.RLock()
        self._requested_ceiling = self._validate_ceiling(ceiling)
        with self._file_lock(reload=False):
            if self.path is not None and self.path.exists():
                self._state = self._read_state(self._requested_ceiling)
            else:
                self._state = {
                    "version": self._VERSION,
                    "ceiling": self._requested_ceiling,
                    "entries": [],
                }
                self._atomic_write()

    @staticmethod
    def _validate_ceiling(value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BudgetStateError("ceiling must be a number")
        number = float(value)
        if not math.isfinite(number) or number <= 0:
            raise BudgetStateError("ceiling must be finite and positive")
        return number

    def _read_state(self, requested_ceiling: float) -> dict[str, Any]:
        assert self.path is not None
        try:
            raw = self.path.read_text(encoding="utf-8")
            decoded = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BudgetStateError("budget ledger is unreadable") from exc
        if not isinstance(decoded, dict):
            raise BudgetStateError("budget ledger must contain an object")
        version = decoded.get("version", self._VERSION)
        if version != self._VERSION:
            raise BudgetStateError("unsupported budget ledger version")
        persisted_ceiling = self._validate_ceiling(decoded.get("ceiling"))
        # A caller may not accidentally reconfigure an existing ledger.  The
        # constructor's default is also checked, so a custom ledger cannot be
        # opened with a different ceiling and silently changed.
        if not math.isclose(persisted_ceiling, requested_ceiling, rel_tol=0, abs_tol=1e-12):
            raise BudgetStateError("ledger ceiling does not match requested ceiling")
        entries = decoded.get("entries")
        if not isinstance(entries, list):
            raise BudgetStateError("budget ledger entries must be a list")
        normalized: list[dict[str, Any]] = []
        ids: set[str] = set()
        for entry in entries:
            normalized.append(self._validate_entry(entry, ids))
        return {"version": self._VERSION, "ceiling": persisted_ceiling, "entries": normalized}

    @staticmethod
    def _validate_entry(entry: Any, ids: set[str]) -> dict[str, Any]:
        if not isinstance(entry, dict):
            raise BudgetStateError("budget entry must be an object")
        reservation_id = entry.get("reservation_id")
        if not isinstance(reservation_id, str) or not reservation_id or reservation_id in ids:
            raise BudgetStateError("budget entry has an invalid or duplicate id")
        ids.add(reservation_id)
        estimate = _finite_number(
            entry.get("estimate"), name="reservation estimate", allow_zero=False
        )
        status = entry.get("status")
        if status not in {"pending", "reconciled"}:
            raise BudgetStateError("budget entry has an invalid status")
        metadata = entry.get("metadata", {})
        if not isinstance(metadata, dict):
            raise BudgetStateError("budget entry metadata must be an object")
        normalized: dict[str, Any] = {
            "reservation_id": reservation_id,
            "estimate": estimate,
            "status": status,
            "metadata": metadata,
        }
        if status == "reconciled":
            cost = _finite_number(entry.get("cost"), name="reconciled cost")
            normalized["cost"] = cost
        return normalized

    def _atomic_write(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self._VERSION,
            "ceiling": self._state["ceiling"],
            "entries": self._state["entries"],
        }
        fd, temporary = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(
                    payload, handle, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                )
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temporary, 0o600)
            os.replace(temporary, self.path)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    @contextmanager
    def _file_lock(self, *, reload: bool = True) -> Iterator[None]:
        """Serialize processes and refresh state before each public operation."""
        with self._lock:
            if self.path is None:
                yield
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = self.path.with_name(f"{self.path.name}.lock")
            with lock_path.open("a+", encoding="utf-8") as lock_file:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    if reload:
                        if not self.path.exists():
                            raise BudgetStateError("budget ledger is missing")
                        self._state = self._read_state(self._requested_ceiling)
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def _totals(self) -> tuple[float, float, float, float]:
        spent = sum(
            entry.get("cost", 0.0)
            for entry in self._state["entries"]
            if entry["status"] == "reconciled"
        )
        reserved = sum(
            entry["estimate"] for entry in self._state["entries"] if entry["status"] == "pending"
        )
        total = spent + reserved
        remaining = max(0.0, self._state["ceiling"] - total)
        return spent, reserved, total, remaining

    def snapshot(self) -> dict[str, Any]:
        with self._file_lock():
            spent, reserved, total, remaining = self._totals()
            return {
                "ceiling": self._state["ceiling"],
                "spent_estimate": spent,
                "reserved": reserved,
                "total_committed": total,
                "remaining": remaining,
                "entries": [dict(entry) for entry in self._state["entries"]],
            }

    def reserve(self, amount: float, metadata: dict[str, Any] | None = None) -> str:
        if isinstance(amount, bool) or not isinstance(amount, (int, float)):
            raise BudgetExceededError("reservation must be a number")
        amount_float = float(amount)
        if not math.isfinite(amount_float) or amount_float <= 0:
            raise BudgetExceededError("reservation must be finite and positive")
        metadata = {} if metadata is None else dict(metadata)
        try:
            json.dumps(metadata)
        except (TypeError, ValueError) as exc:
            raise BudgetError("reservation metadata must be JSON serializable") from exc
        with self._file_lock():
            _, _, _, remaining = self._totals()
            if amount_float > remaining + 1e-12:
                raise BudgetExceededError("budget ceiling would be exceeded")
            old_entries = deepcopy(self._state["entries"])
            reservation_id = uuid.uuid4().hex
            self._state["entries"].append(
                {
                    "reservation_id": reservation_id,
                    "estimate": amount_float,
                    "status": "pending",
                    "metadata": metadata,
                }
            )
            try:
                self._atomic_write()
            except Exception:
                self._state["entries"] = old_entries
                raise
            return reservation_id

    def reconcile(self, reservation_id: str, cost: float | None) -> None:
        if not isinstance(reservation_id, str) or not reservation_id:
            raise BudgetError("reservation id is required")
        if cost is not None:
            if isinstance(cost, bool) or not isinstance(cost, (int, float)):
                raise BudgetError("reconciled cost must be a number")
            cost = float(cost)
            if not math.isfinite(cost) or cost < 0:
                raise BudgetError("reconciled cost must be finite and non-negative")
        with self._file_lock():
            entry = next(
                (
                    item
                    for item in self._state["entries"]
                    if item["reservation_id"] == reservation_id
                ),
                None,
            )
            if entry is None:
                raise BudgetError("unknown reservation id")
            if entry["status"] == "reconciled" or cost is None:
                return
            old_entry = dict(entry)
            entry["status"] = "reconciled"
            entry["cost"] = cost
            try:
                self._atomic_write()
            except Exception:
                entry.clear()
                entry.update(old_entry)
                raise

    def can_reserve(self, amount: float) -> bool:
        try:
            value = float(amount)
        except (TypeError, ValueError):
            return False
        if not math.isfinite(value) or value <= 0:
            return False
        with self._file_lock():
            return value <= self._totals()[3] + 1e-12
