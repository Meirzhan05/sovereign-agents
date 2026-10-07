"""Read-only presentation of recorded turns and live controller snapshots."""

from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

Snapshot = dict[str, Any]
Turn = dict[str, Any]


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
    return (
        f"{direction} {country_name(snapshot, offer['partner'])}: "
        f"{offer['quantity']} energy for {offer['payment']} credits"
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
        status, state_class = "Stopped · request failed", "failed"
    heading = offer_label(snapshot, offer) if action else "Reviewing possible offers"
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
            f"{country_name(snapshot, seller)} transferred {offer['quantity']} energy to "
            f"{country_name(snapshot, buyer)}. {country_name(snapshot, buyer)} paid "
            f"{offer['payment']} credits to {country_name(snapshot, seller)}."
        )
    elif turn.get("executed") is False:
        result = (
            "The engine could not settle the accepted offer: affordability or energy reserves failed. "
            "No resources transferred."
            if response and response["decision"] == "ACCEPT"
            else "No resources transferred."
        )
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
        label = "Request stopped — use Retry failed stage"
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
