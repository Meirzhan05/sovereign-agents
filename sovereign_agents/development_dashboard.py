"""Read-only presentation of engine-owned domestic development evidence."""

from __future__ import annotations

from typing import Any

import streamlit as st

from .theme import section


def render_investment_options(turn: dict[str, Any]) -> None:
    options = [offer for offer in turn.get("offers", {}).values() if offer.get("kind") == "investment"]
    if not options:
        return
    st.write("**Investment options**")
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
    st.caption("Investing uses the turn instead of a trade, so it has no forecast or gap.")


def render_development_state(snapshot: dict[str, Any]) -> None:
    section("Investments")
    rows = [
        {"Country": state["name"], **project}
        for state in snapshot["countries"].values()
        for project in state.get("investments", [])
    ]
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.caption("No country has invested yet.")
    events = [
        event
        for event in snapshot.get("events", [])
        if "investment" in event.get("type", "")
    ]
    if events:
        with st.expander("When each investment was bought and started producing"):
            st.json(events)
