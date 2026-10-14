"""Thin, read-only presentation of prepared reporting facts."""

from __future__ import annotations

import copy
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Callable

import streamlit as st

from . import report_jobs
from .reporting import REPAIR_SCOPE_SECTION, ReportController, remaining_estimate

# Display-only cost previews of exact recording bytes. Estimating replays and plans
# the whole recording, which takes seconds; the paid action re-derives everything.
_SOURCE_ESTIMATES: dict[tuple[str, str, bool], dict[str, Any]] = {}
_SOURCE_ESTIMATE_LIMIT = 16


def _estimate_source(
    estimator: ReportController, directory: Path, source: bytes, *, stopped: bool, cacheable: bool
) -> Any:
    key = (str(directory.resolve()), hashlib.sha256(source).hexdigest(), stopped)
    if cacheable and key in _SOURCE_ESTIMATES:
        return copy.deepcopy(_SOURCE_ESTIMATES[key])
    estimate = estimator.estimate_source(source, stopped=stopped)
    if cacheable and isinstance(estimate, dict):
        if len(_SOURCE_ESTIMATES) >= _SOURCE_ESTIMATE_LIMIT:
            _SOURCE_ESTIMATES.pop(next(iter(_SOURCE_ESTIMATES)))
        _SOURCE_ESTIMATES[key] = copy.deepcopy(estimate)
    return estimate


# How often an open page refreshes the progress of a background report job.
REPORT_JOB_REFRESH_SECONDS = 3.0


def _report_identity(report: dict[str, Any]) -> str | None:
    """Return the durable generated-version identity used by the controller."""
    value = report.get("report_id")
    return value if isinstance(value, str) and value else None


def _report_label(report: dict[str, Any]) -> str:
    identity = _report_identity(report) or "unknown"
    state = str(report.get("state", report.get("status", "saved"))).replace("_", " ")
    created = str(report.get("created_at", report.get("updated_at", "")))[:19]
    source = report.get("source") or {}
    source_state = "complete source" if source.get("complete") else "partial source"
    return f"{state.title()} · {source_state} · {created} · {identity[:8]}"


def _report_kind(state: str, source_complete: bool) -> str:
    """Name a version by its saved state; only a complete version is a report."""
    if state == "complete":
        return "Final report" if source_complete else "Partial report"
    return {
        "error": "Failed report attempt",
        "interrupted": "Interrupted report attempt",
        "generating": "Report generation in progress",
    }.get(state, "Unfinished report attempt")


def _start_report_job(
    action: str,
    operation_id: str,
    work: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]],
    error_prefix: str,
) -> None:
    """Run an explicit paid action in the background so no rerun can stop it (ADR 0027)."""
    job = report_jobs.start_job(
        action,
        operation_id,
        work,
        format_error=lambda failure: _safe_error(error_prefix, failure),
    )
    st.session_state["report_job_id"] = job.job_id


def _own_report_job() -> report_jobs.ReportJob | None:
    """The job this session started, whether running or ended."""
    return report_jobs.get_job(st.session_state.get("report_job_id"))


def _render_report_job() -> bool:
    """Show any running job, refreshing while it runs; True while one runs.

    Every session sees a running job and cannot start another, but only the
    session that started a job adopts its version and error when it ends.
    """
    own = _own_report_job()
    if own is not None and not own.running:
        handled = st.session_state.setdefault("report_jobs_handled", [])
        if own.job_id not in handled:
            handled.append(own.job_id)
            if own.report_id:
                st.session_state["report_selected_id"] = own.report_id
            if own.error:
                st.session_state["report_error"] = own.error
            else:
                st.session_state.pop("report_error", None)
    active = report_jobs.active_job()
    if active is None:
        return False
    _report_job_panel(active.job_id)
    return True


@st.fragment(run_every=REPORT_JOB_REFRESH_SECONDS)
def _report_job_panel(job_id: str) -> None:
    job = report_jobs.get_job(job_id)
    if job is None or not job.running:
        # The job ended since the last refresh: rerender the whole page once.
        st.rerun()
        return
    verb = "Retrying" if job.action == "retry" else "Writing"
    st.info(
        f"{verb} the report in the background. You can click, reload or close this tab; "
        "the writer keeps going while this dashboard server runs."
    )
    if job.report_id:
        st.caption(f"Report version: {job.report_id[:8]}")
    if job.progress:
        _render_section_progress(job.progress)
    else:
        st.caption("Preparing the first section...")


def _preflight_error_message(error: BaseException) -> str:
    """Return a safe fixed message for known bounded preflight failures."""
    bounded_messages = {
        "report input exceeds the configured bounded request size": (
            "Frozen report evidence does not fit the configured input limit; "
            "no paid request was made."
        ),
        "Required report coverage exceeds the configured output capacity.": (
            "Frozen report evidence does not fit the configured output limit; "
            "no paid request was made."
        ),
    }
    return bounded_messages.get(str(error), "Estimate is unavailable for this recording.")


def _render_block(block: Any, *, title: str | None = None) -> None:
    """Render model-authored prose as literal text with its fact references visible."""
    if title:
        st.subheader(title)
    if not isinstance(block, dict):
        st.text("No generated explanation is available.")
        return
    text = block.get("text")
    st.text(text if isinstance(text, str) and text else "No generated explanation is available.")
    evidence = block.get("evidence")
    if isinstance(evidence, list) and evidence:
        st.text("Evidence references: " + ", ".join(str(item) for item in evidence))
    numbers = block.get("numbers")
    if isinstance(numbers, list) and numbers:
        st.caption("Authoritative numbers cited by this explanation:")
        st.json(numbers)


