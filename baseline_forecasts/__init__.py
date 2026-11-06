"""The arithmetic of the 1.6 baselines, shared by the comparator and the scorer.

**Frozen at stage 1.** ``tradeflows.comparator`` chose the primary comparator
(BA1) with this code, and ``holdout_scoring.baselines`` scores with it at stage
3. Changing any formula, or the order of any sum, changes the frozen stage-1
record (``docs/research/probe-results/2026-11-05-primary-comparator.json``).
``tests/test_baseline_forecasts.py`` pins exact outputs without the snapshot;
``python -m tradeflows.comparator choose`` recomputes the record from it.

This package imports nothing from either caller, so the scorer does not depend
on the download code and the comparator does not depend on the scorer.

Each formula reads its inputs **by lag**: ``by_lag[k]`` is ``R(t−k)``. The lags
each formula needs are the constants below, so no caller orders values by hand.
Each caller gathers the values its own way (:func:`lagged`) and keeps its own
gap rule: the comparator treats a missing month as unavailable, the scorer
refuses it. A value that is not finite is refused here, for both.

- **no change:** ``R(t−1)``;
- **trend:** the least-squares line through ``R(t−12) … R(t−1)``, extended one
  month, cut at zero (BA2);
- **seasonal:** ``R(t−12) × ΣR(t−3…t−1) / ΣR(t−15…t−13)``; when the year-earlier
  three months sum to zero it equals no change (BA2). Seasonal needs
  ``R(t−12)`` even then.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping

NO_CHANGE_LAGS: tuple[int, ...] = (1,)
TREND_LAGS: tuple[int, ...] = tuple(range(12, 0, -1))
"""``R(t−12) … R(t−1)``, oldest first: the order the trend line is fitted in."""
SEASONAL_LAGS: tuple[int, ...] = (12, 3, 2, 1, 15, 14, 13)
"""``R(t−12)``; then ``R(t−3), R(t−2), R(t−1)``; then ``R(t−15), R(t−14), R(t−13)``."""
LAGS: Mapping[str, tuple[int, ...]] = {
    "no_change": NO_CHANGE_LAGS,
    "trend": TREND_LAGS,
    "seasonal": SEASONAL_LAGS,
}
"""The lags each baseline needs, by the candidate names both callers use."""


def lagged(
    lookup: Callable[[int], float | None], lags: Iterable[int]
) -> dict[int, float] | None:
    """``{k: lookup(k)}`` for every lag, or None as soon as one is None (missing)."""
    out: dict[int, float] = {}
    for lag in lags:
        value = lookup(lag)
        if value is None:
            return None
        out[lag] = value
    return out


def _values(by_lag: Mapping[int, float], lags: tuple[int, ...], name: str) -> list[float]:
    values: list[float] = []
    for lag in lags:
        if lag not in by_lag:
            raise ValueError(f"{name} needs R(t-{lag})")
        value = by_lag[lag]
        if not math.isfinite(value):
            raise ValueError(f"{name}: R(t-{lag}) is {value!r}, not a finite number")
        values.append(value)
    return values


def no_change_forecast(by_lag: Mapping[int, float]) -> float:
    return _values(by_lag, NO_CHANGE_LAGS, "no change")[0]


def trend_forecast(by_lag: Mapping[int, float]) -> float:
    history = _values(by_lag, TREND_LAGS, "trend")
    n = len(history)
    xs = range(1, n + 1)
    mean_x = sum(xs) / n
    mean_y = sum(history) / n
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, history, strict=True)) / sum(
        (x - mean_x) ** 2 for x in xs
    )
    return max(0.0, mean_y + slope * (n + 1 - mean_x))


def seasonal_forecast(by_lag: Mapping[int, float]) -> float:
    values = _values(by_lag, SEASONAL_LAGS, "seasonal")
    year_ago, recent_sum, earlier_sum = values[0], sum(values[1:4]), sum(values[4:7])
    if earlier_sum == 0:
        return values[3]  # R(t−1): no change
    return year_ago * recent_sum / earlier_sum
