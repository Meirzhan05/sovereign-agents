"""China's import-share error (plan 1.1b) and its pool (ME2, ADRs 0038 and 0039).

For commodity ``k`` and month ``t`` the share of China's imports from source
``s`` is ``share(s) = F(s→CN) / Σ_s F(s→CN)``. The error of one
**commodity-month** (a *cell*) is the mean over sources of
``|share_S(s) − share_R(s)|``, in percentage points.

Sources:

- crude, confirmatory pool: the official **three-source** split — Russia, the
  US and ``OTHER`` ("W including Iran"; ADR 0039). The simulation's ``OTHER``
  is its IR→CN plus W→CN crude.
- crude, secondary (estimate case only): the four sources RU, US, IR, W from the
  estimate-based reference rows (decision b).
- every other commodity: RU, US, IR, W.

A cell **remains** when the series is available that month, no source link is
an excluded link-month, and the reference has every source value. A reference
value that is missing but not declared unavailable by the stage-3 rules is an
error, not a silent drop. A cell whose real total is zero has no share and is
dropped with that reason (plan 1.0: unavailable, never zero).

The pooled value (ME2) is the sum of cell errors over the number of cells, so a
month weighs by its number of remaining series. A crude cell averages over three
sources and every other cell over four, so the same total absolute share
distance weighs 4/3 as much in a crude cell.

A combined January–February value (flagged ``combined`` in the reference)
makes both months unavailable for that series in every score (TM2 check 3):
:func:`remaining_cells` drops the cell with that reason. The labeled comparison
of the combined value with the simulation's two-month total is in
:mod:`holdout_scoring.jan_feb`.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from holdout_scoring.baselines import baseline_value
from holdout_scoring.inputs import (
    COMMODITIES,
    ESTIMATE,
    IMPORTER,
    OTHER,
    WORLD,
    Comparator,
    InputError,
    Link,
    ReferenceTable,
    ScoringRules,
    SimulatedRun,
)
from holdout_scoring.months import TEST_MONTHS

THREE = "three"
COMBINED_REASON = "combined January–February value: unavailable in every score (TM2 check 3)"
FOUR = "four"

Cell = tuple[str, str]
"""(commodity, month)."""


class UndefinedShareError(ValueError):
    """A simulated run imported nothing into China in a scored commodity-month.

    Plan 1.1(b) defines no share for an empty total, and the plan fixes no rule
    for the simulation side (BA2 covers baselines only). Scoring stops rather
    than invent one; the owner has to fix a rule before stage 1 closes.
    """


def sources(commodity: str, crude_sources: str = THREE) -> tuple[str, ...]:
    if commodity == "crude":
        if crude_sources == THREE:
            return ("RU", "US", OTHER)
        if crude_sources == FOUR:
            return ("RU", "US", "IR", WORLD)
        raise InputError(f"crude_sources must be 'three' or 'four', not {crude_sources!r}")
    return ("RU", "US", "IR", WORLD)


def link(source: str, commodity: str) -> Link:
    return (source, IMPORTER, commodity)


def shares(flows: Mapping[str, float]) -> dict[str, float] | None:
    """Source shares, or ``None`` when every flow is zero."""
    total = sum(flows.values())
    if total <= 0:
        return None
    return {s: v / total for s, v in flows.items()}


def share_error(simulated: Mapping[str, float], real: Mapping[str, float]) -> float:
    """Mean absolute share error over sources, in percentage points."""
    if set(simulated) != set(real):
        raise InputError("simulated and real flows must have the same sources")
    sim = shares(simulated)
    ref = shares(real)
    if ref is None:
        raise InputError("the real total is zero; the cell has no share")
    if sim is None:
        raise UndefinedShareError("the simulated total is zero; the cell has no share")
    return 100.0 * sum(abs(sim[s] - ref[s]) for s in ref) / len(ref)


def _check_crude_sources(rules: ScoringRules, crude_sources: str) -> None:
    if crude_sources == FOUR and rules.adr0039_case != ESTIMATE:
        raise InputError(
            "four-source crude shares exist only in the ADR 0039 estimate case; "
            f"this vintage is in the {rules.adr0039_case!r} case"
        )


@dataclass(frozen=True)
class CellSet:
    """The remaining commodity-months and why every other one was dropped."""

    cells: tuple[Cell, ...]
    dropped: Mapping[Cell, str]
    crude_sources: str

    def months_with_value(self) -> tuple[str, ...]:
        return tuple(sorted({m for _, m in self.cells}))

    def restrict(
        self, commodities: Iterable[str] | None = None, months: Iterable[str] | None = None
    ) -> CellSet:
        keep_k = set(commodities) if commodities is not None else None
        keep_m = set(months) if months is not None else None
        cells = tuple(
            c
            for c in self.cells
            if (keep_k is None or c[0] in keep_k) and (keep_m is None or c[1] in keep_m)
        )
        return CellSet(cells=cells, dropped=self.dropped, crude_sources=self.crude_sources)


def real_flows(reference: ReferenceTable, cell: Cell, crude_sources: str) -> dict[str, float]:
    commodity, month = cell
    out: dict[str, float] = {}
    for source in sources(commodity, crude_sources):
        value = reference.value(link(source, commodity), month)
        if value is None:
            raise InputError(f"reference has no value for {source}→CN {commodity} {month}")
        out[source] = value
    return out


def remaining_cells(
    reference: ReferenceTable,
    rules: ScoringRules,
    months: Sequence[str] = TEST_MONTHS,
    commodities: Sequence[str] = COMMODITIES,
    crude_sources: str = THREE,
) -> CellSet:
    _check_crude_sources(rules, crude_sources)
    cells: list[Cell] = []
    dropped: dict[Cell, str] = {}
    for month in months:
        for commodity in commodities:
            cell = (commodity, month)
            if rules.series_unavailable(commodity, month):
                dropped[cell] = "series unavailable (stage-3 rule)"
                continue
            excluded = [
                s for s in sources(commodity, crude_sources)
                if rules.link_excluded(link(s, commodity), month)
            ]
            if excluded:
                dropped[cell] = "excluded link-month: " + ", ".join(f"{s}→CN" for s in excluded)
                continue
            combined = [
                s for s in sources(commodity, crude_sources)
                if (link(s, commodity), month) in reference.combined
            ]
            if combined:
                dropped[cell] = COMBINED_REASON + " for " + ", ".join(f"{s}→CN" for s in combined)
                continue
            missing = [
                s for s in sources(commodity, crude_sources)
                if reference.value(link(s, commodity), month) is None
            ]
            if missing:
                raise InputError(
                    f"reference lacks {commodity} {month} for {missing}; a missing value must be "
                    "declared unavailable by the stage-3 rules, not dropped silently"
                )
            if shares(real_flows(reference, cell, crude_sources)) is None:
                dropped[cell] = "real total is zero"
                continue
            cells.append(cell)
    return CellSet(cells=tuple(cells), dropped=dropped, crude_sources=crude_sources)


def simulated_flows(run: SimulatedRun, cell: Cell, crude_sources: str) -> dict[str, float]:
    commodity, month = cell
    out: dict[str, float] = {}
    for source in sources(commodity, crude_sources):
        if source == OTHER:
            out[source] = run.value(link("IR", commodity), month) + run.value(
                link(WORLD, commodity), month
            )
        else:
            out[source] = run.value(link(source, commodity), month)
    return out


def run_cell_errors(
    reference: ReferenceTable, run: SimulatedRun, cell_set: CellSet
) -> list[float]:
    errors: list[float] = []
    for cell in cell_set.cells:
        try:
            errors.append(
                share_error(
                    simulated_flows(run, cell, cell_set.crude_sources),
                    real_flows(reference, cell, cell_set.crude_sources),
                )
            )
        except UndefinedShareError as exc:
            raise UndefinedShareError(
                f"run {run.condition}/{run.mode}/{run.run}, {cell[0]} {cell[1]}: {exc}"
            ) from exc
    return errors


def run_cell_errors_or_nan(
    reference: ReferenceTable, run: SimulatedRun, cell_set: CellSet
) -> list[float]:
    """Like :func:`run_cell_errors`, with NaN where the run imported nothing (no share)."""
    errors: list[float] = []
    for cell in cell_set.cells:
        try:
            errors.append(
                share_error(
                    simulated_flows(run, cell, cell_set.crude_sources),
                    real_flows(reference, cell, cell_set.crude_sources),
                )
            )
        except UndefinedShareError:
            errors.append(math.nan)
    return errors


def baseline_flows(
    reference: ReferenceTable, baseline: str, cell: Cell, crude_sources: str
) -> dict[str, float]:
    commodity, month = cell
    return {
        source: baseline_value(
            baseline,
            dict(reference.series.get(link(source, commodity), {})),
            month,
            label=f"{source}→CN {commodity}",
        )
        for source in sources(commodity, crude_sources)
    }


def comparator_cell_errors(
    reference: ReferenceTable, comparator: Comparator, cell_set: CellSet
) -> tuple[list[float | None], dict[Cell, str]]:
    """The comparator's error per cell, ``None`` where its share is unavailable (BA2).

    Returns the errors in ``cell_set`` order and the unavailable cells with reasons.
    """
    errors: list[float | None] = []
    unavailable: dict[Cell, str] = {}
    for cell in cell_set.cells:
        baseline = comparator.choice[cell[0]]
        flows = baseline_flows(reference, baseline, cell, cell_set.crude_sources)
        if shares(flows) is None:
            errors.append(None)
            unavailable[cell] = f"{baseline} forecasts zero for every source (BA2)"
            continue
        errors.append(share_error(flows, real_flows(reference, cell, cell_set.crude_sources)))
    return errors, unavailable


def pooled(errors: Sequence[float]) -> float:
    """ME2: the sum of cell errors over the number of cells."""
    if not errors:
        raise InputError("no remaining commodity-months: the pool has no value")
    return sum(errors) / len(errors)
