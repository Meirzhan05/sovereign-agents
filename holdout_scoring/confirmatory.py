"""C1 and C2 with Holm's procedure, SS1's gates and 1.4(b) (ADR 0038, plan ME1, SS1, SS3).

- **C1:** country adapters against the primary comparator (read from its frozen
  file), China's pooled share error, **re-anchored mode only** (1.6 compares
  with baselines in that mode alone).
- **C2:** country adapters against the neutral adapter, same measure and mode.
- **Free-running C2** is a secondary result only (ME5, SS3 scope): 95%
  intervals, never a claim, from :func:`free_running_c2`. There is no
  free-running C1. :func:`confirmatory_tests` and :func:`secondary_versions`
  refuse any mode but re-anchored.

The statistic is country minus the other side, so a negative difference means
the country adapters' shares are closer to reality ("favorable").

**Holm over the two** (ME1): if neither full-pool 97.5% interval excludes zero
there is no claim; if one's does it is a claim and the other is a claim if its
95% interval excludes zero. A comparison that is not computed has no interval
and cannot pass.

**Gates** that can only remove a claim, never add one (so the error rate is
unchanged):

- SS1's minimum: at least 12 test months with a value in the full pool;
- SS1's sign condition: the point difference without pipeline gas has the same
  sign as the full-pool difference; if that version has no value, the result
  rests on pipeline gas;
- 1.4(b), C2 only: a difference smaller than the larger of the two conditions'
  between-run standard deviations of the pooled measure is "not
  distinguishing", whatever the interval. This package reads "whatever the
  interval" as withholding the claim (see ``README.md``).

**Empty simulated imports** (owner rule, stage 2, November 10, 2026; decision
A17). A run that imports nothing into China in a scored commodity-month has no
share. That commodity-month is dropped from every side and run of the comparison
that includes the run, so both sides stay on the same cells, and each dropped cell
is reported with the runs that emptied it ("dropped: empty simulated import in
<condition, run>; ..."). The other comparison keeps the cell when it does not use
that condition. No value is invented.

Cells are China's remaining commodity-months (:mod:`holdout_scoring.shares`).
C1 is scored on the cells where the comparator's share is defined (BA2), on
both sides; the cells dropped for that reason are reported.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property

import numpy as np

from holdout_scoring.bootstrap import (
    CONFIRMATORY_REPLICATES,
    BootstrapResult,
    FloatArray,
    NotComputable,
    Side,
    compare,
)
from holdout_scoring.inputs import (
    COMMODITIES,
    PIPELINE_GAS,
    Comparator,
    ReferenceTable,
    ScoringRules,
    SimulationTable,
)
from holdout_scoring.months import SUB_PERIODS, TEST_MONTHS
from holdout_scoring.shares import (
    THREE,
    Cell,
    CellSet,
    comparator_cell_errors,
    remaining_cells,
    run_cell_errors_or_nan,
)

CONFIRMATORY_MINIMUM_MONTHS = 12
PERIOD_MINIMUM_MONTHS = 4
TM3_LABEL = "fewer than four months: not a period result"
SECONDARY_LABEL = "secondary: not confirmatory"
FREE_RUNNING_LABEL = "secondary: free-running C2, never confirmatory (ME5, SS3)"
RE_ANCHORED = "re_anchored"
FREE_RUNNING = "free_running"
COUNTRY = "country"
NEUTRAL = "neutral"
COMPARATOR = "comparator"
NO_CELL = "not computed: no remaining commodity-month"
EMPTY_IMPORT = "dropped: empty simulated import in "
ALL_EMPTY = "not computed: every commodity-month dropped for an empty simulated import (A17)"


def tm3_label(months_with_value: int) -> str | None:
    """TM3: a sub-period value on fewer than four months carries this label."""
    return TM3_LABEL if months_with_value < PERIOD_MINIMUM_MONTHS else None


def split_reported(event_months: int, other_months: int) -> bool:
    """Plan 1.0: an event/other split is reported only when each group has four months."""
    return event_months >= PERIOD_MINIMUM_MONTHS and other_months >= PERIOD_MINIMUM_MONTHS


def holm_two(excl_975: Mapping[str, bool], excl_95: Mapping[str, bool]) -> dict[str, bool]:
    """Holm's procedure over exactly two comparisons, stated on intervals (ME1)."""
    if len(excl_975) != 2 or set(excl_975) != set(excl_95):
        raise ValueError("Holm's procedure here is for exactly two named comparisons")
    names = list(excl_975)
    if not any(excl_975.values()):
        return {n: False for n in names}
    out: dict[str, bool] = {}
    for name in names:
        other = names[1] if name == names[0] else names[0]
        out[name] = excl_975[name] or (excl_975[other] and excl_95[name])
    return out


