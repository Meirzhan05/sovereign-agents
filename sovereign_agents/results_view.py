"""Results: the run's answer to the research question, read from recorded metrics.

The page leads with the agreed within-run comparison (first four rounds against
the last four), then splits the question in two: were the forecasts accurate,
and did each country act on its own forecasts? Everything is computed from the
recorded snapshot; nothing here calls a model or changes the engine.
"""

from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import Any

import altair as alt
import streamlit as st

from .dashboard import country_name
from .situation_room import (
    RESOURCE_COLOURS,
    choice_check,
    condition_events,
    event_text,
    matches_own_best,
)
from .theme import section

Snapshot = dict[str, Any]

INK, INK_2, ACCENT = "#142231", "#4A5B6B", "#3E63DD"


def _resources(snapshot: Snapshot) -> tuple[str, ...]:
    first: dict[str, Any] = next(iter(snapshot["countries"].values()), {})
    return tuple(first["reserves"]) if "reserves" in first else ("energy",)


def _needs(window: dict[str, Any]) -> float | None:
    return window.get("overall_fulfillment", window.get("energy_fulfillment"))


def _resource_needs(window: dict[str, Any], resource: str) -> float | None:
    if "fulfillment" in window:
        return window["fulfillment"].get(resource)
    return window.get("energy_fulfillment") if resource == "energy" else None


def _percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def _decimal(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}"


def windows(snapshot: Snapshot) -> tuple[set[int], set[int]]:
    """The agreed comparison windows: the first four and the configured last four rounds."""
    total = int(snapshot["config"]["rounds"])
    return set(range(1, 5)), set(range(total - 3, total + 1)) if total >= 8 else set()


def full_window(window: Any) -> dict[str, Any]:
    """A comparison window's measures, or none until all four of its rounds are complete."""
    if isinstance(window, dict) and window.get("completed_rounds", 0) >= 4:
        return window
    return {}


def choice_record(snapshot: Snapshot, rounds: set[int] | None = None) -> dict[str, Any]:
    """How often countries picked their best option by their own forecasts.

    Near-ties (gaps under the display precision) count as the best option, as in
    Watch; only a visible gap is a worse pick.
    """
    completed = {record["round"] for record in snapshot.get("rounds", [])}
    gaps = [
        gap
        for turn in snapshot.get("turns", [])
        if turn["round"] in completed and (rounds is None or turn["round"] in rounds)
        if (gap := choice_check(turn)) is not None
    ]
    return {
        "best": sum(1 for gap in gaps if matches_own_best(gap)),
        "count": len(gaps),
        "mean_gap": sum(gaps) / len(gaps) if gaps else None,
    }


def _real_world(snapshot: Snapshot) -> bool:
    return snapshot.get("schema_version") == 11


def _gap_share(turn: dict[str, Any]) -> float | None:
    share = (turn.get("comparator") or {}).get("selection_gap_share")
    return None if share is None else float(share)


def _per_round_gap(snapshot: Snapshot) -> dict[int, float]:
    """Average choice gap per completed round, on the same basis as choice_record.

    Version 11 gaps are in $ thousand and differ by commodity by orders of magnitude, so
    its rounds average the recorded unit-free share instead (ADR 0041 Decision 6).
    """
    completed = {record["round"] for record in snapshot.get("rounds", [])}
    by_round: dict[int, list[float]] = {}
    measure = _gap_share if _real_world(snapshot) else choice_check
    for turn in snapshot.get("turns", []):
        gap = measure(turn)
        if gap is not None and turn["round"] in completed:
            by_round.setdefault(turn["round"], []).append(gap)
    return {number: sum(values) / len(values) for number, values in by_round.items()}


# ---------------------------------------------------------------- headline


def verdict(joint_status: str, total_rounds: int | None = None) -> tuple[str, str]:
    """(tone, sentence) for the agreed two-measure comparison."""
    if joint_status == "unavailable" and total_rounds is not None and total_rounds >= 8:
        # The evaluator also reports "unavailable" when a window has no scored offers.
        return (
            "waiting",
            "The first and last four rounds cannot be compared: one of them has no scored offers.",
        )
    return {
        "met": ("good", "Both measures improved from the first four rounds to the last four."),
        "unmet": (
            "mixed",
            "Not both measures improved from the first four rounds to the last four.",
        ),
        "incomplete": ("waiting", "Finish every round to compare the first four with the last four."),
    }.get(joint_status, ("waiting", "This run is too short to compare its first and last four rounds."))