def _is_m4_facts(facts: Any) -> bool:
    return isinstance(facts, dict) and facts.get("fact_contract_version") == "m4-report-facts-1"


def _render_m4_chronology(
    chronology: Any,
    *,
    title: str = "Chronological evidence",
    story: Any = None,
) -> None:
    """Show recorded events and notebook claims without presenting claims as facts."""
    if not isinstance(chronology, list):
        return
    story_by_reference = {
        item.get("reference"): item
        for item in (story if isinstance(story, list) else [])
        if isinstance(item, dict) and isinstance(item.get("reference"), str)
    }
    st.write(title)
    for item in chronology:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", "evidence")).replace("_", " ").title()
        reference = item.get("reference", "unreferenced")
        with st.expander(f"{kind} · {reference}"):
            if item.get("kind") == "scenario_event":
                st.write("Recorded scenario event (engine fact)")
                st.json(item.get("value"))
                st.caption(
                    "The recorded event is descriptive evidence and does not establish a causal effect."
                )
            elif item.get("kind") == "notebook_revision":
                st.write("Country notebook: recorded beliefs and plans")
                st.json(
                    {
                        key: item.get(key)
                        for key in ("country", "trigger", "operation_id", "status", "version")
                        if key in item
                    }
                )
                if "notebook" in item:
                    st.json(item["notebook"])
                if "attempts" in item:
                    st.write("Notebook request attempts")
                    st.json(item["attempts"])
                elif "attempt_references" in item:
                    st.write("Notebook request attempt references")
                    st.json(item["attempt_references"])
                if "provenance" in item:
                    st.write("Observed evidence provenance")
                    st.json(item["provenance"])
                elif "provenance_references" in item:
                    st.write("Observed evidence provenance references")
                    st.json(item["provenance_references"])
                st.caption(
                    "Notebook text is a country claim. It is kept separate from engine facts and writer interpretation."
                )
            else:
                st.json(item)
            story_item = story_by_reference.get(reference)
            if isinstance(story_item, dict):
                _render_block(
                    story_item.get("explanation"),
                    title="Writer explanation of recorded facts",
                )
                _render_block(
                    story_item.get("interpretation"),
                    title="Writer interpretation (human review)",
                )


def _render_m4_fact_summary(facts: dict[str, Any]) -> None:
    scenario = facts.get("scenario")
    completion = facts.get("completion")
    if scenario is not None:
        st.subheader("Scenario")
        st.json(scenario)
    if completion is not None:
        st.subheader("Completion")
        st.json(completion)
    metrics = facts.get("metrics")
    adaptation = metrics.get("adaptation") if isinstance(metrics, dict) else None
    if isinstance(adaptation, dict):
        st.subheader("Before and after each condition change")
        st.caption(adaptation.get("interpretation", "Descriptive evidence only."))
        st.caption(
            adaptation.get(
                "objective_scope",
                "Physical needs and preference utility are separate.",
            )
        )
        for comparison in adaptation.get("event_comparisons", []):
            if not isinstance(comparison, dict):
                continue
            event = comparison.get("event", {})
            with st.expander(
                f"Event {event.get('id', 'unknown')} · round {event.get('round', '?')} · "
                f"{'available' if comparison.get('comparison_available') else 'comparison unavailable'}"
            ):
                st.json(event)
                for label in ("before", "after"):
                    window = comparison.get(label)
                    if isinstance(window, dict):
                        st.write(f"{label.title()} four-round window")
                        st.json(window)
                st.write("Overlapping events")
                st.json(comparison.get("other_events", []))
                st.write("Descriptive change")
                st.json(comparison.get("comparison", {}))


def _select_m4_detail(
    label: str,
    options: list[Any],
    *,
    key: str,
    format_func: Callable[[Any], str] = str,
) -> Any:
    """An inspection rerun loads no details until the researcher selects one."""
    if st.session_state.get(key) is not None and st.session_state[key] not in options:
        st.session_state.pop(key, None)
    return st.selectbox(label, options, index=None, key=key, format_func=format_func)


def _render_m4_inspection(
    facts: dict[str, Any], *, key_prefix: str, narration: dict[str, Any] | None = None
) -> None:
    """List every stage, but serialize only one chosen stage and round's details."""
    rounds = [row for row in facts.get("rounds", []) if isinstance(row, dict)]
    stages: dict[str, dict[str, Any]] = {}
    rows = []
    for row in rounds:
        for item in [*row.get("turns", []), *row.get("chronology", [])]:
            if not isinstance(item, dict) or not isinstance(item.get("reference"), str):
                continue
            reference = item["reference"]
            stages[reference] = item
            rows.append(
                {
                    "Round": row.get("round"),
                    "Kind": item.get("kind", "country_turn"),
                    "Country": item.get("country", item.get("actor", "")),
                    "Status": item.get("status", "pending" if item.get("pending") else "recorded"),
                    "Reference": reference,
                    "Attempts": len(item.get("attempts", [])),
                    "Provenance": len(item.get("provenance", [])),
                }
            )
    st.subheader("Recorded evidence")
    st.caption(
        "Every recorded event, notebook stage and country turn is listed. "
        "Choose one for complete details; all evidence remains in the downloads."
    )
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    round_stories = {
        row.get("round"): row
        for row in (narration or {}).get("rounds", [])
        if isinstance(row, dict)
    }
    stories = {
        item.get("reference", item.get("turn_reference")): item
        for row in round_stories.values()
        for item in [*row.get("turns", []), *row.get("chronology", [])]
        if isinstance(item, dict)
    }
    selected = _select_m4_detail(
        "Evidence detail", list(stages), key=f"{key_prefix}:evidence"
    )
    if selected is not None:
        item = stages[selected]
        story = stories.get(selected)
        if "kind" in item:
            _render_m4_chronology([item], story=[story] if story is not None else [])
        else:
            st.text(f"Turn reference: {selected}")
            _render_turn_attribution(facts, selected)
            with st.expander("Complete recorded turn facts"):
                st.json(item)
            if isinstance(story, dict):
                _render_block(story.get("explanation"), title="Writer explanation of recorded facts")
                _render_block(story.get("interpretation"), title="Writer interpretation (human review)")
    by_round = {row["round"]: row for row in rounds}
    number = _select_m4_detail("Round detail", list(by_round), key=f"{key_prefix}:round")
    if number is not None:
        row = by_round[number]
        st.caption(
            "Engine state, production, investment and consumption for this round. "
            "Its turns and notebook stages are inspected separately above."
        )
        st.json({key: value for key, value in row.items() if key not in {"turns", "chronology"}})
        story = round_stories.get(number)
        if isinstance(story, dict):
            _render_block(story.get("summary"), title="Round summary")
    st.download_button(
        "Download authoritative facts (JSON)",
        data=json.dumps(facts, ensure_ascii=False, indent=2),
        file_name=f"facts-{key_prefix.replace(':', '-')}.json",
        mime="application/json",
        key=f"{key_prefix}:facts_download",
        on_click="ignore",
    )


