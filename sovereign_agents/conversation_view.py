"""Country-to-country conversations of a version 11 run, read from its recording.

    uv run streamlit run sovereign_agents/conversation_view.py -- TRACE_OR_DIRECTORY

Each bilateral exchange shows the messages the countries' models wrote to each other, in
order, then the engine's terms and outcome. The messages are the models' own words and
can disagree with the terms (a model may state a different quantity or price); the terms
line is what the engine settled. Read-only: it never changes a recording.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from sovereign_agents.real_units import SERIES, display_quantity, dollars, month_range, units

FLAGS = {"CN": "🇨🇳", "US": "🇺🇸", "RU": "🇷🇺", "IR": "🇮🇷"}
PHASES = {
    "initial_offer": "offer",
    "initial_response": "reply",
    "counter_offer": "counter-offer",
    "counter_response": "reply to counter-offer",
}
RESOURCE_NAMES = {"crude_oil": "crude oil", "lng": "LNG", "pipeline_gas": "pipeline gas",
                  "soybeans": "soybeans", "wheat": "wheat"}


def _name(snapshot: Mapping[str, Any], code: str) -> str:
    return str(snapshot.get("countries", {}).get(code, {}).get("name", code))


def _month(snapshot: Mapping[str, Any], round_number: int) -> str:
    start = snapshot.get("config", {}).get("start_month")
    return month_range(start, round_number)[-1] if start else f"round {round_number}"


def terms_text(offer: Mapping[str, Any], snapshot: Mapping[str, Any] | None = None) -> str:
    """The engine's terms of an offer in display units, e.g. '2000 kb/d of crude oil ...'."""
    resource = offer["resource"]
    unit = units(resource)
    shown = unit.trade_unit if unit.display_divisor == 1 else unit.display_unit
    return (f"{display_quantity(resource, offer['quantity'])} {shown} of "
            f"{RESOURCE_NAMES.get(resource, resource)} at ${dollars(offer['unit_price'])}"
            f"{unit.price_unit.removeprefix('$')}, {_name(snapshot or {}, offer['seller'])} sells to "
            f"{_name(snapshot or {}, offer['buyer'])}")


def outcome_text(turn: Mapping[str, Any]) -> str:
    if turn.get("executed"):
        return "Trade settled"
    response = (turn.get("counter_response") or turn.get("response") or {})
    decision = str(response.get("decision", "")).lower()
    return f"No trade ({decision})" if decision else "No trade"


def conversations(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every exchange with messages, in the order the engine ran them."""
    rows = []
    for turn in snapshot.get("turns", []):
        messages = turn.get("messages") or []
        if not messages:
            continue
        offer = turn.get("final_offer") or turn.get("original_offer") or {}
        rows.append({
            "round": turn["round"],
            "month": _month(snapshot, turn["round"]),
            "resource": offer.get("resource"),
            "pair": tuple(sorted({turn["actor"], *(m["recipient"] for m in messages)})),
            "messages": [{"speaker": m["speaker"], "speaker_name": _name(snapshot, m["speaker"]),
                          "recipient": m["recipient"],
                          "recipient_name": _name(snapshot, m["recipient"]),
                          "phase": PHASES.get(m["phase"], m["phase"].replace("_", " ")),
                          "text": m["text"]} for m in messages],
            "terms": terms_text(offer, snapshot) if offer.get("resource") in SERIES else "",
            "outcome": outcome_text(turn),
        })
    return rows


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def main() -> None:  # pragma: no cover - Streamlit page
    import streamlit as st

    st.set_page_config(page_title="Country conversations", layout="centered")
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/traces").expanduser()
    files = sorted(target.glob("*.json")) if target.is_dir() else [target]
    if not files:
        st.error(f"No run recordings in {target}.")
        return
    labels = {}
    for path in files:
        snap = _load(path)
        models = snap.get("metadata", {}).get("provider", {}).get("country_models") or {}
        setup = ("base model" if not models else
                 "neutral adapter" if all("neutral" in str(v) for v in models.values())
                 else "country adapters")
        labels[f"{path.stem[:8]} · {setup} · {snap.get('config', {}).get('anchoring', '')} · "
               f"seed {snap.get('config', {}).get('seed')}"] = snap
    # ?run=<first characters of the recording's name> opens that run (stable links).
    wanted = st.query_params.get("run", "")
    names = list(labels)
    start = next((i for i, n in enumerate(names) if wanted and n.startswith(wanted)), 0)
    snapshot = labels[st.sidebar.selectbox("Run", names, index=start)]
    rows = conversations(snapshot)
    st.title("Country conversations")
    st.caption("Messages each country's model wrote to another country, with the terms the "
               "engine settled. Models' words can differ from the settled terms.")
    if not rows:
        st.info("This run has no bilateral messages yet.")
        return
    pairs = sorted({row["pair"] for row in rows})
    pair_names = {" ↔ ".join(_name(snapshot, c) for c in p): p for p in pairs}
    chosen = st.sidebar.multiselect("Country pairs", list(pair_names))
    months = sorted({row["month"] for row in rows})
    month = st.sidebar.selectbox("Month", ["All", *months])
    shown = [r for r in rows
             if (not chosen or r["pair"] in {pair_names[c] for c in chosen})
             and (month == "All" or r["month"] == month)]
    for row in shown:
        names = " ↔ ".join(f"{FLAGS.get(c, '')} {_name(snapshot, c)}" for c in row["pair"])
        st.subheader(f"{row['month']} · {names}")
        for message in row["messages"]:
            with st.chat_message(message["speaker_name"], avatar=FLAGS.get(message["speaker"])):
                st.markdown(f"**{message['speaker_name']} → {message['recipient_name']}** "
                            f"· _{message['phase']}_")
                st.write(message["text"])
        settled = "✅" if row["outcome"] == "Trade settled" else "❌"
        st.caption(f"{settled} {row['outcome']}. Engine terms: {row['terms']}")
        st.divider()


if __name__ == "__main__":  # pragma: no cover
    main()
