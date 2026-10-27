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
from typing import Any, Iterator, cast


class BudgetError(RuntimeError):
    """Base error for invalid or unavailable budget state."""


class BudgetExceededError(BudgetError):
    """Raised when a new reservation would exceed a retained numeric ceiling."""


class BudgetStateError(BudgetError):
    """Raised when a persisted ledger cannot be trusted."""


def _finite_number(value: Any, *, name: str, allow_zero: bool = True) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BudgetStateError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number) or (not allow_zero and number <= 0) or (allow_zero and number < 0):
        raise BudgetStateError(f"{name} must be finite and non-negative")
    return number


def _budget_totals(state: dict[str, Any]) -> tuple[float, float, float, float | None]:
    """Compute usage estimates and retained reservations from validated state."""
    spent = sum(
        entry.get("cost", 0.0) for entry in state["entries"] if entry["status"] == "reconciled"
    )
    reserved = sum(entry["estimate"] for entry in state["entries"] if entry["status"] == "pending")
    total = spent + reserved
    limit = state.get("ceiling")
    remaining = None if limit is None else max(0.0, limit - total)
    return spent, reserved, total, remaining


class BudgetLedger:
    """An atomic JSON ledger whose reservations survive episode resets.

    A pending reservation is intentionally kept when its provider call has no
    usage information.  This makes the ledger conservative: retrying creates a
    second reservation rather than silently returning the unknown amount.
    """

    _VERSION = 2
    _LEGACY_VERSION = 1

    def __init__(
        self,
        path: Path | str | None = None,
        ceiling: float | None = None,
        *,
        zero_cost: bool = False,
    ) -> None:
        """Open or create a ledger.

        ``zero_cost`` selects a separate ledger for a provider without a
        per-token price (the self-hosted model). Its file records the
        ``zero_cost`` policy, every entry is exactly zero, and it is never the
        shared paid ledger: each kind refuses to open the other's file, so the
        paid ledger keeps the format older checkouts read.
        """
        self.path = Path(path) if path is not None else None
        self._lock = threading.RLock()
        if type(zero_cost) is not bool:
            raise BudgetStateError("zero_cost must be a boolean")
        if zero_cost and ceiling is not None:
            raise BudgetStateError("a zero-cost ledger has no ceiling")
        self._zero_cost = zero_cost
        self._requested_ceiling = (
            None if ceiling is None else self._validate_ceiling(ceiling)
        )
        with self._file_lock(reload=False):
            if self.path is not None and self.path.exists():
                self._state = self._read_state(self._requested_ceiling)
            else:
                if zero_cost:
                    self._state = {
                        "version": self._VERSION,
                        "policy": {"kind": "zero_cost", "limit": None},
                        "ceiling": None,
                        "entries": [],
                    }
                elif self._requested_ceiling is None:
                    self._state = {
                        "version": self._VERSION,
                        "policy": {"kind": "uncapped", "limit": None},
                        "ceiling": None,
                        "entries": [],
                    }
                else:
                    self._state = {
                        "version": self._LEGACY_VERSION,
                        "policy": {
                            "kind": "legacy_ceiling",
                            "limit": self._requested_ceiling,
                        },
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

    def _read_state(self, requested_ceiling: float | None) -> dict[str, Any]:
        assert self.path is not None
        return self._read_existing_state(self.path, requested_ceiling, zero_cost=self._zero_cost)

    @classmethod
    def _read_existing_state(
        cls, path: Path, requested_ceiling: float | None, *, zero_cost: bool = False
    ) -> dict[str, Any]:
        try:
            raw = path.read_text(encoding="utf-8")
            decoded = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BudgetStateError("budget ledger is unreadable") from exc
        if not isinstance(decoded, dict):
            raise BudgetStateError("budget ledger must contain an object")
        version = decoded.get("version", cls._LEGACY_VERSION)
        persisted_ceiling: float | None
        if version == cls._LEGACY_VERSION:
            persisted_ceiling = cls._validate_ceiling(decoded.get("ceiling"))
            policy = {"kind": "legacy_ceiling", "limit": persisted_ceiling}
        elif version == cls._VERSION:
            policy = cls._validate_policy(decoded.get("policy"))
            persisted_ceiling = cast(float | None, policy["limit"])
            if persisted_ceiling is not None:
                persisted_ceiling = cls._validate_ceiling(persisted_ceiling)
        else:
            raise BudgetStateError("unsupported budget ledger version")
        if (policy["kind"] == "zero_cost") != zero_cost:
            raise BudgetStateError(
                "zero-cost ledger kind does not match the requested ledger"
            )
        # A finite constructor argument remains an explicit fixture/legacy
        # compatibility mode.  The uncapped default accepts either a new
        # ledger or a legacy ledger for read-only inspection and migration.
        if requested_ceiling is not None:
            if persisted_ceiling is None or not math.isclose(
                persisted_ceiling, requested_ceiling, rel_tol=0, abs_tol=1e-12
            ):
                raise BudgetStateError("ledger ceiling does not match requested ceiling")
        entries = decoded.get("entries")
        if not isinstance(entries, list):
            raise BudgetStateError("budget ledger entries must be a list")
        normalized: list[dict[str, Any]] = []
        ids: set[str] = set()
        for entry in entries:
            normalized.append(cls._validate_entry(entry, ids, zero_cost=zero_cost))
        state = {
            "version": version,
            "ceiling": persisted_ceiling,
            "entries": normalized,
            "policy": policy,
        }
        if version == cls._VERSION:
            previous = decoded.get("previous_policy")
            if previous is None:
                # Accept the short-lived development representation while
                # keeping the public active policy normalized.
                previous = decoded.get("policy", {}).get("previous")
            if previous is not None:
                state["previous_policy"] = cls._validate_policy(previous)
                if state["previous_policy"]["kind"] != "legacy_ceiling":
                    raise BudgetStateError("previous budget policy must be legacy")
        return state

    @staticmethod
    def _validate_policy(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise BudgetStateError("budget policy must be an object")
        kind = value.get("kind")
        limit = value.get("limit")
        if kind in {"uncapped", "zero_cost"}:
            if limit is not None:
                raise BudgetStateError(f"{kind} budget policy limit must be null")
            return {"kind": kind, "limit": None}
        if kind == "legacy_ceiling":
            return {"kind": kind, "limit": BudgetLedger._validate_ceiling(limit)}
        raise BudgetStateError("budget policy kind is invalid")

    @classmethod
    def peek(
        cls, path: Path | str, ceiling: float | None = None, *, zero_cost: bool = False
    ) -> dict[str, Any] | None:
        """Read one coherent atomic-file snapshot without creating a ledger/lock.

        This is display-only capacity. Reservation still uses the locked writer
        boundary, so concurrent changes cannot bypass the ceiling.
        """
        target = Path(path)
        if not target.exists():
            return None
        requested = None if ceiling is None else cls._validate_ceiling(ceiling)
        state = cls._read_existing_state(target, requested, zero_cost=zero_cost)
        spent, reserved, total, remaining = _budget_totals(state)
        return {
            "ceiling": state["ceiling"],
            "policy": deepcopy(state["policy"]),
            "limit": state["ceiling"],
            "spent_estimate": spent,
            "reserved": reserved,
            "total_committed": total,
            "remaining": remaining,
            "entries": [dict(entry) for entry in state["entries"]],
        }

    @staticmethod
    def _validate_entry(entry: Any, ids: set[str], *, zero_cost: bool = False) -> dict[str, Any]:
        if not isinstance(entry, dict):
            raise BudgetStateError("budget entry must be an object")
        reservation_id = entry.get("reservation_id")
        if not isinstance(reservation_id, str) or not reservation_id or reservation_id in ids:
            raise BudgetStateError("budget entry has an invalid or duplicate id")
        ids.add(reservation_id)
        estimate = _finite_number(
            entry.get("estimate"), name="reservation estimate", allow_zero=zero_cost
        )
        if zero_cost and estimate != 0:
            raise BudgetStateError("zero-cost ledger estimate must be zero")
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
            if zero_cost and cost != 0:
                raise BudgetStateError("zero-cost ledger cost must be zero")
            normalized["cost"] = cost
        return normalized

    def _atomic_write(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self._state["version"],
            "ceiling": self._state["ceiling"],
            "entries": self._state["entries"],
        }
        if self._state["version"] == self._VERSION:
            payload["policy"] = self._state["policy"]
            if self._state.get("previous_policy") is not None:
                payload["previous_policy"] = self._state["previous_policy"]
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

    def snapshot(self) -> dict[str, Any]:
        with self._file_lock():
            return self._snapshot_unlocked()

    def _snapshot_unlocked(self) -> dict[str, Any]:
        spent, reserved, total, remaining = _budget_totals(self._state)
        return {
            "ceiling": self._state["ceiling"],
            "policy": deepcopy(self._state["policy"]),
            "previous_policy": deepcopy(self._state.get("previous_policy")),
            "limit": self._state["ceiling"],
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
        # A self-hosted model costs nothing, but each of its dispatches still
        # gets its own entry, in its own zero-cost ledger.
        if self._zero_cost:
            if amount_float != 0:
                raise BudgetExceededError("a zero-cost ledger reservation must be zero")
        elif not math.isfinite(amount_float) or amount_float <= 0:
            raise BudgetExceededError("reservation must be finite and positive")
        metadata = {} if metadata is None else dict(metadata)
        try:
            json.dumps(metadata)
        except (TypeError, ValueError) as exc:
            raise BudgetError("reservation metadata must be JSON serializable") from exc
        with self._file_lock():
            _, _, _, remaining = _budget_totals(self._state)
            if remaining is not None and amount_float > remaining + 1e-12:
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
            if self._zero_cost and cost != 0:
                raise BudgetError("a zero-cost ledger cost must be zero")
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
            remaining = _budget_totals(self._state)[3]
            return remaining is None or value <= remaining + 1e-12

    def adopt_uncapped_policy(self, *, expected_ceiling: float | None = None) -> dict[str, Any]:
        """Atomically migrate a legacy numeric policy to the uncapped policy.

        The caller supplies the policy it observed when it prepared the writer
        action.  A second writer that already changed the ledger is rejected,
        rather than silently treating an old observation as current.
        """
        expected = None if expected_ceiling is None else self._validate_ceiling(expected_ceiling)
        with self._file_lock():
            current = self._state["policy"]
            if current["kind"] != "legacy_ceiling":
                raise BudgetStateError("stale uncapped-policy migration: ledger is already uncapped")
            if expected is not None and not math.isclose(
                current["limit"], expected, rel_tol=0, abs_tol=1e-12
            ):
                raise BudgetStateError("stale uncapped-policy migration")
            return self._migrate_to_uncapped_unlocked(current)

    def _migrate_to_uncapped_unlocked(self, current: dict[str, Any]) -> dict[str, Any]:
        """Persist the uncapped policy; the caller holds the file lock."""
        old_state = deepcopy(self._state)
        self._state["version"] = self._VERSION
        self._state["policy"] = {
            "kind": "uncapped",
            "limit": None,
        }
        self._state["previous_policy"] = deepcopy(current)
        self._state["ceiling"] = None
        try:
            self._atomic_write()
        except Exception:
            self._state = old_state
            raise
        return self._snapshot_unlocked()

    def ensure_uncapped_policy(self) -> dict[str, Any]:
        """Adopt the current legacy policy when needed for an explicit app action.

        The check and migration share one lock acquisition, which reloads the
        persisted state first.  A concurrent process that migrated the ledger
        earlier therefore makes this call a no-op rather than a stale write.
        """
        with self._file_lock():
            current = self._state["policy"]
            if current["kind"] in {"uncapped", "zero_cost"}:
                return self._snapshot_unlocked()
            return self._migrate_to_uncapped_unlocked(current)


# Keep this noncreating read boundary independent of the paid writer constructor.
read_existing_budget = BudgetLedger.peek


def open_application_ledger(path: Path | str) -> BudgetLedger:
    """Open the shared ledger for an explicit paid application action.

    New ledgers are already uncapped.  A legacy numeric policy is migrated at
    this writer boundary, while read-only callers continue using ``peek``.
    """
    ledger = BudgetLedger(path)
    ledger.ensure_uncapped_policy()
    return ledger


# The self-hosted model's zero-cost entries live beside the paid ledger, never in it.
ZERO_COST_LEDGER_NAME = "self-hosted-ledger.json"


def open_zero_cost_ledger(path: Path | str) -> BudgetLedger:
    """Open the separate per-dispatch ledger for a provider without a price."""
    return BudgetLedger(path, zero_cost=True)
