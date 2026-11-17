"""Version 11 runs built from one world-inputs file (Milestone 6 PR 6).

    uv run python -m sovereign_agents.world_loader FILE              # check and summarize
    uv run python -m sovereign_agents.world_loader FILE --out CONFIG  # also write the config

``tradeflows.world_inputs`` writes one file per window (development, holdout or
comparison). ``config_from_world_inputs`` turns it into a configuration version 11
that the engine plays, converting the file's flow units into the engine's stored
units:

- **Rounds:** one per month of the window, warm-up included, from its first month.
- **Need and sell amount (ADR 0043):** each country's month-``t`` cells. Crude kb/d
  times the days of month ``t`` gives kb; gas bcm times 1,000 gives mcm; grains stay
  kt. Each month's label is the worse of the two cells' labels.
- **Reference price (ADR 0041):** ``W(t-1)`` per series and round month, in cents.
- **Ladder (ADR 0041 Decision 4):** each series' top step, given in the file's flow
  unit and converted to trade units (crude kb/d, gas mcm, grains kt); the engine
  builds the four steps from it.
- **Transport spread (ADR 0042 Decision 2)** and the **mmbtu-per-mcm factor**.
- **Treasury (ADR 0041 Decision 7):** each country's starting money, in $ thousand.
  Opening stocks are zero; the warm-up months fill them.
- **Storage (ADR 0045):** one capacity per cell, gas in mcm.
- **Access (ADR 0042):** the file's rows, one per pair, series and month, merged
  into date ranges; ``open`` rows are left out because open is the default. A row's
  ``events`` names the event texts that announced it (ADR 0044 Decision 5).

Every value keeps its label. A cell with no value (labeled ``provisional``) stops the
load unless a **stand-in** for it is given; each stand-in used is recorded in the
configuration's ``world_inputs`` record. ``DEVELOPMENT_STAND_INS`` holds the ones
proposed for the development window; they are a researcher's choice, not data.

**Holdout guard** (``check_world_guard``): a holdout window may not start while any
value is provisional, any stand-in is used, the mmbtu factor is provisional, or its
event texts are missing or not frozen by the owner. A development or comparison
window may not reach 2025.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from .band_rules import round_half_even
from .real_units import SERIES, check_month, days_in_month, month_range

FORMAT = "sovereign-agents-world-inputs-1"
KINDS = ("development", "holdout", "comparison")
HOLDOUT = "holdout"
FIRST_HOLDOUT_MONTH = "2025-01"
# The file's country codes and the engine's.
COUNTRIES = {"CHN": "CN", "USA": "US", "RUS": "RU", "IRN": "IR"}
NAMES = {"CN": "China", "US": "United States", "RU": "Russia", "IR": "Iran"}
WORLD = "W"
LABEL_RANK = {"reported": 0, "mirror": 1, "estimated": 2, "provisional": 3}
STORAGE_CELLS = ("crude_oil", "gas", "soybeans", "wheat")
GAS = ("lng", "pipeline_gas")
FLOW_UNITS = {"crude_oil": "kb/d", "lng": "bcm", "pipeline_gas": "bcm",
              "soybeans": "kt", "wheat": "kt"}
STOCK_UNITS = {"crude_oil": "kb", "gas": "bcm", "soybeans": "kt", "wheat": "kt"}
PRICE_UNITS = {"crude_oil": "USD/bbl", "lng": "USD/mmbtu", "pipeline_gas": "USD/mmbtu",
               "soybeans": "USD/t", "wheat": "USD/t"}
BAND = [0.65, 0.82, 1.0, 1.18, 1.35]
# Stand-in kinds: ``missing_amount`` (a need or sell cell), and per series
# ``transport_half_spread`` (a share, for an empty or negative cell) and ``ladder_top``
# (in the file's flow unit).
STAND_IN_KINDS = ("missing_amount", "transport_half_spread", "ladder_top")
RECORD_FIELDS = frozenset({"format", "content_sha256", "built", "window", "provisional_count",
                           "labels", "stand_ins"})
_SHA256 = re.compile(r"[0-9a-f]{64}")

# Stand-ins proposed for the development window's empty cells (November 13, 2026):
# - a need or sell amount with no volume (Russia's LNG imports of 2021-11, read for the
#   2021-12 round) counts as zero;
# - pipeline gas, which has no partner-year with both sides' monthly records, takes the
#   test world's provisional 0.05 transport half-spread.
DEVELOPMENT_STAND_INS: dict[str, Any] = {
    "missing_amount": 0,
    "transport_half_spread": {"pipeline_gas": "0.05"},
}


class WorldInputsError(ValueError):
    """The world-inputs file cannot be loaded into a run."""


# --- helpers ---------------------------------------------------------------------------


def worst(labels: Iterable[str]) -> str:
    return max(labels, key=lambda label: LABEL_RANK[label])


def _decimal(value: Any, where: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WorldInputsError(f"{where} must be a number")
    return Decimal(str(value))


def _cell(node: Any, where: str, unit: str | None = None) -> Mapping[str, Any]:
    if not isinstance(node, Mapping) or not {"value", "unit", "label"} <= set(node):
        raise WorldInputsError(f"{where} is not a value cell")
    if node["label"] not in LABEL_RANK:
        raise WorldInputsError(f"{where} has an unknown label {node['label']!r}")
    if unit is not None and node["unit"] != unit:
        raise WorldInputsError(f"{where} is in {node['unit']!r}, expected {unit!r}")
    return node


def check_stand_ins(stand_ins: Mapping[str, Any]) -> dict[str, Any]:
    """Stand-ins name known kinds and hold plain numbers or decimal strings."""
    if not isinstance(stand_ins, Mapping) or not set(stand_ins) <= set(STAND_IN_KINDS):
        raise WorldInputsError(f"stand-in kinds are {', '.join(STAND_IN_KINDS)}")

    def plain(value: Any, where: str) -> Any:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise WorldInputsError(f"stand-in {where} must be a number or a decimal string")
        return value

    checked: dict[str, Any] = {}
    for kind, value in stand_ins.items():
        if kind == "missing_amount":
            checked[kind] = plain(value, kind)
            continue
        if not isinstance(value, Mapping) or not set(value) <= set(SERIES):
            raise WorldInputsError(f"stand-in {kind} maps series names to values")
        checked[kind] = {s: plain(v, f"{kind}.{s}") for s, v in value.items()}
    return checked


class _Load:
    """One load: its stand-ins and the record of those used."""

    def __init__(self, stand_ins: Mapping[str, Any]) -> None:
        self.stand_ins = check_stand_ins(stand_ins)
        self.used: list[dict[str, Any]] = []

    def stand_in(self, where: str, key: str, series: str | None = None) -> Any:
        value = self.stand_ins.get(key)
        if isinstance(value, Mapping):
            value = value.get(series)
        if value is None:
            raise WorldInputsError(
                f"{where} has no value (provisional) and no stand-in was given for it"
            )
        self.used.append({"path": where, "value": value, "stand_in": key})
        return value

    def stored(self, node: Mapping[str, Any], where: str, series: str, month: str) -> int:
        """One flow cell in the engine's stored units."""
        _cell(node, where, FLOW_UNITS[series])
        value = node["value"]
        if value is None:
            value = self.stand_in(where, "missing_amount")
        amount = _decimal(value, where)
        if amount < 0:
            raise WorldInputsError(f"{where} is negative")
        if series == "crude_oil":
            amount *= days_in_month(month)
        elif series in GAS:
            amount *= 1000
        return round_half_even(amount)


