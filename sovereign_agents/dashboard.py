"""Read-only presentation of recorded turns and live controller snapshots."""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

from .config import RESOURCES, EpisodeConfig, M1EpisodeConfig
from .development_dashboard import (
    render_investment_options,
    render_investment_turn,
)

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
    configuration = config.as_dict()
    st.caption(
        f"Synthetic scenario · rules {configuration.get('rules_version', 'v1')} · "
        f"configuration version {configuration.get('version', 1)} · {config.rounds} rounds · seed {config.seed}. "
        "Country names are case-study labels, not calibrated national statistics."
    )
    if configuration.get("rules_version") in {"M3", "M4"}:
        st.write("**Bilateral negotiation rules · provisional protocol**")
        st.write(
            "Each trade carries a message of up to 280 characters. The recipient can accept, "
            "reject or counter once; the initiator then accepts or rejects the revised terms."
        )
    if configuration.get("rules_version") == "M4":
        st.write(f"**M4 {configuration['scenario']} conditions**")
        st.write(
            "Initial public profiles may become outdated. Affected countries observe their own "
            "changed conditions; event schedules remain researcher information."
        )
        if configuration.get("version") == 8:
            st.caption("Private strategy notebooks revise after completed exchanges, owner investments and each country’s round-end consumption and shortages.")
        elif configuration.get("notebook_policy"):
            st.caption(
                "Private notebooks revise after completed exchanges and owner investments. "
                "Round-end consumption feedback is the next implementation slice."
            )
        else:
            st.caption("This version predates private strategy notebooks.")
        st.caption(
            "Forecasts target direct settlement of the original offer. A counteroffer scores as "
            "nonexecution of those original terms, even if the revised trade settles."
        )
    if investment_rules := configuration.get("investment_rules"):
        st.write("**Domestic investment rules · provisional synthetic defaults**")
        st.write(
            f"Food or energy: {investment_rules['cost']} credits for "
            f"+{investment_rules['capacity_gain']} production per round after "
            f"{investment_rules['delay']} rounds. Investment replaces the primary trade."
        )
        st.caption(
            "Maturity precedes production. Late purchases remain legal and may produce no units "
            "within the episode. Current projects and capacity are private country information."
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


def met_fraction(consumed: float, need: float) -> float:
    """Share of a need that was met, kept within the range a progress bar accepts."""
    if need <= 0:
        return 1.0
    return min(max(consumed / need, 0.0), 1.0)


def render_m1_country_state(snapshot: Snapshot) -> None:
    rules = snapshot["config"].get("rules_version", "M1")
    st.caption(
        f"{rules} food-and-energy state at this checkpoint. Each resource has its own profile."
    )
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
                    decomposition = ""
                    if "underlying_production" in state:
                        decomposition = (
                            f" Underlying {state['underlying_production'][resource]} + "
                            f"investment gain {state['investment_production'][resource]} = effective {production}."
                        )
                    st.caption(
                        f"{resource.title()}: {profile}. Produces {production}; needs {need} per round."
                        + decomposition
                    )
                    if code in latest:
                        outcome = latest[code]
                        consumed = outcome["consumed"][resource]
                        # The round's recorded need: a condition event can have changed
                        # the current need since, and it must not rescale last round.
                        round_need = outcome.get("needs", {}).get(resource, need)
                        st.progress(
                            met_fraction(consumed, round_need),
                            text=f"Last round {resource}: {consumed}/{round_need} needs met",
                        )
                        st.caption(
                            f"Last-round {resource} shortage: {outcome['shortfall'][resource]} units."
                        )


def render_m1_performance(snapshot: Snapshot) -> None:
    metrics = snapshot.get("metrics", {})
    if snapshot.get("config", {}).get("rules_version") in {"M3", "M4"}:

        st.caption(
            "M3/M4 forecast error uses direct execution of original terms. Accepted counteroffers "
            "contribute to needs met, while their original offers score as not executed."
        )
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
                "Original-term forecast error"
                if snapshot.get("config", {}).get("rules_version") in {"M3", "M4"}

                else "Execution forecast error",
                "Unavailable" if error is None else f"{error:.3f}",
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
        "The joint improvement comparison requires a complete episode, strictly higher overall needs met "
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
    if metrics.get("adaptation"):
        from .m4_diagnostics_dashboard import render_adaptation_evidence

        render_adaptation_evidence(snapshot)


def country_name(snapshot: Snapshot, code: str) -> str:
    return str(snapshot["countries"].get(code, {}).get("name", code))


def round_turns(snapshot: Snapshot, round_number: int) -> list[Turn]:
    turns = [turn for turn in snapshot["turns"] if turn["round"] == round_number]
    current = (snapshot.get("pending") or {}).get("current_turn")
    if current and current["round"] == round_number:
        turns.append(current)
    return turns


def chronological_turn_rows(snapshot: Snapshot) -> list[dict[str, Any]]:
    rows = []
    for turn in snapshot["turns"]:
        choice = (turn.get("choice") or {}).get("action_id", "HOLD")
        original = turn["offers"].get(choice, {})
        final = turn.get("final_offer") or original
        rows.append(
            {
                "Round": turn["round"],
                "Country": turn["actor"],
                "Choice": choice,
                "Response": (turn.get("response") or {}).get("decision"),
                "Executed": turn.get("executed"),
                "Resource": original.get("resource", "energy" if choice != "HOLD" else ""),
                "Resource units": final.get("quantity", 0),
                "Offered payment": final.get("payment", 0),
                "Actual trade payment": final.get("payment", 0) if turn.get("executed") else 0,
                **(
                    {"Investment cost": (turn.get("investment") or {}).get("cost")}
                    if snapshot.get("schema_version") in (3, 4, 5, 6, 7, 8)
                    else {}
                ),
                **(
                    {
                        "Final response": (turn.get("counter_response") or {}).get("decision"),
                        "Original terms executed": turn.get("original_executed"),
                        "Original resource units": original.get("quantity", 0),
                    }
                    if snapshot.get("schema_version") in (4, 5, 6, 7, 8)
                    else {}
                ),
            }
        )
    return rows


def offer_label(snapshot: Snapshot, offer: dict[str, Any]) -> str:
    if offer.get("action_id") == "HOLD":
        return "Hold — make no offer"
    if offer.get("kind") == "investment":
        return f"Invest in {offer['resource']} production for {offer['cost']} credits"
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
    if choice and choice.startswith("INVEST_"):
        return "Investment purchased" if turn.get("investment") else "Investment selected"
    if response.get("decision") == "COUNTER":
        if turn.get("executed"):
            return "Counteroffer settled"
        if (turn.get("counter_response") or {}).get("decision") == "REJECT":
            return "Counteroffer rejected"
        return "Counteroffer pending"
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
    if offer.get("kind") == "investment":
        render_investment_turn(snapshot, turn, position, active=active)
        return
    if snapshot.get("schema_version") in (4, 5, 6, 7, 8) and action and action != "HOLD":
        from .negotiation_dashboard import render_negotiation_exchange

        render_negotiation_exchange(snapshot, turn, position, active=active)
        return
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
    from .notebook_dashboard import render_choice_notebook

    render_choice_notebook(snapshot, turn)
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
        if snapshot.get("schema_version") in (4, 5, 6, 7, 8):
            st.caption(
                "M3 evaluates direct execution of original terms. The reference does not score "
                "counter acceptance or the full bargaining policy."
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
                if offer.get("kind") != "investment"
            ],
            hide_index=True,
            width="stretch",
        )
        render_investment_options(turn)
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
                            "Role": "Domestic investment"
                            if entry.get("kind") == "investment"
                            else "Made offer"
                            if entry.get("role") == "initiator"
                            else "Received offer",
                            "Partner": country_name(snapshot, entry.get("partner", "")),
                            "Action": entry.get("action_id"),
                            "Settled": entry.get("executed"),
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
    if snapshot.get("schema_version") not in (1, 2, 3, 4, 5, 6, 7, 8):
        st.error("Resource flows are unavailable for this unsupported recording version.")
        return
    result = next((row for row in snapshot["rounds"] if row["round"] == round_number), None)
    if result:
        if snapshot.get("schema_version") in (2, 3, 4, 5, 6, 7, 8):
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
        "respond": "Waiting for the partner’s negotiation response",
        "revise_notebook": "Revising a private strategy notebook",
        "ready": "Recording the turn and settling the round",
        "complete": "Run complete",
        "error": "Request stopped — use Retry failed stage",
    }
    stage = snapshot["stage"]
    if stage == "select" and snapshot["config"].get("investment_rules"):
        stages["select"] = "Choosing a trade, domestic investment or hold"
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
    total_turns = len(snapshot["countries"])
    finished = min(finished_turns, total_turns) / total_turns if pending else 1.0
    st.progress(finished, text=f"{total_turns} primary country turns per round")
    if turn:
        render_exchange(snapshot, turn, pending.get("turn_index", 0) + 1, active=True)
    elif round_turns(snapshot, round_number):
        turns = round_turns(snapshot, round_number)
        render_exchange(snapshot, turns[-1], len(turns))
    render_round_end(snapshot, round_number)
