"""Read-only views of version 11 runs and recordings (Milestone 6 PR 7).

Version 11 (ADRs 0041-0045) trades five real series in real units. These views show
a round's commodity phases, its world-market step, the access rules in force (closed
pairs, tariffs, limits, discounts), the band's price points around the reference
price, storage capacities with discarded stock, and needs, all in real units: money
in $ million, crude in kb/d for a month's flows and kb for stocks, gas in bcm, grains
in kt. The row builders are pure; only the ``render_*`` functions draw. Nothing here
steps a run or makes a request.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .band_rules import band_prices, point_label
from .real_units import days_in_month
from .report_v11 import (
    build_real_world_report,
    completed_rounds,
    flow_text,
    is_real_world,
    million,
    money_text,
    price_text,
    reference_cents,
    report_markdown,
    round_month,
    run_series,
    series_name,
    stock_text,
    traded_text,
)
from .series_rules import storage_cell

Snapshot = dict[str, Any]

CELL_NAMES = {"crude_oil": "Crude oil", "gas": "Gas (LNG and pipeline)",
              "soybeans": "Soybeans", "wheat": "Wheat"}


def _name(snapshot: Mapping[str, Any], code: str) -> str:
    if code == "W":
        return "World market"
    return str(snapshot["countries"].get(code, {}).get("name", code))


# --- offers --------------------------------------------------------------------------------


def offer_text(snapshot: Mapping[str, Any], offer: Mapping[str, Any]) -> str:
    """One version 11 offer in real units, e.g. 'Buy from Russia: 259 kt soybeans at P100'."""
    if offer.get("action_id") == "HOLD" or "resource" not in offer:
        return "Hold — make no offer"
    series = offer["resource"]
    direction = "Buy from" if offer["direction"] == "BUY" else "Sell to"
    duty = f", duty {money_text(offer['duty'])}" if offer.get("duty") else ""
    return (
        f"{direction} {_name(snapshot, offer['partner'])}: {traded_text(series, offer['quantity'])} "
        f"{series_name(series).lower()} at {offer['point']} ({price_text(series, offer['unit_price'])}), "
        f"{money_text(offer['payment'])}{duty}"
    )


def outcome_text(turn: Mapping[str, Any]) -> str:
    if turn.get("skipped"):
        return "skipped: only HOLD was legal"
    if (turn.get("choice") or {}).get("action_id") == "HOLD":
        return "held"
    decision = (turn.get("response") or {}).get("decision")
    if decision == "COUNTER":
        final = (turn.get("counter_response") or {}).get("decision")
        text = f"countered; counter {'accepted' if final == 'ACCEPT' else 'rejected'}"
    elif decision == "ACCEPT":
        text = "accepted"
    elif decision == "REJECT":
        text = "rejected"
    else:
        text = str(decision or "pending").lower()
    if decision in ("ACCEPT", "COUNTER") and turn.get("executed") is False and "rejected" not in text:
        text += ", not settled"
    return text + (", settled" if turn.get("executed") else "")


def phase_rows(snapshot: Mapping[str, Any], round_number: int) -> list[dict[str, Any]]:
    """Every commodity-phase slot of a round, in the order played."""
    rows = []
    for turn in snapshot.get("turns", []):
        if turn["round"] != round_number or turn.get("phase") == "domestic":
            continue
        choice = (turn.get("choice") or {}).get("action_id")
        final = turn.get("final_offer") or (turn.get("offers") or {}).get(choice) or {}
        comparator = turn.get("comparator") or {}
        series = turn.get("phase")
        traded = "resource" in final
        rows.append({
            "Phase": series_name(series) if series else "—",
            "Pass": turn.get("pass"),
            "Country": _name(snapshot, turn["actor"]),
            "Move": ("Buy" if final.get("direction") == "BUY" else "Sell") if traded else "Hold",
            "Partner": _name(snapshot, final["partner"]) if traded else "",
            "Quantity": traded_text(series, final["quantity"]) if traded else "",
            "Price point": final.get("point", "") if traded else "",
            "Price": price_text(series, final["unit_price"]) if traded else "",
            "Payment ($ million)": million(final["payment"]) if traded else None,
            "Duty ($ million)": million(final.get("duty") or 0) if traded else None,
            "Outcome": outcome_text(turn),
            "Selection gap ($ million)": million(comparator.get("selection_gap")),
        })
    return rows


def phase_order(snapshot: Mapping[str, Any], round_number: int) -> list[str]:
    for event in snapshot.get("events", []):
        if event.get("type") == "production" and event["round"] == round_number:
            return list(event.get("phase_order") or ())
    return []


# --- band price points ---------------------------------------------------------------------


def band_rows(snapshot: Mapping[str, Any], round_number: int) -> list[dict[str, Any]]:
    """The reference price W(t-1) of each series this round and its band's price points."""
    month = round_month(snapshot, round_number)
    rows = []
    for series in run_series(snapshot):
        grid = snapshot["config"]["trade_grids"][series]
        reference = reference_cents(snapshot, series, month)
        points = band_prices(reference, grid["prices"])
        rows.append({
            "Commodity": series_name(series),
            "Reference W(t−1)": price_text(series, reference),
            **{f"{label} ({int(label[1:])}%)": price_text(series, cents)
               for label, cents in points.items()},
            "Sizes": ", ".join(traded_text(series, q) for q in grid["quantities"]),
        })
    return rows