def direction(difference: float) -> str:
    if difference < 0:
        return "favorable"
    if difference > 0:
        return "unfavorable"
    return "zero"


def _require_re_anchored(mode: str) -> None:
    if mode != RE_ANCHORED:
        raise ValueError(
            f"C1 and C2 are scored in re-anchored mode only (1.6, ME5), not {mode!r}; "
            "free-running C2 is the secondary free_running_c2()"
        )


# ----------------------------------------------------------------------------- sides


@dataclass(frozen=True)
class SideErrors:
    """One side's cell errors per run; NaN marks an empty simulated import."""

    label: str
    runs: tuple[int, ...]
    errors: FloatArray
    resample: bool


@dataclass(frozen=True)
class ComparisonSides:
    """The cells and both sides' errors for one comparison."""

    name: str
    cells: tuple[Cell, ...]
    a: SideErrors
    b: SideErrors
    dropped_for_comparator: Mapping[Cell, str] = field(default_factory=dict)

    @cached_property
    def empty_cells(self) -> dict[Cell, str]:
        """Cells some run on either side imported nothing in, with those runs (A17)."""
        found: dict[Cell, list[str]] = {}
        for side in (self.a, self.b):
            for r, j in zip(*np.nonzero(np.isnan(side.errors)), strict=True):
                found.setdefault(self.cells[int(j)], []).append(
                    f"{side.label}, run {side.runs[int(r)]}")
        return {cell: EMPTY_IMPORT + "; ".join(runs) for cell, runs in found.items()}

    def version(self, keep: Sequence[Cell]) -> tuple[tuple[Cell, ...], Side, Side] | str:
        """The two sides on ``keep`` without empty-import cells, or why there are none."""
        asked = set(keep) & set(self.cells)
        wanted = asked - set(self.empty_cells)
        idx = [i for i, c in enumerate(self.cells) if c in wanted]
        if not idx:
            return ALL_EMPTY if asked else NO_CELL
        cells = tuple(self.cells[i] for i in idx)
        return (
            cells,
            Side(self.a.label, self.a.errors[:, idx], self.a.resample),
            Side(self.b.label, self.b.errors[:, idx], self.b.resample),
        )


def _condition_errors(
    reference: ReferenceTable, simulation: SimulationTable, condition: str, mode: str,
    cell_set: CellSet,
) -> SideErrors:
    runs = simulation.condition_runs(condition, mode)
    errors = np.array([run_cell_errors_or_nan(reference, run, cell_set) for run in runs],
                      dtype=float).reshape(len(runs), len(cell_set.cells))
    return SideErrors(condition, tuple(r.run for r in runs), errors, resample=True)


def c1_sides(
    reference: ReferenceTable, simulation: SimulationTable, comparator: Comparator,
    cell_set: CellSet,
) -> ComparisonSides:
    comp_errors, unavailable = comparator_cell_errors(reference, comparator, cell_set)
    country = _condition_errors(reference, simulation, COUNTRY, RE_ANCHORED, cell_set)
    keep = [i for i, e in enumerate(comp_errors) if e is not None]
    comp = np.array([[comp_errors[i] for i in keep]], dtype=float).reshape(1, len(keep))
    return ComparisonSides(
        name="C1",
        cells=tuple(cell_set.cells[i] for i in keep),
        a=SideErrors(COUNTRY, country.runs, country.errors[:, keep], resample=True),
        b=SideErrors(COMPARATOR, (), comp, resample=False),
        dropped_for_comparator=unavailable,
    )


def c2_sides(
    reference: ReferenceTable, simulation: SimulationTable, cell_set: CellSet, mode: str,
) -> ComparisonSides:
    return ComparisonSides(
        name="C2",
        cells=cell_set.cells,
        a=_condition_errors(reference, simulation, COUNTRY, mode, cell_set),
        b=_condition_errors(reference, simulation, NEUTRAL, mode, cell_set),
    )