def _render_m4_retained_sections(report: dict[str, Any], sections: list[Any]) -> None:
    st.caption("Validated narration is retained for recovery; this is not a complete report.")
    st.dataframe(
        [
            {key: section.get(key) for key in ("section_id", "kind", "round", "state")}
            for section in sections
            if isinstance(section, dict)
        ],
        hide_index=True,
        width="stretch",
    )
    accepted = {
        section["section_id"]: section
        for section in sections
        if isinstance(section, dict) and section.get("state") == "accepted"
    }
    selected = _select_m4_detail(
        "Retained narration section",
        list(accepted),
        key=f"m4_report:{_report_identity(report)}:section",
    )
    if selected is not None:
        st.json(accepted[selected].get("narration"))


def _m4_feedback_stopping_message(facts: dict[str, Any], stop: dict[str, Any]) -> str | None:
    completion = facts.get("completion")
    trigger = stop.get("notebook_trigger")
    if not (
        _is_m4_facts(facts)
        and isinstance(completion, dict)
        and completion.get("notebook_feedback_required") is True
        and isinstance(trigger, dict)
        and trigger.get("kind") == "round_end"
    ):
        return None
    economic = completion["economic_rounds_completed"]
    notebook = completion["notebook_rounds_completed"]
    economic_label = "economic round is" if economic == 1 else "economic rounds are"
    notebook_label = "notebook round is" if notebook == 1 else "notebook rounds are"
    feedback = "Final notebook feedback" if economic == facts["config"]["rounds"] else "Notebook feedback"
    return (
        f"{economic} {economic_label} complete; {notebook} {notebook_label} complete. "
        f"{feedback} for trigger round {stop['trigger_round']} is pending. "
        "Economic outcomes for the completed rounds remain available. "
        f"The episode is partial (recorded controller round {stop['round']}, {stop['pending_step']})."
    )


def _render_within_run_comparison(facts: dict[str, Any]) -> None:
    """Show the agreed first-four versus last-four comparison from engine facts."""
    metrics = facts.get("metrics")
    if not isinstance(metrics, dict) or not all(
        isinstance(metrics.get(window), dict) for window in ("early", "late")
    ):
        return
    st.subheader("Within-run comparison")
    counts = facts.get("counts") or {}
    rounds = facts.get("rounds") or []
    st.text(
        f"{counts.get('committed_choices', 'Unavailable')} committed choices; "
        f"{counts.get('executions', 'Unavailable')} executed trades; "
        f"{sum(isinstance(row, dict) and row.get('complete') is True for row in rounds)} "
        "completed rounds."
    )
    st.dataframe(
        [
            {
                "Window": label,
                "Needs met": window.get("overall_fulfillment", window.get("energy_fulfillment")),
                "Execution forecast error": window.get("forecast_error"),
                "Eligible offers": window.get("forecast_count"),
                "Country-round samples": window.get(
                    "country_round_count", window.get("energy_count")
                ),
            }
            for label, window in (
                ("First four", metrics["early"]),
                ("Configured final four", metrics["late"]),
            )
        ],
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Within-run comparison: {metrics.get('joint_status', 'unavailable')}. "
        "Engine facts; empty values are unavailable. Descriptive evidence only."
    )
    # Definitions only: the complete metrics stay in the facts panel or download.
    definitions = facts.get("definitions")
    if isinstance(definitions, dict) and definitions:
        with st.expander("Metric definitions"):
            for definition in definitions.values():
                st.caption(str(definition))


