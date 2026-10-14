"""API-free researcher inspection of private country notebook versions."""

from __future__ import annotations

import json
from difflib import unified_diff
from typing import Any

import streamlit as st

from .notebooks import NOTEBOOK_LABEL
from .theme import section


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
    with st.expander("Its private notebook at this point"):
        if notebook is None:
            st.write("It had not written a notebook yet.")
        else:
            previous = [item for item in snapshot["notebook_revisions"]
                        if item["country"] == turn["actor"] and item["request_index"] < index]
            st.caption(f"Version {previous[-1]['version']}")
            for field in ("beliefs", "plan", "uncertainties"):
                # Model-written text is shown literally: Markdown would turn $...$ into
                # LaTeX and fetch remote images from an agent-chosen URL.
                st.markdown(f"**{field.title()}**")
                st.text(notebook[field])
            st.caption("Evidence cited: " + (", ".join(notebook["evidence_refs"]) or "none"))


def _version_label(snapshot: dict[str, Any], version: dict[str, Any]) -> str:
    trigger = version["trigger"]
    if trigger.get("kind") not in {"exchange", "investment"}:
        why = "after round results"
    elif trigger.get("actor") == version["country"]:
        why = "after its own move"
    else:
        actor = snapshot["countries"].get(trigger.get("actor"), {}).get("name", trigger.get("actor"))
        why = f"after {actor}’s move"
    return f"Version {version['version']} · round {trigger['round']} · {why}"


def render_notebooks(snapshot: dict[str, Any]) -> None:
    section("Private notebooks")
    if "notebooks" not in snapshot:
        st.caption("This recording predates private notebooks.")
        return
    st.caption(
        f"{NOTEBOOK_LABEL}: notes each country keeps for itself. Cited evidence shows what it "
        "saw, not whether its reading is right."
    )
    queue = snapshot["notebook_queue"]
    if queue:
        pending = queue[0]
        state = "Failed" if snapshot["status"] == "error" else "Pending"
        name = snapshot["countries"].get(pending["country"], {}).get("name", pending["country"])
        st.warning(
            f"{state} notebook update for {name}. Everything before it is kept"
            + ("; use Retry failed stage." if state == "Failed" else ".")
        )
    left, right = st.columns([1, 2])
    with left:
        country = st.selectbox(
            "Notebook country", list(snapshot["notebooks"]),
            format_func=lambda code: snapshot["countries"][code]["name"],
        )
    versions = [item for item in snapshot["notebook_revisions"] if item["country"] == country]
    if not versions:
        st.info("This country has not written a notebook yet.")
    else:
        with right:
            index = st.selectbox(
                "Version",
                range(len(versions)),
                index=len(versions) - 1,
                format_func=lambda position: _version_label(snapshot, versions[position]),
                key=f"notebook_version:{country}:{len(versions)}",
            )
        notebook = versions[index]["notebook"]
        previous = versions[index - 1]["notebook"] if index else None
        for field in ("beliefs", "plan", "uncertainties"):
            st.markdown(f"**{field.title()}**")
            st.text(notebook[field] or "No text recorded.")
        st.caption("Evidence cited: " + (", ".join(notebook["evidence_refs"]) or "none"))
        with st.expander("Changes from previous version"):
            before = json.dumps(previous, ensure_ascii=False, indent=2) if previous else ""
            after = json.dumps(notebook, ensure_ascii=False, indent=2)
            diff = "\n".join(unified_diff(before.splitlines(), after.splitlines(),
                                           fromfile="previous", tofile="accepted", lineterm=""))
            st.code(diff or "No content changes.", language="diff")
    st.download_button(
        "Download notebook history JSON",
        data=json.dumps({"run_id": snapshot["run_id"], "label": NOTEBOOK_LABEL,
                         "country": country, "accepted_versions": versions},
                        ensure_ascii=False, indent=2),
        file_name=f"{snapshot['run_id']}-{country}-notebooks.json",
        mime="application/json", on_click="ignore",
    )