def _run(
    sides: ComparisonSides, keep: Sequence[Cell], circle: Sequence[str], seed: int,
    replicates: int, levels: Sequence[float],
) -> BootstrapResult | str:
    version = sides.version(keep)
    if isinstance(version, str):
        return version
    cells, side_a, side_b = version
    try:
        return compare(side_a, side_b, cells, circle, seed=seed, replicates=replicates,
                       levels=levels)
    except NotComputable:
        return NO_CELL


# ----------------------------------------------------------------------------- confirmatory


@dataclass(frozen=True)
class ConfirmatoryResult:
    name: str
    full: BootstrapResult | None
    without_pipeline_gas: BootstrapResult | None
    holm_claim: bool
    minimum_met: bool
    sign_condition_met: bool
    not_distinguishing: bool | None
    claim: bool
    direction: str | None
    reasons: tuple[str, ...]
    dropped_for_comparator: Mapping[Cell, str]
    without_pipeline_gas_reason: str | None = None
    dropped_for_empty_import: Mapping[Cell, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "full": None if self.full is None else self.full.to_dict(),
            "without_pipeline_gas": (
                None if self.without_pipeline_gas is None else self.without_pipeline_gas.to_dict()
            ),
            "without_pipeline_gas_reason": self.without_pipeline_gas_reason,
            "holm_claim": self.holm_claim,
            "minimum_met": self.minimum_met,
            "sign_condition_met": self.sign_condition_met,
            "not_distinguishing": self.not_distinguishing,
            "claim": self.claim,
            "direction": self.direction,
            "reasons": list(self.reasons),
            "dropped_for_comparator": {f"{k} {m}": v for (k, m), v in
                                       sorted(self.dropped_for_comparator.items())},
            "dropped_for_empty_import": {f"{k} {m}": v for (k, m), v in
                                         sorted(self.dropped_for_empty_import.items())},
        }


@dataclass(frozen=True)
class ConfirmatoryReport:
    c1: ConfirmatoryResult
    c2: ConfirmatoryResult
    seed: int
    replicates: int
    mode: str
    cells_dropped: Mapping[Cell, str]
    input_sha256: Mapping[str, str]

    def to_dict(self) -> dict[str, object]:
        return {
            "c1": self.c1.to_dict(),
            "c2": self.c2.to_dict(),
            "seed": self.seed,
            "replicates": self.replicates,
            "mode": self.mode,
            "cells_dropped": {f"{k} {m}": v for (k, m), v in sorted(self.cells_dropped.items())},
            "input_sha256": dict(self.input_sha256),
        }


def not_distinguishing(result: BootstrapResult) -> bool | None:
    """1.4(b): the difference is below the larger between-run SD that exists.

    One rule for the confirmatory C2 and every secondary C2: it applies when at
    least one side has a between-run SD (None when neither has).
    """
    sds = [s for s in (result.sd_a, result.sd_b) if s is not None]
    if not sds:
        return None
    return abs(result.difference) < max(sds)


def _without_gas(cells: Sequence[Cell]) -> list[Cell]:
    return [c for c in cells if c[0] != PIPELINE_GAS]


