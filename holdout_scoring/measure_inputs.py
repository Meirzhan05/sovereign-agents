"""Inputs fixed before any holdout run that the 1.1 measures read (plan 1.0, re-freeze 1).

The engine owns these files (ADRs 0041–0043); this package only reads them:

- ``measure_inputs.json``: the smallest size step per series (ADR 0041's
  ladder), the simulation's resolution in 1.1(a) and 1.1(d);
- ``access.csv``: the access table (ADR 0042, Decision 5), one row per directed
  pair, series and month with its state;
- ``sell_amounts.csv``: the sell amount ``X(i, k, t)`` from the input file
  (ADR 0043), for the input-dominated flag of 1.1(c) and (d).

It also fixes the scored links of plan 1.7 and reads a simulated link,
including the merged ``OTHER`` crude link of ADR 0039's fallback.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from holdout_scoring.inputs import (
    COMMODITIES,
    COUNTRIES,
    ESTIMATE,
    FALLBACK,
    IMPORTER,
    NODES,
    OTHER,
    WORLD,
    InputError,
    Link,
    SimulatedRun,
    _commodity,
    _month,
    _read_csv,
    sha256_file,
)

ACCESS_STATES = ("open", "tariff", "limited", "discounted", "closed")
"""ADR 0042, Decision 5. Only ``closed`` stops trade; the others change its terms."""


def scored_links(adr0039_case: str) -> tuple[Link, ...]:
    """Plan 1.7's scored links.

    RU→CN, US→CN, IR→CN and W→CN for all five series, US→W and W→US crude. In
    ADR 0039's fallback the merged ``OTHER→CN`` crude link replaces IR→CN and
    W→CN crude (ADR 0039 item 7).
    """
    if adr0039_case not in (FALLBACK, ESTIMATE):
        raise InputError(f"unknown ADR 0039 case {adr0039_case!r}")
    out: list[Link] = []
    for commodity in COMMODITIES:
        for source in ("RU", "US", "IR", WORLD):
            if commodity == "crude" and adr0039_case == FALLBACK and source in ("IR", WORLD):
                continue
            out.append((source, IMPORTER, commodity))
        if commodity == "crude" and adr0039_case == FALLBACK:
            out.append((OTHER, IMPORTER, "crude"))
    out += [("US", WORLD, "crude"), (WORLD, "US", "crude")]
    return tuple(out)


def simulated_value(run: SimulatedRun, link: Link, month: str) -> float:
    """``S`` on a link; the simulation's ``OTHER`` crude is its IR→CN plus W→CN crude."""
    exporter, importer, commodity = link
    if exporter == OTHER:
        return run.value(("IR", importer, commodity), month) + run.value(
            (WORLD, importer, commodity), month
        )
    return run.value(link, month)


@dataclass(frozen=True)
class MeasureInputs:
    """``measure_inputs.json``: ``{"smallest_step": {"crude": 30.0, ...}}`` in plan units."""

    smallest_step: Mapping[str, float]
    source_sha256: str = ""


def measure_inputs_from_dict(data: Mapping[str, object], source: str = "inputs") -> MeasureInputs:
    steps = data.get("smallest_step")
    if not isinstance(steps, Mapping):
        raise InputError(f"{source}: needs a 'smallest_step' object mapping series to a size")
    out: dict[str, float] = {}
    for commodity, raw in steps.items():
        name = _commodity(str(commodity), source)
        if not isinstance(raw, int | float) or not math.isfinite(raw) or raw <= 0:
            raise InputError(f"{source}: smallest_step.{name} must be a positive number")
        out[name] = float(raw)
    missing = sorted(set(COMMODITIES) - set(out))
    if missing:
        raise InputError(f"{source}: smallest_step lacks {missing}")
    return MeasureInputs(smallest_step=out)


def load_measure_inputs(path: Path) -> MeasureInputs:
    data = json.loads(path.read_text(encoding="utf-8"))
    loaded = measure_inputs_from_dict(data, source=path.name)
    return MeasureInputs(smallest_step=loaded.smallest_step, source_sha256=sha256_file(path))


@dataclass(frozen=True)
class AccessTable:
    """The access table: ``(exporter, importer, commodity, month) -> state``.

    A directed pair, series and month with no row is **not** assumed open: a
    question about it is refused, so a gap in the engine's table cannot pass as
    access.
    """

    states: Mapping[tuple[str, str, str, str], str]
    source_sha256: str = ""

    def state(self, exporter: str, importer: str, commodity: str, month: str) -> str:
        key = (exporter, importer, commodity, month)
        if key not in self.states:
            raise InputError(f"access table has no row for {exporter}→{importer} {commodity} {month}")
        return self.states[key]

    def other_open_destination(self, link: Link, month: str) -> bool:
        """Whether the exporter has an open destination for the series besides ``link``'s importer.

        Destinations are the other countries and ``W``; every state but
        ``closed`` is open (README reading 18).
        """
        exporter, importer, commodity = link
        for destination in (*COUNTRIES, WORLD):
            if destination in (exporter, importer):
                continue
            if self.state(exporter, destination, commodity, month) != "closed":
                return True
        return False


def access_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> AccessTable:
    states: dict[tuple[str, str, str, str], str] = {}
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        exporter, importer = row["exporter"].strip(), row["importer"].strip()
        if exporter not in NODES or importer not in NODES or exporter == importer:
            raise InputError(f"{where}: bad pair {exporter!r}→{importer!r}")
        commodity = _commodity(row["commodity"], where)
        month = _month(row["month"], where)
        state = row["state"].strip()
        if state not in ACCESS_STATES:
            raise InputError(f"{where}: state must be one of {ACCESS_STATES}, not {state!r}")
        key = (exporter, importer, commodity, month)
        if key in states:
            raise InputError(f"{where}: duplicate row")
        states[key] = state
    return AccessTable(states=states)


def load_access(path: Path) -> AccessTable:
    rows = _read_csv(path, ("exporter", "importer", "commodity", "month", "state"))
    return AccessTable(states=access_from_rows(rows, path.name).states,
                       source_sha256=sha256_file(path))


@dataclass(frozen=True)
class SellAmounts:
    """``X(i, k, t)`` from the input file, in plan units (ADR 0043)."""

    values: Mapping[tuple[str, str, str], float] = field(default_factory=dict)
    source_sha256: str = ""

    def value(self, country: str, commodity: str, month: str) -> float | None:
        return self.values.get((country, commodity, month))


def sell_amounts_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> SellAmounts:
    values: dict[tuple[str, str, str], float] = {}
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        country = row["country"].strip()
        if country not in COUNTRIES:
            raise InputError(f"{where}: unknown country {country!r}")
        commodity = _commodity(row["commodity"], where)
        month = _month(row["month"], where)
        try:
            value = float(row["value"])
        except ValueError as exc:
            raise InputError(f"{where}: value must be a number") from exc
        if not math.isfinite(value) or value < 0:
            raise InputError(f"{where}: value must be finite and not negative")
        key = (country, commodity, month)
        if key in values:
            raise InputError(f"{where}: duplicate row")
        values[key] = value
    return SellAmounts(values=values)


def load_sell_amounts(path: Path) -> SellAmounts:
    rows = _read_csv(path, ("country", "commodity", "month", "value"))
    return SellAmounts(values=sell_amounts_from_rows(rows, path.name).values,
                       source_sha256=sha256_file(path))
