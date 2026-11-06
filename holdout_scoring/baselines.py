"""The 1.6 month-level baselines with BA2's gap rules.

Each baseline forecasts a link's month ``t`` from real data dated before ``t``:

- **no change:** ``R(t−1)``;
- **trend:** the least-squares line through ``R(t−12) … R(t−1)``, extended one
  month, fitted to unadjusted ``R`` and cut at zero (BA2);
- **seasonal:** ``R(t−12) × ΣR(t−3…t−1) / ΣR(t−15…t−13)``; when the
  year-earlier three months sum to zero it equals no change (BA2).

Inputs must be complete: a combined January–February value is split by days
before it reaches here (TM2 check 3, :func:`holdout_scoring.inputs.split_combined_jan_feb`).
A missing input is refused rather than guessed. BA2's other two rules (an
all-zero baseline share is unavailable; baselines use the simulation's excluded
link-months) live in :mod:`holdout_scoring.shares`, where the shares are built.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from holdout_scoring.inputs import NO_CHANGE, SEASONAL, TREND, InputError, Series
from holdout_scoring.months import add_months


class BaselineInputError(InputError):
    """A baseline needs a real value that the reference table does not have."""


def _get(series: Mapping[str, float], month: str, label: str) -> float:
    if month not in series:
        raise BaselineInputError(f"{label}: no real value for {month}")
    return series[month]


def no_change(series: Mapping[str, float], month: str, label: str = "series") -> float:
    return _get(series, add_months(month, -1), label)


def trend(series: Mapping[str, float], month: str, label: str = "series") -> float:
    ys = [_get(series, add_months(month, -12 + i), label) for i in range(12)]
    xs = list(range(12))
    x_mean = sum(xs) / 12
    y_mean = sum(ys) / 12
    sxx = sum((x - x_mean) ** 2 for x in xs)
    sxy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys, strict=True))
    slope = sxy / sxx
    forecast = y_mean + slope * (12 - x_mean)
    return max(0.0, forecast)


def seasonal(series: Mapping[str, float], month: str, label: str = "series") -> float:
    recent = sum(_get(series, add_months(month, -k), label) for k in (1, 2, 3))
    year_earlier = sum(_get(series, add_months(month, -k), label) for k in (13, 14, 15))
    if year_earlier == 0:
        return no_change(series, month, label)
    return _get(series, add_months(month, -12), label) * recent / year_earlier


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