def _delta(before: float | None, after: float | None, *, percent: bool, lower_is_better: bool) -> str:
    if before is None or after is None:
        return ""
    change = after - before
    better = change < 0 if lower_is_better else change > 0
    tone = "good" if better else "bad" if change else ""
    text = f"{change * 100:+.1f} pts" if percent else f"{change:+.3f}"
    return f'<span class="rs-delta {tone}">{text}</span>'


def _stat(label: str, before: str, after: str, delta: str, note: str) -> str:
    return (
        f'<div class="rs-stat"><p class="rs-stat-label">{escape(label)}</p>'
        f'<p class="rs-stat-value"><span>{before}</span><i>→</i><b>{after}</b>{delta}</p>'
        f'<p class="rs-stat-note">{escape(note)}</p></div>'
    )


def headline_html(snapshot: Snapshot) -> str:
    metrics = snapshot.get("metrics", {})
    # A window shows values only once its four rounds are complete, so a partial
    # last window is never presented as the agreed comparison.
    early, late = full_window(metrics.get("early")), full_window(metrics.get("late"))
    first, last = windows(snapshot)
    early_choice, late_choice = choice_record(snapshot, first), choice_record(snapshot, last)
    tone, sentence = verdict(
        str(metrics.get("joint_status", "unavailable")), int(snapshot["config"]["rounds"])
    )

    def picks(record: dict[str, Any], window: dict[str, Any]) -> str:
        return f"{record['best']}/{record['count']}" if window and record["count"] else "—"

    stats = [
        _stat(
            "Needs met",
            _percent(_needs(early)),
            _percent(_needs(late)),
            _delta(_needs(early), _needs(late), percent=True, lower_is_better=False),
            "Share of needs covered, all five series"
            if _real_world(snapshot)
            else "Share of food and energy needs covered",
        ),
        _stat(
            "Forecast error",
            _decimal(early.get("forecast_error")),
            _decimal(late.get("forecast_error")),
            _delta(
                early.get("forecast_error"), late.get("forecast_error"),
                percent=False, lower_is_better=True,
            ),
            "Lower is better · 0 is a perfect forecast",
        ),
        _stat(
            "Picked own best option",
            picks(early_choice, early),
            picks(late_choice, late),
            "",
            "Choices that matched the country’s own forecasts; near-ties count",
        ),
    ]
    return (
        f'<section class="rs-head {tone}"><p class="rs-kicker">First four rounds → last four rounds</p>'
        f'<p class="rs-verdict">{escape(sentence)}</p>'
        f'<div class="rs-stats">{"".join(stats)}</div></section>'
    )


# ---------------------------------------------------------------- charts


def round_chart(
    snapshot: Snapshot,
    series: Mapping[str, Mapping[int, float | None]],
    colours: dict[str, str],
    *,
    y_title: str,
    y_format: str,
    y_domain: tuple[float, float] | None = None,
) -> Any:
    """A per-round line chart with the comparison windows shaded and condition changes marked."""
    total = int(snapshot["config"]["rounds"])
    first, last = windows(snapshot)
    rows = [
        {"Round": number, "Series": label, "Value": value}
        for label, values in series.items()
        for number, value in sorted(values.items())
        if value is not None
    ]
    x = alt.X(
        "Round:Q",
        scale=alt.Scale(domain=[0.5, total + 0.5], nice=False),
        axis=alt.Axis(values=list(range(1, total + 1)), format="d", grid=False, title="Round"),
    )
    y_scale = alt.Scale(domain=list(y_domain)) if y_domain else alt.Scale(zero=True)
    shading = [
        {"start": min(numbers) - 0.5, "end": max(numbers) + 0.5, "Window": label}
        for label, numbers in (("First four", first), ("Last four", last))
        if numbers
    ]
    layers: list[Any] = []
    if shading:
        band = alt.Chart(alt.Data(values=shading))
        layers.append(
            band.mark_rect(color="#E9EDF3", opacity=0.7).encode(
                x=alt.X("start:Q", scale=alt.Scale(domain=[0.5, total + 0.5], nice=False)),
                x2="end:Q",
                tooltip=[alt.Tooltip("Window:N")],
            )
        )
    events = [
        {"Round": event["round"], "Change": event_text(snapshot, event)}
        for event in condition_events(snapshot)
    ]
    if events:
        layers.append(
            alt.Chart(alt.Data(values=events))
            .mark_rule(color="#8E4EC6", strokeDash=[4, 3], strokeWidth=1.5)
            .encode(x=alt.X("Round:Q"), tooltip=[alt.Tooltip("Round:Q"), alt.Tooltip("Change:N")])
        )
    labels = list(series)
    layers.append(
        alt.Chart(alt.Data(values=rows))
        .mark_line(point=alt.OverlayMarkDef(size=36), strokeWidth=2.2)
        .encode(
            x=x,
            y=alt.Y("Value:Q", title=y_title, scale=y_scale, axis=alt.Axis(format=y_format)),
            color=alt.Color(
                "Series:N",
                scale=alt.Scale(domain=labels, range=[colours[label] for label in labels]),
                legend=alt.Legend(orient="top", title=None) if len(labels) > 1 else None,
            ),
            tooltip=[
                alt.Tooltip("Round:Q"),
                alt.Tooltip("Series:N"),
                alt.Tooltip("Value:Q", format=y_format),
            ],
        )
    )
    return alt.layer(*layers).properties(height=240)


