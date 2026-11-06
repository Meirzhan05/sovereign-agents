"""The circular block bootstrap of SS3 (ADR 0038 item 5) and 1.6's months-only version.

One replicate:

1. **Months.** ``ceil(n / L)`` blocks of ``L = min(3, n)`` consecutive months of
   the circle (the 20 test months, or one sub-period's months), each starting at
   a month drawn uniformly and wrapping from the last month to the first; the
   first ``n`` months drawn are kept. The same month draw serves both sides.
2. **Runs.** Independently, each simulated side draws as many runs as it has,
   with replacement. A deterministic side (the comparator) is not resampled.
   With ``months_only=True`` (1.6's procedure) no side resamples runs.
3. **Statistic.** Each side's pooled error is the sum of its cell errors over
   the drawn months (each drawn month contributes all its cells, once per
   draw), divided by the number of those cells, averaged over the side's drawn
   runs. The statistic is side A minus side B.
4. **Empty replicates.** A replicate whose drawn months hold no cell has no
   statistic. Its month draw is redrawn and the redraw is counted.

Percentile intervals use numpy's default (linear) quantile. Random draws come
from ``numpy.random.SeedSequence(seed)``: child 0 draws months, child 1 side A's
runs and child 2 side B's runs, so two comparisons with the same seed and circle
share their month draws and side A's run draws.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import numpy.typing as npt

from holdout_scoring.shares import Cell

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

CONFIRMATORY_REPLICATES = 10_000
MONTHS_ONLY_REPLICATES = 2_000
BLOCK_LENGTH = 3


class NotComputable(ValueError):
    """The comparison has no remaining cell, so it has no value."""


@dataclass(frozen=True)
class Side:
    """One side of a comparison: cell errors per run, in the comparison's cell order.

    ``errors`` has shape ``(runs, cells)``. ``resample`` is False for a
    deterministic side such as the comparator (one row).
    """

    label: str
    errors: FloatArray
    resample: bool

    def __post_init__(self) -> None:
        if self.errors.ndim != 2 or self.errors.shape[0] < 1:
            raise ValueError(f"{self.label}: errors must be a (runs, cells) array")
        if not np.all(np.isfinite(self.errors)):
            raise ValueError(f"{self.label}: errors must be finite")

    def per_run_pooled(self) -> FloatArray:
        if self.errors.shape[1] == 0:
            raise NotComputable(f"{self.label}: no cells")
        return np.asarray(self.errors.mean(axis=1), dtype=np.float64)

    def pooled(self) -> float:
        return float(self.per_run_pooled().mean())

    def between_run_sd(self) -> float | None:
        """Sample standard deviation (ddof 1) of the per-run pooled value; None for one run."""
        values = self.per_run_pooled()
        if values.size < 2:
            return None
        return float(values.std(ddof=1))


@dataclass(frozen=True)
class BootstrapResult:
    difference: float
    side_a: float
    side_b: float
    intervals: dict[float, tuple[float, float]]
    replicates: int
    redrawn: int
    seed: int
    bit_generator: str
    numpy_version: str
    months_only: bool
    circle: tuple[str, ...]
    months_with_value: tuple[str, ...]
    cells: int
    sd_a: float | None
    sd_b: float | None
    distribution: FloatArray = field(repr=False, compare=False)

    def excludes_zero(self, level: float) -> bool:
        low, high = self.intervals[level]
        return low > 0 or high < 0

    def to_dict(self) -> dict[str, object]:
        return {
            "difference": self.difference,
            "side_a": self.side_a,
            "side_b": self.side_b,
            "intervals": {f"{level:.3f}": list(v) for level, v in self.intervals.items()},
            "replicates": self.replicates,
            "redrawn": self.redrawn,
            "seed": self.seed,
            "bit_generator": self.bit_generator,
            "numpy_version": self.numpy_version,
            "months_only": self.months_only,
            "circle": list(self.circle),
            "months_with_value": list(self.months_with_value),
            "months_with_value_count": len(self.months_with_value),
            "cells": self.cells,
            "between_run_sd_a": self.sd_a,
            "between_run_sd_b": self.sd_b,
        }


def block_draws(
    rng: np.random.Generator, n_months: int, replicates: int, block: int = BLOCK_LENGTH
) -> IntArray:
    """Month indices ``(replicates, n_months)`` drawn in circular blocks."""
    if n_months < 1:
        raise ValueError("the circle needs at least one month")
    length = min(block, n_months)
    n_blocks = math.ceil(n_months / length)
    starts = rng.integers(0, n_months, size=(replicates, n_blocks))
    idx = (starts[:, :, None] + np.arange(length)[None, None, :]) % n_months
    return np.asarray(idx.reshape(replicates, n_blocks * length)[:, :n_months], dtype=np.int64)


def _multiplicity(draws: IntArray, n_months: int) -> FloatArray:
    mult = np.zeros((draws.shape[0], n_months), dtype=np.float64)
    rows = np.repeat(np.arange(draws.shape[0]), draws.shape[1])
    np.add.at(mult, (rows, draws.ravel()), 1.0)
    return mult


def _month_sums(errors: FloatArray, cell_month: IntArray, n_months: int) -> FloatArray:
    """Sum of each run's cell errors per circle month: ``(runs, months)``."""
    sums = np.zeros((errors.shape[0], n_months), dtype=np.float64)
    for j, m in enumerate(cell_month):
        sums[:, m] += errors[:, j]
    return sums


