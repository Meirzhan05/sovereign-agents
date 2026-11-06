"""Researcher reporting workflow; preparation and saved viewing are API-free."""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import re
import tempfile
import threading
import uuid
from collections import OrderedDict
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from . import trace as trace_limits
from .budget import BudgetError, BudgetLedger, read_existing_budget
from .config import EpisodeConfig
from .episode import EpisodeController
from .report_facts import build_facts
from .report_narration import researcher_packet, validate_narration
from .report_sections import (
    REPAIR_PREFLIGHT,
    assemble_narration,
    plan_sections,
    planning_prompt_version,
    section_plan_version,
    validate_section_plan_version,
)
from .report_validation import reject_secret_fields, validate_legacy_facts
from .trace import TraceStore, encode_trace, read_trace_bytes
from .versions import SUPPORTED_SCHEMA_VERSIONS

# Stored versions written by this release reference the frozen facts, references
# and section packets by digest; all are re-derived from the frozen source on
# load. Files without the marker are storage version 1 and embed every copy.
STORAGE_SCHEMA_VERSION = 2
_STORAGE_KEYS = ("storage_schema_version", "facts_sha256", "references_sha256")
# Conservative projection for narration not yet stored: bytes per output token,
# and stored copies (attempt output, one repair output, accepted section, and
# the assembled report), plus each attempt's own record.
PROJECTED_BYTES_PER_OUTPUT_TOKEN = 4
PROJECTED_OUTPUT_COPIES = 4
PROJECTED_ATTEMPT_BYTES = 4096
# Automatic repair bound of one invocation. Invocations recorded before ADR 0025
# carry no scope and allowed one repair in total; later ones allow one per section.
REPAIR_SCOPE_INVOCATION = "invocation"
REPAIR_SCOPE_SECTION = "section"


def _repair_bound_exceeded(
    attempts: list[dict[str, Any]], identity: str, scope: Any, section_ids: set[str]
) -> bool:
    """Whether one invocation's saved repairs break the bound it ran under.

    An invocation-scope record allows one repair in total. A section-scope
    record allows one per planned section, each directly after that section's
    invalid output in the same invocation.
    """
    own = [attempt for attempt in attempts if attempt["operation_id"] == identity]
    if scope != REPAIR_SCOPE_SECTION:
        return sum(bool(attempt["repair"]) for attempt in own) > 1
    repaired: set[str] = set()
    for index, attempt in enumerate(own):
        if not attempt["repair"]:
            continue
        section_id = attempt.get("section_id")
        previous = own[index - 1] if index else None
        if (
            not isinstance(section_id, str)
            or section_id not in section_ids
            or section_id in repaired
            or previous is None
            or previous.get("section_id") != section_id
            or previous.get("state") != "invalid_output"
            or previous["repair"]
        ):
            return True
        repaired.add(section_id)
    return False


# Verified results are memoized per process by exact stored bytes; the frozen
# source digest is re-checked on every reopen.
_VERIFIED_CACHE_BYTES = 256_000_000
_EVIDENCE_CACHE_ENTRIES = 8
_verified: OrderedDict[tuple[Any, ...], tuple[str, str, bool, str]] = OrderedDict()
_evidence: OrderedDict[tuple[str, bool], tuple[dict[str, Any], str, str, str, str]] = OrderedDict()
_cache_lock = threading.Lock()


def remaining_estimate(version: dict[str, Any]) -> dict[str, Any] | None:
    """Price the sections a Retry would still request, from persisted estimates.

    The maximum includes one automatic repair for every unfinished section
    (ADR 0025), whatever repair rule the version was first estimated under.
    """
    estimates = version.get("estimates")
    sections = version.get("sections")
    if not isinstance(estimates, dict) or not isinstance(sections, list):
        return None
    rows = {
        row.get("section_id"): row for row in estimates.get("sections", []) if isinstance(row, dict)
    }
    initial = repair = 0.0
    remaining = 0
    for section in sections:
        if not isinstance(section, dict) or section.get("state") == "accepted":
            continue
        row = rows.get(section.get("section_id"))
        if row is None:
            return None
        first, again = row.get("initial_estimate_usd"), row.get("repair_estimate_usd")
        if not (
            isinstance(first, (int, float))
            and isinstance(again, (int, float))
            and not isinstance(first, bool)
            and not isinstance(again, bool)
            and math.isfinite(first)
            and math.isfinite(again)
        ):
            return None
        initial += first
        repair += again
        remaining += 1
    return {
        "remaining_sections": remaining,
        "initial_estimate_usd": initial,
        "maximum_estimate_usd": initial + repair,
        "repair_scope": REPAIR_SCOPE_SECTION,
    }


class UnsupportedReportRules(ValueError):
    """The recording uses economic facts the writer cannot yet explain safely."""


class ReportStorageLimit(ValueError):
    """A report version cannot be stored within the bounded trace size."""