def _assess(
    name: str,
    full: BootstrapResult | str,
    no_gas: BootstrapResult | str,
    holm: bool,
    check_distinguishing: bool,
    dropped_for_comparator: Mapping[Cell, str] | None = None,
    dropped_for_empty_import: Mapping[Cell, str] | None = None,
) -> ConfirmatoryResult:
    dropped = dropped_for_comparator or {}
    empty = dropped_for_empty_import or {}
    no_gas_result = None if isinstance(no_gas, str) else no_gas
    no_gas_reason = no_gas if isinstance(no_gas, str) else None
    if isinstance(full, str):
        return ConfirmatoryResult(
            name, None, no_gas_result, False, False, False, None, False, None, (full,), dropped,
            no_gas_reason, empty,
        )
    reasons: list[str] = []
    months = len(full.months_with_value)
    minimum_met = months >= CONFIRMATORY_MINIMUM_MONTHS
    if not minimum_met:
        reasons.append(
            f"descriptive: {months} months with a value, fewer than "
            f"{CONFIRMATORY_MINIMUM_MONTHS} (SS1)"
        )
    if no_gas_result is None:
        sign_met = False
        if no_gas_reason is not None and no_gas_reason != NO_CELL:
            reasons.append(f"without pipeline gas {no_gas_reason}")
        else:
            reasons.append("rests on pipeline gas: no value without pipeline gas (SS1)")
    else:
        sign_met = bool(np.sign(no_gas_result.difference) == np.sign(full.difference) != 0)
        if not sign_met:
            reasons.append("rests on pipeline gas: the difference without it has another sign (SS1)")
    indistinct: bool | None = None
    if check_distinguishing:
        indistinct = not_distinguishing(full)
        if indistinct:
            reasons.append("not distinguishing: difference below the between-run SD (1.4b)")
    if not holm:
        reasons.append("no claim by Holm's procedure (ME1)")
    claim = holm and minimum_met and sign_met and not bool(indistinct)
    if claim:
        reasons.append("confirmatory claim")
    return ConfirmatoryResult(
        name=name,
        full=full,
        without_pipeline_gas=no_gas_result,
        holm_claim=holm,
        minimum_met=minimum_met,
        sign_condition_met=sign_met,
        not_distinguishing=indistinct,
        claim=claim,
        direction=direction(full.difference),
        reasons=tuple(reasons),
        dropped_for_comparator=dropped,
        without_pipeline_gas_reason=no_gas_reason,
        dropped_for_empty_import=empty,
    )


def _cell_set(reference: ReferenceTable, rules: ScoringRules) -> CellSet:
    return remaining_cells(reference, rules, TEST_MONTHS, COMMODITIES, THREE)


@dataclass(frozen=True)
class ReAnchoredSides:
    """China's remaining cells and the re-anchored C1 and C2 sides, built once."""

    cell_set: CellSet
    c1: ComparisonSides
    c2: ComparisonSides


def build_re_anchored_sides(
    reference: ReferenceTable, simulation: SimulationTable, rules: ScoringRules,
    comparator: Comparator,
) -> ReAnchoredSides:
    """Check the runs and compute every cell error for C1 and C2 once."""
    simulation.check_runs((COUNTRY, NEUTRAL), RE_ANCHORED)
    cell_set = _cell_set(reference, rules)
    return ReAnchoredSides(
        cell_set=cell_set,
        c1=c1_sides(reference, simulation, comparator, cell_set),
        c2=c2_sides(reference, simulation, cell_set, RE_ANCHORED),
    )


def confirmatory_tests(
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
    comparator: Comparator,
    *,
    seed: int,
    replicates: int = CONFIRMATORY_REPLICATES,
    mode: str = RE_ANCHORED,
    prepared: ReAnchoredSides | None = None,
) -> ConfirmatoryReport:
    """C1 and C2 as frozen at stage 1, re-anchored, with the version without pipeline gas.

    ``prepared`` reuses sides from :func:`build_re_anchored_sides` (built from the
    same inputs) instead of computing them again.
    """
    _require_re_anchored(mode)
    built = prepared or build_re_anchored_sides(reference, simulation, rules, comparator)
    cell_set = built.cell_set
    sides = {"C1": built.c1, "C2": built.c2}
    full: dict[str, BootstrapResult | str] = {}
    no_gas: dict[str, BootstrapResult | str] = {}
    for name, s in sides.items():
        full[name] = _run(s, s.cells, TEST_MONTHS, seed, replicates, (0.975, 0.95))
        no_gas[name] = _run(s, _without_gas(s.cells), TEST_MONTHS, seed, replicates,
                            (0.975, 0.95))
    excl_975 = {n: not isinstance(r, str) and r.excludes_zero(0.975) for n, r in full.items()}
    excl_95 = {n: not isinstance(r, str) and r.excludes_zero(0.95) for n, r in full.items()}
    holm = holm_two(excl_975, excl_95)
    return ConfirmatoryReport(
        c1=_assess("C1", full["C1"], no_gas["C1"], holm["C1"], check_distinguishing=False,
                   dropped_for_comparator=sides["C1"].dropped_for_comparator,
                   dropped_for_empty_import=sides["C1"].empty_cells),
        c2=_assess("C2", full["C2"], no_gas["C2"], holm["C2"], check_distinguishing=True,
                   dropped_for_empty_import=sides["C2"].empty_cells),
        seed=seed,
        replicates=replicates,
        mode=RE_ANCHORED,
        cells_dropped=cell_set.dropped,
        input_sha256={
            "reference": reference.source_sha256,
            "simulation": simulation.source_sha256,
            "rules": rules.source_sha256,
            "comparator": comparator.source_sha256,
        },
    )


