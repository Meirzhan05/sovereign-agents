"""1.2(a) the swap panel: difference between country models (plan 1.2a, re-freeze 1).

The frozen observations of one holdout run are replayed with every adapter in
every seat, selection only, no engine effects. The **observation unit is the
commodity slot** (ADR 0040); skipped slots are excluded, and the real-data
version has no domestic slot to report. Recorded observations are replayed as
recorded, event texts included (ADR 0044).

Inputs (scoring extracts of the replay; the replay itself needs the models):

- ``swap_samples.csv``: ``seat, observation, adapter, draw, sample, choice``:
  the action sampled (a menu cell id or ``HOLD``), 10 samples per observation
  at the run temperature, in two independent draws (``draw`` 1 and 2);
- ``swap_forecasts.csv``: ``seat, observation, adapter, entry, probability``:
  the F2 vector, one entry per partner, direction and price point (ADR 0041);
- ``swap_market.csv`` (optional): ``seat, observation, adapter, series,
  quantity``: market requests replayed separately (RF8).

Per seat, a matrix over adapters:

- the mean Jensen–Shannon divergence between two adapters' action
  distributions (draw 1 each) on identical observations;
- the mean absolute difference between their forecast vectors;
- on the diagonal, the **sampling floor** (RF8): each adapter's divergence
  from its own second, independent 10-sample draw;
- the market diagnostic: per series, the mean absolute difference between two
  adapters' ordered quantities, in plan units. Market requests are not in the
  matrix.
"""

from __future__ import annotations

import csv
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from pathlib import Path

from holdout_scoring.inputs import COMMODITIES, COUNTRIES, InputError

SAMPLES = 10

Samples = dict[tuple[str, str, str, int], list[str]]
"""(seat, observation, adapter, draw) -> sampled choices."""
Forecasts = dict[tuple[str, str, str], dict[str, float]]
"""(seat, observation, adapter) -> entry -> probability."""
Market = dict[tuple[str, str, str], dict[str, float]]
"""(seat, observation, adapter) -> series -> quantity."""


def jensen_shannon(p: Mapping[str, float], q: Mapping[str, float]) -> float:
    """Jensen–Shannon divergence in bits (base 2, in [0, 1]; README reading 37)."""
    keys = set(p) | set(q)
    m = {k: (p.get(k, 0.0) + q.get(k, 0.0)) / 2 for k in keys}

    def kl(a: Mapping[str, float]) -> float:
        return math.fsum(a[k] * math.log2(a[k] / m[k]) for k in a if a[k] > 0)

    return (kl(p) + kl(q)) / 2


def distribution(choices: Sequence[str]) -> dict[str, float]:
    counts = Counter(choices)
    return {k: v / len(choices) for k, v in counts.items()}


def _read(path: Path, required: Sequence[str]) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"{path.name}: missing columns {missing}")
        return list(reader)


def _seat(raw: str, where: str) -> str:
    seat = raw.strip()
    if seat not in COUNTRIES:
        raise InputError(f"{where}: seat must be one of {COUNTRIES}")
    return seat


def samples_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> Samples:
    out: Samples = {}
    seen: set[tuple[str, str, str, int, int]] = set()
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        seat = _seat(row["seat"], where)
        try:
            draw, sample = int(row["draw"]), int(row["sample"])
        except ValueError as exc:
            raise InputError(f"{where}: draw and sample must be integers") from exc
        if draw not in (1, 2):
            raise InputError(f"{where}: draw is 1 or 2 (RF8's second draw)")
        key = (seat, row["observation"].strip(), row["adapter"].strip(), draw)
        if (*key, sample) in seen:
            raise InputError(f"{where}: duplicate sample")
        seen.add((*key, sample))
        out.setdefault(key, []).append(row["choice"].strip())
    for key, choices in out.items():
        if len(choices) != SAMPLES:
            raise InputError(f"{source}: {key} has {len(choices)} samples; plan 1.2(a) fixes 10")
    return out