def _render_generated_report(report: dict[str, Any]) -> None:
    """Render a validated generated version while keeping fact and prose layers apart."""
    state = str(report.get("state", report.get("status", "saved")))
    source = report.get("source") or {}
    facts = report.get("facts")
    m4_facts = facts if isinstance(facts, dict) and _is_m4_facts(facts) else None
    st.caption(
        f"{_report_kind(state, bool(source.get('complete')))} · "
        f"Created {str(report.get('created_at', 'unavailable'))[:19]} · "
        f"Version {_report_identity(report) or 'unavailable'}."
    )
    st.caption(
        f"Report state: {state}. Source: "
        f"{'complete' if source.get('complete') else 'partial'} · "
        "Generated interpretations require human review."
    )
    sections = report.get("sections")
    if isinstance(sections, list):
        generation = report.get("generation") or {}
        _render_section_progress(
            {
                "total_sections": len(sections),
                "accepted_sections": sum(row.get("state") == "accepted" for row in sections),
                "active_section_id": generation.get("active_section_id"),
            }
        )
        if state != "complete":
            if m4_facts is not None:
                _render_m4_retained_sections(report, sections)
            else:
                with st.expander("Retained accepted narration sections"):
                    st.caption(
                        "Validated work is retained for explicit recovery; this is not a complete report."
                    )
                    for section in sections:
                        if section.get("state") == "accepted":
                            st.text(str(section.get("section_id")))
                            st.json(section.get("narration"))
    if state in {"error", "interrupted"}:
        error = report.get("error")
        if isinstance(error, dict):
            message = error.get("message")
        else:
            message = error
        if message:
            st.error("The report generation attempt ended with an error.")
            st.text(str(message))

    narration = report.get("narration") or {}
    if m4_facts is not None:
        _render_m4_fact_summary(m4_facts)
    if isinstance(facts, dict) and (stop := facts.get("stopping_point")):
        st.text(
            _m4_feedback_stopping_message(facts, stop)
            or (
                f"Stopped at round {stop['round']}, {stop['pending_step']}. "
                "Unfinished-round consumption and outcome scores are unavailable; "
                "the within-run comparison is not final."
            )
        )
        if stop.get("error"):
            st.text("Source failure (separate from country choices):")
            st.json(stop["error"])
    if report.get("source_stopped") is True:
        st.caption(
            "Stopped source capture: caller attestation. The original recorded status is unchanged."
        )
    if isinstance(facts, dict):
        _render_within_run_comparison(facts)
    _render_block(narration.get("overview"), title="Overview")

    rounds = narration.get("rounds")
    if m4_facts is not None:
        _render_m4_inspection(
            m4_facts, key_prefix=f"m4_report:{_report_identity(report)}", narration=narration
        )
    elif isinstance(rounds, list):
        st.subheader("Rounds")
        for round_report in rounds:
            if not isinstance(round_report, dict):
                continue
            round_number = round_report.get("round", "?")
            with st.expander(f"Round {round_number}"):
                _render_block(round_report.get("summary"), title="Round summary")
                turns = round_report.get("turns")
                if isinstance(turns, list):
                    for turn in turns:
                        if not isinstance(turn, dict):
                            continue
                        reference = turn.get("turn_reference", "unreferenced turn")
                        with st.expander(f"Turn {round_number} detail"):
                            st.text(f"Turn reference: {reference}")
                            _render_turn_attribution(facts, reference)
                            _render_block(
                                turn.get("explanation"),
                                title="Writer explanation of recorded facts",
                            )
                            _render_block(
                                turn.get("interpretation"),
                                title="Writer interpretation (human review)",
                            )

    _render_block(narration.get("appendix"), title="Technical appendix")
    _render_block(narration.get("limitations"), title="Limitations")

    if facts is not None and m4_facts is None:
        with st.expander("Authoritative facts"):
            st.caption(
                "These values are constructed by the engine and evaluator; prose cannot change them."
            )
            st.json(facts)
    _render_generation_audit(report)


def _render_section_progress(progress: dict[str, Any]) -> None:
    accepted = progress.get("accepted_sections", 0)
    total = progress.get("total_sections", 0)
    st.text(f"Narration sections accepted: {accepted} / {total}")
    if isinstance(total, int) and total > 0 and isinstance(accepted, int):
        st.progress(min(1.0, accepted / total))
    if progress.get("active_section_id"):
        st.caption(f"Current section: {progress['active_section_id']}")


def _find_fact_turn(facts: Any, reference: Any) -> dict[str, Any] | None:
    if not isinstance(facts, dict) or not isinstance(reference, str):
        return None
    for round_fact in facts.get("rounds", []):
        if not isinstance(round_fact, dict):
            continue
        for turn in round_fact.get("turns", []):
            if isinstance(turn, dict) and turn.get("reference") == reference:
                return turn
    return None


def _render_turn_attribution(facts: Any, reference: Any) -> None:
    """Show code-owned facts and distinguish country statements from writer prose."""
    turn = _find_fact_turn(facts, reference)
    if turn is None:
        st.text("Code-owned fact record: unavailable for this turn reference.")
        return
    actor = turn.get("actor", "the acting country")
    st.text(f"Code-owned fact record for {actor}; matching reference: {reference}")
    st.json(
        {
            key: turn.get(key)
            for key in (
                "actor",
                "choice",
                "response",
                "offer",
                "executed",
                "transfer",
                "comparator",
                "forecast_error",
            )
        }
    )
    if turn.get("action_kind") == "investment":
        st.text("Domestic investment purchase and finite horizon")
        st.json({"investment": turn["investment"], "horizon": turn["investment_horizon"]})
        st.caption(
            "Investment has no recipient response or immediate trade selection gap. "
            "Potential future output is not guaranteed consumption or payoff."
        )
    if turn.get("negotiation_stages"):
        st.text("Bilateral negotiation chronology")
        st.json(turn["negotiation_stages"])
        st.text("Original execution forecast target")
        st.json(
            {
                "original_executed": turn["original_executed"],
                "forecast_error": turn["forecast_error"],
            }
        )
        st.caption(
            "Final transfers use the final terms; the original-menu diagnostic does not grade the complete bargaining policy."
        )
    explanations = turn.get("explanations") or {}
    selection = explanations.get("selection")
    if isinstance(selection, dict) and selection.get("text"):
        st.text(f"Recorded selection explanation from {actor}: {selection['text']}")
    else:
        st.text(f"Recorded selection explanation from {actor}: unavailable.")
    response = explanations.get("response")
    offer = turn.get("offer") or {}
    recipient = offer.get("partner", "recipient")
    if isinstance(response, dict) and response.get("text"):
        st.text(f"Recorded recipient response explanation from {recipient}: {response['text']}")
    elif (turn.get("choice") or {}).get("action_id") != "HOLD" and turn.get(
        "action_kind"
    ) != "investment":
        st.text(f"Recorded recipient response explanation from {recipient}: unavailable.")
    if isinstance(final_response := explanations.get("counter_response"), dict):
        st.text(f"Recorded final response explanation from {actor}: {final_response['text']}")
    engine_text = explanations.get("engine_text")
    if engine_text:
        st.text(f"Engine-generated HOLD text: {engine_text}")
    st.text("Forecast rationale: unavailable in the recording. Private reasoning: unavailable.")
    knowledge = turn.get("knowledge") or {}
    observations = knowledge.get("country_observations")
    if observations:
        st.text(f"Actor observation supplied to {actor}:")
        st.json(observations)
    else:
        st.text(f"Actor observation supplied to {actor}: unavailable.")
    if (
        knowledge.get("researcher_before") is not None
        or knowledge.get("researcher_after") is not None
    ):
        with st.expander("Researcher-only state (not supplied to the country model)"):
            st.json(
                {
                    "before": knowledge.get("researcher_before"),
                    "after": knowledge.get("researcher_after"),
                }
            )


