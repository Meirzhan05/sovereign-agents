"""API-free display and export of M4 adaptation and matched-pair evidence."""

from __future__ import annotations

import json
from typing import Any

import streamlit as st

from .episode import EpisodeController
from .evaluation import compare_m4_recordings, measure


def _number(value: float | None) -> str:
    return "Unavailable" if value is None else f"{value:.3f}"


def render_adaptation_evidence(snapshot: dict[str, Any]) -> None:
    metrics = measure(snapshot)
    evidence = metrics.get("adaptation")
    if evidence is None:
        return
    st.subheader("Evidence around scenario events")
    st.caption(evidence["interpretation"])
    st.caption(evidence["objective_scope"])
    st.caption("Needs met uses consumed units divided by actual required units for each resource.")
    events = evidence["event_comparisons"]
    if not events:
        st.write("This stable recording has no external events.")
    else:
        applied = {
            event["event_id"]
            for event in snapshot.get("events", [])
            if event["type"] == "scenario_event"
        }
        st.dataframe(
            [
                {
                    "Event": item["event"]["id"],
                    "Round": item["event"]["round"],
                    "Country": item["event"]["country"],
                    "Resource": item["event"]["resource"],
                    "Change": item["event"]["type"],
                    "Before": item["event"]["before"],
                    "After": item["event"]["after"],
                    "Applied": item["event"]["id"] in applied,
                }
                for item in events
            ],
            hide_index=True,
            width="stretch",
        )
    for item in events:
        event = item["event"]
        with st.expander(
            f"{event['id']} · round {event['round']} · {event['country']} {event['resource']}"
        ):
            for label in ("before", "after"):
                window = item[label]
                st.write(f"**{label.title()} rounds:** {window['requested_rounds']}")
                st.caption(
                    f"Included economic rounds: {window['included_rounds']}; "
                    f"missing: {window['missing_rounds']}. "
                    f"{window['forecast_count']} original-offer forecasts; "
                    f"{window['selection_gap_count']} original-menu selection gaps."
                )
                if not window["available"]:
                    st.info("Comparison unavailable: all four economic rounds are required.")
                st.write("**Original-term forecast error:** " + _number(window["forecast_error"]))
                st.write(
                    "**Original-menu selection gap:** " + _number(window["mean_selection_gap"])
                )
                st.write(
                    f"**Final settled trades:** {window['final_settlement_count']} "
                    f"of {window['trade_attempt_count']} trade attempts"
                )
                st.dataframe(
                    [
                        {
                            "Resource": resource,
                            "Needs met": window["fulfillment"][resource],
                            "Consumed": window["consumed"][resource],
                            "Actual needs": window["needs"][resource],
                            "Shortfall": window["shortages"][resource],
                            "Forecast count": window["forecast_by_resource"][resource]["count"],
                            "Forecast error": window["forecast_by_resource"][resource]["error"],
                            "Final settled trades": window["settlement_by_resource"][resource][
                                "settled_count"
                            ],
                        }
                        for resource in ("food", "energy")
                    ],
                    hide_index=True,
                    width="stretch",
                )
            if item["other_events"]:
                st.warning(
                    "Other events in these windows: "
                    + "; ".join(
                        f"{other['event']['id']} in {', '.join(other['windows'])} "
                        f"(round {other['event']['round']})"
                        for other in item["other_events"]
                    )
                    + ". The measured change cannot be assigned exclusively to this event."
                )
            comparison = item["comparison"]
            st.table(
                [
                    {"Measure": label, "Change": _number(value)}
                    for label, value in (
                        ("Overall needs met (after − before)", comparison["overall_improvement"]),
                        (
                            "Forecast MSE reduction (before − after)",
                            comparison["forecast_improvement"],
                        ),
                        ("Selection gap (after − before)", comparison["selection_gap_change"]),
                        *(
                            (f"{resource.title()} needs met (after − before)", value)
                            for resource, value in comparison["resource_improvement"].items()
                        ),
                    )
                ]
            )
    st.download_button(
        "Export adaptation evidence",
        data=json.dumps({"run_id": snapshot.get("run_id"), "metrics": metrics}, indent=2),
        file_name=f"{snapshot.get('run_id', 'm4')}-adaptation.json",
        mime="application/json",
        key="export_m4_adaptation_evidence",
    )
    render_recording_pair()


def render_recording_pair() -> None:
    with st.expander("Compare stable and changing recordings"):
        st.caption(
            "Load two genuine recordings. Viewing and recalculating their evidence uses no model calls."
        )
        stable_file = st.file_uploader("Stable M4 recording", type=["json"], key="m4_pair_stable")
        changing_file = st.file_uploader(
            "Changing M4 recording", type=["json"], key="m4_pair_changing"
        )
        if stable_file is None or changing_file is None:
            return
        try:
            stable = EpisodeController.load_replay(
                stable_file.getvalue().decode("utf-8")
            ).snapshot()
            changing = EpisodeController.load_replay(
                changing_file.getvalue().decode("utf-8")
            ).snapshot()
            if stable["source_mode"] != "live" or changing["source_mode"] != "live":
                raise ValueError("Select recorded real-model runs for the public comparison.")
            pair = compare_m4_recordings(stable, changing)
        except (ValueError, TypeError, KeyError, UnicodeDecodeError) as error:
            st.error(f"Cannot compare these recordings: {error}")
            return
        if pair["matched"]:
            st.success(
                f"Starting conditions and turn order matched for rounds {pair['compared_rounds']}."
            )
        else:
            st.warning("Recordings are not matched: " + "; ".join(pair["mismatches"]))
        if not pair["contract_compatible"]:
            st.warning(
                "These recordings were produced under different contracts ("
                + "; ".join(pair["contract_differences"])
                + "). Their measurements are not directly comparable."
            )
        if not pair["measurement_compatible"]:
            st.warning(
                "These recording versions use different needs-met weighting. Each value retains "
                "its original measurement contract; shared starting conditions do not make "
                "those needs-met scores directly comparable."
            )
        st.caption(pair["interpretation"])
        st.caption(
            f"Unpaired economic rounds · stable: {pair['unpaired_rounds']['stable']}; "
            f"changing: {pair['unpaired_rounds']['changing']}."
        )
        st.dataframe(
            [
                {
                    "Recording": label,
                    "Window": name,
                    "Needs-met weighting": pair["measurement_basis"][label],
                    "Overall needs met": pair[f"{label}_metrics"][name].get("overall_fulfillment"),
                    "Forecast error": pair[f"{label}_metrics"][name]["forecast_error"],
                    "Forecast count": pair[f"{label}_metrics"][name]["forecast_count"],
                }
                for label in ("stable", "changing")
                for name in ("early", "late")
            ],
            hide_index=True,
            width="stretch",
        )
        st.download_button(
            "Export recording-pair evidence",
            data=json.dumps(pair, indent=2),
            file_name="m4-recording-pair.json",
            mime="application/json",
            key="export_m4_pair_evidence",
        )
