"""The 1.6 month-level baselines with BA2's gap rules.

Each baseline forecasts a link's month ``t`` from real data dated before ``t``:

- **no change:** ``R(t−1)``;
- **trend:** the least-squares line through ``R(t−12) … R(t−1)``, extended one
  month, fitted to unadjusted ``R`` and cut at zero (BA2);
- **seasonal:** ``R(t−12) × ΣR(t−3…t−1) / ΣR(t−15…t−13)``; when the
  year-earlier three months sum to zero it equals no change (BA2).

Inputs must be complete: a combined January–February value is split by days
before it reaches here (TM2 check 3, :func:`holdout_scoring.inputs.split_combined_jan_feb`).
A missing input is refused rather than guessed. The arithmetic is
:mod:`baseline_forecasts`, the code the stage-1 comparator was chosen with.
BA2's other two rules (an all-zero baseline share is unavailable; baselines use
the simulation's excluded link-months) live in :mod:`holdout_scoring.shares`,
where the shares are built.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from baseline_forecasts import (
    NO_CHANGE_LAGS,
    SEASONAL_LAGS,
    TREND_LAGS,
    no_change_forecast,
    seasonal_forecast,
    trend_forecast,
)
from holdout_scoring.inputs import NO_CHANGE, SEASONAL, TREND, InputError, Series
from holdout_scoring.months import add_months


class BaselineInputError(InputError):
    """A baseline needs a real value that the reference table does not have."""


def _get(series: Mapping[str, float], month: str, label: str) -> float:
    if month not in series:
        raise BaselineInputError(f"{label}: no real value for {month}")
    return series[month]


def _by_lag(
    series: Mapping[str, float], month: str, label: str, lags: tuple[int, ...]
) -> dict[int, float]:
    """``R(t-k)`` for each lag; a missing month is refused (:class:`BaselineInputError`)."""
    return {lag: _get(series, add_months(month, -lag), label) for lag in lags}


def no_change(series: Mapping[str, float], month: str, label: str = "series") -> float:
    return no_change_forecast(_by_lag(series, month, label, NO_CHANGE_LAGS))


def trend(series: Mapping[str, float], month: str, label: str = "series") -> float:
    return trend_forecast(_by_lag(series, month, label, TREND_LAGS))


def seasonal(series: Mapping[str, float], month: str, label: str = "series") -> float:
    """Needs ``R(t-12)`` even when the year-earlier sum is zero (README reading 12)."""
    return seasonal_forecast(_by_lag(series, month, label, SEASONAL_LAGS))


BASELINES: dict[str, Callable[[Mapping[str, float], str, str], float]] = {
    NO_CHANGE: no_change,
    TREND: trend,
    SEASONAL: seasonal,
}


def baseline_value(name: str, series: Series, month: str, label: str = "series") -> float:
    try:
        function = BASELINES[name]
    except KeyError as exc:
        raise InputError(f"unknown baseline {name!r}") from exc
    return function(series, month, label)