# ----------------------------------------------------------------------------- secondary


@dataclass(frozen=True)
class SecondaryResult:
    """A secondary version of C1 or C2: 95% interval, never a claim (SS3 scope)."""

    comparison: str
    version: str
    mode: str
    result: BootstrapResult | None
    labels: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "comparison": self.comparison,
            "version": self.version,
            "mode": self.mode,
            "result": None if self.result is None else self.result.to_dict(),
            "labels": list(self.labels),
        }


def _secondary(
    sides: ComparisonSides, version: str, mode: str, keep: Sequence[Cell],
    circle: Sequence[str], seed: int, replicates: int, period: bool, first_label: str,
) -> SecondaryResult:
    outcome = _run(sides, keep, circle, seed, replicates, (0.95,))
    labels = [first_label]
    empty = set(sides.empty_cells) & set(keep)
    if empty:
        labels.append(f"{len(empty)} commodity-month(s) dropped: empty simulated import (A17)")
    result: BootstrapResult | None = None
    if isinstance(outcome, str):
        labels.append(outcome)
    else:
        result = outcome
        months = len(result.months_with_value)
        if months < CONFIRMATORY_MINIMUM_MONTHS:
            labels.append(f"descriptive: {months} months (SS1)")
        if period and (label := tm3_label(months)) is not None:
            labels.append(label)
        if sides.name == "C2" and not_distinguishing(result):
            labels.append("not distinguishing (1.4b)")
    return SecondaryResult(sides.name, version, mode, result, tuple(labels))


def _versions(sides: ComparisonSides) -> list[tuple[str, list[Cell], tuple[str, ...], bool]]:
    """(version, cells, circle, is a sub-period) for each per-series and per-period version."""
    out: list[tuple[str, list[Cell], tuple[str, ...], bool]] = []
    for commodity in COMMODITIES:
        out.append((f"commodity {commodity}", [c for c in sides.cells if c[0] == commodity],
                    TEST_MONTHS, False))
    for name, months in SUB_PERIODS.items():
        out.append((f"sub-period {name}", [c for c in sides.cells if c[1] in months],
                    months, True))
    for commodity in COMMODITIES:
        for name, months in SUB_PERIODS.items():
            out.append((
                f"commodity {commodity}, sub-period {name}",
                [c for c in sides.cells if c[0] == commodity and c[1] in months],
                months, True,
            ))
    return out


def secondary_versions(
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
    comparator: Comparator,
    *,
    seed: int,
    replicates: int = CONFIRMATORY_REPLICATES,
    mode: str = RE_ANCHORED,
    prepared: ReAnchoredSides | None = None,
) -> list[SecondaryResult]:
    """Re-anchored C1 and C2 per series, per sub-period and per series × sub-period (SS3, TM3)."""
    _require_re_anchored(mode)
    built = prepared or build_re_anchored_sides(reference, simulation, rules, comparator)
    out: list[SecondaryResult] = []
    for sides in (built.c1, built.c2):
        for version, keep, circle, period in _versions(sides):
            out.append(_secondary(sides, version, RE_ANCHORED, keep, circle, seed, replicates,
                                  period, SECONDARY_LABEL))
    return out


def free_running_c2(
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
    *,
    seed: int,
    replicates: int = CONFIRMATORY_REPLICATES,
) -> list[SecondaryResult]:
    """Free-running C2, full pool and without pipeline gas: secondary, 95%, never a claim."""
    simulation.check_runs((COUNTRY, NEUTRAL), FREE_RUNNING)
    cell_set = _cell_set(reference, rules)
    sides = c2_sides(reference, simulation, cell_set, FREE_RUNNING)
    return [
        _secondary(sides, "full pool", FREE_RUNNING, sides.cells, TEST_MONTHS, seed, replicates,
                   False, FREE_RUNNING_LABEL),
        _secondary(sides, "without pipeline gas", FREE_RUNNING, _without_gas(sides.cells),
                   TEST_MONTHS, seed, replicates, False, FREE_RUNNING_LABEL),
    ]