def _chart_note(snapshot: Snapshot) -> str:
    parts = ["Shaded: the first and last four rounds"]
    if condition_events(snapshot):
        parts.append("dashed purple: a condition change")
    return " · ".join(parts) + "."


# ---------------------------------------------------------------- page


def render_results(snapshot: Snapshot) -> None:
    metrics = snapshot.get("metrics", {})
    per_round = metrics.get("per_round", [])
    resources = _resources(snapshot)
    st.markdown(headline_html(snapshot), unsafe_allow_html=True)
    if not per_round:
        st.info("Results appear after the first round finishes.")
        return

    forecasts, choices = st.columns(2, gap="large")
    with forecasts:
        section("Were the forecasts right?")
        st.caption(
            "Before each offer, the country predicts the chance it goes through as proposed. "
            "Error is the squared miss: 0 is perfect; always guessing 50% scores 0.25."
        )
        st.altair_chart(
            round_chart(
                snapshot,
                {"Forecast error": {row["round"]: row.get("forecast_error") for row in per_round}},
                {"Forecast error": ACCENT},
                y_title="Forecast error",
                y_format=".2f",
            ),
            width="stretch",
        )
    with choices:
        section("Did they act on their own forecasts?")
        st.caption(
            "Expected payoff of the country’s best option, by its own forecasts, minus that "
            "of the option it picked. 0 means it picked its best."
            + (
                " Version 11: each gap is divided by the largest absolute payoff in its menu, "
                "a unit-free share; gaps per commodity in $ million are in the Report tab."
                if _real_world(snapshot)
                else ""
            )
        )
        st.altair_chart(
            round_chart(
                snapshot,
                {"Choice gap": _per_round_gap(snapshot)},
                {"Choice gap": INK_2},
                y_title="Average gap share" if _real_world(snapshot) else "Average gap",
                y_format=".2f" if _real_world(snapshot) else ".1f",
            ),
            width="stretch",
        )

    section("Needs met each round")
    needs_series = {
        "All needs": {row["round"]: _needs(row) for row in per_round},
        **(
            {
                f"{resource.title()}": {
                    row["round"]: _resource_needs(row, resource) for row in per_round
                }
                for resource in resources
            }
            if len(resources) > 1
            else {}
        ),
    }
    st.altair_chart(
        round_chart(
            snapshot,
            needs_series,
            {"All needs": INK, **{resource.title(): RESOURCE_COLOURS[resource] for resource in resources}},
            y_title="Needs met",
            y_format=".0%",
            y_domain=(0, 1),
        ),
        width="stretch",
    )
    st.caption(_chart_note(snapshot))

    section("By country")
    st.dataframe(country_rows(snapshot), hide_index=True, width="stretch")

    with st.expander("All measures, first four vs last four"):
        st.dataframe(measure_rows(snapshot), hide_index=True, width="stretch")
    if metrics.get("adaptation"):
        from .m4_diagnostics_dashboard import render_adaptation_evidence

        section("Before and after each condition change")
        render_adaptation_evidence(snapshot)
    st.caption(
        "A descriptive comparison within one run. Stocks, prices and partner behavior change "
        "together, so a difference here is not proof of learning."
    )