# --- the load --------------------------------------------------------------------------


def config_from_world_inputs(
    document: Mapping[str, Any],
    *,
    event_texts: Mapping[str, Any] | None = None,
    stand_ins: Mapping[str, Any] | None = None,
    seed: int = 42,
    max_history: int = 6,
    anchoring: str = "free_running",
) -> Any:
    """A configuration version 11 built from one world-inputs document."""
    from .band_rules import ladder
    from .config import (
        V11_BAND_PERCENTS,
        WORLD_SOURCE_INPUTS,
        RealCountryConfig,
        RealWorldEpisodeConfig,
        TradeGrid,
    )

    if not isinstance(document, Mapping) or document.get("format") != FORMAT:
        raise WorldInputsError(f"not a world-inputs file of format {FORMAT}")
    if document.get("config_version") != 11:
        raise WorldInputsError("the file is not for configuration version 11")
    from tradeflows.world_inputs import content_hash

    if content_hash(dict(document)) != document.get("content_sha256"):
        raise WorldInputsError("the file's content does not match its content_sha256")
    load = _Load(stand_ins or {})
    window = document["window"]
    if window.get("kind") == HOLDOUT:
        # Refuse a holdout file with the guard's reasons before converting it: its
        # provisional cells (unpriced tariffs, g_k limits) cannot become engine rows.
        factor_label = document["conversion_factors"]["mmbtu_per_bcm"]["label"]
        problems = holdout_problems(int(document["provisional_count"]), [], factor_label,
                                    event_texts)
        if problems:
            raise WorldInputsError("a holdout run cannot start: " + "; ".join(problems))
    rounds = list(window["rounds"])
    for month in rounds:
        check_month(month)
    if rounds != list(month_range(rounds[0], len(rounds))):
        raise WorldInputsError("the window's rounds are not consecutive months")
    parameters = document["parameters"]
    band = _cell(parameters["band"], "parameters.band")
    if band["value"] != BAND or tuple(round(v * 100) for v in BAND) != V11_BAND_PERCENTS:
        raise WorldInputsError(f"parameters.band must be {BAND} (ADR 0041 Decision 3)")
    if _cell(parameters["reserve_weight"], "parameters.reserve_weight")["value"] != 0:
        raise WorldInputsError("parameters.reserve_weight must be 0 (ADR 0041 Decision 6)")

    series_inputs: dict[str, Any] = {}
    for file_code, code in COUNTRIES.items():
        series_inputs[code] = {}
        for series in SERIES:
            series_inputs[code][series] = {}
            for month in rounds:
                cells = {}
                for flow in ("need", "sell"):
                    where = f"{flow}.{file_code}.{series}.{month}"
                    node = document[flow][file_code][series][month]
                    cells[flow] = (load.stored(node, where, series, month), node["label"])
                series_inputs[code][series][month] = {
                    "need": cells["need"][0], "sell": cells["sell"][0],
                    "label": worst([cells["need"][1], cells["sell"][1]]),
                }

    reference_by_month: dict[str, dict[str, int]] = {}
    for series in SERIES:
        reference_by_month[series] = {}
        for month in rounds:
            where = f"world_price.{series}.months.{month}"
            node = _cell(document["world_price"][series]["months"][month], where,
                         PRICE_UNITS[series])
            if node["value"] is None:
                raise WorldInputsError(f"{where} has no price; a round cannot be priced")
            cents = round_half_even(_decimal(node["value"], where) * 100)
            if cents < 1:
                raise WorldInputsError(f"{where} is not a positive price")
            reference_by_month[series][month] = cents

    trade_grids = {}
    for series in SERIES:
        where = f"parameters.ladder.{series}"
        node = _cell(parameters["ladder"][series], where, FLOW_UNITS[series])
        top = _decimal(node["top"] if node["value"] is not None
                       else load.stand_in(where, "ladder_top", series), f"{where}.top")
        if series in GAS:
            top *= 1000
        try:
            steps = ladder(round_half_even(top))
        except ValueError as error:
            raise WorldInputsError(f"{where}: {error} in trade units") from None
        trade_grids[series] = TradeGrid(quantities=steps, prices=V11_BAND_PERCENTS)

    spread, spread_labels = {}, []
    for series in SERIES:
        where = f"parameters.transport_half_spread.{series}"
        node = _cell(parameters["transport_half_spread"][series], where, "share of W")
        value = node["value"]
        if value is None or _decimal(value, where) < 0:
            # Empty, or negative (a median CIF/FOB ratio below 1): not a usable spread.
            value = load.stand_in(where, "transport_half_spread", series)
        spread[series] = str(value)
        spread_labels.append(node["label"])

    factor = _cell(document["conversion_factors"]["mmbtu_per_bcm"],
                   "conversion_factors.mmbtu_per_bcm")
    per_mcm = _decimal(factor["mmbtu_per_mcm"], "conversion_factors.mmbtu_per_bcm.mmbtu_per_mcm")
    mmbtu_per_mcm = format(per_mcm.normalize(), "f")

    treasury_labels, countries = {}, []
    for file_code, code in COUNTRIES.items():
        where = f"treasury.{file_code}"
        node = _cell(document["treasury"][file_code], where, "USD million")
        if node["value"] is None:
            raise WorldInputsError(f"{where} has no value")
        credits = round_half_even(_decimal(node["value"], where) * 1000)  # $ thousand
        treasury_labels[code] = node["label"]
        first = {s: series_inputs[code][s][rounds[0]] for s in SERIES}
        countries.append(RealCountryConfig(
            code, NAMES[code],
            {s: 0 for s in SERIES},
            {s: first[s]["sell"] for s in SERIES},
            {s: first[s]["need"] for s in SERIES},
            credits,
        ))

    storage: dict[str, Any] = {}
    for file_code, code in COUNTRIES.items():
        storage[code] = {}
        for cell in STORAGE_CELLS:
            where = f"storage_capacity.{file_code}.{cell}"
            node = _cell(document["storage_capacity"][file_code][cell], where, STOCK_UNITS[cell])
            if node["value"] is None:
                raise WorldInputsError(f"{where} has no value")
            amount = _decimal(node["value"], where) * (1000 if cell == "gas" else 1)
            storage[code][cell] = {"value": round_half_even(amount), "label": node["label"]}

    access = access_rows_from_file(document["access"]["rows"], rounds)

    record = {
        "format": FORMAT,
        "content_sha256": document["content_sha256"],
        "built": str(document.get("built", "")),
        "window": {"name": window["name"], "kind": window["kind"], "rounds": rounds},
        "provisional_count": int(document["provisional_count"]),
        "labels": {
            "mmbtu_per_mcm": factor["label"],
            "transport_half_spread": worst(spread_labels),
            "treasury": treasury_labels,
        },
        "stand_ins": load.used,
    }
    return RealWorldEpisodeConfig(
        rounds=len(rounds),
        seed=seed,
        max_history=max_history,
        countries=tuple(countries),
        trade_grids=trade_grids,
        start_month=rounds[0],
        reference_cents={s: reference_by_month[s][rounds[0]] for s in SERIES},
        mmbtu_per_mcm=mmbtu_per_mcm,
        world_source=WORLD_SOURCE_INPUTS,
        transport_half_spread=spread,
        access=tuple(access),
        series_inputs=series_inputs,
        storage_capacity=storage,
        anchoring=anchoring,
        event_texts=event_texts,
        reference_by_month=reference_by_month,
        world_inputs=record,
    )


