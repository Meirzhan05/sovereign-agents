"""Read-only presentation of recorded turns and live controller snapshots."""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

from .config import RESOURCES, EpisodeConfig, M1EpisodeConfig

Snapshot = dict[str, Any]
Turn = dict[str, Any]


def _error_labels(snapshot: Snapshot) -> tuple[str, str]:
    return {
        "settlement_error": (
            "Stopped · settlement failed",
            "Settlement stopped — use Retry failed stage",
        ),
        "interruption": (
            "Paused · interrupted stage",
            "Interrupted stage — use Retry failed stage",
        ),
    }.get(
        str((snapshot.get("error") or {}).get("kind", "")),
        ("Stopped · request failed", "Request stopped — use Retry failed stage"),
    )


def render_config_preview(config: EpisodeConfig | M1EpisodeConfig) -> None:
    """Display a validated scenario without creating or changing an episode."""
    m1 = isinstance(config, M1EpisodeConfig)
    st.caption(
        f"Synthetic scenario · rules {'M1' if m1 else 'v1'} · "
        f"configuration version {2 if m1 else 1} · {config.rounds} rounds · seed {config.seed}. "
        "Country names are case-study labels, not calibrated national statistics."
    )
    if m1:
        assert isinstance(config, M1EpisodeConfig)
        st.dataframe(
            [
                {
                    "Code": country.code,
                    "Country": country.name,
                    "Starting treasury": country.initial_credits,
                    **{
                        f"{resource.title()} {label}": values[resource]
                        for resource in RESOURCES
                        for label, values in (
                            ("reserve", country.initial_reserves),
                            ("production", country.production),
                            ("need", country.needs),
                        )
                    },
                }
                for country in config.countries
            ],
            hide_index=True,
            width="stretch",
        )
        st.dataframe(
            [
                {
                    "Resource": resource.title(),
                    "Production / round": sum(
                        country.production[resource] for country in config.countries
                    ),
                    "Need / round": sum(country.needs[resource] for country in config.countries),
                    "Starting reserves": sum(
                        country.initial_reserves[resource] for country in config.countries
                    ),
                    "Quantities": ", ".join(map(str, config.trade_grids[resource].quantities)),
                    "Prices / unit": ", ".join(map(str, config.trade_grids[resource].prices)),
                }
                for resource in RESOURCES
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        assert isinstance(config, EpisodeConfig)
        st.dataframe(
            [
                {
                    "Code": country.code,
                    "Country": country.name,
                    "Starting treasury": country.initial_credits,
                    "Energy reserve": country.initial_energy,
                    "Energy production": country.production,
                    "Energy need": country.need,
                }
                for country in config.countries
            ],
            hide_index=True,
            width="stretch",
        )
        st.caption(f"Energy quantities: {config.quantity}. Prices / unit: {config.prices}.")
    st.write(
        f"**Starting liquidity:** {sum(country.initial_credits for country in config.countries)} credits"
    )
    st.caption(
        "Matching aggregate supply and need does not guarantee feasible distribution or cooperation."
    )


def render_m1_country_state(snapshot: Snapshot) -> None:
    st.caption("M1 food-and-energy state at this checkpoint. Each resource has its own profile.")
    latest = snapshot["rounds"][-1]["countries"] if snapshot["rounds"] else {}
    countries = list(snapshot["countries"].items())
    for start in range(0, len(countries), 4):
        batch = countries[start : start + 4]
        for column, (code, state) in zip(st.columns(len(batch)), batch, strict=True):
            with column.container(border=True):
                st.markdown(f"#### {state['name']}")
                st.metric("Treasury (credits)", state["credits"])
                for resource in RESOURCES:
                    production, need = state["production"][resource], state["needs"][resource]
                    profile = "Importer" if production < need else "Exporter"
                    st.metric(f"{resource.title()} in reserve", state["reserves"][resource])
                    st.caption(
                        f"{resource.title()}: {profile}. Produces {production}; needs {need} per round."
                    )
                    if code in latest:
                        outcome = latest[code]
                        consumed = outcome["consumed"][resource]
                        st.progress(
                            consumed / need,
                            text=f"Last round {resource}: {consumed}/{need} needs met",
                        )
                        st.caption(
                            f"Last-round {resource} shortage: {outcome['shortfall'][resource]} units."
                        )


def render_m1_performance(snapshot: Snapshot) -> None:
    metrics = snapshot.get("metrics", {})
    for column, key, title in zip(
        st.columns(2), ("early", "late"), ("First four rounds", "Last four rounds"), strict=True
    ):
        window = metrics.get(key, {})
        with column:
            st.subheader(title)
            overall = window.get("overall_fulfillment")
            st.metric("Overall needs met", "Unavailable" if overall is None else f"{overall:.2%}")
            for resource in RESOURCES:
                fulfilled = window.get("fulfillment", {}).get(resource)
                st.metric(
                    f"{resource.title()} needs met",
                    "Unavailable" if fulfilled is None else f"{fulfilled:.2%}",
                )
            error = window.get("forecast_error")
            st.metric(
                "Execution forecast error", "Unavailable" if error is None else f"{error:.3f}"
            )
            st.caption(
                f"{window.get('country_round_count', 0)} country-rounds; "
                f"{window.get('resource_count', 0)} resource observations; "
                f"{window.get('forecast_count', 0)} observed offers."
            )
            st.dataframe(
                [
                    {
                        "Resource": resource.title(),
                        "Shortfall (units)": window.get("shortages", {}).get(resource, 0),
                        "Forecast MSE": window.get("forecast_by_resource", {})
                        .get(resource, {})
                        .get("error"),
                        "Observed offers": window.get("forecast_by_resource", {})
                        .get(resource, {})
                        .get("count", 0),
                    }
                    for resource in RESOURCES
                ],
                hide_index=True,
                width="stretch",
            )
    st.write(f"Descriptive joint comparison: **{metrics.get('joint_status', 'unavailable')}**")
    st.caption(
        "M1 joint improvement requires a complete episode, strictly higher overall needs met "
        "and strictly lower pooled forecast error on unrounded values."
    )
    st.dataframe(
        [
            {
                "Measure": "Overall needs met (late − early)",
                "Change": metrics.get("overall_improvement"),
            },
            *[
                {
                    "Measure": f"{resource.title()} needs met (late − early)",
                    "Change": metrics.get("resource_improvement", {}).get(resource),
                }
                for resource in RESOURCES
            ],
            {
                "Measure": "Forecast MSE reduction (early − late)",
                "Change": metrics.get("forecast_improvement"),
            },
        ],
        hide_index=True,
        width="stretch",
    )
    series = metrics.get("per_round", [])
    if series:
        st.line_chart(
            [
                {
                    "Round": row["round"],
                    "Overall fulfillment": row["overall_fulfillment"],
                    **{
                        f"{resource.title()} fulfillment": row["fulfillment"][resource]
                        for resource in RESOURCES
                    },
                }
                for row in series
            ],
            x="Round",
            y=["Overall fulfillment", "Food fulfillment", "Energy fulfillment"],
        )
        st.line_chart(
            [{"Round": row["round"], "Forecast error": row["forecast_error"]} for row in series],
            x="Round",
            y="Forecast error",
        )
        st.dataframe(
            [
                {
                    "Country": state["name"],
                    "Resource": resource.title(),
                    "Early fulfillment": metrics.get("early", {})
                    .get("per_country", {})
                    .get(code, {})
                    .get("fulfillment", {})
                    .get(resource),
                    "Late fulfillment": metrics.get("late", {})
                    .get("per_country", {})
                    .get(code, {})
                    .get("fulfillment", {})
                    .get(resource),
                }
                for code, state in snapshot["countries"].items()
                for resource in RESOURCES
            ],
            hide_index=True,
            width="stretch",
        )
    st.caption(
        "Descriptive within-run comparison: stocks, liquidity, offer mix and partner behavior "
        "change together. It does not isolate a causal memory effect. Empty samples are unavailable."
    )


def country_name(snapshot: Snapshot, code: str) -> str:
    return str(snapshot["countries"].get(code, {}).get("name", code))


def round_turns(snapshot: Snapshot, round_number: int) -> list[Turn]:
    turns = [turn for turn in snapshot["turns"] if turn["round"] == round_number]
    current = (snapshot.get("pending") or {}).get("current_turn")
    if current and current["round"] == round_number:
        turns.append(current)
    return turns


def offer_label(snapshot: Snapshot, offer: dict[str, Any]) -> str:
    if offer.get("action_id") == "HOLD":
        return "Hold — make no offer"
    direction = "Buy from" if offer["direction"] == "BUY" else "Sell to"
    resource = offer.get("resource", "energy")
    price = f" ({offer['unit_price']} credits/unit)" if "resource" in offer else ""
    return (
        f"{direction} {country_name(snapshot, offer['partner'])}: "
        f"{offer['quantity']} {resource} for {offer['payment']} credits{price}"
    )


def outcome_label(turn: Turn) -> str:
    choice = (turn.get("choice") or {}).get("action_id")
    response = turn.get("response") or {}
    if choice == "HOLD":
        return "Held"
    if turn.get("executed"):
        return "Trade settled"
    if response.get("decision") == "REJECT":
        return "Offer rejected"
    if response.get("decision") == "ACCEPT" and turn.get("executed") is False:
        return "Accepted · infeasible"
    return "In progress" if choice else "Preparing"


def _quote(explanation: str) -> str:
    if not explanation:
        return '<p class="exchange-note">No explanation was recorded.</p>'
    return f"<blockquote>{escape(explanation)}</blockquote>"


def render_exchange(snapshot: Snapshot, turn: Turn, position: int, *, active: bool = False) -> None:
    actor = turn["actor"]
    name = country_name(snapshot, actor)
    own = turn["before"][actor]
    choice = turn.get("choice") or {}
    action = choice.get("action_id")
    offer = turn["offers"].get(action, {})
    status = outcome_label(turn)
    state_class = "settled" if turn.get("executed") else "neutral"
    if snapshot["status"] == "error" and active:
        status = _error_labels(snapshot)[0]
        state_class = "failed"
    heading = offer_label(snapshot, offer) if action else "Reviewing possible offers"
    if "reserves" in own:
        context = (
            " · ".join(
                f"{own['reserves'][resource]} {resource} available, {own['needs'][resource]} needed"
                for resource in RESOURCES
            )
            + f" · {own['credits']} credits"
        )
    else:
        context = (
            f"{own['energy']} energy available · {own['need']} needed this round · "
            f"{own['credits']} credits"
        )
    initiator = (
        f'<section class="exchange-message"><h4>{escape(name)} · Offer decision</h4>'
        f'<p class="exchange-note">Stated reason</p>{_quote(choice.get("explanation", ""))}</section>'
        if action
        else '<p class="exchange-note">The country has not returned a decision yet.</p>'
    )
    response = turn.get("response")
    recipient = ""
    if action and action != "HOLD":
        partner = country_name(snapshot, offer["partner"])
        if response:
            decision = "Accept" if response["decision"] == "ACCEPT" else "Reject"
            recipient = (
                f'<section class="exchange-message reply"><h4>{escape(partner)} · {decision}</h4>'
                f'<p class="exchange-note">Stated reason</p>{_quote(response.get("explanation", ""))}</section>'
            )
        else:
            recipient = (
                f'<section class="exchange-message reply"><h4>{escape(partner)} · Response pending</h4>'
                "<p>The partner’s response has not been recorded yet.</p></section>"
            )
    probability = turn.get("chosen_probability")
    forecast = (
        f'<p class="exchange-forecast">{escape(name)} predicted a <strong>{probability:.0%}</strong> '
        "chance this offer would execute. Forecast recorded before the partner replied.</p>"
        if action and action != "HOLD" and probability is not None
        else ""
    )
    result = ""
    if action == "HOLD":
        result = "No offer sent. No partner request or resource transfer."
    elif turn.get("executed"):
        buyer, seller = (
            (actor, offer["partner"]) if offer["direction"] == "BUY" else (offer["partner"], actor)
        )
        result = (
            f"{country_name(snapshot, seller)} transferred {offer['quantity']} {offer.get('resource', 'energy')} to "
            f"{country_name(snapshot, buyer)}. {country_name(snapshot, buyer)} paid "
            f"{offer['payment']} credits to {country_name(snapshot, seller)}."
        )
    elif turn.get("executed") is False:
        result = (
            "The engine could not settle the accepted offer: affordability or resource reserves failed. "
            "No resources transferred."
            if response and response["decision"] == "ACCEPT"
            else "No resources transferred."
        )
    elif active and (snapshot.get("error") or {}).get("kind") == "settlement_error":
        result = "The accepted offer is retained. Settlement stopped without transfers; retry rechecks the same offer."
    footer = (
        f'<p class="exchange-result"><strong>Result</strong> {escape(result)}</p>' if result else ""
    )
    st.markdown(
        f'<article class="exchange"><header class="exchange-header">'
        f"<h3>Turn {position} · {escape(name)}</h3>"
        f'<span class="exchange-state {state_class}">{escape(status)}</span></header>'
        f'<p class="exchange-context">{escape(context)}</p>'
        f'<h3 class="exchange-offer">{escape(heading)}</h3>{forecast}'
        f'<div class="exchange-dialogue">{initiator}{recipient}</div>{footer}</article>',
        unsafe_allow_html=True,
    )


def render_turn_details(snapshot: Snapshot, turn: Turn) -> None:
    choice = (turn.get("choice") or {}).get("action_id")
    comparator = turn.get("comparator") or {}
    with st.expander("Forecasts and decision comparison"):
        best = comparator.get("best_action")
        if best:
            st.write("**Numerical reference:** " + offer_label(snapshot, turn["offers"][best]))
            st.write(f"**Selection gap:** {comparator['selection_gap']:.3f} payoff units")
        st.caption(
            "Expected payoff = execution forecast × payoff if settled. The reference uses the "
            "same stored forecasts; its alternative was not executed. A zero gap can include ties."
        )
        st.dataframe(
            [
                {
                    "Offer": offer_label(snapshot, offer),
                    "Execution forecast": turn["forecasts"].get(action),
                    "Payoff if settled": offer["payoff"],
                    "Expected payoff": comparator.get("expected_payoffs", {}).get(action),
                    "Chosen": action == choice,
                    "Reference": action == best,
                }
                for action, offer in turn["offers"].items()
            ],
            hide_index=True,
            width="stretch",
        )
    requests = [
        request
        for request in snapshot["requests"]
        if (request.get("observation") or {}).get("round") == turn["round"]
        and (
            (request["country"] == turn["actor"] and request["stage"] in {"forecast", "select"})
            or (
                request["stage"] == "respond"
                and (request.get("observation") or {}).get("offer", {}).get("initiator")
                == turn["actor"]
            )
        )
    ]
    with st.expander("What informed this decision and the exact model outputs"):
        observation = next(
            (request["observation"] for request in requests if request["stage"] == "select"),
            requests[0]["observation"] if requests else None,
        )
        if observation:
            history = observation.get("history", [])
            st.caption(
                f"Own state, public rules, and {len(history)} recent interactions were supplied. "
                "Other countries’ private balances and histories were not supplied."
            )
            if history:
                st.dataframe(
                    [
                        {
                            "Round": entry["round"],
                            "Role": "Made offer"
                            if entry["role"] == "initiator"
                            else "Received offer",
                            "Partner": country_name(snapshot, entry.get("partner", "")),
                            "Action": entry.get("action_id"),
                            "Settled": entry["executed"],
                            "Recorded reason": (
                                entry.get("decision") or entry.get("response") or {}
                            ).get("explanation", ""),
                        }
                        for entry in history
                    ],
                    hide_index=True,
                    width="stretch",
                )
            else:
                st.write("This country had no recent interactions in its observation.")
            st.write("**Exact observation supplied to the initiator**")
            st.json(observation, expanded=False)
        else:
            st.caption("No request for this turn has been recorded yet.")
        st.write("**Exact requests and model outputs for this exchange**")
        st.json(requests, expanded=False)


def render_round_end(snapshot: Snapshot, round_number: int) -> None:
    result = next((row for row in snapshot["rounds"] if row["round"] == round_number), None)
    if result:
        if snapshot.get("schema_version") == 2:
            st.write(f"**Round {round_number} finished · Resource flows**")
            st.dataframe(
                [
                    {
                        "Country": country_name(snapshot, code),
                        "Resource": resource,
                        "Opening reserve": state["opening_reserves"][resource],
                        "Produced": state["produced"][resource],
                        "Consumed": state["consumed"][resource],
                        "Need": state["needs"][resource],
                        "Shortfall": state["shortfall"][resource],
                        "Closing reserve": state["closing_reserves"][resource],
                    }
                    for code, state in result["countries"].items()
                    for resource in RESOURCES
                ],
                hide_index=True,
                width="stretch",
            )
            return
        summary = " · ".join(
            f"{country_name(snapshot, code)} {state['consumed']}/{state['need']}"
            for code, state in result["countries"].items()
        )
        st.write(f"**Round {round_number} finished · Energy needs met:** {summary}")
        shortages = [
            f"{country_name(snapshot, code)}: {state['shortfall']} energy"
            for code, state in result["countries"].items()
            if state["shortfall"]
        ]
        st.caption(
            "Shortages: " + "; ".join(shortages) if shortages else "No energy shortages this round."
        )


def render_progress(snapshot: Snapshot) -> None:
    pending = snapshot.get("pending") or {}
    turn = pending.get("current_turn")
    round_number: int = snapshot["round"]
    if not pending and snapshot["rounds"]:
        round_number = snapshot["rounds"][-1]["round"]
    actor = turn["actor"] if turn else None
    stages = {
        "forecast": "Forecasting which offers will execute",
        "select": "Choosing an offer using the recorded forecasts",
        "respond": "Waiting for the partner’s accept or reject decision",
        "ready": "Recording the turn and settling the round",
        "complete": "Run complete",
        "error": "Request stopped — use Retry failed stage",
    }
    stage = snapshot["stage"]
    label = stages.get(stage, "Preparing the round")
    if turn and turn.get("executed") is not None:
        label = outcome_label(turn)
    elif turn and turn.get("response"):
        label = "Partner replied · settling the offer"
    elif turn and turn.get("choice") and stage == "select":
        label = "Offer chosen"
    elif turn and turn.get("forecast_committed") and stage == "forecast":
        label = "Forecast recorded"
    if snapshot["status"] == "error":
        label = _error_labels(snapshot)[1]
    actor_text = country_name(snapshot, actor) + " · " if actor else ""
    st.subheader(f"Round {round_number} · {actor_text}{label}")
    st.caption(
        "Live activity · Updates as each request finishes. Explanations appear when returned by the model."
    )
    finished_turns = pending.get("turn_index", 0) + int(
        bool(turn and turn.get("executed") is not None)
    )
    finished = min(finished_turns, 4) / 4 if pending else 1.0
    st.progress(finished, text="Four primary country turns per round")
    if turn:
        render_exchange(snapshot, turn, pending.get("turn_index", 0) + 1, active=True)
    elif round_turns(snapshot, round_number):
        turns = round_turns(snapshot, round_number)
        render_exchange(snapshot, turns[-1], len(turns))
    render_round_end(snapshot, round_number)
