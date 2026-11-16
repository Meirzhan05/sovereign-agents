"""Read-only presentation of recorded turns and live controller snapshots."""

from __future__ import annotations

from typing import Any

import streamlit as st

from .config import RESOURCES, EpisodeConfig, M1EpisodeConfig, RealWorldEpisodeConfig
from .development_dashboard import (
    render_investment_options,
)
from .versions import (
    DEVELOPMENT_SCHEMA_VERSIONS,
    NEGOTIATION_SCHEMA_VERSIONS,
    REAL_WORLD_SCHEMA_VERSIONS,
    RESOURCE_SCHEMA_VERSIONS,
    ROUND_FEEDBACK_SCHEMA_VERSIONS,
    SUPPORTED_SCHEMA_VERSIONS,
    WORLD_SCHEMA_VERSIONS,
)

Snapshot = dict[str, Any]
Turn = dict[str, Any]


def render_config_preview(config: EpisodeConfig | M1EpisodeConfig) -> None:
    """Display a validated scenario without creating or changing an episode."""
    if isinstance(config, RealWorldEpisodeConfig):
        from .real_world_view import render_real_world_preview

        render_real_world_preview(config)
        return
    m1 = isinstance(config, M1EpisodeConfig)
    configuration = config.as_dict()
    scenario = configuration.get("scenario")
    st.caption(
        f"{config.rounds} rounds · turn-order seed {config.seed}"
        + (f" · {scenario} conditions" if scenario else "")
        + (
            ". Simplified synthetic quantities; the countries are real."
            if configuration.get("version") in WORLD_SCHEMA_VERSIONS
            else ". Synthetic numbers; country names are labels, not real statistics."
        )
    )
    rules = []
    if configuration.get("rules_version") in {"M3", "M4"}:
        rules.append(
            "**Negotiation.** Each offer carries a short message. The partner accepts, rejects "
            "or counters once; the offering country then accepts or rejects the counter."
        )
    if scenario == "changing":
        rules.append(
            "**Changing conditions.** A country’s production, needs or preferences may change "
            "mid-run. Only that country is told."
        )
    if configuration.get("notebook_policy") or configuration.get("version") in ROUND_FEEDBACK_SCHEMA_VERSIONS:
        rules.append(
            "**Private notebooks.** Each country keeps notes on its beliefs and plans, "
            "updated after trades, investments and each round’s results."
        )
    if configuration.get("action_policy") == "commodity_phases":
        rules.append(
            "**Commodity phases.** Each round has one phase per commodity, then a domestic "
            "phase. In a commodity phase a country can offer to each partner once; HOLD ends "
            "its phase. Notebooks are revised once per phase a country took part in."
        )
    if configuration.get("version") in WORLD_SCHEMA_VERSIONS:
        rules.append(
            "**Storage.** At round end, after consumption, stock above "
            f"{configuration['storage_capacity_multiplier']} × current need is discarded."
        )
    if investment_rules := configuration.get("investment_rules"):
        rules.append(
            f"**Investment.** Instead of trading, a country can pay {investment_rules['cost']} "
            f"credits for +{investment_rules['capacity_gain']} production per round, starting "
            f"{investment_rules['delay']} rounds later."
        )
    if rules:
        st.markdown("\n\n".join(rules))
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
    st.caption(
        f"{sum(country.initial_credits for country in config.countries)} credits in total at the start."
    )


def render_country_table(snapshot: Snapshot) -> None:
    """Each country's current treasury, reserves, production and needs in one table."""
    if snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS:
        from .real_world_view import render_real_world_country_table

        render_real_world_country_table(snapshot)
        return
    rows = []
    for state in snapshot["countries"].values():
        row: dict[str, Any] = {"Country": state.get("name"), "Credits": state.get("credits")}
        if "reserves" in state:
            for resource in RESOURCES:
                production, need = state["production"][resource], state["needs"][resource]
                row[f"{resource.title()} role"] = "Exporter" if production >= need else "Importer"
                row[f"{resource.title()} reserve"] = state["reserves"][resource]
                row[f"{resource.title()} made / need per round"] = f"{production} / {need}"
        else:
            row["Energy role"] = "Exporter" if state["production"] >= state["need"] else "Importer"
            row["Energy reserve"] = state["energy"]
            row["Energy made / need per round"] = f"{state['production']} / {state['need']}"
        rows.append(row)
    st.dataframe(rows, hide_index=True, width="stretch")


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
                "Country": country_name(snapshot, turn["actor"]),
                "Choice": choice,
                "Response": (turn.get("response") or {}).get("decision"),
                "Executed": turn.get("executed"),
                "Resource": original.get("resource", "energy" if choice != "HOLD" else ""),
                "Resource units": final.get("quantity", 0),
                "Offered payment": final.get("payment", 0),
                "Actual trade payment": final.get("payment", 0) if turn.get("executed") else 0,
                **(
                    {"Investment cost": (turn.get("investment") or {}).get("cost")}
                    if snapshot.get("schema_version") in DEVELOPMENT_SCHEMA_VERSIONS
                    else {}
                ),
                **(
                    {
                        "Final response": (turn.get("counter_response") or {}).get("decision"),
                        "Original terms executed": turn.get("original_executed"),
                        "Original resource units": original.get("quantity", 0),
                    }
                    if snapshot.get("schema_version") in NEGOTIATION_SCHEMA_VERSIONS
                    else {}
                ),
            }
        )
    return rows


