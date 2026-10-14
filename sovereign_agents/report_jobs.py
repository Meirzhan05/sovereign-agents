"""Background reporting jobs that outlive a Streamlit script run (ADR 0027).

A Streamlit rerun (any click, a reload, a reconnect) stops the script thread at
its next ``st.*`` call. A report written inside that thread was therefore cut off
between sections. A job instead runs the controller's ``generate`` or ``retry``
in its own server-process thread, which never calls Streamlit; pages only read
its latest progress. The controller's exclusive file lock still prevents a
second concurrent action, and every effect is checkpointed as before. The thread
is a daemon so stopping the server stays immediate; a job stopped that way is
recovered as ``interrupted`` on reopen and resumes with Retry report.
"""

from __future__ import annotations

import sys
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

_KNOWN_ERRORS = (ValueError, OSError, RuntimeError, KeyError, TypeError)


@dataclass
class ReportJob:
    """One explicit paid reporting action running outside any script run."""

    job_id: str
    action: str
    operation_id: str
    started_at: str
    state: str = "running"
    report_id: str | None = None
    progress: dict[str, Any] | None = None
    result_state: str | None = None
    error: str | None = None
    finished_at: str | None = None
    _thread: threading.Thread | None = field(default=None, repr=False)

    @property
    def running(self) -> bool:
        return self.state == "running"


# Streamlit re-imports every watched project module when any source file changes,
# which would empty a module-level registry while a job still runs. The registry
# therefore lives on ``sys``, which is never reloaded, for the server's lifetime.
_REGISTRY: dict[str, Any] = sys.__dict__.setdefault(
    "_sovereign_agents_report_jobs", {"lock": threading.Lock(), "jobs": {}}
)
_lock: threading.Lock = _REGISTRY["lock"]
_jobs: dict[str, Any] = _REGISTRY["jobs"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def active_job() -> ReportJob | None:
    """The job still running in this server process, if any."""
    with _lock:
        return next((job for job in _jobs.values() if job.running), None)


def latest_job() -> ReportJob | None:
    with _lock:
        return max(_jobs.values(), key=lambda job: job.started_at, default=None)


def get_job(job_id: str | None) -> ReportJob | None:
    with _lock:
        return _jobs.get(job_id) if job_id else None


def start_job(
    action: str,
    operation_id: str,
    work: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]],
    *,
    format_error: Callable[[Exception], str],
) -> ReportJob:
    """Run ``work(on_progress)`` in a background thread; one job at a time.

    ``work`` is the explicit paid action (controller construction already done by
    the caller, inside its button handler). ``format_error`` turns a failure into
    displayable text without credential or prompt material. Raises
    ``ValueError`` without starting anything while another job runs here.
    """
    with _lock:
        if any(job.running for job in _jobs.values()):
            raise ValueError("Reporting is busy; this action did not dispatch.")
        job = ReportJob(
            job_id=uuid.uuid4().hex,
            action=action,
            operation_id=operation_id,
            started_at=_now(),
        )
        _jobs[job.job_id] = job

    def on_progress(snapshot: dict[str, Any]) -> None:
        with _lock:
            job.progress = dict(snapshot)
            identity = snapshot.get("report_id")
            if isinstance(identity, str) and identity:
                job.report_id = identity

    def run() -> None:
        try:
            result = work(on_progress)
        except _KNOWN_ERRORS as failure:
            with _lock:
                job.state, job.error = "failed", format_error(failure)
        except Exception as failure:  # noqa: BLE001 - a background thread records every exit
            with _lock:
                job.state, job.error = "failed", format_error(failure)
        else:
            with _lock:
                identity = result.get("report_id") if isinstance(result, dict) else None
                if isinstance(identity, str) and identity:
                    job.report_id = identity
                job.result_state = result.get("state") if isinstance(result, dict) else None
                job.state = "finished"
        finally:
            with _lock:
                if job.state == "running":
                    # A BaseException, or a failing formatter, must not leave the
                    # job blocking every later report action.
                    job.state, job.error = "failed", job.error or "Report job stopped unexpectedly."
                job.finished_at = _now()

    thread = threading.Thread(target=run, name=f"report-job-{job.job_id[:8]}", daemon=True)
    job._thread = thread
    thread.start()
    return job


def reset(timeout: float = 30.0) -> None:
    """Wait for running jobs, then forget all jobs (tests only)."""
    with _lock:
        jobs = list(_jobs.values())
    for job in jobs:
        wait(job, timeout)
    with _lock:
        _jobs.clear()


def wait(job: ReportJob, timeout: float | None = None) -> bool:
    """Block until the job ends (tests and orderly shutdown); True when it ended."""
    if job._thread is not None:
        job._thread.join(timeout)
    return not job.running