def access_rows_from_file(rows: Iterable[Mapping[str, Any]], rounds: list[str]) -> list[dict]:
    """The file's per-month rows as engine rows with date ranges.

    Consecutive months of one pair and series with the same state, parameter, label,
    source and events become one row; its end is the month after its last, or none
    when it runs to the last round. ``open`` rows are left out.
    """
    index = {month: number for number, month in enumerate(rounds)}
    grouped: dict[tuple[str, str, str], list[Mapping[str, Any]]] = {}
    for row in rows:
        if row["value"] == "open":
            continue
        if row["month"] not in index:
            raise WorldInputsError(f"access row month {row['month']} is not a round")
        exporter = COUNTRIES.get(row["exporter"], row["exporter"])
        importer = COUNTRIES.get(row["importer"], row["importer"])
        if WORLD not in (exporter, importer) and not {exporter, importer} <= set(NAMES):
            raise WorldInputsError(f"access row names an unknown node {row['exporter']}")
        grouped.setdefault((exporter, importer, row["series"]), []).append(row)
    result: list[dict[str, Any]] = []
    for (exporter, importer, series), found in sorted(grouped.items()):
        found.sort(key=lambda row: row["month"])
        current: dict[str, Any] | None = None
        last = -2
        for row in found:
            parameter = row.get("parameter")
            if parameter is None and row["value"] in ("tariff", "limited", "discounted"):
                raise WorldInputsError(
                    f"access row {row['exporter']}->{row['importer']} {row['series']} "
                    f"{row['month']} is {row['value']} with no parameter (provisional)"
                )
            key = {
                "state": row["value"],
                "parameter": None if parameter is None else _parameter(row),
                "label": row["label"],
                "source": row["source"],
                "events": list(row.get("events") or []),
            }
            number = index[row["month"]]
            if current is not None and number == last + 1 and all(
                current[k] == key[k] for k in key
            ):
                last = number
                continue
            if current is not None:
                result.append(_finish(current, last, rounds))
            current = {"exporter": exporter, "importer": importer, "series": series,
                       "start": row["month"], **key}
            last = number
        if current is not None:
            result.append(_finish(current, last, rounds))
    return result


