"""Researcher reporting workflow; preparation and saved viewing are API-free."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from .budget import BudgetError, BudgetLedger, read_existing_budget
from .config import EpisodeConfig
from .episode import EpisodeController
from .report_facts import build_facts
from .report_narration import researcher_packet, validate_narration
from .report_sections import (
    REPAIR_PREFLIGHT,
    assemble_narration,
    plan_sections,
    section_plan_version,
    validate_section_plan_version,
)
from .report_validation import reject_secret_fields, validate_legacy_facts
from .trace import TraceStore, encode_trace


class UnsupportedReportRules(ValueError):
    """The recording uses economic facts the writer cannot yet explain safely."""


class ReportController:
    """Prepare frozen evidence without changing a run or using the narrator.

    ``narrator`` and ``ledger`` are injected boundaries for explicit generation.
    Preparation and loading neither construct a provider nor access the ledger.
    Test recordings require an explicit test-only opt-in; the product uses live
    recordings exclusively.
    """

    def __init__(
        self,
        directory: Path,
        *,
        narrator: Any | None = None,
        ledger: BudgetLedger | None = None,
        allow_test_recordings: bool = False,
    ) -> None:
        self.directory = Path(directory)
        self.narrator = narrator
        self.ledger = ledger
        self.allow_test_recordings = allow_test_recordings

    def prepare(self, source: bytes | str, *, stopped: bool = False) -> dict[str, Any]:
        """Freeze evidence; ``stopped`` attests capture outside active stepping.

        Ready checkpoints cannot establish whether the source is still stepping,
        including between rounds of an active multi-round operation. A caller
        that owns the run must attest it has stopped. This report-only context
        never rewrites the recorded status.
        """
        raw, evidence = self._source_preview(source, stopped=stopped)
        preview: dict[str, Any] = {
            "report_schema_version": 1,
            "report_id": uuid.uuid4().hex,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "state": "prepared",
            **evidence,
        }
        self._freeze(preview["source"]["digest"], raw)
        TraceStore(self.directory / "versions").save(preview["report_id"], preview)
        return preview

    def _source_preview(
        self, source: bytes | str, *, stopped: bool
    ) -> tuple[bytes, dict[str, Any]]:
        if type(stopped) is not bool:
            raise ValueError("The stopped capture attestation must be a boolean.")
        raw = source.encode("utf-8") if isinstance(source, str) else source
        original, snapshot = self._validated_source(raw)
        digest = hashlib.sha256(raw).hexdigest()
        facts, references = build_facts(snapshot, original, digest)
        evidence: dict[str, Any] = {
            "source": self._source_identity(original, digest),
            "facts": facts,
            "references": references,
        }
        if stopped:
            evidence["source_stopped"] = True
        return raw, evidence

    def _validated_source(self, raw: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
        try:
            original = json.loads(raw)
            reject_secret_fields(original)
            if isinstance(original, dict) and original.get("schema_version") not in range(1, 9):
                raise UnsupportedReportRules("Reporting supports v1 and M1–M4 recordings only.")
            replay = EpisodeController.load_replay(raw.decode("utf-8"))
            if isinstance(replay.config, EpisodeConfig):
                validate_legacy_facts(original, replay.config)
            snapshot = replay.snapshot()
        except UnsupportedReportRules:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError(
                "Recording cannot be prepared: invalid or inconsistent recording."
            ) from exc
        if snapshot["source_mode"] != "live" and not self.allow_test_recordings:
            raise ValueError("Reporting accepts recorded real-model runs only.")
        return original, snapshot

    @staticmethod
    def _source_identity(original: dict[str, Any], digest: str) -> dict[str, Any]:
        return {
            "run_id": original["run_id"],
            "digest": digest,
            "schema_version": original["schema_version"],
            "rules_version": {
                1: "v1",
                2: "M1",
                3: "M2",
                4: "M3",
                5: "M4",
                6: "M4",
                7: "M4",
                8: "M4",
            }[original["schema_version"]],
            "status": original["status"],
            "complete": original["status"] == "complete",
            "mode": original["source_mode"],
        }

    def _freeze(self, digest: str, raw: bytes) -> None:
        source_path = self.directory / "sources" / f"{digest}.json"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".source-", dir=source_path.parent)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                # A complete fsynced file becomes visible in one operation;
                # concurrent preparations cannot replace existing evidence.
                os.link(temporary, source_path)
            except FileExistsError:
                if source_path.read_bytes() != raw:
                    raise ValueError("Frozen evidence does not match its digest.")
            directory_fd = os.open(source_path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            os.unlink(temporary)

    def load_preview(self, report_id: str) -> dict[str, Any]:
        """Reopen a saved preparation after verifying its frozen evidence."""
        if not re.fullmatch(r"[0-9a-f]{32}", report_id):
            raise ValueError("Invalid report identifier.")
        try:
            preview = json.loads(
                (self.directory / "versions" / f"{report_id}.json").read_text(encoding="utf-8")
            )
            reject_secret_fields(preview)
            digest = preview["source"]["digest"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ValueError("Saved report data is missing, altered or incompatible.") from exc
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid frozen evidence digest.")
        try:
            raw = (self.directory / "sources" / f"{digest}.json").read_bytes()
        except OSError as exc:
            raise ValueError("Frozen evidence is missing or unreadable.") from exc
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Frozen evidence does not match its digest.")
        original, snapshot = self._validated_source(raw)
        facts, references = build_facts(snapshot, original, digest)
        if (
            preview.get("report_schema_version") != 1
            or preview.get("report_id") != report_id
            or preview.get("source") != self._source_identity(original, digest)
            or preview.get("facts") != facts
            or preview.get("references") != references
            or ("source_stopped" in preview and type(preview["source_stopped"]) is not bool)
        ):
            raise ValueError("Saved facts or evidence identity do not match frozen evidence.")
        return dict(preview)

    def list_previews(self, run_id: str | None = None) -> list[dict[str, Any]]:
        """List retained versions; visible integrity failures are not skipped."""
        previews = [
            self.load_preview(path.stem)
            for path in sorted((self.directory / "versions").glob("*.json"))
        ]
        return [
            preview
            for preview in previews
            if run_id is None or preview["source"]["run_id"] == run_id
        ]

    def source_bytes(self, report_id: str) -> bytes:
        """Read the exact source, never the replay-normalized snapshot."""
        preview = self.load_preview(report_id)
        return (self.directory / "sources" / f"{preview['source']['digest']}.json").read_bytes()

    def resolve_reference(self, report_id: str, reference: str) -> dict[str, Any]:
        """Resolve a registered source or derived fact reference offline."""
        preview = self.load_preview(report_id)
        if reference not in preview["references"]:
            raise ValueError("Unknown report evidence reference.")
        entry = preview["references"][reference]
        value = (
            json.loads(self.source_bytes(report_id))
            if entry["kind"] == "source"
            else preview["facts"]
        )
        for part in entry["location"].split("/")[1:]:
            key = part.replace("~1", "/").replace("~0", "~")
            value = value[int(key)] if isinstance(value, list) else value[key]
        return {**entry, "value": value}

    def estimate(self, report_id: str) -> dict[str, Any]:
        """Preflight the complete packet and bounded repair before reservation."""
        return self._estimate_preview(self.load_preview(report_id))

    def estimate_source(self, source: bytes | str, *, stopped: bool = False) -> dict[str, Any]:
        """Validate and estimate current bytes without saving evidence or a version.

        The capture attestation has the same meaning as ``prepare``. This read-only
        preflight lets a caller show Generate before optional factual inspection;
        the explicit action must still freeze the exact source before inference.
        """
        _, preview = self._source_preview(source, stopped=stopped)
        return self._estimate_preview(preview)

    def _estimate_preview(self, preview: dict[str, Any]) -> dict[str, Any]:
        from .report_provider import (
            OpenAIReportNarrator,
            ReportRequest,
            ReportSettings,
        )

        stopped = preview.get("source_stopped") is True or preview["source"]["status"] == "error"
        if not preview["source"]["complete"] and not stopped:
            raise ValueError("Report generation requires a completed or stopped recording.")
        narrator = self.narrator or OpenAIReportNarrator(build_client=False)
        settings = getattr(narrator, "settings", ReportSettings())
        plan = plan_sections(preview, settings)
        initial = [
            narrator.estimate(ReportRequest(row["packet"], kind=row["kind"])) for row in plan
        ]
        repair = [
            narrator.estimate(ReportRequest(row["packet"], REPAIR_PREFLIGHT, row["kind"]))
            for row in plan
        ]
        return {
            "supported": True,
            "initial_estimate_usd": sum(initial),
            "maximum_estimate_usd": sum(initial) + max(repair),
            "required_output_tokens": max(row["required_output_tokens"] for row in plan),
            "max_output_tokens": settings.max_output_tokens,
            "section_count": len(plan),
            "sections": [
                {
                    "section_id": row["section_id"],
                    "kind": row["kind"],
                    "initial_estimate_usd": cost,
                    "repair_estimate_usd": repair_cost,
                    "required_output_tokens": row["required_output_tokens"],
                }
                for row, cost, repair_cost in zip(plan, initial, repair, strict=True)
            ],
        }

    @staticmethod
    def budget_capacity(path: Path | str, *, ceiling: float | None = None) -> dict[str, Any] | None:
        """Display shared capacity without constructing or changing a ledger."""
        return read_existing_budget(path, ceiling)

    @contextmanager
    def _exclusive_action(self, operation_id: str, paid_opt_in: bool) -> Iterator[None]:
        """Authorize one explicit action and release its lock on every exit."""
        if paid_opt_in is not True:
            raise ValueError("Explicit paid reporting opt-in is required.")
        if not isinstance(operation_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,128}", operation_id
        ):
            raise ValueError("A bounded reporting operation identifier is required.")
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / ".generation.lock").open("a+") as lock:
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("Reporting is busy; this action did not dispatch.") from exc
            try:
                yield
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def generate(
        self,
        report_id: str,
        operation_id: str,
        *,
        paid_opt_in: bool = False,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """One explicit paid invocation; duplicate identities never redispatch."""
        from .report_provider import ReportSettings

        with self._exclusive_action(operation_id, paid_opt_in):
            operation_key = hashlib.sha256(operation_id.encode()).hexdigest()
            operation_path = self.directory / "operations" / f"{operation_key}.json"
            if operation_path.exists():
                operation = json.loads(operation_path.read_text())
                if (
                    operation.get("action", "generate") != "generate"
                    or operation["preview_id"] != report_id
                ):
                    raise ValueError("Reporting operation belongs to a different source version.")
                retained = self.load_report(operation["report_id"])
                if retained["state"] == "generating":
                    # We acquired the exclusive generation lock, so no old
                    # dispatch can still own this operation in this process.
                    retained = self._recover_interrupted_locked(retained["report_id"])
                return retained
            estimates = self.estimate(report_id)
            if self.narrator is None:
                raise ValueError("A reporting narrator is required for generation.")
            if hasattr(self.narrator, "ensure_available"):
                self.narrator.ensure_available()
            if self.ledger is None:
                raise ValueError("A shared reporting spending ledger is required.")
            preview = self.load_preview(report_id)
            plan_version = section_plan_version(preview)
            plan = plan_sections(
                preview, getattr(self.narrator, "settings", ReportSettings()), plan_version=plan_version
            )
            version = deepcopy(preview)
            version.update(
                {
                    "report_id": uuid.uuid4().hex,
                    "preview_id": report_id,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "state": "generating",
                    "operation_id": operation_id,
                    "settings": deepcopy(self.narrator.metadata),
                    "estimates": estimates,
                    "attempts": [],
                    "section_settings": asdict(
                        getattr(self.narrator, "settings", ReportSettings())
                    ),
                    "sections": [
                        {**deepcopy(row), "state": "pending", "narration": None} for row in plan
                    ],
                    "generation": {
                        "plan_version": plan_version,
                        "invocation_id": operation_id,
                        "automatic_repair_used": False,
                        "active_section_id": None,
                        "invocations": [
                            {
                                "invocation_id": operation_id,
                                "action": "generate",
                                "created_at": datetime.now(timezone.utc).isoformat(),
                                "automatic_repair_used": False,
                            }
                        ],
                    },
                    "narration": None,
                    "error": None,
                }
            )
            store = TraceStore(self.directory / "versions")
            store.save(version["report_id"], version)
            TraceStore(self.directory / "operations").save(
                operation_key,
                {
                    "operation_id": operation_id,
                    "preview_id": report_id,
                    "report_id": version["report_id"],
                },
            )
            return self._run_sections_locked(version, store, on_progress)

    def retry(
        self,
        report_id: str,
        operation_id: str,
        *,
        paid_opt_in: bool = False,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Explicitly resume retained work with the original evidence and settings."""
        from .report_provider import ReportSettings

        with self._exclusive_action(operation_id, paid_opt_in):
            operation_key = hashlib.sha256(operation_id.encode()).hexdigest()
            operation_path = self.directory / "operations" / f"{operation_key}.json"
            if operation_path.exists():
                operation = json.loads(operation_path.read_text())
                if operation.get("action") != "retry" or operation["report_id"] != report_id:
                    raise ValueError("Reporting operation belongs to a different source version.")
                retained = self.load_report(report_id)
                if retained["state"] == "generating":
                    retained = self._recover_interrupted_locked(report_id)
                return retained
            version = self.load_report(report_id)
            if version["state"] == "generating":
                version = self._recover_interrupted_locked(report_id)
            if version["state"] not in {"error", "interrupted"}:
                raise ValueError("Only failed or interrupted reports can be retried.")
            if "sections" not in version:
                raise ValueError("This report has no compatible saved recovery plan.")
            if self.narrator is None or self.ledger is None:
                raise ValueError("A reporting narrator and shared spending ledger are required.")
            if (
                self.narrator.metadata != version["settings"]
                or asdict(getattr(self.narrator, "settings", ReportSettings()))
                != version["section_settings"]
            ):
                raise ValueError(
                    "Retry requires the saved reporting settings; generate a new version."
                )
            if hasattr(self.narrator, "ensure_available"):
                self.narrator.ensure_available()
            self._restore_reservation_identities(version)
            generation = version["generation"]
            if "invocations" not in generation:
                # Existing sectioned versions keep their original boundary.
                generation["invocations"] = [
                    {
                        "invocation_id": generation["invocation_id"],
                        "action": "generate",
                        "created_at": version["created_at"],
                        "automatic_repair_used": generation["automatic_repair_used"],
                    }
                ]
            generation["invocations"].append(
                {
                    "invocation_id": operation_id,
                    "action": "retry",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "automatic_repair_used": False,
                }
            )
            version.update({"state": "generating", "error": None})
            generation.update(
                {
                    "invocation_id": operation_id,
                    "automatic_repair_used": False,
                    "active_section_id": None,
                }
            )
            store = TraceStore(self.directory / "versions")
            # Consume identity before publishing the new invocation. A crash
            # between these writes cannot create the same boundary twice.
            TraceStore(self.directory / "operations").save(
                operation_key,
                {
                    "action": "retry",
                    "operation_id": operation_id,
                    "preview_id": version["preview_id"],
                    "report_id": report_id,
                },
            )
            store.save(report_id, version)
            return self._run_sections_locked(version, store, on_progress)

    def _restore_reservation_identities(self, version: dict[str, Any]) -> None:
        """Join a reservation saved just before a failed version checkpoint.

        Request identity is durable before reserve. The ledger is authoritative
        for spending; recovery only restores audit linkage and never refunds it.
        """
        assert self.ledger is not None
        entries = self.ledger.snapshot()["entries"]
        for attempt in version["attempts"]:
            matches = [
                entry
                for entry in entries
                if entry["metadata"].get("purpose") == "reporting"
                and entry["metadata"].get("report_id") == version["report_id"]
                and entry["metadata"].get("request_id") == attempt["request_id"]
                and entry["metadata"].get("operation_id") == attempt["operation_id"]
            ]
            if len(matches) > 1 or (
                attempt["reservation_id"] is not None
                and (not matches or matches[0]["reservation_id"] != attempt["reservation_id"])
            ):
                raise ValueError("Retry requires the original shared spending ledger.")
            if matches and attempt["reservation_id"] is None:
                entry = matches[0]
                attempt.update(
                    {
                        "reservation_id": entry["reservation_id"],
                        "state": "interrupted",
                        "error": "Reservation retained; prior dispatch or result is unconfirmed.",
                        "cost_estimate_usd": entry.get("cost"),
                    }
                )

    def _run_sections_locked(
        self,
        version: dict[str, Any],
        store: TraceStore,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Dispatch unfinished sections under the caller's exclusive generation lock."""
        from .report_provider import ReportFailure, ReportRequest

        assert self.narrator is not None and self.ledger is not None
        source = json.loads(self.source_bytes(version["report_id"]))
        generation = version["generation"]
        operation_id = generation["invocation_id"]
        if on_progress:
            on_progress(self._progress_snapshot(version))
        for section in version["sections"]:
            if section["state"] == "accepted":
                continue
            generation["active_section_id"] = section["section_id"]
            repair_hint = None
            while True:
                request = ReportRequest(deepcopy(section["packet"]), repair_hint, section["kind"])
                # Even a later/manual invocation preflights the actual request,
                # schema, instructions and largest allowed hint before reserving.
                self.narrator.estimate(
                    ReportRequest(request.packet, REPAIR_PREFLIGHT, request.kind)
                )
                request_id = uuid.uuid4().hex
                attempt = {
                    "request_id": request_id,
                    "operation_id": operation_id,
                    "section_id": section["section_id"],
                    "kind": section["kind"],
                    "repair": repair_hint is not None,
                    "state": "planned",
                    "reservation_id": None,
                    "estimate_usd": self.narrator.estimate(request),
                    "usage": None,
                    "cost_estimate_usd": None,
                    "output": None,
                    "error": None,
                }
                version["attempts"].append(attempt)
                store.save(version["report_id"], version)
                try:
                    reservation = self.ledger.reserve(
                        attempt["estimate_usd"],
                        {
                            "purpose": "reporting",
                            "report_id": version["report_id"],
                            "operation_id": operation_id,
                            "request_id": request_id,
                            "section_id": section["section_id"],
                            "repair": attempt["repair"],
                        },
                    )
                    attempt.update({"reservation_id": reservation, "state": "dispatched"})
                    store.save(version["report_id"], version)
                    try:
                        result = self.narrator.narrate(request)
                    except ReportFailure as failure:
                        cost = self.narrator.usage_cost(failure.usage) if failure.usage else None
                        self.ledger.reconcile(reservation, cost)
                        attempt.update(
                            {
                                "usage": asdict(failure.usage) if failure.usage else None,
                                "cost_estimate_usd": cost,
                                "model": failure.model,
                            }
                        )
                        raise
                    except Exception as failure:
                        raise ReportFailure(
                            "Reporting transport failed; usage remains unconfirmed."
                        ) from failure
                    cost = self.narrator.usage_cost(result.usage) if result.usage else None
                    self.ledger.reconcile(reservation, cost)
                    attempt.update(
                        {
                            "usage": asdict(result.usage) if result.usage else None,
                            "cost_estimate_usd": cost,
                            "model": result.model,
                        }
                    )
                    try:
                        reject_secret_fields(result.data)
                        json.dumps(result.data, allow_nan=False)
                        attempt["output"] = deepcopy(result.data)
                        # The external narrator receives a copy. Validate against
                        # our frozen plan even if that boundary mutates its copy.
                        validate_narration(result.data, section["packet"], source, section["kind"])
                    except (ValueError, TypeError) as failure:
                        raise ReportFailure(str(failure), repairable=True) from failure
                    attempt["state"] = "accepted"
                    section.update({"state": "accepted", "narration": deepcopy(result.data)})
                    # Checkpoint each accepted effect before the following request.
                    store.save(version["report_id"], version)
                    if on_progress:
                        on_progress(self._progress_snapshot(version))
                    break
                except (ReportFailure, BudgetError) as failure:
                    repairable = isinstance(failure, ReportFailure) and failure.repairable
                    attempt.update(
                        {
                            "state": "invalid_output" if repairable else "error",
                            "error": str(failure)[:160],
                        }
                    )
                    if repairable and not generation["automatic_repair_used"]:
                        generation["automatic_repair_used"] = True
                        if "invocations" in generation:
                            generation["invocations"][-1]["automatic_repair_used"] = True
                        repair_hint = {"errors": [str(failure)[:160]]}
                        store.save(version["report_id"], version)
                        continue
                    section["state"] = "error"
                    version.update(
                        {
                            "state": "error",
                            "error": "Report output validation failed after one repair."
                            if repairable
                            else str(failure)[:160],
                        }
                    )
                    store.save(version["report_id"], version)
                    if on_progress:
                        on_progress(self._progress_snapshot(version))
                    return version
        narration = assemble_narration(version["sections"], researcher_packet(version))
        validate_narration(narration, researcher_packet(version), source)
        generation["active_section_id"] = None
        version.update({"state": "complete", "narration": narration, "error": None})
        self._publish_complete(version)
        if on_progress:
            on_progress(self._progress_snapshot(version))
        return version

    def progress(self, report_id: str) -> dict[str, Any]:
        """Read durable reporting progress offline, without replacement dispatch."""
        version = self.load_report(report_id)
        return self._progress_snapshot(version)

    @staticmethod
    def _progress_snapshot(version: dict[str, Any]) -> dict[str, Any]:
        sections = version.get("sections", [])
        return {
            "report_id": version["report_id"],
            "state": version["state"],
            "total_sections": len(sections),
            "accepted_sections": sum(row["state"] == "accepted" for row in sections),
            "active_section_id": version.get("generation", {}).get("active_section_id"),
            "automatic_repair_used": version.get("generation", {}).get(
                "automatic_repair_used", False
            ),
            "unfinished_sections": [
                row["section_id"] for row in sections if row["state"] != "accepted"
            ],
            "error": version["error"],
        }

    def load_report(self, report_id: str) -> dict[str, Any]:
        """Load a generated version offline, verifying its frozen factual evidence."""
        version = self.load_preview(report_id)
        if "preview_id" not in version:
            raise ValueError("This version is a factual preview, not a generated report.")
        if version["state"] not in {"complete", "error", "generating", "interrupted"}:
            raise ValueError("Invalid reporting generation state.")
        if "sections" in version:
            generation = version["generation"]
            if not isinstance(generation, dict):
                raise ValueError("Invalid saved report section plan version.")
            validate_section_plan_version(generation.get("plan_version"))
            repairs = [
                attempt
                for attempt in version["attempts"]
                if attempt["operation_id"] == generation["invocation_id"] and attempt["repair"]
            ]
            if (
                type(generation.get("automatic_repair_used")) is not bool
                or len(repairs) > 1
                or (repairs and not generation["automatic_repair_used"])
            ):
                raise ValueError("Invalid saved automatic repair boundary.")
            if "invocations" in generation:
                invocations = generation["invocations"]
                identities: set[str] = set()
                if not isinstance(invocations, list) or not invocations:
                    raise ValueError("Invalid saved invocation history.")
                for index, invocation in enumerate(invocations):
                    if not isinstance(invocation, dict):
                        raise ValueError("Invalid saved invocation history.")
                    identity = invocation.get("invocation_id")
                    if (
                        not isinstance(identity, str)
                        or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", identity)
                        or identity in identities
                        or invocation.get("action") != ("generate" if index == 0 else "retry")
                        or type(invocation.get("automatic_repair_used")) is not bool
                    ):
                        raise ValueError("Invalid saved invocation history.")
                    identities.add(identity)
                    prior_repairs = [
                        attempt
                        for attempt in version["attempts"]
                        if attempt["operation_id"] == identity and attempt["repair"]
                    ]
                    if len(prior_repairs) > 1 or (
                        prior_repairs and not invocation["automatic_repair_used"]
                    ):
                        raise ValueError("Invalid saved automatic repair boundary.")
                if (
                    invocations[0]["invocation_id"] != version["operation_id"]
                    or invocations[-1]["invocation_id"] != generation["invocation_id"]
                    or invocations[-1]["automatic_repair_used"]
                    != generation["automatic_repair_used"]
                    or any(
                        attempt["operation_id"] not in identities for attempt in version["attempts"]
                    )
                ):
                    raise ValueError("Invalid saved invocation history.")
            source = json.loads(self.source_bytes(report_id))
            self._validate_saved_plan(version, source)
        if version["state"] == "complete":
            validate_narration(
                version["narration"],
                researcher_packet(version),
                json.loads(self.source_bytes(report_id)),
            )
            self._verify_complete_seal(report_id)
            if (
                "sections" in version
                and assemble_narration(version["sections"], researcher_packet(version))
                != version["narration"]
            ):
                raise ValueError("Saved assembled narration does not match its accepted sections.")
        elif version["narration"] is not None:
            raise ValueError("An unfinished report cannot have completed narration.")
        if version["state"] == "generating":
            path = self.directory / ".generation.lock"
            if path.exists():
                with path.open("r") as lock:
                    try:
                        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        return version
                    else:
                        try:
                            return self._recover_interrupted_locked(report_id)
                        finally:
                            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            version = self._recover_interrupted_locked(report_id)
        return version

    @staticmethod
    def _validate_saved_plan(version: dict[str, Any], source: dict[str, Any]) -> None:
        """Verify local and portable sections using their recorded planner contract."""
        from .report_provider import ReportSettings

        generation = version.get("generation")
        if not isinstance(generation, dict):
            raise ValueError("Invalid saved report section plan version.")
        plan_version = validate_section_plan_version(generation.get("plan_version"))
        plan = plan_sections(
            version, ReportSettings(**version["section_settings"]), plan_version=plan_version
        )
        if len(plan) != len(version["sections"]):
            raise ValueError("Saved section coverage does not match frozen evidence.")
        for expected, section in zip(plan, version["sections"], strict=True):
            if any(section.get(key) != value for key, value in expected.items()):
                raise ValueError("Saved section coverage does not match frozen evidence.")
            if section["state"] == "accepted":
                validate_narration(section["narration"], section["packet"], source, section["kind"])
            elif section["state"] not in {"pending", "error"} or section["narration"] is not None:
                raise ValueError("Invalid saved section state.")

    def _publish_complete(self, version: dict[str, Any]) -> None:
        """Make the atomic complete-version write the publication commit point.

        Persist the seal first. An interruption before the final version write
        leaves accepted section checkpoints recoverable by explicit retry. A seal
        for an unpublished version can be replaced as invocation audit changes;
        completed artifacts must verify and are never silently resealed.
        This checksum detects accidental artifact changes, not coordinated tampering.
        """
        if version["state"] != "complete":
            raise ValueError("Only complete reports can receive a completed-artifact seal.")
        raw = encode_trace(version).encode("utf-8")
        seal = {
            "seal_schema_version": 1,
            "report_id": version["report_id"],
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        current = self.load_preview(version["report_id"])
        if current["state"] == "complete":
            self._verify_complete_seal(version["report_id"])
            if current != version:
                raise ValueError("Saved report seal cannot be replaced with changed content.")
            return
        for directory, payload in (("seals", seal), ("versions", version)):
            target = self.directory / directory
            TraceStore(target).save(version["report_id"], payload)
            directory_fd = os.open(target, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)

    def _verify_complete_seal(self, report_id: str) -> None:
        try:
            seal = json.loads((self.directory / "seals" / f"{report_id}.json").read_bytes())
            raw = (self.directory / "versions" / f"{report_id}.json").read_bytes()
            if seal != {
                "seal_schema_version": 1,
                "report_id": report_id,
                "sha256": hashlib.sha256(raw).hexdigest(),
            }:
                raise ValueError
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError("Saved report integrity seal is missing or does not match.") from exc

    def _recover_interrupted_locked(self, report_id: str) -> dict[str, Any]:
        # Re-read after acquiring the lock: a dispatch may have completed since
        # the earlier read, and a stale recovery must never overwrite success.
        version = self.load_preview(report_id)
        if version["state"] == "generating":
            version["state"] = "interrupted"
            version["error"] = "Reporting was interrupted. No request is dispatched when reopening."
            for attempt in version["attempts"]:
                if attempt["state"] == "dispatched":
                    attempt.update(
                        {
                            "state": "interrupted",
                            "error": "Prior reporting result is unconfirmed; reservation is retained.",
                        }
                    )
            TraceStore(self.directory / "versions").save(report_id, version)
        return version

    def list_reports(self, run_id: str | None = None) -> list[dict[str, Any]]:
        """List retained generated versions, including visible failed attempts."""
        return [
            self.load_report(version["report_id"])
            for version in self.list_previews(run_id)
            if "preview_id" in version
        ]

    def export_report(self, report_id: str, *, format: str = "html") -> bytes:
        """Download a saved complete narration with its frozen evidence, API-free."""
        from .report_exports import export_package

        report = self.load_report(report_id)
        if report["state"] != "complete":
            raise ValueError("Only a complete generated report can be exported.")
        return export_package(
            report,
            self.source_bytes(report_id),
            format=format,
        )

    def read_export(self, package: bytes) -> dict[str, Any]:
        """Verify a portable saved report offline without writing to local storage."""
        from .report_exports import read_package

        try:
            report, raw = read_package(package)
            reject_secret_fields(report)
            json.dumps(report, allow_nan=False)
            original, snapshot = self._validated_source(raw)
            digest = hashlib.sha256(raw).hexdigest()
            facts, references = build_facts(snapshot, original, digest)
            if (
                report["report_schema_version"] != 1
                or report["state"] != "complete"
                or report["source"] != self._source_identity(original, digest)
                or report["facts"] != facts
                or report["references"] != references
            ):
                raise ValueError
            validate_narration(report["narration"], researcher_packet(report), original)
            if "sections" in report:
                self._validate_saved_plan(report, original)
                if assemble_narration(report["sections"], researcher_packet(report)) != report["narration"]:
                    raise ValueError("Saved assembled narration does not match accepted sections.")
            return report
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("Report package is missing, altered or incompatible.") from exc