def offer_label(snapshot: Snapshot, offer: dict[str, Any]) -> str:
    if snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS:
        from .real_world_view import offer_text

        return offer_text(snapshot, offer)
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


def _forecast(turn: Turn, action: str, offer: dict[str, Any], real_world: bool) -> Any:
    """The committed forecast behind an option; version 11's F2 forecasts are keyed by
    partner, direction and price point, shared by every size (ADR 0041)."""
    forecasts = turn.get("forecasts") or {}
    if real_world and "partner" in offer:
        from .band_rules import forecast_key

        return forecasts.get(forecast_key(offer["partner"], offer["direction"], offer["point"]))
    return forecasts.get(action)


def render_turn_details(snapshot: Snapshot, turn: Turn) -> None:
    from .notebook_dashboard import render_choice_notebook

    render_choice_notebook(snapshot, turn)
    choice = (turn.get("choice") or {}).get("action_id")
    comparator = turn.get("comparator") or {}
    real_world = snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS
    # Version 11 payoffs are stored in $ thousand and shown in $ million (ADR 0041).
    scale = 1000.0 if real_world else 1.0
    with st.expander("Its options and forecasts"):
        best = comparator.get("best_action")
        if best:
            gap = comparator["selection_gap"] / scale
            st.write(
                "**Best option by its own forecasts:** "
                + offer_label(snapshot, turn["offers"][best])
                + (f"  \n**Gap to the option it picked:** ${gap:,.3f} million" if real_world
                   else f"  \n**Gap to the option it picked:** {gap:.3f}")
            )
        st.caption(
            "Expected payoff = forecast × payoff if settled, using the forecasts it committed. "
            "Only the picked option was actually tried."
            + (" Payoffs in $ million (ADR 0041 P2)." if real_world else "")
        )
        st.dataframe(
            [
                {
                    "Offer": offer_label(snapshot, offer),
                    "Forecast": _forecast(turn, action, offer, real_world),
                    "Payoff if settled": (
                        None if offer.get("payoff") is None else offer["payoff"] / scale
                    ),
                    "Expected payoff": (
                        None
                        if (expected := comparator.get("expected_payoffs", {}).get(action)) is None
                        else expected / scale
                    ),
                    "Picked": action == choice,
                    "Best": action == best,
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
    with st.expander("What it was told, and the exact model outputs"):
        observation = next(
            (request["observation"] for request in requests if request["stage"] == "select"),
            requests[0]["observation"] if requests else None,
        )
        if observation:
            history = observation.get("history", [])
            st.caption(
                f"It saw its own state, the public rules and its {len(history)} most recent "
                "interactions. Other countries’ private data was withheld."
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
            st.write("**Exact observation sent to its model**")
            st.json(observation, expanded=False)
        else:
            st.caption("No request for this turn has been recorded yet.")
        st.write("**Exact requests and model outputs for this turn**")
        st.json(requests, expanded=False)


def render_round_end(snapshot: Snapshot, round_number: int) -> None:
    if snapshot.get("schema_version") not in SUPPORTED_SCHEMA_VERSIONS:
        st.error("Resource flows are unavailable for this unsupported recording version.")
        return
    if snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS:
        # Version 11 shows needs, storage and discards in its own round panel.
        return
    result = next((row for row in snapshot["rounds"] if row["round"] == round_number), None)
    if not result:
        return
    with st.expander(f"Resources at the end of round {round_number}"):
        if snapshot.get("schema_version") in RESOURCE_SCHEMA_VERSIONS:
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
                        **(
                            {"Discarded": state["discarded"][resource]}
                            if "discarded" in state
                            else {}
                        ),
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