def _repair_bound_text(estimates: dict[str, Any]) -> str:
    # Estimates saved before ADR 0025 priced a single repair for the whole report.
    if estimates.get("repair_scope") == REPAIR_SCOPE_SECTION:
        return "if every section uses its one automatic repair"
    return (
        "with one repair for the whole report (the rule when it was estimated; "
        "a Retry now allows one per section)"
    )


def _render_generation_audit(report: dict[str, Any]) -> None:
    """Expose persisted estimates, attempts and unknown usage without reading the ledger."""
    estimates = report.get("estimates")
    attempts = report.get("attempts")
    if not isinstance(estimates, dict) and not isinstance(attempts, list):
        return
    with st.expander("Reporting spending and attempts"):
        if isinstance(estimates, dict):
            initial = estimates.get("initial_estimate_usd")
            maximum = estimates.get("maximum_estimate_usd")
            st.text(
                f"Persisted estimate: ${float(initial):.4f} initially; "
                f"up to ${float(maximum):.4f} {_repair_bound_text(estimates)}."
                if isinstance(initial, (int, float)) and isinstance(maximum, (int, float))
                else "Persisted estimate is unavailable."
            )
        if isinstance(attempts, list):
            rows = []
            for attempt in attempts:
                if not isinstance(attempt, dict):
                    continue
                usage = attempt.get("usage")
                rows.append(
                    {
                        "Attempt": "repair" if attempt.get("repair") else "initial",
                        "Section": attempt.get("section_id", "report"),
                        "Request": attempt.get("request_id"),
                        "Reservation": attempt.get("reservation_id"),
                        "State": attempt.get("state", "unknown"),
                        "Reserved estimate (USD)": attempt.get("estimate_usd"),
                        "Usage cost estimate (USD)": attempt.get("cost_estimate_usd"),
                        # One text type per column: Arrow cannot mix usage objects with text.
                        "Usage": (
                            "unknown / reservation retained"
                            if usage is None
                            else json.dumps(usage, sort_keys=True)
                        ),
                        "Error": attempt.get("error") or "",
                    }
                )
            if rows:
                st.dataframe(rows, hide_index=True, width="stretch")
        st.text("Unknown provider usage remains reserved and is not silently refunded.")


def _safe_error(prefix: str, error: Exception) -> str:
    """Keep provider errors useful without displaying credential or prompt material."""
    if type(error).__name__ == "LiveConfigurationError":
        return str(error)
    return f"{prefix} ({type(error).__name__}). Existing reports and run data were preserved."


def _make_narrator(
    narrator_factory: Callable[..., Any] | None,
    *,
    build_client: bool,
    saved_report: dict[str, Any] | None = None,
) -> Any:
    """Build a narrator at the requested boundary; ``False`` is API-free preflight."""
    if narrator_factory is None:
        from .report_provider import (
            LEGACY_REPORT_PROMPT_VERSION,
            OpenAIReportNarrator,
            ReportSettings,
        )

        if saved_report is not None:
            # Retry reproduces the saved version's prompt; older versions recorded r1.
            return OpenAIReportNarrator(
                settings=ReportSettings(**saved_report["section_settings"]),
                timeout_seconds=saved_report["settings"]["timeout_seconds"],
                build_client=build_client,
                prompt_version=saved_report["settings"].get(
                    "prompt_version", LEGACY_REPORT_PROMPT_VERSION
                ),
            )
        return OpenAIReportNarrator(build_client=build_client)
    return narrator_factory(build_client=build_client)


def _make_live_report_controller(
    directory: Path,
    *,
    load_live_environment: Callable[[], None],
    narrator_factory: Callable[..., Any] | None = None,
    saved_report: dict[str, Any] | None = None,
) -> ReportController:
    """Construct paid reporting dependencies only inside an explicit action."""
    load_live_environment()
    from .budget import open_application_ledger

    narrator = _make_narrator(narrator_factory, build_client=True, saved_report=saved_report)
    ledger = open_application_ledger(directory.parent / "budget.json")
    return ReportController(directory, narrator=narrator, ledger=ledger)


