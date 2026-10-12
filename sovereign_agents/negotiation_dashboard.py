"""Literal presentation of bounded, recorded bilateral negotiations."""

from __future__ import annotations

from typing import Any

import streamlit as st


def render_negotiation_exchange(
    snapshot: dict[str, Any], turn: dict[str, Any], position: int, *, active: bool = False
) -> None:
    # Imported on use to keep the shared labels in the incumbent dashboard.
    from .dashboard import country_name, offer_label

    actor = turn["actor"]
    chosen = (turn.get("choice") or {}).get("action_id")
    original = turn["offers"][chosen]
    st.subheader(f"Turn {position} · {country_name(snapshot, actor)} · Trade negotiation")
    st.write("**Original offer:** " + offer_label(snapshot, original))
    probability = turn.get("chosen_probability")
    if probability is not None:
        st.caption(
            f"Recorded forecast: {probability:.0%} probability of direct settlement of these "
            "original terms, without a counteroffer."
        )
    st.text((turn.get("choice") or {}).get("explanation", ""))
    for message in turn.get("messages", []):
        st.write(
            f"**{country_name(snapshot, message['speaker'])} → "
            f"{country_name(snapshot, message['recipient'])}**"
        )
        st.text(message["text"] or "(Empty message recorded)")
    response = turn.get("response") or {}
    if response:
        st.write(f"**Recipient decision:** {response['decision']}")
        st.text(response.get("explanation", ""))
    if counter := turn.get("counter_offer"):
        st.write("**Counteroffer:** " + offer_label(snapshot, counter))
        final_response = turn.get("counter_response") or {}
        if final_response:
            st.write(f"**Initiator's final decision:** {final_response['decision']}")
            st.text(final_response.get("explanation", ""))
        else:
            st.info("The initiator's response to the counteroffer has not been recorded.")
    original_outcome = turn.get("original_executed")
    st.write(
        "**Original terms settled directly:** "
        + ("Pending" if original_outcome is None else "Yes" if original_outcome else "No")
    )
    if turn.get("executed") is True:
        st.success("Final trade settled: " + offer_label(snapshot, turn["final_offer"]))
    elif turn.get("executed") is False:
        st.write("**Final settlement:** No resources or trade payment transferred.")
    elif active and snapshot.get("error"):
        st.warning(
            "Negotiation stopped. The recorded forecasts, messages and decisions are retained."
        )
    st.caption(
        "Messages are recorded participant statements. Only validated engine terms can settle. "
        "A counteroffer means the original terms did not execute, even if revised terms later settle. "
        "The original-menu selection gap does not evaluate the whole bargaining policy."
    )