def _narrator_prompt_version(narrator: Any) -> str:
    """The prompt group a narrator's recorded settings re-derive their plan under."""
    return planning_prompt_version({"settings": getattr(narrator, "metadata", None)})


def _canonical_output(narrator: Any, data: Any, section: dict[str, Any]) -> Any:
    """A narrator's output in stored form; aliased (r3 to r6) wire output is mapped back.

    The paid attempt keeps the model's own output. Only the accepted section and
    assembled narration carry canonical references (ADR 0020).
    """
    canonical = getattr(narrator, "canonical_narration", None)
    if canonical is None:
        return data
    return canonical(data, section["packet"], section["kind"])


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _evidence_digest(value: Any) -> str:
    return _sha256(encode_trace(value).encode("utf-8"))


def _cached(key: tuple[Any, ...]) -> tuple[str, str, bool, str] | None:
    with _cache_lock:
        entry = _verified.get(key)
        if entry is not None:
            _verified.move_to_end(key)
        return entry


def _remember(key: tuple[Any, ...], version: dict[str, Any]) -> None:
    entry = (
        version["source"]["digest"],
        version["source"]["run_id"],
        "preview_id" in version,
        encode_trace(version),
    )
    with _cache_lock:
        _verified[key] = entry
        _verified.move_to_end(key)
        total = sum(len(item[3]) for item in _verified.values())
        while total > _VERIFIED_CACHE_BYTES and len(_verified) > 1:
            _, evicted = _verified.popitem(last=False)
            total -= len(evicted[3])