def country_rows(snapshot: Snapshot) -> list[dict[str, Any]]:
    metrics = snapshot.get("metrics", {})
    resources = _resources(snapshot)
    rows = []
    for code, state in snapshot["countries"].items():
        early = full_window(metrics.get("early")).get("per_country", {}).get(code)
        late = full_window(metrics.get("late")).get("per_country", {}).get(code)
        row: dict[str, Any] = {"Country": country_name(snapshot, code), "Credits": state.get("credits")}
        for resource in resources:
            row[f"{resource.title()} needs met, first → last four"] = (
                f"{_percent(_country_needs(early, resource))} → "
                f"{_percent(_country_needs(late, resource))}"
            )
        shortfall = 0
        for record in snapshot.get("rounds", []):
            short = record["countries"].get(code, {}).get("shortfall", 0)
            shortfall += sum(short.values()) if isinstance(short, dict) else int(short)
        row["Units short, all rounds"] = shortfall
        own = [turn for turn in snapshot.get("turns", []) if turn["actor"] == code]
        record = choice_record({**snapshot, "turns": own})
        row["Picked own best option, all rounds"] = (
            f"{record['best']}/{record['count']}" if record["count"] else "—"
        )
        rows.append(row)
    return rows


def _country_needs(window: Any, resource: str) -> float | None:
    if window is None:
        return None
    if isinstance(window, (int, float)):
        return float(window) if resource == "energy" else None
    return (window.get("fulfillment") or {}).get(resource)


def measure_rows(snapshot: Snapshot) -> list[dict[str, Any]]:
    metrics = snapshot.get("metrics", {})
    early, late = full_window(metrics.get("early")), full_window(metrics.get("late"))
    first, last = windows(snapshot)
    resources = _resources(snapshot)
    empty = {"best": 0, "count": 0, "mean_gap": None}
    early_choice = choice_record(snapshot, first) if early else empty
    late_choice = choice_record(snapshot, last) if late else empty

    def row(label: str, before: str, after: str) -> dict[str, str]:
        return {"Measure": label, "First four rounds": before, "Last four rounds": after}

    rows = [row("Needs met (all)", _percent(_needs(early)), _percent(_needs(late)))]
    if len(resources) > 1:
        rows += [
            row(
                f"{resource.title()} needs met",
                _percent(_resource_needs(early, resource)),
                _percent(_resource_needs(late, resource)),
            )
            for resource in resources
        ]
    if "needs_met_upper_bound" in early or "needs_met_upper_bound" in late:
        # Version 9 has a world deficit: compare needs met with this upper bound
        # (ADR 0032). It ignores the trading rules, so it may not be reachable.
        rows += [
            row(
                f"{resource.title()} needs met, upper bound",
                _percent((early.get("needs_met_upper_bound") or {}).get(resource)),
                _percent((late.get("needs_met_upper_bound") or {}).get(resource)),
            )
            for resource in resources
        ]
        rows += [
            row(
                f"{resource.title()} units discarded",
                str((early.get("discarded") or {}).get(resource, "—")),
                str((late.get("discarded") or {}).get(resource, "—")),
            )
            for resource in resources
        ]
    rows += [
        row(
            f"{resource.title()} units short",
            str((early.get("shortages") or {}).get(resource, "—")),
            str((late.get("shortages") or {}).get(resource, "—")),
        )
        for resource in resources
        if "shortages" in early or "shortages" in late
    ]
    rows.append(
        row("Forecast error (all offers)", _decimal(early.get("forecast_error")), _decimal(late.get("forecast_error")))
    )
    if len(resources) > 1:
        rows += [
            row(
                f"Forecast error ({resource})",
                _decimal(((early.get("forecast_by_resource") or {}).get(resource) or {}).get("error")),
                _decimal(((late.get("forecast_by_resource") or {}).get(resource) or {}).get("error")),
            )
            for resource in resources
        ]
    rows += [
        row("Offers scored", str(early.get("forecast_count", 0)), str(late.get("forecast_count", 0))),
        row(
            "Picked own best option",
            f"{early_choice['best']}/{early_choice['count']}",
            f"{late_choice['best']}/{late_choice['count']}",
        ),
        row("Average choice gap", _decimal(early_choice["mean_gap"]), _decimal(late_choice["mean_gap"])),
    ]
    return rows