def _render_report_retry(
    report: dict[str, Any],
    directory: Path,
    *,
    busy: bool,
    capacity_available: bool,
    load_live_environment: Callable[[], None] | None,
    narrator_factory: Callable[..., Any] | None,
) -> None:
    """Resume one selected failed version only after an explicit paid action."""
    if report.get("state") not in {"error", "interrupted"}:
        return
    report_id = _report_identity(report)
    sections = report.get("sections")
    if report_id is None or not isinstance(sections, list):
        st.info(
            "This saved report has no recovery plan. Load its recording and choose Generate report."
        )
        return
    next_section = next(
        (section for section in sections if section.get("state") != "accepted"), None
    )
    st.caption("Retry retains accepted narration, request attempts and the original frozen source.")
    if next_section is None:
        st.caption("All narration sections are accepted. Final publication remains.")
    else:
        st.caption(f"Next section: {next_section['section_id']}")
        estimate = remaining_estimate(report)
        if estimate is not None:
            st.caption(
                f"Retry estimate for {estimate['remaining_sections']} unfinished sections: "
                f"USD {estimate['initial_estimate_usd']:.4f} initially; up to "
                f"USD {estimate['maximum_estimate_usd']:.4f} "
                f"{_repair_bound_text(estimate)}."
            )
    operation_key = f"report_retry_operation:{report_id}"
    consumed_key = f"report_retry_consumed:{report_id}"
    action_busy = busy or bool(st.session_state.get("report_busy", False))
    own = _own_report_job()
    if (
        st.session_state.get(consumed_key, False)
        and own is not None
        and own.running
        and own.operation_id == st.session_state.get(operation_key)
    ):
        st.caption("This retry is running in the background; progress is shown above.")
        return
    if st.session_state.get(consumed_key, False):
        st.info(
            f"This retry attempt ended; the saved report is {report['state']}. "
            "Re-arm explicitly to retry this report again."
        )
        if st.button("Retry again", key=f"rearm_report_retry:{report_id}", disabled=action_busy):
            for key in (operation_key, consumed_key, "report_error"):
                st.session_state.pop(key, None)
            st.rerun()
        return
    # Clicking Retry report is the explicit paid action (owner decision, ADR 0024).
    can_retry = (
        not action_busy
        and report_jobs.active_job() is None
        and capacity_available
        and load_live_environment is not None
    )
    if not st.button("Retry report", key=f"retry_report:{report_id}", disabled=not can_retry):
        return
    assert load_live_environment is not None
    operation_id = st.session_state.get(operation_key)
    if not isinstance(operation_id, str):
        operation_id = f"report-retry-{report_id}-{uuid.uuid4().hex}"
        st.session_state[operation_key] = operation_id
    # Keep this consumed after a failure until the user explicitly re-arms it.
    st.session_state[consumed_key] = True
    st.session_state["report_busy"] = True
    try:
        controller = _make_live_report_controller(
            directory,
            load_live_environment=load_live_environment,
            narrator_factory=narrator_factory,
            saved_report=report,
        )
        _start_report_job(
            "retry",
            operation_id,
            lambda progress: controller.retry(
                report_id, operation_id, paid_opt_in=True, on_progress=progress
            ),
            "Report retry failed",
        )
        st.session_state["report_selected_id"] = report_id
        st.session_state.pop("report_error", None)
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as retry_error:
        st.session_state["report_error"] = _safe_error("Report retry failed", retry_error)
    finally:
        st.session_state["report_busy"] = False
    st.rerun()


def _warn_skipped_versions(skipped: list[dict[str, str]], *, kind: str) -> None:
    """Keep integrity failures visible: unverifiable versions are hidden, never silent."""
    if not skipped:
        return
    ids = ", ".join(str(item.get("report_id", "?"))[:12] for item in skipped)
    st.warning(
        f"{len(skipped)} saved {kind} could not be verified and "
        f"{'is' if len(skipped) == 1 else 'are'} not listed: {ids}. "
        "Their files were not changed. Restore the original files to reopen them."
    )
    with st.expander("Why these versions were skipped"):
        for item in skipped:
            st.text(f"{str(item.get('report_id', '?'))[:12]}: {item.get('error', 'unverifiable')}")


def _render_frozen_evidence(reports: ReportController, report: dict[str, Any]) -> None:
    """Resolve the report's evidence references against its frozen recording on request."""
    references = report.get("references")
    preview_id = report.get("preview_id")
    if not isinstance(references, dict) or not references or not isinstance(preview_id, str):
        return
    source = report.get("source") or {}
    with st.expander("Inspect frozen evidence"):
        st.caption(
            f"Source SHA-256: {source.get('digest', 'unavailable')}. A reference resolves to "
            "the retained original recording or to the engine facts built from it."
        )
        reference = _select_m4_detail(
            "Evidence reference",
            list(references),
            key=f"report_evidence:{_report_identity(report)}",
            format_func=lambda value: str((references.get(value) or {}).get("location", value)),
        )
        if reference is not None:
            try:
                st.json(reports.resolve_reference(preview_id, reference))
            except (ValueError, OSError, KeyError, TypeError, IndexError):
                st.error("This reference could not be resolved from the frozen recording.")


NO_RUN_HINT = "Load a recorded run to generate its report."


def render_report_writer(
    directory: Path,
    *,
    source: bytes | None = None,
    snapshot: dict[str, Any] | None = None,
    busy: bool = False,
    load_live_environment: Callable[[], None] | None = None,
    narrator_factory: Callable[..., Any] | None = None,
) -> None:
    """Render the one Generate report action and saved reports without paid work on rerun.

    Generation freezes the recording's facts itself; the generated report shows
    them beside the writer's prose (owner decision, ADR 0029).
    """
    live = (snapshot or {}).get("source_mode") == "live"
    if snapshot is None:
        no_source_hint = NO_RUN_HINT
    elif not live:
        no_source_hint = "Reports can be generated only from live recordings."
    else:
        no_source_hint = (
            "This run's recording file could not be read, so a report cannot be "
            "generated. Its saved reports still open."
        )
    _render_saved_reports(
        ReportController(directory),
        directory,
        run_id=snapshot["run_id"] if snapshot else None,
        source=source if live else None,
        stopped=not busy and (snapshot or {}).get("status") == "ready",
        busy=busy,
        load_live_environment=load_live_environment,
        narrator_factory=narrator_factory,
        no_source_hint=no_source_hint,
    )