class _VersionWriter:
    """Persist versions with frozen evidence referenced by digest, never copied.

    Frozen facts and packets are not mutated while a version is written, so each
    object's digest is computed once per action; the object is retained with
    its digest so the identity cannot be reused.
    """

    def __init__(self, directory: Path) -> None:
        self.store = TraceStore(directory)
        self._digests: dict[int, tuple[Any, str]] = {}

    def _digest(self, value: Any) -> str:
        known = self._digests.get(id(value))
        if known is None or known[0] is not value:
            known = (value, _evidence_digest(value))
            self._digests[id(value)] = known
        return known[1]

    def stored(self, version: dict[str, Any]) -> dict[str, Any]:
        stored = {
            key: value
            for key, value in version.items()
            if key not in {"facts", "references", "sections"}
        }
        stored.update(
            {
                "storage_schema_version": STORAGE_SCHEMA_VERSION,
                "facts_sha256": self._digest(version["facts"]),
                "references_sha256": self._digest(version["references"]),
            }
        )
        if "sections" in version:
            stored["sections"] = [
                {
                    **{key: value for key, value in row.items() if key != "packet"},
                    "packet_sha256": self._digest(row["packet"]),
                }
                for row in version["sections"]
            ]
        return stored

    def encoded(self, version: dict[str, Any]) -> bytes:
        return encode_trace(self.stored(version)).encode("utf-8")

    def save(self, version: dict[str, Any]) -> dict[str, Any]:
        stored = self.stored(version)
        if len(encode_trace(stored).encode("utf-8")) > trace_limits.MAX_TRACE_BYTES:
            raise ReportStorageLimit("The report version exceeds the storage limit.")
        self.store.save(version["report_id"], stored)
        return stored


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
        # Versions the most recent listing could not verify, with the reason.
        self.skipped_versions: list[dict[str, str]] = []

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
        _VersionWriter(self.directory / "versions").save(preview)
        return preview

    def prepared_source(self, source: bytes | str, *, stopped: bool = False) -> dict[str, Any]:
        """Reuse a verified preparation of these exact bytes, or prepare one.

        Generated versions and other sources are skipped by their stored source
        digest before verification. ``stopped`` has the same meaning as in
        ``prepare``; a stopped capture reuses only a preparation that attested it.
        An unverifiable version is never reused; listings report it.
        """
        raw = source.encode("utf-8") if isinstance(source, str) else source
        digest = hashlib.sha256(raw).hexdigest()
        for path in sorted((self.directory / "versions").glob("*.json")):
            try:
                _, stored = self._read_stored(path.stem)
                if (
                    not isinstance(stored, dict)
                    or "preview_id" in stored
                    or (stored.get("source") or {}).get("digest") != digest
                    or (stopped and stored.get("source_stopped") is not True)
                ):
                    continue
                return self.load_preview(path.stem)
            except (ValueError, OSError, KeyError, TypeError, AttributeError):
                continue
        return self.prepare(raw, stopped=stopped)

    def _source_preview(
        self, source: bytes | str, *, stopped: bool
    ) -> tuple[bytes, dict[str, Any]]:
        if type(stopped) is not bool:
            raise ValueError("The stopped capture attestation must be a boolean.")
        raw = source.encode("utf-8") if isinstance(source, str) else source
        original, snapshot = self._validated_source(raw)
        digest = hashlib.sha256(raw).hexdigest()
        facts, references = build_facts(snapshot, original, digest)
        self._remember_evidence(digest, original, facts, references)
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
            if isinstance(original, dict) and original.get("schema_version") not in SUPPORTED_SCHEMA_VERSIONS:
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
                9: "M4",
                10: "M4",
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
        raw, stored = self._read_stored(report_id)
        return self._verified_version(report_id, raw, stored)[0]

    def _read_stored(self, report_id: str) -> tuple[bytes, Any]:
        if not isinstance(report_id, str) or not re.fullmatch(r"[0-9a-f]{32}", report_id):
            raise ValueError("Invalid report identifier.")
        try:
            raw = read_trace_bytes(self.directory / "versions" / f"{report_id}.json")
            return raw, json.loads(raw)
        except (OSError, ValueError, RecursionError) as exc:
            raise ValueError("Saved report data is missing, altered or incompatible.") from exc

    def _cache_key(self, level: str, report_id: str, *parts: Any) -> tuple[Any, ...]:
        return (
            level,
            os.path.abspath(self.directory),
            report_id,
            self.allow_test_recordings,
            *parts,
        )

    def _verified_version(
        self, report_id: str, raw: bytes, stored: Any
    ) -> tuple[dict[str, Any], list[dict[str, Any]] | None]:
        """Verify exact stored bytes; a section plan is returned when re-derived."""
        key = self._cache_key("preview", report_id, _sha256(raw))
        cached = _cached(key)
        if cached is not None:
            self._frozen_source(cached[0])
            return json.loads(cached[3]), None
        try:
            reject_secret_fields(stored)
            digest = stored["source"]["digest"]
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("Saved report data is missing, altered or incompatible.") from exc
        identity, facts_text, references_text, facts_digest, references_digest = (
            self._frozen_evidence(digest)
        )
        plan = None
        if "storage_schema_version" not in stored:
            preview = stored
            evidence_matches = preview.get("facts") == json.loads(facts_text) and preview.get(
                "references"
            ) == json.loads(references_text)
        elif stored["storage_schema_version"] == STORAGE_SCHEMA_VERSION and (
            type(stored["storage_schema_version"]) is int
        ):
            preview = {key: value for key, value in stored.items() if key not in _STORAGE_KEYS}
            evidence_matches = (
                "facts" not in stored
                and "references" not in stored
                and stored.get("facts_sha256") == facts_digest
                and stored.get("references_sha256") == references_digest
            )
            preview["facts"] = json.loads(facts_text)
            preview["references"] = json.loads(references_text)
        else:
            raise ValueError("Unsupported saved report storage version.")
        if (
            preview.get("report_schema_version") != 1
            or preview.get("report_id") != report_id
            or preview.get("source") != identity
            or not evidence_matches
            or ("source_stopped" in preview and type(preview["source_stopped"]) is not bool)
        ):
            raise ValueError("Saved facts or evidence identity do not match frozen evidence.")
        if preview is not stored and "sections" in preview:
            plan = self._expand_sections(preview)
        _remember(key, preview)
        return dict(preview), plan

    def _expand_sections(self, version: dict[str, Any]) -> list[dict[str, Any]]:
        """Restore each section packet from the frozen plan after matching its digest."""
        plan = self._saved_plan(version)
        sections = version["sections"]
        if not isinstance(sections, list) or len(plan) != len(sections):
            raise ValueError("Saved section coverage does not match frozen evidence.")
        expanded = []
        for expected, row in zip(plan, sections, strict=True):
            if (
                not isinstance(row, dict)
                or "packet" in row
                or row.get("packet_sha256") != _evidence_digest(expected["packet"])
            ):
                raise ValueError("Saved section coverage does not match frozen evidence.")
            expanded.append(
                {
                    **{key: value for key, value in row.items() if key != "packet_sha256"},
                    "packet": deepcopy(expected["packet"]),
                }
            )
        version["sections"] = expanded
        return plan

    def _frozen_source(self, digest: Any) -> bytes:
        """Read frozen source bytes and verify them against their digest."""
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid frozen evidence digest.")
        try:
            raw = (self.directory / "sources" / f"{digest}.json").read_bytes()
        except OSError as exc:
            raise ValueError("Frozen evidence is missing or unreadable.") from exc
        if _sha256(raw) != digest:
            raise ValueError("Frozen evidence does not match its digest.")
        return raw

    def _frozen_evidence(self, digest: Any) -> tuple[dict[str, Any], str, str, str, str]:
        """Identity, facts and references derived from verified frozen bytes."""
        raw = self._frozen_source(digest)
        with _cache_lock:
            entry = _evidence.get((digest, self.allow_test_recordings))
        if entry is None:
            original, snapshot = self._validated_source(raw)
            facts, references = build_facts(snapshot, original, digest)
            entry = self._remember_evidence(digest, original, facts, references)
        return (deepcopy(entry[0]), *entry[1:])

    def _remember_evidence(
        self,
        digest: str,
        original: dict[str, Any],
        facts: dict[str, Any],
        references: dict[str, Any],
    ) -> tuple[dict[str, Any], str, str, str, str]:
        facts_text = encode_trace(facts)
        references_text = encode_trace(references)
        entry = (
            self._source_identity(original, digest),
            facts_text,
            references_text,
            _sha256(facts_text.encode("utf-8")),
            _sha256(references_text.encode("utf-8")),
        )
        with _cache_lock:
            _evidence[(digest, self.allow_test_recordings)] = entry
            _evidence.move_to_end((digest, self.allow_test_recordings))
            while len(_evidence) > _EVIDENCE_CACHE_ENTRIES:
                _evidence.popitem(last=False)
        return entry

    def _stored_summary(self, report_id: str) -> tuple[Any, bool]:
        """Cheap listing filter: run identity and kind, before full verification."""
        raw, stored = self._read_stored(report_id)
        cached = _cached(self._cache_key("preview", report_id, _sha256(raw)))
        if cached is not None:
            return cached[1], cached[2]
        source = stored.get("source") if isinstance(stored, dict) else None
        if not isinstance(source, dict):
            raise ValueError("Saved report data is missing, altered or incompatible.")
        return source.get("run_id"), "preview_id" in stored

    def _listed(
        self,
        run_id: str | None,
        load: Callable[[str], dict[str, Any]],
        *,
        generated_only: bool,
    ) -> list[dict[str, Any]]:
        self.skipped_versions = []
        listed = []
        for path in sorted((self.directory / "versions").glob("*.json")):
            try:
                stored_run, generated = self._stored_summary(path.stem)
                if (run_id is not None and stored_run != run_id) or (
                    generated_only and not generated
                ):
                    continue
                listed.append(load(path.stem))
            except (ValueError, OSError, KeyError, TypeError) as exc:
                # One unverifiable version stays unavailable without hiding others.
                self.skipped_versions.append({"report_id": path.stem, "error": str(exc)[:160]})
        return listed

    def list_previews(self, run_id: str | None = None) -> list[dict[str, Any]]:
        """List verified retained versions, filtering by run before verification.

        A version that cannot be verified is skipped and recorded in
        ``skipped_versions``; it never blocks other versions or runs.
        """
        return self._listed(run_id, self.load_preview, generated_only=False)

    def source_bytes(self, report_id: str) -> bytes:
        """Read the exact source, never the replay-normalized snapshot."""
        preview = self.load_preview(report_id)
        return self._frozen_source(preview["source"]["digest"])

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
        preflight lets a caller show Generate's estimate on render without saving;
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
        plan = plan_sections(
            preview, settings, prompt_version=_narrator_prompt_version(narrator)
        )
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
            # Every section may use its own automatic repair (ADR 0025).
            "maximum_estimate_usd": sum(initial) + sum(repair),
            "repair_scope": REPAIR_SCOPE_SECTION,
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
            # Plan under the narrator's own prompt: reopening re-derives the plan
            # from the settings recorded below, so both must agree (ADR 0012).
            plan = plan_sections(
                preview,
                getattr(self.narrator, "settings", ReportSettings()),
                plan_version=plan_version,
                prompt_version=_narrator_prompt_version(self.narrator),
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
                                "repair_scope": REPAIR_SCOPE_SECTION,
                            }
                        ],
                    },
                    "narration": None,
                    "error": None,
                }
            )
            writer = _VersionWriter(self.directory / "versions")
            # The projected final size is checked before any version, operation
            # identity or reservation exists.
            self._preflight_storage(writer, version)
            writer.save(version)
            TraceStore(self.directory / "operations").save(
                operation_key,
                {
                    "operation_id": operation_id,
                    "preview_id": report_id,
                    "report_id": version["report_id"],
                },
            )
            return self._run_sections_locked(version, writer, on_progress)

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
                    "repair_scope": REPAIR_SCOPE_SECTION,
                    # What this Retry was priced at before it dispatched anything.
                    "estimate": remaining_estimate(version),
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
            writer = _VersionWriter(self.directory / "versions")
            # A version whose retained and projected narration cannot be stored
            # is refused before its identity is consumed or anything is paid.
            self._preflight_storage(writer, version)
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
            writer.save(version)
            return self._run_sections_locked(version, writer, on_progress)

    @staticmethod
    def _preflight_storage(writer: _VersionWriter, version: dict[str, Any]) -> None:
        """Refuse a version whose projected final size exceeds the trace bound.

        Accepted narration is counted once more for the assembled report. Each
        unfinished section projects the larger of its declared coverage
        allowance and any output size already observed for it.
        """
        projected = len(writer.encoded(version))
        for section in version["sections"]:
            if section["state"] == "accepted":
                projected += len(encode_trace(section["narration"]).encode("utf-8"))
                continue
            observed = [
                attempt["usage"]["output_tokens"]
                for attempt in version["attempts"]
                if attempt.get("section_id") == section["section_id"]
                and isinstance(attempt.get("usage"), dict)
                and type(attempt["usage"].get("output_tokens")) is int
            ]
            tokens = max([section["required_output_tokens"], *observed])
            projected += (
                tokens * PROJECTED_BYTES_PER_OUTPUT_TOKEN * PROJECTED_OUTPUT_COPIES
                + 2 * PROJECTED_ATTEMPT_BYTES
            )
        if projected > trace_limits.MAX_TRACE_BYTES:
            raise ReportStorageLimit(
                "This report version would exceed the 25 MB storage limit; "
                "no request was dispatched."
            )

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
        writer: _VersionWriter,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Dispatch unfinished sections under the caller's exclusive generation lock."""
        from .report_provider import ReportFailure, ReportRequest

        assert self.narrator is not None and self.ledger is not None
        source = json.loads(self._frozen_source(version["source"]["digest"]))
        generation = version["generation"]
        operation_id = generation["invocation_id"]
        if on_progress:
            on_progress(self._progress_snapshot(version))
        for section in version["sections"]:
            if section["state"] == "accepted":
                continue
            generation["active_section_id"] = section["section_id"]
            retained = self._retained_output(version, section, source, self.narrator)
            if retained is not None:
                # A prior process paid for this valid output and stopped before
                # accepting it. Accepting it dispatches and reserves nothing.
                retained.update(
                    {
                        "state": "accepted",
                        "accepted_from_retained_output": True,
                        "error": "Accepted from a retained paid output; "
                        "no new request was dispatched.",
                    }
                )
                self._settle_retained(retained)
                section.update(
                    {
                        "state": "accepted",
                        "narration": _canonical_output(self.narrator, retained["output"], section),
                    }
                )
                if not self._paid_checkpoint(writer, version):
                    return self._storage_failure(writer, version, section, retained, on_progress)
                if on_progress:
                    on_progress(self._progress_snapshot(version))
                continue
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
                writer.save(version)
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
                    writer.save(version)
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
                    attempt.update(
                        {
                            "usage": asdict(result.usage) if result.usage else None,
                            "model": result.model,
                        }
                    )
                    try:
                        reject_secret_fields(result.data)
                        json.dumps(result.data, allow_nan=False)
                    except (ValueError, TypeError) as failure:
                        self._reconcile_paid(reservation, result.usage, attempt)
                        raise ReportFailure(str(failure), repairable=True) from failure
                    attempt["output"] = deepcopy(result.data)
                    # A paid output is durable before reconciliation or validation
                    # can fail, so neither failure discards what was bought.
                    if not self._paid_checkpoint(writer, version):
                        self._reconcile_paid(reservation, result.usage, attempt)
                        return self._storage_failure(writer, version, section, attempt, on_progress)
                    self._reconcile_paid(reservation, result.usage, attempt)
                    try:
                        # The external narrator receives a copy. Validate against
                        # our frozen plan even if that boundary mutates its copy.
                        narration = _canonical_output(self.narrator, result.data, section)
                        validate_narration(narration, section["packet"], source, section["kind"])
                    except (ValueError, TypeError, KeyError) as failure:
                        raise ReportFailure(str(failure), repairable=True) from failure
                    attempt["state"] = "accepted"
                    section.update({"state": "accepted", "narration": deepcopy(narration)})
                    # Checkpoint each accepted effect before the following request.
                    if not self._paid_checkpoint(writer, version):
                        return self._storage_failure(writer, version, section, attempt, on_progress)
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
                    # Each section gets one automatic repair per invocation;
                    # its second invalid output stops the invocation (ADR 0025).
                    if repairable and repair_hint is None:
                        generation["automatic_repair_used"] = True
                        if "invocations" in generation:
                            generation["invocations"][-1]["automatic_repair_used"] = True
                        repair_hint = {"errors": [str(failure)[:160]]}
                        writer.save(version)
                        continue
                    section["state"] = "error"
                    version.update(
                        {
                            "state": "error",
                            "error": f"Report section {section['section_id']} output "
                            "validation failed after its one repair."
                            if repairable
                            else str(failure)[:160],
                        }
                    )
                    writer.save(version)
                    if on_progress:
                        on_progress(self._progress_snapshot(version))
                    return version
        try:
            narration = assemble_narration(version["sections"], researcher_packet(version))
            validate_narration(narration, researcher_packet(version), source)
        except (ValueError, TypeError, KeyError) as failure:
            # Every section passed its own checks but the whole report did not.
            # Record a visible error; a Retry would request nothing and fail the
            # same way, so a new version is the way forward.
            generation["active_section_id"] = None
            version.update(
                {
                    "state": "error",
                    "error": (
                        "Accepted sections did not assemble into a valid report "
                        f"({str(failure)[:100]}); generate a new version."
                    )[:240],
                }
            )
            writer.save(version)
            if on_progress:
                on_progress(self._progress_snapshot(version))
            return version
        generation["active_section_id"] = None
        version.update({"state": "complete", "narration": narration, "error": None})
        try:
            self._publish_complete(version, writer)
        except ReportStorageLimit:
            # Accepted sections stay retained; nothing further is dispatched.
            version.update(
                {
                    "state": "error",
                    "narration": None,
                    "error": "The assembled report exceeds the version storage limit; "
                    "accepted sections are retained.",
                }
            )
            writer.save(version)
        if on_progress:
            on_progress(self._progress_snapshot(version))
        return version

    @staticmethod
    def _retained_output(
        version: dict[str, Any],
        section: dict[str, Any],
        source: dict[str, Any],
        narrator: Any = None,
    ) -> dict[str, Any] | None:
        """The latest interrupted attempt for this section whose paid output is valid.

        A process can stop after a paid output was checkpointed and before it was
        reconciled or accepted. The output passes exactly the checks a fresh
        response passes, against the frozen section packet; otherwise it is
        ignored and the section is requested again.
        """
        for attempt in reversed(version["attempts"]):
            output = attempt.get("output")
            if (
                attempt.get("section_id") != section["section_id"]
                or attempt["state"] != "interrupted"
                or attempt["reservation_id"] is None
                or not isinstance(output, dict)
            ):
                continue
            try:
                reject_secret_fields(output)
                json.dumps(output, allow_nan=False)
                validate_narration(
                    _canonical_output(narrator, output, section),
                    section["packet"],
                    source,
                    section["kind"],
                )
            except (ValueError, TypeError, KeyError, RecursionError):
                continue
            return attempt
        return None

    def _settle_retained(self, attempt: dict[str, Any]) -> None:
        """Reconcile a retained output's recorded usage once; unrecorded usage stays unknown.

        Reconciliation is idempotent, so a prior process that stopped after the
        ledger write is recognized from the ledger and never counted again.
        """
        from .report_provider import ReportUsage

        assert self.ledger is not None
        entry = next(
            (
                row
                for row in self.ledger.snapshot()["entries"]
                if row["reservation_id"] == attempt["reservation_id"]
            ),
            None,
        )
        if entry is not None and entry["status"] == "reconciled":
            attempt["cost_estimate_usd"] = entry["cost"]
            return
        try:
            usage = ReportUsage(**attempt["usage"]) if isinstance(attempt["usage"], dict) else None
        except (TypeError, ValueError):
            usage = None
        if usage is not None:
            self._reconcile_paid(attempt["reservation_id"], usage, attempt)

    def _reconcile_paid(
        self, reservation: str, usage: Any, attempt: dict[str, Any]
    ) -> None:
        """Reconcile a returned response; a failure retains the reservation as unknown usage."""
        assert self.narrator is not None and self.ledger is not None
        try:
            cost = self.narrator.usage_cost(usage) if usage else None
            self.ledger.reconcile(reservation, cost)
        except (BudgetError, ValueError, ArithmeticError):
            attempt.update(
                {
                    "cost_estimate_usd": None,
                    "error": "Spending reconciliation failed; the reservation is retained.",
                }
            )
            return
        attempt["cost_estimate_usd"] = cost

    @staticmethod
    def _paid_checkpoint(writer: _VersionWriter, version: dict[str, Any]) -> bool:
        try:
            writer.save(version)
        except ReportStorageLimit:
            return False
        return True

    def _storage_failure(
        self,
        writer: _VersionWriter,
        version: dict[str, Any],
        section: dict[str, Any],
        attempt: dict[str, Any],
        on_progress: Callable[[dict[str, Any]], None] | None,
    ) -> dict[str, Any]:
        """Record a paid output that cannot be checkpointed as a visible error.

        The output stays retained when the unaccepted record fits. Its observed
        usage makes the storage preflight refuse a Retry that cannot fit either.
        """
        section.update({"state": "error", "narration": None})
        attempt.update(
            {
                "state": "error",
                "error": "Paid report output exceeds the version storage limit.",
            }
        )
        version.update(
            {
                "state": "error",
                "error": "The report version reached its storage limit; "
                "Retry is refused while the projected report cannot fit.",
            }
        )
        try:
            writer.save(version)
        except ReportStorageLimit:
            attempt["output"] = None
            writer.save(version)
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
            # Whether any section was repaired in the current invocation. Since
            # ADR 0025 this is not a remaining allowance: each section has its own.
            "automatic_repair_used": version.get("generation", {}).get(
                "automatic_repair_used", False
            ),
            "repaired_sections": [
                attempt["section_id"]
                for attempt in version.get("attempts", [])
                if attempt.get("repair")
                and attempt.get("operation_id")
                == version.get("generation", {}).get("invocation_id")
            ],
            "unfinished_sections": [
                row["section_id"] for row in sections if row["state"] != "accepted"
            ],
            "error": version["error"],
        }

    def load_report(self, report_id: str) -> dict[str, Any]:
        """Load a generated version offline, verifying its frozen factual evidence.

        A verified result is reused only for identical version and seal bytes;
        the frozen source is re-checked against its digest on every reopen.
        """
        raw, stored = self._read_stored(report_id)
        seal = self._seal_bytes(report_id)
        key = self._cache_key(
            "report", report_id, _sha256(raw), None if seal is None else _sha256(seal)
        )
        cached = _cached(key)
        if cached is not None:
            self._frozen_source(cached[0])
            return json.loads(cached[3])
        version, plan = self._verified_version(report_id, raw, stored)
        if "preview_id" not in version:
            raise ValueError("This version is a factual preview, not a generated report.")
        if version["state"] not in {"complete", "error", "generating", "interrupted"}:
            raise ValueError("Invalid reporting generation state.")
        source: dict[str, Any] | None = None
        if "sections" in version:
            generation = version["generation"]
            if not isinstance(generation, dict):
                raise ValueError("Invalid saved report section plan version.")
            validate_section_plan_version(generation.get("plan_version"))
            section_ids = {
                row["section_id"]
                for row in version["sections"]
                if isinstance(row, dict) and isinstance(row.get("section_id"), str)
            }
            if type(generation.get("automatic_repair_used")) is not bool:
                raise ValueError("Invalid saved automatic repair boundary.")
            if "invocations" not in generation:
                # Versions saved before invocation histories had one invocation,
                # bounded to one repair in total. Later ones are checked per
                # invocation below, including the current (last) one.
                repaired = any(
                    attempt["operation_id"] == generation["invocation_id"] and attempt["repair"]
                    for attempt in version["attempts"]
                )
                if _repair_bound_exceeded(
                    version["attempts"],
                    generation["invocation_id"],
                    REPAIR_SCOPE_INVOCATION,
                    section_ids,
                ) or (repaired and not generation["automatic_repair_used"]):
                    raise ValueError("Invalid saved automatic repair boundary.")
            else:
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
                        or not isinstance(
                            invocation.get("repair_scope", REPAIR_SCOPE_INVOCATION), str
                        )
                        or invocation.get("repair_scope", REPAIR_SCOPE_INVOCATION)
                        not in {REPAIR_SCOPE_INVOCATION, REPAIR_SCOPE_SECTION}
                    ):
                        raise ValueError("Invalid saved invocation history.")
                    identities.add(identity)
                    repaired = any(
                        attempt["operation_id"] == identity and attempt["repair"]
                        for attempt in version["attempts"]
                    )
                    if _repair_bound_exceeded(
                        version["attempts"],
                        identity,
                        invocation.get("repair_scope", REPAIR_SCOPE_INVOCATION),
                        section_ids,
                    ) or (repaired and not invocation["automatic_repair_used"]):
                        raise ValueError("Invalid saved automatic repair boundary.")
                if invocations[-1]["automatic_repair_used"] != generation["automatic_repair_used"]:
                    raise ValueError("Invalid saved automatic repair boundary.")
                if (
                    invocations[0]["invocation_id"] != version["operation_id"]
                    or invocations[-1]["invocation_id"] != generation["invocation_id"]
                    or any(
                        attempt["operation_id"] not in identities for attempt in version["attempts"]
                    )
                ):
                    raise ValueError("Invalid saved invocation history.")
            source = json.loads(self._frozen_source(version["source"]["digest"]))
            self._validate_saved_plan(version, source, plan)
        if version["state"] == "complete":
            validate_narration(
                version["narration"],
                researcher_packet(version),
                source or json.loads(self._frozen_source(version["source"]["digest"])),
            )
            self._verify_complete_seal(report_id, raw, seal)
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
        _remember(key, version)
        return version

    def _seal_bytes(self, report_id: str) -> bytes | None:
        try:
            return (self.directory / "seals" / f"{report_id}.json").read_bytes()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise ValueError("Saved report integrity seal is missing or does not match.") from exc

    @staticmethod
    def _saved_plan(version: dict[str, Any]) -> list[dict[str, Any]]:
        """Re-derive the frozen section plan under its recorded planner contract."""
        from .report_provider import ReportFailure, ReportSettings

        generation = version.get("generation")
        if not isinstance(generation, dict):
            raise ValueError("Invalid saved report section plan version.")
        plan_version = validate_section_plan_version(generation.get("plan_version"))
        try:
            return plan_sections(
                version, ReportSettings(**version["section_settings"]), plan_version=plan_version
            )
        except (ReportFailure, TypeError, KeyError) as exc:
            raise ValueError("Saved section coverage does not match frozen evidence.") from exc

    @staticmethod
    def _validate_saved_plan(
        version: dict[str, Any],
        source: dict[str, Any],
        plan: list[dict[str, Any]] | None = None,
    ) -> None:
        """Verify local and portable sections using their recorded planner contract."""
        if plan is None:
            plan = ReportController._saved_plan(version)
        if len(plan) != len(version["sections"]):
            raise ValueError("Saved section coverage does not match frozen evidence.")
        for expected, section in zip(plan, version["sections"], strict=True):
            if any(section.get(key) != value for key, value in expected.items()):
                raise ValueError("Saved section coverage does not match frozen evidence.")
            if section["state"] == "accepted":
                validate_narration(section["narration"], section["packet"], source, section["kind"])
            elif section["state"] not in {"pending", "error"} or section["narration"] is not None:
                raise ValueError("Invalid saved section state.")

    def _publish_complete(
        self, version: dict[str, Any], writer: _VersionWriter | None = None
    ) -> None:
        """Make the atomic complete-version write the publication commit point.

        Persist the seal first. An interruption before the final version write
        leaves accepted section checkpoints recoverable by explicit retry. A seal
        for an unpublished version can be replaced as invocation audit changes;
        completed artifacts must verify and are never silently resealed.
        This checksum detects accidental artifact changes, not coordinated tampering.
        The seal covers the stored bytes, which reference frozen evidence by digest.
        """
        if version["state"] != "complete":
            raise ValueError("Only complete reports can receive a completed-artifact seal.")
        writer = writer or _VersionWriter(self.directory / "versions")
        stored = writer.stored(version)
        raw = encode_trace(stored).encode("utf-8")
        if len(raw) > trace_limits.MAX_TRACE_BYTES:
            raise ReportStorageLimit("The completed report exceeds the storage limit.")
        seal = {
            "seal_schema_version": 1,
            "report_id": version["report_id"],
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        _, current_stored = self._read_stored(version["report_id"])
        if isinstance(current_stored, dict) and current_stored.get("state") == "complete":
            self._verify_complete_seal(version["report_id"])
            if self.load_preview(version["report_id"]) != version:
                raise ValueError("Saved report seal cannot be replaced with changed content.")
            return
        for directory, payload in (("seals", seal), ("versions", stored)):
            target = self.directory / directory
            TraceStore(target).save(version["report_id"], payload)
            directory_fd = os.open(target, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)

    def _verify_complete_seal(
        self, report_id: str, raw: bytes | None = None, seal_bytes: bytes | None = None
    ) -> None:
        try:
            seal = json.loads(
                seal_bytes
                if seal_bytes is not None
                else (self.directory / "seals" / f"{report_id}.json").read_bytes()
            )
            if raw is None:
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
            _VersionWriter(self.directory / "versions").save(version)
        return version

    def list_reports(self, run_id: str | None = None) -> list[dict[str, Any]]:
        """List verified generated versions, including visible failed attempts.

        Like ``list_previews``, an unverifiable version is skipped and recorded
        in ``skipped_versions`` rather than blocking the others.
        """
        return self._listed(run_id, self.load_report, generated_only=True)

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

        derived: dict[str, Any] = {}

        def evidence(raw: bytes) -> dict[str, Any]:
            # The packaged source is replayed once, for re-derivation and checks alike.
            if derived.get("raw") is not raw:
                original, snapshot = self._validated_source(raw)
                digest = hashlib.sha256(raw).hexdigest()
                facts, references = build_facts(snapshot, original, digest)
                derived.clear()
                derived.update(
                    raw=raw, original=original, digest=digest, facts=facts, references=references
                )
            return derived

        def derive(portable: dict[str, Any], raw: bytes) -> dict[str, Any]:
            """Restore format-2 frozen evidence from the packaged source by digest."""
            frozen = evidence(raw)
            if (
                "facts" in portable
                or "references" in portable
                or portable.get("facts_sha256") != _evidence_digest(frozen["facts"])
                or portable.get("references_sha256") != _evidence_digest(frozen["references"])
            ):
                raise ValueError("Packaged facts do not match the packaged source.")
            report = {
                key: value
                for key, value in portable.items()
                if key not in {"facts_sha256", "references_sha256"}
            }
            report["facts"] = frozen["facts"]
            report["references"] = frozen["references"]
            if "sections" in report:
                frozen["plan"] = self._expand_sections(report)
            return report

        try:
            report, raw = read_package(package, derive)
            reject_secret_fields(report)
            json.dumps(report, allow_nan=False)
            frozen = evidence(raw)
            original, digest = frozen["original"], frozen["digest"]
            if (
                report["report_schema_version"] != 1
                or report["state"] != "complete"
                or report["source"] != self._source_identity(original, digest)
                or report["facts"] != frozen["facts"]
                or report["references"] != frozen["references"]
            ):
                raise ValueError
            validate_narration(report["narration"], researcher_packet(report), original)
            if "sections" in report:
                self._validate_saved_plan(report, original, frozen.get("plan"))
                if assemble_narration(report["sections"], researcher_packet(report)) != report["narration"]:
                    raise ValueError("Saved assembled narration does not match accepted sections.")
            return report
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError("Report package is missing, altered or incompatible.") from exc
