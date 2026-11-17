"""The version 11 report (Milestone 6 PR 7), built only from a recording.

    uv run python -m sovereign_agents.report_v11 TRACE [--markdown OUT] [--json OUT]

Version 11 (ADRs 0041-0045) trades five real series in real units, with a passive
world market, an access table and storage capacities. Its payoffs follow P2 (ADR
0041), so its selection gaps are not comparable with any earlier version and are
never pooled with them: this report reads only version 11 recordings.

- **Selection gaps per commodity, in $ million** (ADR 0041 Decision 6, "Reporting
  the gap"). A gap covers one commodity slot's partners and terms (ADR 0040);
  skipped and domestic slots have none. The pooled value is the recorded unit-free
  share (each slot's gap divided by the largest absolute payoff in its menu), a
  recorded deviation.
- **Needs met** per commodity: consumed over needed, in stored units, for the whole
  run and the agreed comparison windows (the first four and the last four rounds).
- **World market:** each country's purchases, sales and duties per commodity.
- **Bilateral trades, storage discards and the access rules** the run used.

Everything is descriptive. The report makes no model request and changes nothing.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from .real_units import SERIES, days_in_month, month_range, units
from .versions import REAL_WORLD_SCHEMA_VERSIONS

REPORT_CONTRACT = "v11-real-world-report-1"
SCOPE = (
    "Version 11 only (real units, ADR 0041 P2 payoffs). Its selection gaps are not "
    "comparable with versions 1-10 and are never pooled with them. Descriptive "
    "evidence from one recording; an unlucky outcome alone does not establish a poor "
    "decision."
)
GAP_BASIS = (
    "Expected payoff of the best option in the slot, by the country's own committed "
    "forecasts, minus that of the option it picked; one commodity slot's partners and "
    "terms (ADR 0040). Skipped and domestic slots have no gap."
)
SHARE_BASIS = (
    "Each slot's gap divided by the largest absolute payoff in its menu, a unit-free "
    "share (ADR 0041 Decision 6, recorded deviation); the only pooled gap."
)
WINDOWS = ("all", "early", "late")
SERIES_NAMES = {
    "crude_oil": "Crude oil",
    "lng": "LNG",
    "pipeline_gas": "Pipeline gas",
    "soybeans": "Soybeans",
    "wheat": "Wheat",
}


# --- units -------------------------------------------------------------------------------


def series_name(series: str) -> str:
    return SERIES_NAMES.get(series, series.replace("_", " "))


def million(thousand: float | int | None) -> float | None:
    """A stored $ thousand amount in $ million, rounded to $1,000."""
    return None if thousand is None else round(float(thousand) / 1000, 3)


def money_text(thousand: float | int | None) -> str:
    return "—" if thousand is None else f"${float(thousand) / 1000:,.3f} million"


def stock_text(series: str, volume: int | float) -> str:
    """A stored volume in its display unit: crude kb, gas bcm, grains kt."""
    if series in ("lng", "pipeline_gas"):
        return f"{Decimal(str(volume)) / 1000:,.3f} bcm"
    return f"{volume:,} {units(series).stock_unit}"


def flow_text(series: str, volume: int | float, month: str) -> str:
    """A month's stored volume as a flow: crude in kb/d, gas bcm, grains kt."""
    if series == "crude_oil":
        return f"{float(volume) / days_in_month(month):,.1f} kb/d"
    return stock_text(series, volume)


def traded_text(series: str, quantity: int) -> str:
    """A traded quantity in its trade unit: crude kb/d for the month, gas bcm, grains kt."""
    if series == "crude_oil":
        return f"{quantity:,} kb/d"
    return stock_text(series, quantity)


def price_text(series: str, cents: int) -> str:
    return f"${Decimal(cents) / 100:,.2f}{units(series).price_unit[1:]}"


# --- reading the recording ----------------------------------------------------------------


def is_real_world(snapshot: Mapping[str, Any]) -> bool:
    return snapshot.get("schema_version") in REAL_WORLD_SCHEMA_VERSIONS


def run_months(snapshot: Mapping[str, Any]) -> tuple[str, ...]:
    config = snapshot["config"]
    return month_range(config["start_month"], int(config["rounds"]))