def _parameter(row: Mapping[str, Any]) -> str:
    value = _decimal(row["parameter"], f"access {row['exporter']}->{row['importer']}")
    if row["value"] == "limited":
        return str(round_half_even(value))
    return format(value.normalize(), "f")


def _finish(row: dict[str, Any], last: int, rounds: list[str]) -> dict[str, Any]:
    end = None if last == len(rounds) - 1 else rounds[last + 1]
    out = {key: row[key] for key in ("exporter", "importer", "series", "state", "parameter",
                                      "start", "label", "source")}
    out["end"] = end
    if row["events"]:
        out["events"] = row["events"]
    return out


# --- configuration checks ----------------------------------------------------------------


def validate_world_fields(config: Any) -> None:
    """The world-source fields agree; normalizes ``reference_by_month`` and the record."""
    from .config import WORLD_SOURCE_INPUTS

    months = list(month_range(config.start_month, config.rounds))
    from_file = config.world_source == WORLD_SOURCE_INPUTS
    present = [config.reference_by_month is not None, config.world_inputs is not None,
               config.series_inputs is not None, config.storage_capacity is not None]
    if from_file and not all(present):
        raise ValueError("a world-inputs run needs reference_by_month, world_inputs, "
                         "series_inputs and storage_capacity")
    if not from_file and (present[0] or present[1]):
        raise ValueError("reference_by_month and world_inputs come only from a world-inputs file")
    if not from_file:
        return
    by_month = config.reference_by_month
    if not isinstance(by_month, Mapping) or set(by_month) != set(config.RESOURCE_NAMES):
        raise ValueError("reference_by_month must name every version 11 series")
    normalized: dict[str, dict[str, int]] = {}
    for series in config.RESOURCE_NAMES:
        prices = by_month[series]
        if not isinstance(prices, Mapping) or set(prices) != set(months):
            raise ValueError(f"reference_by_month.{series} must give exactly the run months")
        normalized[series] = {}
        for month in months:
            cents = prices[month]
            if isinstance(cents, bool) or not isinstance(cents, int) or cents < 1:
                raise ValueError(f"reference_by_month.{series}.{month} must be positive cents")
            normalized[series][month] = cents
    if dict(config.reference_cents) != {s: normalized[s][months[0]] for s in normalized}:
        raise ValueError("reference_cents must be the first round's reference prices")
    object.__setattr__(config, "reference_by_month", normalized)
    object.__setattr__(config, "world_inputs", _record(config.world_inputs, months))


