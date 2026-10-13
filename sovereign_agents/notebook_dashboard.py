"""API-free researcher inspection of private country notebook versions."""

from __future__ import annotations

import json
from difflib import unified_diff
from typing import Any

import streamlit as st

from .notebooks import NOTEBOOK_LABEL


def render_choice_notebook(snapshot: dict[str, Any], turn: dict[str, Any]) -> None:
    if "notebooks" not in snapshot:
        return
    selections = [
        (index, request) for index, request in enumerate(snapshot["requests"])
        if request["stage"] == "select" and request.get("status") == "ok"
        and (request.get("observation") or {}).get("country") == turn["actor"]
        and (request.get("observation") or {}).get("round") == turn["round"]
    ]
    if not selections:
        return
    index, request = selections[-1]
    notebook = request["observation"]["strategy_notebook"]
    with st.expander("Strategy notebook supplied to this choice"):
        st.caption(NOTEBOOK_LABEL + "; current state and legal rules take precedence.")
        if notebook is None:
            st.write("No notebook had been accepted before this choice.")
        else:
            previous = [item for item in snapshot["notebook_revisions"]
                        if item["country"] == turn["actor"] and item["request_index"] < index]
            st.caption(f"Accepted version {previous[-1]['version']}")
            for field in ("beliefs", "plan", "uncertainties"):
                # Model-written text is shown literally: Markdown would turn $...$ into
                # LaTeX and fetch remote images from an agent-chosen URL.
                st.markdown(f"**{field.title()}**")
                st.text(notebook[field])
            st.caption("Observed evidence: " + (", ".join(notebook["evidence_refs"]) or "none cited"))


def render_notebooks(snapshot: dict[str, Any]) -> None:
    st.subheader("Private strategy notebooks")
    st.caption(
        f"{NOTEBOOK_LABEL}. Evidence references certify what the country observed, "
        "not whether its interpretation is correct. Current state and legal rules take precedence."
    )
    if "notebooks" not in snapshot:
        st.info("This recording predates strategy notebooks; no revisions have been added.")
        return
    if "economic_rounds_completed" in snapshot:
        st.caption(f"Completed economic rounds: {snapshot['economic_rounds_completed']} · Rounds with all notebook feedback complete: {snapshot['notebook_rounds_completed']}")
    queue = snapshot["notebook_queue"]
    if queue:
        pending = queue[0]
        state = "Failed" if snapshot["status"] == "error" else "Pending"
        st.warning(
            f"{state} revision for {pending['country']} after {pending['trigger']['evidence_id']}. "
            "Completed economic effects and accepted revisions are retained. "
            "Use Retry failed stage after a revision error."
        )
    country = st.selectbox(
        "Notebook country", list(snapshot["notebooks"]),
        format_func=lambda code: snapshot["countries"][code]["name"],
    )
    versions = [item for item in snapshot["notebook_revisions"] if item["country"] == country]
    if not versions:
        st.info("This country has no accepted revision yet. Its next completed interaction can create one.")
    previous: dict[str, Any] | None = None
    for index, version in enumerate(versions):
        notebook = version["notebook"]
        trigger = version["trigger"]
        with st.expander(
            f"Version {version['version']} · round {trigger['round']} · "
            f"{trigger['kind']} · {trigger['evidence_id']}",
            expanded=index == len(versions) - 1,
        ):
            for field in ("beliefs", "plan", "uncertainties"):
                st.markdown(f"**{field.title()}**")
                st.text(notebook[field] or "No text recorded.")
            st.caption("Observed evidence: " + (", ".join(notebook["evidence_refs"]) or "none cited"))
            st.markdown("**Changes from previous version**")
            before = json.dumps(previous, ensure_ascii=False, indent=2) if previous else ""
            after = json.dumps(notebook, ensure_ascii=False, indent=2)
            diff = "\n".join(unified_diff(before.splitlines(), after.splitlines(),
                                           fromfile="previous", tofile="accepted", lineterm=""))
            st.code(diff or "No content changes.", language="diff")
        previous = notebook
    st.download_button(
        "Download notebook history JSON",
        data=json.dumps({"run_id": snapshot["run_id"], "label": NOTEBOOK_LABEL,
                         "country": country, "accepted_versions": versions},
                        ensure_ascii=False, indent=2),
        file_name=f"{snapshot['run_id']}-{country}-notebooks.json",
        mime="application/json", on_click="ignore",
    )