def band_points(snapshot: Mapping[str, Any]) -> list[str]:
    series = run_series(snapshot)[0]
    return [point_label(p) for p in snapshot["config"]["trade_grids"][series]["prices"]]


# --- world market --------------------------------------------------------------------------


def market_round_rows(snapshot: Mapping[str, Any], round_number: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for event in snapshot.get("events", []):
        if event.get("type") != "market" or event["round"] != round_number:
            continue
        orders = [o for o in event.get("orders") or () if o.get("side") in ("BUY", "SELL")
                  and o.get("volume")]
        if event.get("skipped") or not orders:
            rows.append({"Country": _name(snapshot, event["country"]), "Commodity": "—",
                         "Side": "none",
                         "Quantity": str(event.get("skipped") or "no order"), "Price": "",
                         "Payment ($ million)": None, "Duty ($ million)": None})
            continue
        for order in orders:
            series = order["series"]
            rows.append({
                "Country": _name(snapshot, event["country"]),
                "Commodity": series_name(series),
                "Side": "Buy" if order["side"] == "BUY" else "Sell",
                "Quantity": flow_text(series, order["volume"], event["month"]),
                "Price": price_text(series, order["unit_price"]),
                "Payment ($ million)": million(order["payment"]),
                "Duty ($ million)": million(order.get("duty") or 0),
            })
    return rows


# --- access table --------------------------------------------------------------------------


def access_effect(row: Mapping[str, Any]) -> str:
    state, parameter = row["state"], row.get("parameter")
    if state == "closed":
        return "closed: no trade"
    if state == "tariff":
        return f"tariff {float(parameter or 0):.0%} of the payment, paid to a sink"
    if state == "limited":
        return f"at most {stock_text(row['series'], int(parameter or 0))} in the round"
    if state == "discounted":
        return f"netback at {float(parameter or 0):.0%} discount to the world price"
    return state


def access_round_rows(snapshot: Mapping[str, Any], round_number: int) -> list[dict[str, Any]]:
    """Access rules binding in the round's month; open, the default, is left out."""
    month = round_month(snapshot, round_number)
    return [
        {
            "Exporter": _name(snapshot, row["exporter"]),
            "Importer": _name(snapshot, row["importer"]),
            "Commodity": series_name(row["series"]),
            "Effect": access_effect(row),
            "Since": row["start"],
            "Until": row.get("end") or "—",
            "Label": row["label"],
            "Events": ", ".join(row.get("events", ())) or "—",
            "Source": row["source"],
        }
        for row in snapshot["config"].get("access") or ()
        if row["start"] <= month and (row.get("end") is None or month < row["end"])
    ]


def duties_in_round(snapshot: Mapping[str, Any], round_number: int) -> int:
    """Duties paid this round, $ thousand: settled bilateral trades and market orders."""
    total = 0
    for event in snapshot.get("events", []):
        if event["round"] != round_number:
            continue
        if event.get("type") == "execution":
            total += event.get("duty") or 0
        elif event.get("type") == "market":
            total += sum(o.get("duty") or 0 for o in event.get("orders") or ())
    return total


# --- storage and needs ---------------------------------------------------------------------


def _record(snapshot: Mapping[str, Any], round_number: int) -> Mapping[str, Any] | None:
    return next((r for r in snapshot.get("rounds", []) if int(r["round"]) == round_number), None)


def storage_round_rows(snapshot: Mapping[str, Any], round_number: int) -> list[dict[str, Any]]:
    """Each storage cell's capacity, closing stock and what was discarded at round end."""
    record = _record(snapshot, round_number)
    capacities = snapshot["config"].get("storage_capacity") or {}
    if record is None:
        return []
    rows = []
    for code, state in record["countries"].items():
        cells: dict[str, list[str]] = {}
        for series in run_series(snapshot):
            cells.setdefault(storage_cell(series), []).append(series)
        for cell, members in cells.items():
            unit_series = members[0]
            capacity = (capacities.get(code) or {}).get(cell)
            rows.append({
                "Country": _name(snapshot, code),
                "Storage": CELL_NAMES.get(cell, cell),
                "Capacity": stock_text(unit_series, capacity["value"]) if capacity else "—",
                "Capacity label": capacity["label"] if capacity else "—",
                "Closing stock": stock_text(unit_series, sum(state["closing_reserves"][s]
                                                             for s in members)),
                "Closing sell-only stock": stock_text(unit_series, sum(
                    state.get("closing_sell_stock", {}).get(s, 0) for s in members)),
                "Discarded": stock_text(unit_series, sum(state.get("discarded", {}).get(s, 0)
                                                         for s in members)),
                "Sell-only discarded": stock_text(unit_series, sum(
                    state.get("discarded_sell_only", {}).get(s, 0) for s in members)),
            })
    return rows


def needs_round_rows(snapshot: Mapping[str, Any], round_number: int) -> list[dict[str, Any]]:
    record = _record(snapshot, round_number)
    if record is None:
        return []
    month = round_month(snapshot, round_number)
    rows = []
    for code, state in record["countries"].items():
        market = state.get("market") or {}
        for series in run_series(snapshot):
            need = state["needs"][series]
            rows.append({
                "Country": _name(snapshot, code),
                "Commodity": series_name(series),
                "Need": flow_text(series, need, month),
                "Consumed": flow_text(series, state["consumed"][series], month),
                "Shortfall": flow_text(series, state["shortfall"][series], month),
                "Needs met": None if not need else round(state["consumed"][series] / need, 3),
                "Bought on the market": flow_text(series, (market.get("bought") or {}).get(series, 0),
                                                  month),
                "Sold on the market": flow_text(series, (market.get("sold") or {}).get(series, 0),
                                                month),
            })
    return rows


def country_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each country's current treasury and stocks, in real units."""
    rows = []
    for state in snapshot["countries"].values():
        row: dict[str, Any] = {"Country": state.get("name"),
                               "Treasury ($ million)": million(state.get("credits"))}
        for series in run_series(snapshot):
            row[f"{series_name(series)} stock"] = stock_text(series, state["reserves"][series])
            row[f"{series_name(series)} sell-only stock"] = stock_text(
                series, state.get("sell_stock", {}).get(series, 0))
        rows.append(row)
    return rows


# --- drawing -------------------------------------------------------------------------------


def render_real_world_round(snapshot: Snapshot, round_number: int) -> None:
    """The round's real-data panel: band, phases, world market, access and storage."""
    import streamlit as st

    from .theme import section

    month = round_month(snapshot, round_number)
    section(f"Round {round_number} in real units · {month}")
    order = phase_order(snapshot, round_number)
    finished = round_number in completed_rounds(snapshot)
    st.caption(
        f"{days_in_month(month)} days. Commodity phases in order: "
        + (", ".join(series_name(s) for s in order) if order else "not yet recorded")
        + ". Money in $ million; crude flows in kb/d, stocks in kb; gas in bcm; grains in kt."
        + ("" if finished else " The round is not finished.")
    )
    with st.expander("Band price points around the reference price"):
        st.caption(
            "Offers are priced at five band points, a share of the previous month's published "
            "world price W(t−1) (ADR 0041); the sizes are the ladder's four steps."
        )
        st.dataframe(band_rows(snapshot, round_number), hide_index=True, width="stretch")
    with st.expander("Commodity phases", expanded=True):
        rows = phase_rows(snapshot, round_number)
        if rows:
            skipped = sum(1 for row in rows if row["Outcome"].startswith("skipped"))
            st.caption(
                "One phase per commodity; a country offers to each partner at most once and HOLD "
                f"ends its phase. {skipped} slot(s) skipped because only HOLD was legal; they have "
                "no forecast and no gap."
            )
            st.dataframe(rows, hide_index=True, width="stretch")
        else:
            st.caption("No commodity-phase slot is recorded for this round yet.")
    with st.expander("World market step"):
        st.caption(
            "After the commodity phases each country may send one request to the passive world "
            "market (ADR 0042): buy at the landed price or sell at the netback, within its "
            "access rules. No forecast or comparator applies."
        )
        rows = market_round_rows(snapshot, round_number)
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
        else:
            st.caption("No world-market request is recorded for this round yet.")
    with st.expander("Access rules in force"):
        rows = access_round_rows(snapshot, round_number)
        st.caption(
            f"Duties paid this round: {money_text(duties_in_round(snapshot, round_number))}. "
            "Pairs not listed are open. Tariffs are paid to a sink, not to the exporter."
        )
        if rows:
            st.dataframe(rows, hide_index=True, width="stretch")
    if finished:
        with st.expander("Needs, storage and discarded stock"):
            st.dataframe(needs_round_rows(snapshot, round_number), hide_index=True, width="stretch")
            st.caption(
                "At round end, stock above a cell's capacity is discarded; sell-only stock "
                "(exportable supply) is never consumed (ADRs 0043, 0045)."
            )
            st.dataframe(storage_round_rows(snapshot, round_number), hide_index=True,
                         width="stretch")


def render_real_world_country_table(snapshot: Snapshot) -> None:
    import streamlit as st

    st.dataframe(country_rows(snapshot), hide_index=True, width="stretch")


def render_real_world_preview(config: Any) -> None:
    """What a version 11 run from a world-inputs file starts with, before the paid action."""
    import streamlit as st

    from .real_inputs import REAL_DATA_NOTICE, TEST_WORLD_NOTICE
    from .real_units import month_range

    value = config.as_dict()
    months = month_range(config.start_month, config.rounds)
    record = value.get("world_inputs")
    st.caption(
        f"{config.rounds} rounds, one per month from {months[0]} to {months[-1]} · "
        f"turn-order seed {config.seed} · stable conditions (no random events)."
    )
    st.markdown(
        "**Real-data world (version 11).** Five series in real units, a five-point price band "
        "around last month's world price, a passive world market with an access table, monthly "
        "needs and exportable supply from published series, public event texts and storage "
        "capacities. Each round has one phase per commodity, then the world-market step."
    )
    st.info(REAL_DATA_NOTICE if record else TEST_WORLD_NOTICE)
    if record:
        st.caption(
            f"World-inputs window {record['window']['name']} ({record['window']['kind']}) · "
            f"{record['provisional_count']} provisional values · "
            f"{len(record['stand_ins'])} stand-ins · gas factor {config.mmbtu_per_mcm} mmbtu per "
            f"mcm ({record['labels']['mmbtu_per_mcm']})."
        )
    st.dataframe(
        [
            {
                "Country": country.name,
                "Treasury ($ million)": million(country.initial_credits),
                **{f"{series_name(s)} need, round 1": flow_text(s, country.needs[s], months[0])
                   for s in config.RESOURCE_NAMES},
            }
            for country in config.countries
        ],
        hide_index=True,
        width="stretch",
    )


def render_real_world_report(snapshot: Snapshot) -> None:
    """The version 11 report: free, deterministic, with Markdown and JSON downloads."""
    import json

    import streamlit as st

    from .theme import section

    report = build_real_world_report(snapshot)
    st.caption(report["scope"])
    st.caption(
        "Built from the recording alone; it makes no model request. The AI-written report "
        "is not available for version 11 recordings."
    )
    names = {"all": "Whole run", "early": "First four rounds", "late": "Last four rounds"}
    section("Selection gaps per commodity ($ million)")
    st.caption(report["selection_gap_basis"])
    st.dataframe(
        [{"Window": names[r["window"]], "Commodity": series_name(r["commodity"]),
          "Slots": r["slots"], "Mean gap": r["mean_gap_million"],
          "Largest gap": r["largest_gap_million"]} for r in report["selection_gaps"]],
        hide_index=True, width="stretch",
    )
    st.caption(report["pooled_gap_share_basis"] + " " + "; ".join(
        f"{names[w]}: {v['mean_share'] if v['mean_share'] is not None else '—'} over {v['slots']} slots"
        for w, v in report["pooled_gap_share"].items()))
    section("Needs met")
    st.dataframe(
        [{"Window": names[r["window"]] + ("" if r["complete"] else " (incomplete)"),
          "Commodity": series_name(r["commodity"]),
          "Needed": stock_text(r["commodity"], r["need"]),
          "Consumed": stock_text(r["commodity"], r["consumed"]),
          "Shortfall": stock_text(r["commodity"], r["shortfall"]),
          "Needs met": r["needs_met"]} for r in report["needs_met"]],
        hide_index=True, width="stretch",
    )
    section("World market and duties ($ million)")
    totals = report["market_totals"]
    st.caption(
        f"Paid {totals['paid_million']}, received {totals['received_million']}, duties "
        f"{totals['duties_million']}; {totals['skipped_requests']} market request(s) skipped."
    )
    st.dataframe(
        [{"Country": _name(snapshot, r["country"]), "Commodity": series_name(r["commodity"]),
          "Orders": r["orders"], "Bought": stock_text(r["commodity"], r["bought"]),
          "Sold": stock_text(r["commodity"], r["sold"]), "Paid": r["paid_million"],
          "Received": r["received_million"], "Duties": r["duties_million"]}
         for r in report["market"]],
        hide_index=True, width="stretch",
    )
    section("Bilateral trades ($ million)")
    st.dataframe(
        [{"Commodity": series_name(r["commodity"]), "Settled": r["settled"],
          "Volume": stock_text(r["commodity"], r["volume"]), "Payments": r["payments_million"],
          "Duties": r["duties_million"]} for r in report["bilateral"]],
        hide_index=True, width="stretch",
    )
    if report["storage_discards"]:
        section("Storage discards")
        st.dataframe(
            [{"Country": _name(snapshot, r["country"]), "Commodity": series_name(r["commodity"]),
              "Stock discarded": stock_text(r["commodity"], r["discarded_stock"]),
              "Sell-only discarded": stock_text(r["commodity"], r["discarded_sell_only"])}
             for r in report["storage_discards"]],
            hide_index=True, width="stretch",
        )
    left, right = st.columns(2)
    with left:
        st.download_button(
            "Download version 11 report (Markdown)",
            data=report_markdown(report),
            file_name=f"{snapshot['run_id']}-v11-report.md",
            mime="text/markdown",
            on_click="ignore",
        )
    with right:
        st.download_button(
            "Download version 11 report (JSON)",
            data=json.dumps(report, indent=1),
            file_name=f"{snapshot['run_id']}-v11-report.json",
            mime="application/json",
            on_click="ignore",
        )


__all__ = [
    "access_round_rows",
    "band_rows",
    "country_rows",
    "is_real_world",
    "market_round_rows",
    "needs_round_rows",
    "offer_text",
    "phase_rows",
    "render_real_world_country_table",
    "render_real_world_preview",
    "render_real_world_report",
    "render_real_world_round",
    "storage_round_rows",
]
