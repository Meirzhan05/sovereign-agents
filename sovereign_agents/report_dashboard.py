"""Thin, read-only presentation of prepared reporting facts."""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Callable

import streamlit as st

from .reporting import REPAIR_SCOPE_SECTION, ReportController, remaining_estimate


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


def _progress_reporter() -> Callable[[dict[str, Any]], None]:
    """Build a progress callback that survives preemption by a Streamlit rerun.

    A widget interaction raises a rerun at the next ``st.*`` call, which would
    leave the saved version unselected. Selecting it uses session state only and
    precedes every element call, so a preempted run still reopens its version.
    """
    placeholder: list[Any] = []

    def show_progress(progress: dict[str, Any]) -> None:
        identity = progress.get("report_id")
        if isinstance(identity, str) and identity:
            st.session_state["report_selected_id"] = identity
        if not placeholder:
            placeholder.append(st.empty())
        with placeholder[0].container():
            _render_section_progress(progress)

    return show_progress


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
    title: str = "M4 chronological evidence",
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
        st.subheader("M4 scenario")
        st.json(scenario)
    if completion is not None:
        st.subheader("M4 completion")
        st.json(completion)
    metrics = facts.get("metrics")
    adaptation = metrics.get("adaptation") if isinstance(metrics, dict) else None
    if isinstance(adaptation, dict):
        st.subheader("M4 adaptation evidence")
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
    st.subheader("M4 recorded evidence")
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
        "M4 evidence detail", list(stages), key=f"{key_prefix}:evidence"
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
    number = _select_m4_detail("M4 round detail", list(by_round), key=f"{key_prefix}:round")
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
        st.info("This saved report has no recovery plan. Generate a new report from its preview.")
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
    can_retry = not action_busy and capacity_available and load_live_environment is not None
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
        controller.retry(
            report_id, operation_id, paid_opt_in=True, on_progress=_progress_reporter()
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


def render_report_preview(
    directory: Path,
    *,
    source: bytes | None = None,
    snapshot: dict[str, Any] | None = None,
    busy: bool = False,
    load_live_environment: Callable[[], None] | None = None,
    narrator_factory: Callable[..., Any] | None = None,
) -> None:
    """Render factual previews and generated reports without paid work on rerun."""
    st.markdown('<p class="sa-step">Step 1 · Recorded facts</p>', unsafe_allow_html=True)
    st.caption("Factual preparation for reporting. No AI-written report or model request.")
    reports = ReportController(directory)
    run_id = snapshot["run_id"] if snapshot else None
    generation_source = source if (snapshot or {}).get("source_mode") == "live" else None
    capture_stopped = not busy and (snapshot or {}).get("status") == "ready"
    skipped_previews: list[dict[str, str]] = []
    try:
        saved = [
            preview
            for preview in reports.list_previews(run_id)
            if isinstance(preview, dict) and "preview_id" not in preview
        ]
        skipped_previews = list(getattr(reports, "skipped_versions", []))
    except (ValueError, OSError, KeyError, TypeError):
        saved = []
        st.error(
            "A saved preview or its frozen evidence is missing or changed. Restore its original files to reopen it."
        )
    _warn_skipped_versions(skipped_previews, kind="report version")
    if st.button(
        "Prepare factual preview",
        key="prepare_facts",
        disabled=busy or source is None or (snapshot or {}).get("source_mode") != "live",
    ):
        assert source is not None
        try:
            digest = hashlib.sha256(source).hexdigest()
            preview = next(
                (
                    version
                    for version in saved
                    if version["source"]["digest"] == digest
                    and (not capture_stopped or version.get("source_stopped") is True)
                ),
                None,
            )
            if preview is None:
                preview = reports.prepare(source, stopped=capture_stopped)
                saved.append(preview)
            st.session_state["report_preview_id"] = preview["report_id"]
            st.session_state.pop("report_preview_error", None)
        except (ValueError, OSError, KeyError, TypeError):
            st.session_state["report_preview_error"] = (
                "This recording could not be prepared. Load a supported, consistent recording and try again. Earlier saved previews are preserved."
            )
    if saved:
        versions = {version["report_id"]: version for version in saved}
        selected = st.selectbox(
            "Saved factual preview",
            list(versions),
            key=f"saved_fact_version:{run_id}",
            format_func=lambda identity: (
                f"{'Complete' if versions[identity]['source']['complete'] else 'Partial'} · "
                f"{versions[identity]['created_at'][:19]} · {identity[:8]}"
            ),
        )
        if st.button("Open saved factual preview", key="open_facts", disabled=busy):
            st.session_state["report_preview_id"] = selected
            st.session_state.pop("report_preview_error", None)
    if error := st.session_state.get("report_preview_error"):
        st.error(error)
    identity = st.session_state.get("report_preview_id")
    if not identity:
        st.info(
            "Factual inspection is optional. Generate from the current recording below, "
            "or prepare/open a preview to inspect its evidence first."
        )
        _render_saved_reports(
            reports,
            directory,
            run_id=run_id,
            preview=None,
            source=generation_source,
            stopped=capture_stopped,
            busy=busy,
            load_live_environment=load_live_environment,
            narrator_factory=narrator_factory,
            skipped_previews=skipped_previews,
        )
        return
    try:
        preview = reports.load_preview(identity)
    except (ValueError, OSError, KeyError, TypeError):
        st.error(
            "The saved preview cannot be verified. Its frozen evidence or facts are missing or changed."
        )
        return
    facts = preview["facts"]
    origin = preview["source"]
    if run_id is not None and origin["run_id"] != run_id:
        st.session_state.pop("report_preview_id", None)
        st.info("Open this recording's facts optionally, or generate its report below.")
        _render_saved_reports(
            reports,
            directory,
            run_id=run_id,
            preview=None,
            source=generation_source,
            stopped=capture_stopped,
            busy=busy,
            load_live_environment=load_live_environment,
            narrator_factory=narrator_factory,
            skipped_previews=skipped_previews,
        )
        return
    st.caption(
        f"{'Complete source' if origin['complete'] else 'Partial source'} · "
        f"{origin['rules_version']} · Run {origin['run_id'][:12]} · "
        f"Source status: {origin['status']} · Preparation: {preview['state']}."
    )
    if facts["stopping_point"]:
        stop = facts["stopping_point"]
        st.warning(
            _m4_feedback_stopping_message(facts, stop)
            or (
                f"Stopped at round {stop['round']}, {stop['pending_step']}. "
                "Only completed rounds contribute consumption and forecast scores."
            )
        )
    st.write(
        f"{facts['counts']['committed_choices']} committed choices; {facts['counts']['executions']} executed trades; {len([r for r in facts['rounds'] if r['complete']])} completed rounds."
    )
    metrics = facts["metrics"]
    st.dataframe(
        [
            {
                "Window": label,
                "Needs met": window.get("overall_fulfillment", window.get("energy_fulfillment")),
                "Execution forecast error": window["forecast_error"],
                "Eligible offers": window["forecast_count"],
                "Country-round samples": window.get(
                    "country_round_count", window.get("energy_count")
                ),
            }
            for label, window in (
                ("First four", metrics["early"]),
                ("Configured last four", metrics["late"]),
            )
        ],
        hide_index=True,
        width="stretch",
    )
    st.caption(
        f"Within-run comparison: {metrics['joint_status']}. Empty metric values are unavailable."
    )
    if _is_m4_facts(facts):
        _render_m4_fact_summary(facts)
        _render_m4_inspection(facts, key_prefix=f"m4_preview:{identity}")
    with st.expander("Official metrics and definitions"):
        for definition in facts["definitions"].values():
            st.caption(definition)
        st.json(facts["metrics"])
        st.json(facts["totals"])
    for round_fact in ([] if _is_m4_facts(facts) else facts["rounds"]):
        with st.expander(
            f"Round {round_fact['round']} · {'complete' if round_fact['complete'] else 'unfinished'}"
        ):
            st.write("Opening state before production")
            st.json(round_fact["opening"])
            if "investment_events" in round_fact:
                st.write("Investment purchases and maturity")
                st.json(round_fact["investment_events"])
            st.write("Production")
            st.json(round_fact["production"])
            for turn in round_fact["turns"]:
                action = (turn["choice"] or {}).get("action_id", "No committed choice")
                response = (
                    "No recipient response (domestic investment)"
                    if turn.get("action_kind") == "investment"
                    else "No recipient response (HOLD)"
                    if action == "HOLD"
                    else (turn["response"] or {}).get("decision", "No committed response")
                )
                st.write(
                    f"{turn['actor']}: {action} · {response}"
                    + (" · pending" if turn["pending"] else "")
                )
                if turn.get("action_kind") == "investment":
                    st.write("Domestic investment purchase and finite horizon")
                    st.json(
                        {"investment": turn["investment"], "horizon": turn["investment_horizon"]}
                    )
                    st.caption(
                        "Investment has no recipient response or immediate trade selection gap."
                    )
                elif turn.get("negotiation_stages"):
                    st.write("Bilateral negotiation chronology")
                    st.json(turn["negotiation_stages"])
                    st.write("Actual final transfer")
                    st.json(turn["transfer"])
                    st.caption(
                        f"Original execution forecast target: {turn['original_executed']}. "
                        "Final counter settlement is distinct from original direct execution."
                    )
                elif turn["offer"] and action != "HOLD":
                    offer = turn["offer"]
                    st.write(
                        f"{offer['direction']} {offer['quantity']} {offer['resource']} units "
                        f"with {offer['partner']} at {offer['unit_price']} credits/unit "
                        f"({offer['payment']} credits). "
                        f"Settlement: {'executed' if turn['executed'] is True else 'did not execute' if turn['executed'] is False else 'pending'}."
                    )
                if turn["comparator"] is not None:
                    st.caption(
                        f"Same-state numerical reference: {turn['comparator']['best_action']}; "
                        f"selection gap {turn['comparator']['selection_gap']:.6g}. "
                        "The numerical alternative was not executed."
                    )
                st.json(turn)
            if round_fact["consumption"] is None:
                st.caption(
                    "Consumption, shortages and closing state are unavailable for this unfinished round."
                )
            else:
                st.write("Consumption and shortages")
                st.json(round_fact["consumption"])
                st.write("Closing state")
                st.json(round_fact["closing"])
    with st.expander("Inspect frozen evidence"):
        st.caption(
            f"Source SHA-256: {origin['digest']}. Evidence resolves to the retained original recording."
        )
        if _is_m4_facts(facts):
            reference = _select_m4_detail(
                "Evidence reference",
                list(preview["references"]),
                key=f"fact_reference:{identity}",
                format_func=lambda value: preview["references"][value]["location"],
            )
        else:
            reference = st.selectbox(
                "Evidence reference",
                list(preview["references"]),
                key=f"fact_reference:{identity}",
                format_func=lambda value: preview["references"][value]["location"],
            )
        if reference is not None:
            st.json(reports.resolve_reference(identity, reference))
    with st.expander("Recorded request attempts"):
        st.caption(
            "Transport success alone is not a committed country choice. Forecast rationales and private internal reasoning were not recorded."
        )
        if _is_m4_facts(facts):
            attempts = {row["reference"]: row for row in facts["request_audit"]}
            st.dataframe(
                [
                    {key: row.get(key) for key in ("reference", "country", "stage", "status")}
                    for row in attempts.values()
                ],
                hide_index=True,
                width="stretch",
            )
            selected_attempt = _select_m4_detail(
                "Recorded request attempt", list(attempts), key=f"m4_preview:{identity}:attempt"
            )
            if selected_attempt is not None:
                st.json(attempts[selected_attempt])
        else:
            st.json(facts["request_audit"])

    _render_saved_reports(
        reports,
        directory,
        run_id=run_id,
        preview=preview,
        source=generation_source,
        stopped=capture_stopped,
        busy=busy,
        load_live_environment=load_live_environment,
        narrator_factory=narrator_factory,
        skipped_previews=skipped_previews,
    )


def _render_saved_reports(
    reports: ReportController,
    directory: Path,
    *,
    run_id: str | None,
    preview: dict[str, Any] | None,
    source: bytes | None,
    stopped: bool,
    busy: bool,
    load_live_environment: Callable[[], None] | None,
    narrator_factory: Callable[..., Any] | None,
    skipped_previews: list[dict[str, str]] | None = None,
) -> None:
    """Show durable generated versions and controls for an explicit paid action."""
    capacity_available = True
    try:
        capacity = reports.budget_capacity(directory.parent / "budget.json")
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, AttributeError):
        capacity = {"error": "Shared budget capacity is unavailable."}
    if capacity is None:
        st.text(
            "Shared spending ledger: uncapped policy; no numeric allowance until the first paid action"
        )
    elif (
        isinstance(capacity, dict)
        and capacity.get("remaining") is None
        and all(
            isinstance(capacity.get(key), (int, float)) for key in ("spent_estimate", "reserved")
        )
    ):
        st.text(
            f"Shared spending: uncapped (known estimate ${float(capacity['spent_estimate']):.3f}; "
            f"unknown reservations ${float(capacity['reserved']):.3f})"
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
        st.error(
            "Saved generated reports could not be loaded. Earlier factual previews remain available."
        )
        return
    already_shown = {item.get("report_id") for item in skipped_previews or []}
    _warn_skipped_versions(
        [
            item
            for item in getattr(reports, "skipped_versions", [])
            if item.get("report_id") not in already_shown
        ],
        kind="generated report version",
    )
    if not isinstance(saved_reports, list):
        saved_reports = []
    reports_by_id = {
        identity: item
        for item in saved_reports
        if isinstance(item, dict)
        and "preview_id" in item
        and (identity := _report_identity(item)) is not None
    }

    st.markdown('<p class="sa-step">Step 2 · AI-written report</p>', unsafe_allow_html=True)
    st.caption(
        "Generated prose is a separate, paid reporting step. Loading a saved version is offline and does not call a model."
    )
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
    preview_id = _report_identity(preview) if preview else None
    source_digest = hashlib.sha256(source).hexdigest() if source is not None else None
    action_identity = source_digest or preview_id
    if action_identity:
        try:
            estimator = ReportController(
                directory,
                narrator=_make_narrator(narrator_factory, build_client=False),
            )
            estimate_value = (
                estimator.estimate_source(source, stopped=stopped)
                if source is not None
                else estimator.estimate(str(preview_id))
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
                    st.caption(
                        f"Estimated reporting cost: USD {float(initial):.4f} initially; "
                        f"up to USD {float(maximum):.4f} {_repair_bound_text(estimate)}."
                    )
                    if isinstance(estimate.get("section_count"), int):
                        st.caption(
                            f"Planned bounded narration sections: {estimate['section_count']}. All recorded turns remain covered."
                        )

        operation_key = f"report_operation:{action_identity}"
        completed_key = f"report_completed_operation:{action_identity}"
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
            if attempt_state == "complete":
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
                key=f"rearm_report:{action_identity}",
                disabled=busy or attempt_state == "generating",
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
                and load_live_environment is not None
                and capacity_available
                and bool(estimate is None or estimate.get("supported", True))
            )
            if st.button(
                "Generate report",
                key=f"generate_report:{action_identity}",
                disabled=not can_generate,
            ):
                assert load_live_environment is not None
                operation_id = st.session_state.get(operation_key)
                if not isinstance(operation_id, str):
                    operation_id = f"report-{action_identity}-{uuid.uuid4().hex}"
                    st.session_state[operation_key] = operation_id
                # Mark the operation consumed before any external work. A queued duplicate
                # click therefore cannot silently dispatch a second paid request.
                st.session_state[completed_key] = True
                st.session_state["report_busy"] = True
                try:
                    if source is not None:
                        # Freeze only on this explicit action, reusing verified evidence
                        # when optional inspection already prepared these exact bytes.
                        prepared = next(
                            (
                                item
                                for item in reports.list_previews(run_id)
                                if "preview_id" not in item
                                and item["source"]["digest"] == source_digest
                                and (not stopped or item.get("source_stopped") is True)
                            ),
                            None,
                        )
                        if prepared is None:
                            prepared = reports.prepare(source, stopped=stopped)
                        preview_id = prepared["report_id"]
                    if preview_id is None:
                        raise ValueError("A validated frozen recording is required.")
                    controller = _make_live_report_controller(
                        directory,
                        load_live_environment=load_live_environment,
                        narrator_factory=narrator_factory,
                    )
                    generated = controller.generate(
                        preview_id,
                        operation_id,
                        paid_opt_in=True,
                        on_progress=_progress_reporter(),
                    )
                    new_id = _report_identity(generated) if isinstance(generated, dict) else None
                    if new_id is None:
                        raise ValueError("generated report did not return a report identity")
                    st.session_state["report_selected_id"] = new_id
                    st.session_state.pop("report_error", None)
                except (ValueError, OSError, RuntimeError, KeyError, TypeError) as generation_error:
                    st.session_state["report_error"] = _safe_error(
                        "Report generation failed", generation_error
                    )
                finally:
                    st.session_state["report_busy"] = False
                st.rerun()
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
