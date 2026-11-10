"""1.0's diagnostics reported with every run (plan 1.0, re-freeze 1). Not measures; never tested.

- **Skipped slots** with their reason (ADR 0040), from ``slots.csv``.
- **Re-exported volume** per country, series and month (ADR 0040), from the
  simulated flows (:func:`holdout_scoring.links.re_exports`).
- **The cross-commodity diagnostic**: dollars spent and need left per series
  at round end, per country (ADR 0040), from ``round_end.csv``.
- **Discarded and unsold stock** per country, series and month (ADRs 0043,
  0045), from ``round_end.csv``: where the real supply and the agents' choices
  disagree.
- **Affordability refusals** (``refusals.csv``): every offer or market order
  refused for affordability, in any month of the run (warm-up included). A run
  with any such refusal is reported as one in which the treasury bound (ADR
  0041, Decision 7). The other diagnostics cover the test months.
- **Reachability** of 1.1(b): :mod:`holdout_scoring.reachability`.

``round_end.csv``: ``condition, mode, run, month, country, series,
spent_musd, need_left, discarded, unsold`` (plan units; dollars in millions).
``refusals.csv``: ``condition, mode, run, month, country, series, action``
with ``action`` ``offer`` or ``market_order``.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from holdout_scoring.inputs import (
    COMMODITIES,
    CONDITIONS,
    COUNTRIES,
    MODES,
    InputError,
    RunKey,
    SimulationTable,
    _month,
)
from holdout_scoring.links import re_exports
from holdout_scoring.months import TEST_MONTHS
from holdout_scoring.slots import SKIP_REASONS, Slot

LABEL = "diagnostics, not measures: never tested (plan 1.0)"
TREASURY_BOUND = "the treasury bound: at least one affordability refusal (ADR 0041, Decision 7)"
ROUND_END_FIELDS = ("spent_musd", "need_left", "discarded", "unsold")


@dataclass(frozen=True)
class RoundEnd:
    run: RunKey
    month: str
    country: str
    series: str
    values: Mapping[str, float]


def _key(row: Mapping[str, str], where: str) -> RunKey:
    condition, mode = row["condition"].strip(), row["mode"].strip()
    if condition not in CONDITIONS or mode not in MODES:
        raise InputError(f"{where}: unknown condition or mode")
    return (condition, mode, int(row["run"]))


def round_end_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[RoundEnd]:
    out: list[RoundEnd] = []
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        country, series = row["country"].strip(), row["series"].strip()
        if country not in COUNTRIES or series not in COMMODITIES:
            raise InputError(f"{where}: unknown country or series")
        values: dict[str, float] = {}
        for name in ROUND_END_FIELDS:
            value = float(row[name])
            if not math.isfinite(value) or value < 0:
                raise InputError(f"{where}: {name} must be finite and not negative")
            values[name] = value
        out.append(RoundEnd(_key(row, where), _month(row["month"], where), country, series,
                            values))
    return out


def refusals_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[
        tuple[RunKey, str, str, str, str]]:
    out: list[tuple[RunKey, str, str, str, str]] = []
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        action = row["action"].strip()
        if action not in ("offer", "market_order"):
            raise InputError(f"{where}: action must be offer or market_order")
        out.append((_key(row, where), _month(row["month"], where), row["country"].strip(),
                    row["series"].strip(), action))
    return out


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_round_end(path: Path) -> list[RoundEnd]:
    return round_end_from_rows(_read(path), path.name)


def load_refusals(path: Path) -> list[tuple[RunKey, str, str, str, str]]:
    return refusals_from_rows(_read(path), path.name)


def run_diagnostics(
    run: RunKey,
    slots: Sequence[Slot],
    simulation: SimulationTable | None,
    round_end: Sequence[RoundEnd],
    refusals: Sequence[tuple[RunKey, str, str, str, str]],
    months: Sequence[str] = TEST_MONTHS,
) -> dict[str, object]:
    inside = set(months)
    skipped: dict[str, dict[str, int]] = {}
    for s in slots:
        if s.run_key == run and s.skipped and s.month in inside:
            bucket = skipped.setdefault(s.skipped, {})
            label = f"{s.country} {s.series}"
            bucket[label] = bucket.get(label, 0) + 1
    rows = [r for r in round_end if r.run == run and r.month in inside]
    cross = [{"country": r.country, "series": r.series, "month": r.month,
              "spent_musd": r.values["spent_musd"], "need_left": r.values["need_left"]}
             for r in rows]
    stock = [{"country": r.country, "series": r.series, "month": r.month,
              "discarded": r.values["discarded"], "unsold": r.values["unsold"]}
             for r in rows if r.values["discarded"] or r.values["unsold"]]
    refused = [{"month": m, "country": c, "series": k, "action": a}
               for key, m, c, k, a in refusals if key == run]
    out: dict[str, object] = {
        "skipped_slots": {reason: skipped.get(reason, {}) for reason in SKIP_REASONS},
        "cross_commodity": cross,
        "discarded_and_unsold": stock,
        "affordability_refusals": refused,
        "treasury_bound": bool(refused),
    }
    if refused:
        out["treasury_label"] = TREASURY_BOUND
    if simulation is not None and run in simulation.runs:
        out["re_exports"] = re_exports(simulation.runs[run], months)
    return out


def diagnostics_report(
    slots: Sequence[Slot],
    simulation: SimulationTable | None = None,
    round_end: Sequence[RoundEnd] = (),
    refusals: Sequence[tuple[RunKey, str, str, str, str]] = (),
    months: Sequence[str] = TEST_MONTHS,
) -> dict[str, object]:
    runs = sorted({s.run_key for s in slots} | {r.run for r in round_end}
                  | {r[0] for r in refusals}
                  | (set(simulation.runs) if simulation is not None else set()))
    return {"label": LABEL,
            "runs": {f"{c}/{m}/{n}": run_diagnostics((c, m, n), slots, simulation, round_end,
                                                     refusals, months)
                     for c, m, n in runs}}