def _record(value: Any, months: list[str]) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) != RECORD_FIELDS:
        raise ValueError(f"world_inputs has exactly the fields {sorted(RECORD_FIELDS)}")
    if value["format"] != FORMAT:
        raise ValueError(f"world_inputs.format must be {FORMAT}")
    if not isinstance(value["content_sha256"], str) or not _SHA256.fullmatch(value["content_sha256"]):
        raise ValueError("world_inputs.content_sha256 must be a lowercase sha256")
    window = value["window"]
    if (not isinstance(window, Mapping) or set(window) != {"name", "kind", "rounds"}
            or window["kind"] not in KINDS or list(window["rounds"]) != months):
        raise ValueError("world_inputs.window must name its kind and exactly the run months")
    count = value["provisional_count"]
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("world_inputs.provisional_count must be a count")
    labels = value["labels"]
    if (not isinstance(labels, Mapping)
            or set(labels) != {"mmbtu_per_mcm", "transport_half_spread", "treasury"}
            or labels["mmbtu_per_mcm"] not in LABEL_RANK
            or labels["transport_half_spread"] not in LABEL_RANK):
        raise ValueError("world_inputs.labels names the factor, spread and treasury labels")
    if not isinstance(value["stand_ins"], (list, tuple)) or any(
        not isinstance(item, Mapping) or set(item) != {"path", "value", "stand_in"}
        for item in value["stand_ins"]
    ):
        raise ValueError("world_inputs.stand_ins lists each stand-in's path, value and kind")
    return json.loads(json.dumps(value))