def _render_saved_reports(
    reports: ReportController,
    directory: Path,
    *,
    run_id: str | None,
    source: bytes | None,
    stopped: bool,
    busy: bool,
    load_live_environment: Callable[[], None] | None,
    narrator_factory: Callable[..., Any] | None,
    no_source_hint: str = NO_RUN_HINT,
) -> None:
    """Show durable generated versions and controls for an explicit paid action."""
    capacity_available = True
    try:
        capacity = reports.budget_capacity(directory.parent / "budget.json")
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, AttributeError):
        capacity = {"error": "Shared budget capacity is unavailable."}
    if capacity is None:
        st.caption("Spending so far: nothing recorded. No spending limit is set.")
    elif (
        isinstance(capacity, dict)
        and capacity.get("remaining") is None
        and all(
            isinstance(capacity.get(key), (int, float)) for key in ("spent_estimate", "reserved")
        )
    ):
        # USD, not "$": a caption is Markdown, and two dollar signs render as math.
        st.caption(
            f"Spending so far: USD {float(capacity['spent_estimate']):.3f} known, plus up to "
            f"USD {float(capacity['reserved']):.3f} not yet confirmed. No spending limit is set."
        )
    elif isinstance(capacity, dict) and all(
        isinstance(capacity.get(key), (int, float))
        for key in ("remaining", "spent_estimate", "reserved")
    ):
        st.text(
            f"Recorded legacy ceiling remaining: ${float(capacity['remaining']):.3f} "
            f"(spent estimate ${float(capacity['spent_estimate']):.3f}; "
            f"unknown reservations ${float(capacity['reserved']):.3f})"
        )
        st.caption(
            "The next explicit paid report action adopts the current uncapped policy, "
            "retaining earlier spending and unknown reservations."
        )
    else:
        capacity_available = False
        st.text("Shared budget capacity unavailable; report generation is disabled.")
    try:
        saved_reports = reports.list_reports(run_id)
    except (ValueError, OSError, KeyError, TypeError):
        st.error("Saved reports could not be loaded. Their files were not changed.")
        return
    _warn_skipped_versions(list(getattr(reports, "skipped_versions", [])), kind="report version")
    if not isinstance(saved_reports, list):
        saved_reports = []
    reports_by_id = {
        identity: item
        for item in saved_reports
        if isinstance(item, dict)
        and "preview_id" in item
        and (identity := _report_identity(item)) is not None
    }

    job_running = _render_report_job()
    selected_report_id = st.session_state.get("report_selected_id")
    if reports_by_id:
        selected_report_id = st.selectbox(
            "Saved report version",
            list(reports_by_id),
            index=(
                list(reports_by_id).index(selected_report_id)
                if selected_report_id in reports_by_id
                else 0
            ),
            key=f"saved_report_version:{run_id}",
            format_func=lambda identity: _report_label(reports_by_id[identity]),
        )
        if st.button("Open saved report", key="open_saved_report", disabled=busy):
            st.session_state["report_selected_id"] = selected_report_id
            st.session_state.pop("report_error", None)
    elif selected_report_id:
        st.session_state.pop("report_selected_id", None)

    estimate: dict[str, Any] | None = None
    if source is not None:
        source_digest = hashlib.sha256(source).hexdigest()
        try:
            estimator = ReportController(
                directory,
                narrator=_make_narrator(narrator_factory, build_client=False),
            )
            # Only the default narrator is cached; an injected one may price differently.
            estimate_value = _estimate_source(
                estimator, directory, source, stopped=stopped,
                cacheable=narrator_factory is None,
            )
            if isinstance(estimate_value, dict):
                estimate = estimate_value
        except (ValueError, OSError, KeyError, TypeError, RuntimeError) as preflight_error:
            estimate = {
                "supported": False,
                "error": _preflight_error_message(preflight_error),
            }
        if estimate:
            if estimate.get("supported", True) is False:
                st.warning(
                    str(
                        estimate.get("error")
                        or "Report generation is unavailable for this recording."
                    )
                )
            else:
                initial = estimate.get("initial_estimate_usd")
                maximum = estimate.get("maximum_estimate_usd")
                if isinstance(initial, (int, float)) and isinstance(maximum, (int, float)):
                    sections = estimate.get("section_count")
                    st.caption(
                        f"Estimated cost USD {float(initial):.2f}, up to USD "
                        f"{float(maximum):.2f} {_repair_bound_text(estimate)}"
                        + (
                            f" · {sections} sections covering every recorded turn."
                            if isinstance(sections, int)
                            else "."
                        )
                    )

        operation_key = f"report_operation:{source_digest}"
        completed_key = f"report_completed_operation:{source_digest}"
        if st.session_state.get(completed_key, False):
            attempted = next(
                (
                    item
                    for item in reports_by_id.values()
                    if item.get("operation_id") == st.session_state.get(operation_key)
                ),
                None,
            )
            attempt_state = attempted.get("state") if attempted else None
            own = _own_report_job()
            if own is not None and own.running and own.operation_id == st.session_state.get(
                operation_key
            ):
                st.caption("This generation is running in the background; progress is shown above.")
            elif attempt_state == "complete":
                st.info(
                    "This paid generation attempt is complete. Re-arm explicitly to generate another version."
                )
            elif attempt_state == "generating":
                st.info(
                    "This paid generation attempt is still recorded as generating. "
                    "It cannot be re-armed until it ends."
                )
            elif attempted is not None:
                st.info(
                    f"This paid generation attempt ended {attempt_state}; its accepted narration is "
                    "retained. Resume it with Retry report on that saved version, or re-arm "
                    "explicitly to generate a separate version."
                )
            else:
                st.info(
                    "This paid generation attempt saved no report version. "
                    "Re-arm explicitly to try again."
                )
            if st.button(
                "Generate another report",
                key=f"rearm_report:{source_digest}",
                disabled=busy or job_running or attempt_state == "generating",
            ):
                st.session_state.pop(operation_key, None)
                st.session_state.pop(completed_key, None)
                st.session_state.pop("report_error", None)
                st.rerun()
        else:
            # Clicking Generate report is the explicit paid action (owner decision, ADR 0024).
            can_generate = (
                not busy
                and not st.session_state.get("report_busy", False)
                and not job_running
                and load_live_environment is not None
                and capacity_available
                and bool(estimate is None or estimate.get("supported", True))
            )
            if st.button(
                "Generate report",
                key=f"generate_report:{source_digest}",
                disabled=not can_generate,
            ):
                assert load_live_environment is not None
                operation_id = st.session_state.get(operation_key)
                if not isinstance(operation_id, str):
                    operation_id = f"report-{source_digest}-{uuid.uuid4().hex}"
                    st.session_state[operation_key] = operation_id
                # Mark the operation consumed before any external work. A queued duplicate
                # click therefore cannot silently dispatch a second paid request.
                st.session_state[completed_key] = True
                st.session_state["report_busy"] = True
                try:
                    # Credentials are checked first, so a refused click freezes nothing.
                    controller = _make_live_report_controller(
                        directory,
                        load_live_environment=load_live_environment,
                        narrator_factory=narrator_factory,
                    )
                    # Freeze only on this explicit action, reusing a verified earlier
                    # preparation of these exact bytes.
                    prepared = reports.prepared_source(source, stopped=stopped)
                    frozen_id = str(prepared["report_id"])
                    _start_report_job(
                        "generate",
                        operation_id,
                        lambda progress: controller.generate(
                            frozen_id, operation_id, paid_opt_in=True, on_progress=progress
                        ),
                        "Report generation failed",
                    )
                    st.session_state.pop("report_error", None)
                except (ValueError, OSError, RuntimeError, KeyError, TypeError) as generation_error:
                    st.session_state["report_error"] = _safe_error(
                        "Report generation failed", generation_error
                    )
                finally:
                    st.session_state["report_busy"] = False
                st.rerun()
    else:
        st.caption(no_source_hint)
    if error := st.session_state.get("report_error"):
        st.error(error)

    selected_report_id = st.session_state.get("report_selected_id")
    if selected_report_id not in reports_by_id:
        return
    try:
        selected_report = reports.load_report(selected_report_id)
    except (ValueError, OSError, KeyError, TypeError):
        st.error(
            "The saved report cannot be verified. Its frozen source or report data is missing or changed."
        )
        return
    if not isinstance(selected_report, dict):
        st.error("The saved report has an invalid structure and cannot be displayed.")
        return
    report_source = selected_report.get("source") or {}
    if run_id is not None and report_source.get("run_id") not in {None, run_id}:
        st.info("Open a report generated from this recording, or select another recording.")
        return
    _render_report_retry(
        selected_report,
        directory,
        busy=busy,
        capacity_available=capacity_available,
        load_live_environment=load_live_environment,
        narrator_factory=narrator_factory,
    )
    _render_generated_report(selected_report)
    _render_frozen_evidence(reports, selected_report)
    if selected_report.get("state") == "complete":
        m4 = _is_m4_facts(selected_report.get("facts"))
        packages_key = f"m4_report:{selected_report_id}:packages"
        packages = st.session_state.get(packages_key) if m4 else None
        if packages is None:
            if m4:
                st.caption("Prepare complete offline packages when you want to download them.")
                if not st.button(
                    "Prepare offline report downloads", key=f"{packages_key}:prepare", disabled=busy
                ):
                    return
            from .report_exports import MAX_PACKAGE_BYTES, PackageTooLarge

            packages = {}
            for format_name in ("html", "markdown"):
                try:
                    packages[format_name] = reports.export_report(
                        selected_report_id, format=format_name
                    )
                except PackageTooLarge:
                    # The saved report is intact; only this portable package is too large.
                    st.warning(
                        f"The {format_name} package would exceed the "
                        f"{MAX_PACKAGE_BYTES // 1_000_000} MB portable limit; the saved report "
                        "remains available here."
                    )
                except (ValueError, OSError, KeyError, TypeError):
                    st.error(
                        "Report export cannot be verified. "
                        "Restore the saved report and its frozen evidence."
                    )
                    return
            if not packages:
                return
            if m4:
                st.session_state[packages_key] = packages
        st.caption(
            "Each ZIP contains the saved report and its local frozen evidence. "
            "Extract the whole package, then open report.html or report.md offline."
        )
        for format_name, label in (("html", "HTML"), ("markdown", "Markdown")):
            if format_name not in packages:
                continue
            st.download_button(
                f"Download {label} report package",
                data=packages[format_name],
                file_name=f"report-{selected_report_id}-{format_name}.zip",
                mime="application/zip",
                key=f"download_report:{selected_report_id}:{format_name}",
                on_click="ignore",
            )