def round_month(snapshot: Mapping[str, Any], round_number: int) -> str:
    return run_months(snapshot)[int(round_number) - 1]


def comparison_windows(snapshot: Mapping[str, Any]) -> dict[str, set[int]]:
    """The agreed windows: the first four rounds and the configured last four."""
    total = int(snapshot["config"]["rounds"])
    return {
        "all": set(range(1, total + 1)),
        "early": set(range(1, min(4, total) + 1)),
        "late": set(range(total - 3, total + 1)) if total >= 8 else set(),
    }


def completed_rounds(snapshot: Mapping[str, Any]) -> set[int]:
    return {int(record["round"]) for record in snapshot.get("rounds", [])}


def run_series(snapshot: Mapping[str, Any]) -> tuple[str, ...]:
    grids = snapshot["config"].get("trade_grids") or {}
    return tuple(series for series in SERIES if series in grids) or SERIES


def band_percents(snapshot: Mapping[str, Any], series: str) -> tuple[int, ...]:
    """The recording's own band points (percent of the reference price)."""
    return tuple(int(p) for p in snapshot["config"]["trade_grids"][series]["prices"])


def reference_cents(snapshot: Mapping[str, Any], series: str, month: str) -> int:
    config = snapshot["config"]
    by_month = config.get("reference_by_month")
    if by_month:
        return int(by_month[series][month])
    return int(config["reference_cents"][series])


def gap_turns(snapshot: Mapping[str, Any], rounds: Iterable[int] | None = None) -> list[dict]:
    """Commodity-slot turns with a recorded selection gap, in completed rounds."""
    done = completed_rounds(snapshot)
    wanted = None if rounds is None else set(rounds)
    series = set(run_series(snapshot))
    return [
        turn
        for turn in snapshot.get("turns", [])
        if turn["round"] in done
        and (wanted is None or turn["round"] in wanted)
        and turn.get("phase") in series
        and not turn.get("skipped")
        and isinstance(turn.get("comparator"), Mapping)
        and turn["comparator"].get("selection_gap") is not None
    ]


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _events(snapshot: Mapping[str, Any], kind: str) -> list[dict]:
    done = completed_rounds(snapshot)
    return [e for e in snapshot.get("events", []) if e.get("type") == kind and e["round"] in done]


# --- the report ---------------------------------------------------------------------------


def selection_gap_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    windows = comparison_windows(snapshot)
    for window in WINDOWS:
        if not windows[window]:
            continue
        turns = gap_turns(snapshot, windows[window])
        for series in run_series(snapshot):
            gaps = [float(t["comparator"]["selection_gap"]) for t in turns if t["phase"] == series]
            mean = _mean(gaps)
            rows.append({
                "window": window,
                "commodity": series,
                "slots": len(gaps),
                "mean_gap_million": million(mean),
                "largest_gap_million": million(max(gaps)) if gaps else None,
                "total_gap_million": million(sum(gaps)) if gaps else None,
            })
    return rows


