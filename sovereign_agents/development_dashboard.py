"""Read-only presentation of engine-owned domestic development evidence."""

from __future__ import annotations

from typing import Any

import streamlit as st


def render_investment_turn(
    snapshot: dict[str, Any], turn: dict[str, Any], position: int, *, active: bool = False
) -> None:
    actor = turn["actor"]
    choice = turn.get("choice") or {}
    terms = turn["offers"][choice["action_id"]]
    project = turn.get("investment") or {}
    st.subheader(f"Turn {position} · {snapshot['countries'][actor]['name']} · Domestic investment")
    st.write(
        f"Invest {terms['cost']} credits in {terms['resource']} production: "
        f"+{terms['capacity_gain']} unit per round, first productive round {terms['maturity_round']}."
    )
    st.text(choice.get("explanation", ""))
    if project.get("applied"):
        st.success(f"Purchase recorded. First productive round: {terms['maturity_round']}.")
    elif active and snapshot.get("error"):
        st.warning("The selected investment is retained. Its purchase has not completed.")
    else:
        st.info("Investment selected; purchase pending.")
    st.caption(
        f"{terms['remaining_production_rounds']} productive rounds remain in this episode; "
        f"{terms['additional_production_units']} additional units are scheduled. "
        "Additional production does not guarantee additional consumption or payoff. "
        "Trade selection gap is unavailable for a domestic investment."
    )


def render_investment_options(turn: dict[str, Any]) -> None:
    options = [offer for offer in turn.get("offers", {}).values() if offer.get("kind") == "investment"]
    if not options:
        return
    st.write("**Domestic options over the remaining episode**")
    st.dataframe(
        [
            {
                "Resource": option["resource"],
                "Cost (credits)": option["cost"],
                "Production increase / round": option["capacity_gain"],
                "First productive round": option["maturity_round"],
                "Productive rounds remaining": option["remaining_production_rounds"],
                "Additional production units": option["additional_production_units"],
            }
            for option in options
        ],
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Investment replaces the primary trade opportunity. It receives no execution forecast "
        "or immediate trade payoff score. Production potential is separate from observed needs met."
    )


def render_development_state(snapshot: dict[str, Any]) -> None:
    st.subheader("Domestic development")
    st.caption(
        "Researcher view of current projects. Countries receive only their own current capacity "
        "and projects; public profiles describe initial production."
    )
    rows = [
        {"Country": state["name"], **project}
        for state in snapshot["countries"].values()
        for project in state.get("investments", [])
    ]
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info("No domestic investments have been purchased.")
    events = [
        event
        for event in snapshot.get("events", [])
        if "investment" in event.get("type", "")
    ]
    if events:
        with st.expander("Purchase and maturity chronology"):
            st.json(events)