def forecasts_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> Forecasts:
    out: Forecasts = {}
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        key = (_seat(row["seat"], where), row["observation"].strip(), row["adapter"].strip())
        p = float(row["probability"])
        if not math.isfinite(p) or not 0 <= p <= 1:
            raise InputError(f"{where}: probability must be in [0, 1]")
        entry = row["entry"].strip()
        if entry in out.setdefault(key, {}):
            raise InputError(f"{where}: duplicate entry")
        out[key][entry] = p
    return out


def market_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> Market:
    out: Market = {}
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        key = (_seat(row["seat"], where), row["observation"].strip(), row["adapter"].strip())
        series = row["series"].strip()
        if series not in COMMODITIES:
            raise InputError(f"{where}: unknown series")
        out.setdefault(key, {})[series] = float(row["quantity"])
    return out


def load_samples(path: Path) -> Samples:
    return samples_from_rows(_read(path, ("seat", "observation", "adapter", "draw", "sample",
                                          "choice")), path.name)


def load_forecasts(path: Path) -> Forecasts:
    return forecasts_from_rows(_read(path, ("seat", "observation", "adapter", "entry",
                                            "probability")), path.name)


def load_market(path: Path) -> Market:
    return market_from_rows(_read(path, ("seat", "observation", "adapter", "series",
                                         "quantity")), path.name)


def _mean(values: Sequence[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def seat_matrix(seat: str, samples: Samples, forecasts: Forecasts,
                market: Market | None = None) -> dict[str, object]:
    observations = sorted({o for s, o, _, _ in samples if s == seat})
    adapters = sorted({a for s, _, a, _ in samples if s == seat})
    for o in observations:
        for a in adapters:
            if (seat, o, a, 1) not in samples:
                raise InputError(f"seat {seat}: adapter {a} has no draw 1 on observation {o}")
    jsd: dict[str, dict[str, float | None]] = {a: {} for a in adapters}
    forecast_diff: dict[str, dict[str, float | None]] = {a: {} for a in adapters}
    for a, b in combinations(adapters, 2):
        d = _mean([jensen_shannon(distribution(samples[(seat, o, a, 1)]),
                                  distribution(samples[(seat, o, b, 1)])) for o in observations])
        jsd[a][b] = jsd[b][a] = d
        diffs: list[float] = []
        for o in observations:
            fa, fb = forecasts.get((seat, o, a)), forecasts.get((seat, o, b))
            if fa is None or fb is None or set(fa) != set(fb):
                raise InputError(f"seat {seat}, observation {o}: forecast vectors of {a} and {b} "
                                 "are missing or have different entries")
            diffs.append(_mean([abs(fa[e] - fb[e]) for e in fa]) or 0.0)
        forecast_diff[a][b] = forecast_diff[b][a] = _mean(diffs)
    for a in adapters:
        floors = [jensen_shannon(distribution(samples[(seat, o, a, 1)]),
                                 distribution(samples[(seat, o, a, 2)]))
                  for o in observations if (seat, o, a, 2) in samples]
        jsd[a][a] = _mean(floors)
        forecast_diff[a][a] = 0.0
    out: dict[str, object] = {"observations": len(observations), "adapters": adapters,
                              "jensen_shannon": jsd, "sampling_floor_on_diagonal": True,
                              "forecast_mean_abs_difference": forecast_diff}
    if market is not None:
        diag: dict[str, dict[str, float | None]] = {}
        market_obs = sorted({o for s, o, _ in market if s == seat})
        for a, b in combinations(adapters, 2):
            for series in COMMODITIES:
                values = [abs(market[(seat, o, a)].get(series, 0.0)
                              - market[(seat, o, b)].get(series, 0.0))
                          for o in market_obs if (seat, o, a) in market and (seat, o, b) in market]
                diag.setdefault(f"{a}-{b}", {})[series] = _mean(values)
        out["market_mean_abs_quantity_difference"] = diag
    return out


def panel_report(samples: Samples, forecasts: Forecasts,
                 market: Market | None = None) -> dict[str, object]:
    seats = sorted({s for s, _, _, _ in samples})
    return {seat: seat_matrix(seat, samples, forecasts, market) for seat in seats}