def pooled_share(snapshot: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    result = {}
    for window, rounds in comparison_windows(snapshot).items():
        if not rounds:
            continue
        shares = [float(t["comparator"]["selection_gap_share"]) for t in gap_turns(snapshot, rounds)
                  if t["comparator"].get("selection_gap_share") is not None]
        mean = _mean(shares)
        result[window] = {"slots": len(shares), "mean_share": None if mean is None else round(mean, 4)}
    return result


def needs_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    records = {int(r["round"]): r for r in snapshot.get("rounds", [])}
    for window, rounds in comparison_windows(snapshot).items():
        if not rounds:
            continue
        chosen = [records[n] for n in sorted(rounds) if n in records]
        for series in run_series(snapshot):
            need = sum(c["needs"][series] for r in chosen for c in r["countries"].values())
            consumed = sum(c["consumed"][series] for r in chosen for c in r["countries"].values())
            shortfall = sum(c["shortfall"][series] for r in chosen for c in r["countries"].values())
            rows.append({
                "window": window,
                "commodity": series,
                "rounds": len(chosen),
                "complete": len(chosen) == len(rounds),
                "unit": units(series).stock_unit,
                "need": need,
                "consumed": consumed,
                "shortfall": shortfall,
                "needs_met": None if not need else round(consumed / need, 4),
            })
    return rows


def country_needs_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    records = snapshot.get("rounds", [])
    for code in snapshot["countries"]:
        for series in run_series(snapshot):
            need = sum(r["countries"][code]["needs"][series] for r in records)
            consumed = sum(r["countries"][code]["consumed"][series] for r in records)
            if not need and not consumed:
                continue
            rows.append({
                "country": code,
                "commodity": series,
                "unit": units(series).stock_unit,
                "need": need,
                "consumed": consumed,
                "needs_met": None if not need else round(consumed / need, 4),
            })
    return rows


def market_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each country's world-market orders per commodity, summed over completed rounds."""
    totals: dict[tuple[str, str], dict[str, Any]] = {}
    for event in _events(snapshot, "market"):
        for order in event.get("orders") or ():
            if order.get("side") not in ("BUY", "SELL") or not order.get("volume"):
                continue
            row = totals.setdefault((event["country"], order["series"]), {
                "country": event["country"], "commodity": order["series"],
                "unit": units(order["series"]).stock_unit,
                "orders": 0, "bought": 0, "sold": 0, "paid": 0, "received": 0, "duties": 0,
            })
            row["orders"] += 1
            if order["side"] == "BUY":
                row["bought"] += order["volume"]
                row["paid"] += order["payment"]
            else:
                row["sold"] += order["volume"]
                row["received"] += order["payment"]
            row["duties"] += order.get("duty") or 0
    rows = []
    for key in sorted(totals, key=lambda k: (list(snapshot["countries"]).index(k[0]),
                                             SERIES.index(k[1]))):
        row = totals[key]
        rows.append({
            **{k: row[k] for k in ("country", "commodity", "unit", "orders", "bought", "sold")},
            "paid_million": million(row["paid"]),
            "received_million": million(row["received"]),
            "duties_million": million(row["duties"]),
        })
    return rows


def market_totals(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """Totals from the engine's round records (payments include duties)."""
    paid = received = duties = 0
    skipped = 0
    for record in snapshot.get("rounds", []):
        for country in record["countries"].values():
            market = country.get("market") or {}
            paid += market.get("paid", 0)
            received += market.get("received", 0)
            duties += market.get("duties", 0)
    failed: dict[str, int] = {}
    for event in _events(snapshot, "market"):
        skipped += 1 if event.get("skipped") else 0
        if event.get("skipped") == "invalid_after_repair":
            failed[event["country"]] = failed.get(event["country"], 0) + 1
    return {
        "paid_million": million(paid),
        "received_million": million(received),
        "duties_million": million(duties),
        "skipped_requests": skipped,
        # Owner decision, November 17, 2026: replies still not settleable after their
        # repair place no order and are counted here, per country.
        "failed_after_repair": dict(sorted(failed.items())),
        "selections_failed_after_repair": dict(sorted(Counter(
            e["actor"] for e in _events(snapshot, "selection_failed")).items())),
        "notebooks_failed_after_repair": dict(sorted(Counter(
            e["country"] for e in _events(snapshot, "notebook_failed")).items())),
    }


def bilateral_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    executions = _events(snapshot, "execution")
    for series in run_series(snapshot):
        chosen = [e for e in executions if e["resource"] == series]
        rows.append({
            "commodity": series,
            "unit": units(series).stock_unit,
            "settled": len(chosen),
            "volume": sum(e["volume"] for e in chosen),
            "payments_million": million(sum(e["payment"] for e in chosen)),
            "duties_million": million(sum(e.get("duty") or 0 for e in chosen)),
        })
    return rows


def storage_rows(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for code in snapshot["countries"]:
        for series in run_series(snapshot):
            discarded = sum(r["countries"][code].get("discarded", {}).get(series, 0)
                            for r in snapshot.get("rounds", []))
            sell_only = sum(r["countries"][code].get("discarded_sell_only", {}).get(series, 0)
                            for r in snapshot.get("rounds", []))
            if discarded or sell_only:
                rows.append({"country": code, "commodity": series,
                             "unit": units(series).stock_unit,
                             "discarded_stock": discarded, "discarded_sell_only": sell_only})
    return rows


def access_rules(snapshot: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [dict(row) for row in snapshot["config"].get("access") or ()]


def world_inputs_record(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    from .real_inputs import REAL_DATA_NOTICE, TEST_WORLD_NOTICE

    record = snapshot["config"].get("world_inputs")
    if not record:
        return {"source": "test world", "notice": TEST_WORLD_NOTICE}
    return {
        "source": "world-inputs file",
        "window": record["window"]["name"],
        "kind": record["window"]["kind"],
        "content_sha256": record["content_sha256"],
        "built": record.get("built"),
        "provisional_count": record["provisional_count"],
        "stand_ins": list(record["stand_ins"]),
        "labels": record["labels"],
        "notice": REAL_DATA_NOTICE,
    }


def build_real_world_report(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    """The version 11 report of one recording; refuses any other version."""
    if not is_real_world(snapshot):
        raise ValueError("The version 11 report reads only version 11 recordings; "
                         "earlier versions keep their own reports and are never pooled with it.")
    months = run_months(snapshot)
    windows = comparison_windows(snapshot)
    return {
        "contract": REPORT_CONTRACT,
        "scope": SCOPE,
        "run": {
            "run_id": snapshot["run_id"],
            "status": snapshot["status"],
            "source_mode": snapshot.get("source_mode"),
            "model_id": snapshot.get("model_id"),
            "rounds_completed": len(snapshot.get("rounds", [])),
            "rounds_total": int(snapshot["config"]["rounds"]),
            "first_month": months[0] if months else None,
            "last_month": months[-1] if months else None,
            "anchoring": snapshot["config"].get("anchoring"),
        },
        "world_inputs": world_inputs_record(snapshot),
        "units": {
            "money": "$ million",
            "crude_oil": "kb (stored volume; offers in kb/d for the month)",
            "lng": "mcm stored, shown in bcm",
            "pipeline_gas": "mcm stored, shown in bcm",
            "soybeans": "kt",
            "wheat": "kt",
        },
        "windows": {name: sorted(rounds) for name, rounds in windows.items()},
        "selection_gap_basis": GAP_BASIS,
        "selection_gaps": selection_gap_rows(snapshot),
        "pooled_gap_share_basis": SHARE_BASIS,
        "pooled_gap_share": pooled_share(snapshot),
        "needs_met": needs_rows(snapshot),
        "needs_met_by_country": country_needs_rows(snapshot),
        "market": market_rows(snapshot),
        "market_totals": market_totals(snapshot),
        "bilateral": bilateral_rows(snapshot),
        "storage_discards": storage_rows(snapshot),
        "access_rules": access_rules(snapshot),
        "skipped_slots": len(_events(snapshot, "slot_skipped")),
    }


# --- Markdown -----------------------------------------------------------------------------


def _number(value: float | None, digits: int = 3) -> str:
    return "—" if value is None else f"{value:,.{digits}f}"


def _percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    if not rows:
        return ["(none)", ""]
    return [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
        *("| " + " | ".join(row) + " |" for row in rows),
        "",
    ]


def report_markdown(report: Mapping[str, Any]) -> str:
    run, world = report["run"], report["world_inputs"]
    lines = [
        f"# Version 11 report — run {run['run_id']}",
        "",
        f"_{report['scope']}_",
        "",
        f"- Status: {run['status']}; {run['rounds_completed']} of {run['rounds_total']} rounds "
        f"({run['first_month']} to {run['last_month']}), {run['anchoring']}.",
        f"- Model: {run['model_id']} ({run['source_mode']}).",
        f"- World: {world['source']}"
        + (f", window {world['window']} ({world['kind']}), file sha256 "
           f"{world['content_sha256'][:12]}…, {world['provisional_count']} provisional values, "
           f"{len(world['stand_ins'])} stand-ins." if world["source"] == "world-inputs file" else "."),
        f"- Data notice shown to the countries: {world['notice']}",
        f"- Windows: early rounds {report['windows']['early']}, late rounds "
        f"{report['windows']['late'] or 'not available (fewer than 8 rounds)'}.",
        "",
        "## Selection gaps per commodity ($ million)",
        "",
        report["selection_gap_basis"],
        "",
    ]
    lines += _table(
        ["Window", "Commodity", "Slots", "Mean gap", "Largest gap"],
        [[r["window"], series_name(r["commodity"]), str(r["slots"]),
          _number(r["mean_gap_million"]), _number(r["largest_gap_million"])]
         for r in report["selection_gaps"]],
    )
    lines += [report["pooled_gap_share_basis"], ""]
    lines += _table(
        ["Window", "Slots", "Mean share"],
        [[window, str(v["slots"]), _number(v["mean_share"], 4)]
         for window, v in report["pooled_gap_share"].items()],
    )
    lines += ["## Needs met", "", "Consumed over needed, all four countries.", ""]
    lines += _table(
        ["Window", "Commodity", "Needed", "Consumed", "Shortfall", "Needs met"],
        [[r["window"] + ("" if r["complete"] else " (incomplete)"), series_name(r["commodity"]),
          stock_text(r["commodity"], r["need"]), stock_text(r["commodity"], r["consumed"]),
          stock_text(r["commodity"], r["shortfall"]), _percent(r["needs_met"])]
         for r in report["needs_met"]],
    )
    lines += ["### By country (whole run)", ""]
    lines += _table(
        ["Country", "Commodity", "Needed", "Consumed", "Needs met"],
        [[r["country"], series_name(r["commodity"]), stock_text(r["commodity"], r["need"]),
          stock_text(r["commodity"], r["consumed"]), _percent(r["needs_met"])]
         for r in report["needs_met_by_country"]],
    )
    totals = report["market_totals"]
    lines += [
        "## World market ($ million)",
        "",
        f"Paid {_number(totals['paid_million'])}, received {_number(totals['received_million'])}, "
        f"duties {_number(totals['duties_million'])}; {totals['skipped_requests']} market "
        "requests skipped.",
        "",
    ]
    lines += _table(
        ["Country", "Commodity", "Orders", "Bought", "Sold", "Paid", "Received", "Duties"],
        [[r["country"], series_name(r["commodity"]), str(r["orders"]),
          stock_text(r["commodity"], r["bought"]), stock_text(r["commodity"], r["sold"]),
          _number(r["paid_million"]), _number(r["received_million"]), _number(r["duties_million"])]
         for r in report["market"]],
    )
    lines += ["## Bilateral trades ($ million)", ""]
    lines += _table(
        ["Commodity", "Settled", "Volume", "Payments", "Duties"],
        [[series_name(r["commodity"]), str(r["settled"]), stock_text(r["commodity"], r["volume"]),
          _number(r["payments_million"]), _number(r["duties_million"])]
         for r in report["bilateral"]],
    )
    lines += [f"Skipped slots (only HOLD was legal): {report['skipped_slots']}.", "",
              "## Storage discards", ""]
    lines += _table(
        ["Country", "Commodity", "Stock discarded", "Sell-only stock discarded"],
        [[r["country"], series_name(r["commodity"]), stock_text(r["commodity"], r["discarded_stock"]),
          stock_text(r["commodity"], r["discarded_sell_only"])]
         for r in report["storage_discards"]],
    )
    lines += ["## Access rules in the run", ""]
    lines += _table(
        ["Exporter", "Importer", "Commodity", "State", "Parameter", "From", "Until", "Label",
         "Events"],
        [[r["exporter"], r["importer"], series_name(r["series"]), r["state"],
          r.get("parameter") or "—", r["start"], r.get("end") or "—", r["label"],
          ", ".join(r.get("events", ())) or "—"]
         for r in report["access_rules"]],
    )
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("trace", type=Path, help="a recorded version 11 run (JSON)")
    parser.add_argument("--markdown", type=Path, help="write the report as Markdown")
    parser.add_argument("--json", type=Path, help="write the report as JSON")
    args = parser.parse_args(argv)
    from .episode import EpisodeController
    from .trace import read_trace_text

    try:
        snapshot = EpisodeController.load_replay(read_trace_text(args.trace)).snapshot()
        report = build_real_world_report(snapshot)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f"cannot report {args.trace}: {error}\n")
    text = report_markdown(report)
    if args.markdown:
        args.markdown.write_text(text, encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if not args.markdown and not args.json:
        print(text, end="")


if __name__ == "__main__":
    main()