def check_world_guard(config: Any) -> None:
    """Refuse a run the test design does not allow (holdout plan 1.0, TM1, TM6)."""
    months = list(month_range(config.start_month, config.rounds))
    record = config.world_inputs
    _check_event_labels(config)
    if record is None:
        return
    kind = record["window"]["kind"]
    if kind != HOLDOUT:
        if months[-1] >= FIRST_HOLDOUT_MONTH:
            raise ValueError(f"only a holdout window may reach {FIRST_HOLDOUT_MONTH}")
        return
    problems = holdout_problems(record["provisional_count"], record["stand_ins"],
                                record["labels"]["mmbtu_per_mcm"], config.event_texts)
    if problems:
        raise ValueError("a holdout run cannot start: " + "; ".join(problems))


def holdout_problems(
    provisional_count: int,
    stand_ins: list[Any],
    factor_label: str,
    event_texts: Mapping[str, Any] | None,
) -> list[str]:
    """Why a holdout run may not start yet; empty when it may."""
    problems = []
    if provisional_count:
        problems.append(f"{provisional_count} values are still provisional")
    if stand_ins:
        problems.append(f"{len(stand_ins)} stand-ins are used")
    if factor_label == "provisional":
        problems.append("the mmbtu-per-mcm factor is provisional")
    if event_texts is None:
        problems.append("no event texts are configured")
    elif not event_texts["frozen"]:
        problems.append("the event-text file is not frozen by the owner")
    return problems


def _check_event_labels(config: Any) -> None:
    """Every event an access row names has a text shown no later than the row binds
    (ADR 0036 rule 6, ADR 0044 Decision 5)."""
    named: dict[str, str] = {}
    for row in config.access:
        for event in row.get("events", ()):
            named[event] = min(named.get(event, row["start"]), row["start"])
    if not named:
        return
    texts = config.event_texts
    if texts is None:
        raise ValueError(f"access rows name events {sorted(named)} but no event texts are set")
    first: dict[str, str] = {}
    for text in texts["texts"]:
        first[text["event_id"]] = min(first.get(text["event_id"], text["shown_from"]),
                                      text["shown_from"])
    for event, start in sorted(named.items()):
        if event not in first:
            raise ValueError(f"access rows name event {event}, which has no text")
        if first[event] > start:
            raise ValueError(f"event {event}'s rule binds in {start}, before its text informs")


# --- command line ----------------------------------------------------------------------


def summary(config: Any) -> list[str]:
    record = config.world_inputs
    months = list(month_range(config.start_month, config.rounds))
    lines = [
        f"window {record['window']['name']} ({record['window']['kind']}): "
        f"{months[0]} to {months[-1]}, {config.rounds} rounds",
        f"file content_sha256 {record['content_sha256']}, built {record['built'] or '-'}",
        f"provisional values in the file: {record['provisional_count']}",
        f"mmbtu per mcm {config.mmbtu_per_mcm} ({record['labels']['mmbtu_per_mcm']}); "
        f"transport half-spreads {dict(config.transport_half_spread)} "
        f"({record['labels']['transport_half_spread']})",
        "treasuries ($ million): " + ", ".join(
            f"{c.code} {c.initial_credits / 1000:,.0f}" for c in config.countries
        ),
        f"access rows: {len(config.access)}, labeled with events: "
        f"{sorted({e for row in config.access for e in row.get('events', ())})}",
        "event texts: " + ("none" if config.event_texts is None else
                           f"{config.event_texts['file_version']} "
                           f"(frozen: {config.event_texts['frozen']})"),
        f"stand-ins used: {len(record['stand_ins'])}",
    ]
    lines += [f"  {item['path']} = {item['value']} ({item['stand_in']})"
              for item in record["stand_ins"]]
    return lines


