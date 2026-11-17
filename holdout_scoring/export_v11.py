"""Export one finished version 11 recording to the scoring tables (Milestone 8).

    uv run python -m holdout_scoring.export_v11 TRACE --condition country --run 1 --out DIR

This is the exporter that the README's "Not built" list names. It reads a recorded
version 11 run (ADRs 0040-0045) and appends its rows to these files in ``DIR``:

- ``simulated_flows.csv``: every settled bilateral sale and every world-market order,
  per link, commodity and month, in reference units (plan 1.0: crude kb/d, gas bcm,
  soybeans and wheat kt). Every link of every month has a row, zeros included, so a
  month with no trade is not mistaken for an incomplete run.
- ``offers.csv``: each bilateral offer a country made (BA3), with its F2 forecast.
- ``slots.csv`` and ``menus.csv``: each commodity slot and its legal bilateral menu
  (1.3(c)'s gap, 1.4(b)'s slot agreement).
- ``round_end.csv``: spending, unmet need, discards and unsold stock per country,
  commodity and month (1.0's diagnostics).
- ``refusals.csv``: world-market requests refused for cost and then repaired.

Readings this exporter makes (each one is checked by a test):

- A stopped run is refused. Owner decision of November 16, 2026: a stopped holdout run
  is reported as a failure and rerun with the next seed, so it never enters the scores.
- A market request counts as refused for cost when the next request is a repair of the
  same market step. The local schema already bounds each commodity's steps, so the only
  check left to the engine is the joint cost of all purchases (``MarketCostError``).
- ``spent_musd`` is what the country paid for that commodity in the month, duties
  included, on the world market and in bilateral purchases.
- ``observation_hash`` is the SHA-256 of the canonical JSON of the slot's selection
  request; a skipped slot made no request and has an empty hash.

The exporter makes no model request and changes nothing in the recording.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from holdout_scoring.inputs import CONDITIONS, COUNTRIES, MODES, WORLD

# Engine series -> scoring commodity codes (plan 1.0).
COMMODITY = {
    "crude_oil": "crude",
    "pipeline_gas": "gas_pipe",
    "lng": "gas_lng",
    "soybeans": "soy",
    "wheat": "wheat",
}
NODES = (*COUNTRIES, WORLD)
HOLD = "HOLD"

FILES: dict[str, tuple[str, ...]] = {
    "simulated_flows.csv": ("condition", "mode", "run", "exporter", "importer", "commodity",
                            "month", "value"),
    "offers.csv": ("condition", "mode", "run", "seq", "month", "round", "initiator",
                   "responder", "forecast", "executed", "scope", "direction", "price_point",
                   "size_step"),
    "slots.csv": ("condition", "mode", "run", "slot_id", "month", "round", "country", "series",
                  "skipped", "observation_hash", "chosen"),
    "menus.csv": ("condition", "mode", "run", "slot_id", "cell", "partner", "direction",
                  "size_step", "price_point", "probability", "payoff_if_settled"),
    "round_end.csv": ("condition", "mode", "run", "month", "country", "series", "spent_musd",
                      "need_left", "discarded", "unsold"),
    "refusals.csv": ("condition", "mode", "run", "month", "country", "series", "action"),
}


class ExportError(ValueError):
    """The recording cannot be exported as asked."""


# --- units --------------------------------------------------------------------------------


def _days(month: str) -> int:
    from sovereign_agents.real_units import days_in_month

    return days_in_month(month)


def reference_value(series: str, stored: float, month: str) -> float:
    """A stored volume in plan 1.0's reference unit.

    Crude is stored in kb and scored in kb/d (the month's kb over its days); gas is stored
    in mcm and scored in bcm; soybeans and wheat are kt in both.
    """
    if series == "crude_oil":
        value = stored / _days(month)
    elif series in ("lng", "pipeline_gas"):
        value = stored / 1000
    elif series in ("soybeans", "wheat"):
        value = float(stored)
    else:
        raise ExportError(f"unknown series {series!r}")
    return round(value, 6)


def million(thousand: float) -> float:
    """Stored $ thousand in $ million."""
    return round(float(thousand) / 1000, 6)


def price_point_percent(point: str) -> int:
    """``P065`` -> -35, ``P100`` -> 0, ``P135`` -> 35 (signed percent of the reference)."""
    if len(point) != 4 or point[0] != "P" or not point[1:].isdigit():
        raise ExportError(f"unknown price point {point!r}")
    return int(point[1:]) - 100


# --- the recording ------------------------------------------------------------------------


def load_snapshot(path: Path) -> dict[str, Any]:
    """Load a recording through the engine's replay, which re-checks every step."""
    from sovereign_agents.episode import EpisodeController
    from sovereign_agents.trace import read_trace_text

    return EpisodeController.load_replay(read_trace_text(path)).snapshot()


def run_months(snapshot: Mapping[str, Any]) -> tuple[str, ...]:
    from sovereign_agents.real_units import month_range

    config = snapshot["config"]
    return month_range(config["start_month"], int(config["rounds"]))


def infer_condition(snapshot: Mapping[str, Any]) -> str | None:
    """The condition the recording's served models show, or None when they do not say."""
    provider = (snapshot.get("metadata") or {}).get("provider") or {}
    models = provider.get("country_models") or {}
    if not models:
        return None
    names = set(models.values())
    if len(names) == 1 and "neutral" in next(iter(names)):
        return "neutral"
    if len(names) == len(models) == len(COUNTRIES):
        return "country"
    return None


def check_recording(snapshot: Mapping[str, Any], condition: str) -> str:
    """Refuse what the scores cannot use; return the run's mode."""
    from sovereign_agents.versions import REAL_WORLD_SCHEMA_VERSIONS

    if snapshot.get("schema_version") not in REAL_WORLD_SCHEMA_VERSIONS:
        raise ExportError("only version 11 recordings can be exported")
    if snapshot.get("status") != "complete":
        raise ExportError(
            f"the run is {snapshot.get('status')!r}, not complete: a stopped holdout run is "
            "reported as a failure and rerun with the next seed (owner decision, "
            "November 16, 2026)")
    if condition not in CONDITIONS:
        raise ExportError(f"condition must be one of {CONDITIONS}")
    shown = infer_condition(snapshot)
    if shown is not None and shown != condition:
        raise ExportError(f"the recording's models show condition {shown!r}, not {condition!r}")
    mode = snapshot["config"].get("anchoring")
    if mode not in MODES:
        raise ExportError(f"unknown mode {mode!r}")
    return str(mode)


def _completed_events(snapshot: Mapping[str, Any], kind: str) -> list[Mapping[str, Any]]:
    return [e for e in snapshot.get("events", []) if e.get("type") == kind]


def _resource(event: Mapping[str, Any]) -> str:
    series = event.get("resource") or event.get("series")
    if series not in COMMODITY:
        raise ExportError(f"event without a known series: {dict(event)}")
    return str(series)


# --- the tables ---------------------------------------------------------------------------


def flow_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``simulated_flows.csv``: gross directed volumes, every link of every month."""
    months = run_months(snapshot)
    stored: dict[tuple[str, str, str, str], float] = {}
    for event in _completed_events(snapshot, "execution"):
        series = _resource(event)
        key = (event["seller"], event["buyer"], series, event["month"])
        stored[key] = stored.get(key, 0) + event["volume"]
    for event in _completed_events(snapshot, "market"):
        for order in event.get("orders") or ():
            if order.get("side") not in ("BUY", "SELL") or not order.get("volume"):
                continue
            pair = ((WORLD, event["country"]) if order["side"] == "BUY"
                    else (event["country"], WORLD))
            key = (*pair, order["series"], event["month"])
            stored[key] = stored.get(key, 0) + order["volume"]
    unknown = {k[3] for k in stored} - set(months)
    if unknown:
        raise ExportError(f"flows in months outside the run: {sorted(unknown)}")
    rows: list[dict[str, Any]] = []
    for month in months:
        for exporter in NODES:
            for importer in NODES:
                if exporter == importer:
                    continue
                for series, code in COMMODITY.items():
                    volume = stored.get((exporter, importer, series, month), 0)
                    rows.append({"exporter": exporter, "importer": importer, "commodity": code,
                                 "month": month,
                                 "value": reference_value(series, volume, month)})
    return rows


def _trade_turns(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [t for t in snapshot.get("turns", []) if t.get("phase") in COMMODITY]


def _chosen(turn: Mapping[str, Any]) -> str:
    choice = turn.get("choice") or {}
    action = choice.get("action_id") or choice.get("action")
    return str(action) if action else HOLD


def _forecast(turn: Mapping[str, Any], cell: Mapping[str, Any]) -> float:
    from sovereign_agents.band_rules import forecast_key

    key = forecast_key(cell["partner"], cell["direction"], cell["point"])
    value = (turn.get("forecasts") or {}).get(key)
    if value is None:
        raise ExportError(f"slot {turn['slot_id']}: no forecast {key} for cell {cell['action_id']}")
    return float(value)


def offer_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``offers.csv``: each bilateral offer, in the order its outcome became observable."""
    months = run_months(snapshot)
    rows: list[dict[str, Any]] = []
    for turn in _trade_turns(snapshot):
        chosen = _chosen(turn)
        if turn.get("skipped") or chosen == HOLD:
            continue
        cell = (turn.get("offers") or {}).get(chosen)
        if cell is None:
            raise ExportError(f"slot {turn['slot_id']}: chosen offer {chosen} is not in its menu")
        executed = turn.get("executed")
        rows.append({
            "seq": len(rows) + 1,
            "month": months[int(turn["round"]) - 1],
            "round": int(turn["round"]),
            "initiator": turn["actor"],
            "responder": cell["partner"],
            "forecast": _forecast(turn, cell),
            "executed": "" if executed is None else int(bool(executed)),
            "scope": COMMODITY[turn["phase"]],
            "direction": str(cell["direction"]).lower(),
            "price_point": price_point_percent(cell["point"]),
            "size_step": int(cell["size_index"]) + 1,
        })
    return rows


def _canonical_hash(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _selection_hashes(snapshot: Mapping[str, Any]) -> dict[str, str]:
    """Each slot's selection observation hash; a repaired selection keeps its first."""
    hashes: dict[str, str] = {}
    for request in snapshot.get("requests", []):
        if request.get("stage") != "select":
            continue
        turn = (request.get("observation") or {}).get("turn") or {}
        slot_id = turn.get("slot_id")
        if slot_id and slot_id not in hashes:
            hashes[slot_id] = _canonical_hash(request["observation"])
    return hashes


def slot_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``slots.csv``: every slot, commodity and domestic, skipped or not."""
    months = run_months(snapshot)
    hashes = _selection_hashes(snapshot)
    reasons = {e["slot_id"]: e.get("reason") for e in _completed_events(snapshot, "slot_skipped")}
    rows: list[dict[str, Any]] = []
    for turn in snapshot.get("turns", []):
        phase = turn.get("phase")
        if phase not in COMMODITY and phase != "domestic":
            continue
        slot_id = turn["slot_id"]
        skipped = reasons.get(slot_id) or ""
        if turn.get("skipped") and not skipped:
            skipped = str((turn["skipped"] or {}).get("reason", "")) if isinstance(
                turn["skipped"], Mapping) else str(turn["skipped"])
        rows.append({
            "slot_id": slot_id,
            "month": months[int(turn["round"]) - 1],
            "round": int(turn["round"]),
            "country": turn["actor"],
            "series": COMMODITY.get(phase, "domestic"),
            "skipped": skipped,
            "observation_hash": "" if skipped else hashes.get(slot_id, ""),
            "chosen": HOLD if skipped else _chosen(turn),
        })
    return rows


def menu_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``menus.csv``: the legal bilateral cells of each non-skipped commodity slot."""
    rows: list[dict[str, Any]] = []
    for turn in _trade_turns(snapshot):
        if turn.get("skipped"):
            continue
        for action_id, cell in sorted((turn.get("offers") or {}).items()):
            if action_id == HOLD:  # HOLD is implicit in the scoring menu, payoff zero
                continue
            rows.append({
                "slot_id": turn["slot_id"],
                "cell": action_id,
                "partner": cell["partner"],
                "direction": str(cell["direction"]).lower(),
                "size_step": int(cell["size_index"]) + 1,
                "price_point": price_point_percent(cell["point"]),
                "probability": _forecast(turn, cell),
                "payoff_if_settled": million(cell["payoff"]),
            })
    return rows


def round_end_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``round_end.csv``: one row per month, country and commodity."""
    months = run_months(snapshot)
    spent: dict[tuple[str, str, str], float] = {}
    for event in _completed_events(snapshot, "execution"):
        key = (event["month"], event["buyer"], _resource(event))
        spent[key] = spent.get(key, 0) + event["payment"] + (event.get("duty") or 0)
    for event in _completed_events(snapshot, "market"):
        for order in event.get("orders") or ():
            if order.get("side") == "BUY" and order.get("volume"):
                key = (event["month"], event["country"], order["series"])
                spent[key] = spent.get(key, 0) + order["payment"] + (order.get("duty") or 0)
    rows: list[dict[str, Any]] = []
    for record in sorted(snapshot.get("rounds", []), key=lambda r: int(r["round"])):
        month = months[int(record["round"]) - 1]
        for country in COUNTRIES:
            state = record["countries"][country]
            for series, code in COMMODITY.items():
                discarded = (state.get("discarded", {}).get(series, 0)
                             + state.get("discarded_sell_only", {}).get(series, 0))
                rows.append({
                    "month": month,
                    "country": country,
                    "series": code,
                    "spent_musd": million(spent.get((month, country, series), 0)),
                    "need_left": reference_value(series, state["shortfall"][series], month),
                    "discarded": reference_value(series, discarded, month),
                    "unsold": reference_value(series, state["closing_sell_stock"][series], month),
                })
    return rows


def refusal_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """``refusals.csv``: market requests whose next request repaired the same step."""
    months = run_months(snapshot)
    requests = snapshot.get("requests", [])
    rows: list[dict[str, Any]] = []
    for current, following in zip(requests, requests[1:]):
        if current.get("stage") != "market" or following.get("stage") != "market":
            continue
        if not following.get("repair") or following.get("country") != current.get("country"):
            continue
        observation = current.get("observation") or {}
        if (following.get("observation") or {}).get("round") != observation.get("round"):
            continue
        month = observation.get("month") or months[int(observation["round"]) - 1]
        orders = ((current.get("result") or {}).get("orders") or {})
        bought = sorted(series for series, order in orders.items()
                        if isinstance(order, Mapping) and order.get("side") == "BUY"
                        and order.get("steps"))
        for series in bought or sorted(orders):
            if series in COMMODITY:
                rows.append({"month": month, "country": current["country"],
                             "series": COMMODITY[series], "action": "market_order"})
    return rows


def export_tables(snapshot: Mapping[str, Any], condition: str, run: int
                  ) -> dict[str, list[dict[str, Any]]]:
    """Every table's rows for one recording, each row keyed by condition, mode and run."""
    mode = check_recording(snapshot, condition)
    key = {"condition": condition, "mode": mode, "run": run}
    tables = {
        "simulated_flows.csv": flow_rows(snapshot),
        "offers.csv": offer_rows(snapshot),
        "slots.csv": slot_rows(snapshot),
        "menus.csv": menu_rows(snapshot),
        "round_end.csv": round_end_rows(snapshot),
        "refusals.csv": refusal_rows(snapshot),
    }
    return {name: [{**key, **row} for row in rows] for name, rows in tables.items()}


# --- writing ------------------------------------------------------------------------------


def _existing_runs(path: Path) -> set[tuple[str, str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return {(r["condition"], r["mode"], r["run"]) for r in reader}


def write_tables(tables: Mapping[str, Sequence[Mapping[str, Any]]], out: Path,
                 key: tuple[str, str, int]) -> None:
    """Append each table to ``out``; refuse a run already there or a changed header."""
    out.mkdir(parents=True, exist_ok=True)
    wanted = (key[0], key[1], str(key[2]))
    for name, columns in FILES.items():
        path = out / name
        if path.exists():
            with path.open(newline="", encoding="utf-8") as handle:
                header = next(csv.reader(handle), None)
            if tuple(header or ()) != columns:
                raise ExportError(f"{path} has other columns than {columns}")
            if wanted in _existing_runs(path):
                raise ExportError(f"{path} already holds run {'/'.join(wanted)}")
    for name, columns in FILES.items():
        path = out / name
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
            if new:
                writer.writeheader()
            writer.writerows(tables[name])


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trace", type=Path, help="a finished version 11 recording (JSON)")
    parser.add_argument("--condition", required=True, choices=CONDITIONS)
    parser.add_argument("--run", required=True, type=int, help="the seed index, 1 to 5")
    parser.add_argument("--out", required=True, type=Path, help="directory of the CSV tables")
    args = parser.parse_args(None if argv is None else list(argv))
    try:
        snapshot = load_snapshot(args.trace)
        tables = export_tables(snapshot, args.condition, args.run)
        mode = tables["simulated_flows.csv"][0]["mode"]
        write_tables(tables, args.out, (args.condition, mode, args.run))
    except (ExportError, ValueError, OSError, KeyError) as error:
        parser.exit(1, f"cannot export {args.trace}: {error}\n")
    counts = ", ".join(f"{name} {len(rows)}" for name, rows in tables.items())
    print(f"exported {args.condition}/{mode}/{args.run} from {args.trace.name}: {counts}")


if __name__ == "__main__":
    main()