def _side_replicates(
    side: Side,
    month_sums: FloatArray,
    mult: FloatArray,
    counts: FloatArray,
    rng: np.random.Generator,
    resample: bool,
) -> FloatArray:
    per_run = mult @ month_sums.T / counts[:, None]  # (replicates, runs)
    runs = per_run.shape[1]
    if resample and side.resample:
        picks = rng.integers(0, runs, size=(per_run.shape[0], runs))
        chosen = np.take_along_axis(per_run, picks, axis=1)
        return np.asarray(chosen.mean(axis=1), dtype=np.float64)
    return np.asarray(per_run.mean(axis=1), dtype=np.float64)


def compare(
    side_a: Side,
    side_b: Side,
    cells: Sequence[Cell],
    circle: Sequence[str],
    *,
    seed: int,
    replicates: int | None = None,
    levels: Sequence[float] = (0.975, 0.95),
    months_only: bool = False,
) -> BootstrapResult:
    """Bootstrap the difference ``A − B`` in pooled share error over ``cells``.

    ``cells`` gives the column order of both sides' errors; every cell's month
    must be in ``circle``. ``replicates`` defaults to 10,000 (SS3), or 2,000 with
    ``months_only`` (1.6). Raises :class:`NotComputable` when there is no cell.
    """
    if replicates is None:
        replicates = MONTHS_ONLY_REPLICATES if months_only else CONFIRMATORY_REPLICATES
    if not cells:
        raise NotComputable("no remaining commodity-month")
    for side in (side_a, side_b):
        if side.errors.shape[1] != len(cells):
            raise ValueError(f"{side.label}: {side.errors.shape[1]} columns for {len(cells)} cells")
    circle = tuple(circle)
    position = {m: i for i, m in enumerate(circle)}
    try:
        cell_month = np.array([position[m] for _, m in cells], dtype=np.int64)
    except KeyError as exc:
        raise ValueError(f"cell month {exc} is outside the circle") from exc
    n = len(circle)
    counts_per_month = np.bincount(cell_month, minlength=n).astype(np.float64)

    months_rng, runs_a_rng, runs_b_rng = (
        np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(3)
    )
    draws = block_draws(months_rng, n, replicates)
    mult = _multiplicity(draws, n)
    counts = mult @ counts_per_month
    redrawn = 0
    empty = np.flatnonzero(counts == 0)
    while empty.size:
        redrawn += int(empty.size)
        fresh = block_draws(months_rng, n, int(empty.size))
        mult[empty] = _multiplicity(fresh, n)
        counts[empty] = mult[empty] @ counts_per_month
        empty = empty[counts[empty] == 0]

    resample = not months_only
    reps_a = _side_replicates(
        side_a, _month_sums(side_a.errors, cell_month, n), mult, counts, runs_a_rng, resample
    )
    reps_b = _side_replicates(
        side_b, _month_sums(side_b.errors, cell_month, n), mult, counts, runs_b_rng, resample
    )
    distribution = reps_a - reps_b
    intervals: dict[float, tuple[float, float]] = {}
    for level in levels:
        tail = (1.0 - level) / 2.0
        low, high = np.quantile(distribution, [tail, 1.0 - tail])
        intervals[level] = (float(low), float(high))

    a, b = side_a.pooled(), side_b.pooled()
    return BootstrapResult(
        difference=a - b,
        side_a=a,
        side_b=b,
        intervals=intervals,
        replicates=replicates,
        redrawn=redrawn,
        seed=seed,
        bit_generator=type(months_rng.bit_generator).__name__,
        numpy_version=np.__version__,
        months_only=months_only,
        circle=circle,
        months_with_value=tuple(sorted({m for _, m in cells})),
        cells=len(cells),
        sd_a=side_a.between_run_sd(),
        sd_b=side_b.between_run_sd(),
        distribution=distribution,
    )