# Milestone 6 PR 7: the dashboard and the run CLI name a world-inputs file by path; this
# environment variable gives the default path.
WORLD_INPUTS_ENV = "SOVEREIGN_WORLD_INPUTS"


@dataclass(frozen=True)
class LoadedWorld:
    """A version 11 configuration built from one file, with what to show before a run."""

    path: Path
    config: Any
    summary: tuple[str, ...]

    @property
    def record(self) -> Mapping[str, Any]:
        return self.config.world_inputs

    @property
    def provisional_count(self) -> int:
        return int(self.record["provisional_count"])

    @property
    def kind(self) -> str:
        return str(self.record["window"]["kind"])

    @property
    def notice(self) -> str:
        """The data notice every country request carries for this run."""
        from .real_inputs import REAL_DATA_NOTICE

        return REAL_DATA_NOTICE

    def as_dict(self) -> dict[str, Any]:
        return {
            "file": str(self.path),
            "window": self.record["window"]["name"],
            "kind": self.kind,
            "rounds": self.config.rounds,
            "content_sha256": self.record["content_sha256"],
            "provisional_count": self.provisional_count,
            "stand_ins": len(self.record["stand_ins"]),
            "notice": self.notice,
            "summary": list(self.summary),
        }


def event_texts_for(document: Mapping[str, Any]) -> dict[str, Any]:
    """The event-text entry a window uses: the holdout file, or the development texts."""
    from tradeflows import event_texts as et

    kind = document.get("window", {}).get("kind") if isinstance(document, Mapping) else None
    return (et.run_entry(et.EVENT_TEXTS_FILE) if kind == HOLDOUT
            else et.run_entry(et.DEVELOPMENT_TEXTS_FILE, window=True))


def load_world_file(
    path: str | Path,
    *,
    seed: int = 42,
    stand_ins: bool = True,
    event_texts: bool = True,
    anchoring: str = "free_running",
) -> LoadedWorld:
    """Read, check and load one world-inputs file; any problem is a ``ValueError``.

    The holdout guard runs as the configuration is built, so a holdout window with
    provisional values, stand-ins or unfrozen event texts is refused here.
    """
    file = Path(path).expanduser()
    try:
        document = json.loads(file.read_text(encoding="utf-8"))
    except OSError as error:
        raise WorldInputsError(f"cannot read {file}: {error.strerror or error}") from None
    except (UnicodeError, json.JSONDecodeError):
        raise WorldInputsError(f"{file} is not a JSON file") from None
    texts = event_texts_for(document) if event_texts else None
    config = config_from_world_inputs(
        document,
        event_texts=texts,
        stand_ins=deepcopy(DEVELOPMENT_STAND_INS) if stand_ins else None,
        seed=seed,
        anchoring=anchoring,
    )
    return LoadedWorld(file, config, tuple(summary(config)))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("file", type=Path, help="a world-inputs JSON file")
    parser.add_argument("--no-stand-ins", action="store_true",
                        help="refuse empty cells instead of using DEVELOPMENT_STAND_INS")
    parser.add_argument("--no-event-texts", action="store_true",
                        help="build without event texts (refused when rows name events)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, help="write the configuration as JSON")
    args = parser.parse_args(argv)
    try:
        loaded = load_world_file(args.file, seed=args.seed, stand_ins=not args.no_stand_ins,
                                 event_texts=not args.no_event_texts)
    except ValueError as error:
        parser.exit(1, f"cannot load {args.file}: {error}\n")
    for line in loaded.summary:
        print(line)
    if args.out:
        args.out.write_text(json.dumps(loaded.config.as_dict(), indent=1) + "\n", encoding="utf-8")
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
