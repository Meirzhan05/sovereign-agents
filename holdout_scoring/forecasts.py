"""BA3: a base-rate baseline for forecast accuracy (plan 1.3a), with Brier and log scores.

For each completed offer, the initiator's **base-rate forecast** is the share of
executed offers among its own completed offers that appear in its last six
interactions — the history its observation shows (``AGENTS.md``). It is 0.5
when that history holds none of its own completed offers.

The history of an offer is the initiator's last six completed interactions
(as initiator or responder) with ``seq`` at most ``history_through``; that
column defaults to ``seq − 1``, so ``seq`` must be the order in which outcomes
became observable. When ``scope`` is filled (a commodity under ADR 0040,
configuration version 10), the history follows what a commodity slot's
observation shows: the last six interactions in that commodity, plus the
country's own interactions earlier in the same ``round`` in other commodities
(the engine's compact same-round list). ``round`` is required and validated: a
positive integer, one month per round within a run, never decreasing with
``seq``.

Scores, lower is better:

- **Brier** ``(p − y)²``;
- **log** ``−ln(p)`` if executed else ``−ln(1 − p)``, with ``p`` clipped to
  ``[0.01, 0.99]`` (plan 1.3a), for the model and the base rate alike.

Only offers in the test window are scored; every offer, warm-up months
included, stays in the history that later offers see. Each run is scored
separately; a condition is reported as the mean over its runs with the range
(plan 1.0).
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from holdout_scoring.inputs import CONDITIONS, COUNTRIES, MODES, InputError, RunKey
from holdout_scoring.months import TEST_MONTHS, parse_month

DIRECTIONS = ("buy", "sell")
"""The initiator's side of an offer."""
HISTORY_LENGTH = 6
NO_HISTORY_RATE = 0.5
LOG_CLIP = (0.01, 0.99)


@dataclass(frozen=True)
class Offer:
    condition: str
    mode: str
    run: int
    seq: int
    month: str
    round: int
    initiator: str
    responder: str
    forecast: float
    executed: bool | None
    scope: str = ""
    history_through: int | None = None
    direction: str = ""
    price_point: int | None = None
    size_step: int | None = None

    @property
    def run_key(self) -> RunKey:
        return (self.condition, self.mode, self.run)

    @property
    def completed(self) -> bool:
        return self.executed is not None


def offers_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[Offer]:
    out: list[Offer] = []
    seen: set[tuple[RunKey, int]] = set()
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        condition, mode = row["condition"].strip(), row["mode"].strip()
        if condition not in CONDITIONS or mode not in MODES:
            raise InputError(f"{where}: unknown condition or mode")
        initiator, responder = row["initiator"].strip(), row["responder"].strip()
        if initiator not in COUNTRIES or responder not in COUNTRIES or initiator == responder:
            raise InputError(f"{where}: an offer needs two different countries")
        try:
            run, seq = int(row["run"]), int(row["seq"])
            round_number = int(row["round"])
            forecast = float(row["forecast"])
        except (KeyError, ValueError) as exc:
            raise InputError(f"{where}: run, seq, round and forecast must be numbers") from exc
        if round_number < 1:
            raise InputError(f"{where}: round must be a positive integer")
        if not math.isfinite(forecast) or not 0.0 <= forecast <= 1.0:
            raise InputError(f"{where}: forecast must be a finite probability in [0, 1]")
        raw_exec = row["executed"].strip()
        if raw_exec not in ("", "0", "1"):
            raise InputError(f"{where}: executed must be 0, 1 or blank (not completed)")
        month = row["month"].strip()
        try:
            parse_month(month)
        except ValueError as exc:
            raise InputError(f"{where}: {exc}") from exc
        through_raw = (row.get("history_through") or "").strip()
        through = int(through_raw) if through_raw else None
        direction = (row.get("direction") or "").strip()
        if direction not in ("", *DIRECTIONS):
            raise InputError(f"{where}: direction must be blank, 'buy' or 'sell'")
        try:
            point = _optional_int(row.get("price_point"))
            step = _optional_int(row.get("size_step"))
        except ValueError as exc:
            raise InputError(f"{where}: price_point and size_step must be integers") from exc
        if step is not None and step < 1:
            raise InputError(f"{where}: size_step counts from 1 (the smallest step)")
        key = ((condition, mode, run), seq)
        if key in seen:
            raise InputError(f"{where}: duplicate seq {seq} in run {condition}/{mode}/{run}")
        seen.add(key)
        out.append(
            Offer(
                condition=condition, mode=mode, run=run, seq=seq,
                month=month, round=round_number, initiator=initiator, responder=responder,
                forecast=forecast, executed=None if raw_exec == "" else raw_exec == "1",
                scope=(row.get("scope") or "").strip(), history_through=through,
                direction=direction, price_point=point, size_step=step,
            )
        )
    _check_rounds(out, source)
    return out


def _optional_int(raw: str | None) -> int | None:
    text = (raw or "").strip()
    return int(text) if text else None


def _check_rounds(offers: Sequence[Offer], source: str) -> None:
    """One month per round within a run, and rounds never decrease with ``seq``."""
    runs: dict[RunKey, list[Offer]] = {}
    for o in offers:
        runs.setdefault(o.run_key, []).append(o)
    for key, items in runs.items():
        months: dict[int, str] = {}
        last = 0
        for o in sorted(items, key=lambda x: x.seq):
            if months.setdefault(o.round, o.month) != o.month:
                raise InputError(f"{source}: run {key} round {o.round} spans two months")
            if o.round < last:
                raise InputError(f"{source}: run {key} seq {o.seq} goes back to round {o.round}")
            last = o.round


def load_offers(path: Path) -> list[Offer]:
    with path.open(newline="", encoding="utf-8") as handle:
        return offers_from_rows(csv.DictReader(handle), source=path.name)


def base_rate(offer: Offer, run_offers: Sequence[Offer]) -> float:
    """The initiator's base-rate forecast for ``offer`` from its six-interaction history."""
    country = offer.initiator
    through = offer.seq - 1 if offer.history_through is None else offer.history_through
    seen = [
        o for o in run_offers
        if o.completed and o.seq <= through and o.seq != offer.seq
        and country in (o.initiator, o.responder)
    ]
    seen.sort(key=lambda o: o.seq)
    if offer.scope == "":
        shown = seen[-HISTORY_LENGTH:]
    else:
        shown = [o for o in seen if o.scope == offer.scope][-HISTORY_LENGTH:]
        shown += [o for o in seen if o.scope != offer.scope and o.round == offer.round]
    own = [o for o in shown if o.initiator == country]
    if not own:
        return NO_HISTORY_RATE
    return sum(1 for o in own if o.executed) / len(own)


def brier(p: float, executed: bool) -> float:
    return (p - (1.0 if executed else 0.0)) ** 2


def log_score(p: float, executed: bool) -> float:
    clipped = min(max(p, LOG_CLIP[0]), LOG_CLIP[1])
    return -math.log(clipped if executed else 1.0 - clipped)


@dataclass(frozen=True)
class ForecastScores:
    offers: int
    brier_model: float
    brier_base_rate: float
    log_model: float
    log_base_rate: float

    @property
    def brier_difference(self) -> float:
        """Model minus base rate; negative means the model forecast better."""
        return self.brier_model - self.brier_base_rate

    @property
    def log_difference(self) -> float:
        return self.log_model - self.log_base_rate


def _scores(pairs: Sequence[tuple[float, float, bool]]) -> ForecastScores | None:
    if not pairs:
        return None
    n = len(pairs)
    return ForecastScores(
        offers=n,
        brier_model=sum(brier(p, y) for p, _, y in pairs) / n,
        brier_base_rate=sum(brier(b, y) for _, b, y in pairs) / n,
        log_model=sum(log_score(p, y) for p, _, y in pairs) / n,
        log_base_rate=sum(log_score(b, y) for _, b, y in pairs) / n,
    )


def score_run(
    run_offers: Sequence[Offer], scored_months: Iterable[str] = TEST_MONTHS
) -> dict[str, ForecastScores | None]:
    """Scores per initiating country and ``"pooled"`` for one run; None means no offer.

    Only completed offers in ``scored_months`` are scored; all offers form the history.
    """
    scored = set(scored_months)
    keys = {o.run_key for o in run_offers}
    if len(keys) > 1:
        raise InputError("score_run takes the offers of one run")
    pairs: dict[str, list[tuple[float, float, bool]]] = {c: [] for c in COUNTRIES}
    for offer in sorted(run_offers, key=lambda o: o.seq):
        if offer.executed is None or offer.month not in scored:
            continue
        pairs[offer.initiator].append((offer.forecast, base_rate(offer, run_offers),
                                       offer.executed))
    out: dict[str, ForecastScores | None] = {c: _scores(p) for c, p in pairs.items()}
    out["pooled"] = _scores([x for c in COUNTRIES for x in pairs[c]])
    return out


@dataclass(frozen=True)
class Summary:
    """Mean over runs, with the range, of one score."""

    runs: int
    mean: float
    low: float
    high: float


def summarize(
    offers: Sequence[Offer], condition: str, mode: str
) -> dict[str, dict[str, Summary | None]]:
    """For one condition and mode: per country and pooled, each score's mean and range."""
    runs: dict[int, list[Offer]] = {}
    for o in offers:
        if o.condition == condition and o.mode == mode:
            runs.setdefault(o.run, []).append(o)
    if not runs:
        raise InputError(f"no offers for {condition}/{mode}")
    per_run = [score_run(runs[r]) for r in sorted(runs)]
    fields = ("brier_model", "brier_base_rate", "log_model", "log_base_rate",
              "brier_difference", "log_difference")
    out: dict[str, dict[str, Summary | None]] = {}
    for group in (*COUNTRIES, "pooled"):
        out[group] = {}
        for name in fields:
            values = [float(getattr(s[group], name)) for s in per_run if s[group] is not None]
            out[group][name] = (
                Summary(len(values), sum(values) / len(values), min(values), max(values))
                if values else None
            )
    return out


def forecast_report(offers: Sequence[Offer]) -> dict[str, object]:
    """BA3 for every condition and mode present in ``offers``, as plain data for the result JSON."""
    pairs = sorted({(o.condition, o.mode) for o in offers})
    out: dict[str, object] = {}
    for condition, mode in pairs:
        summary = summarize(offers, condition, mode)
        out[f"{condition}/{mode}"] = {
            group: {name: (None if value is None else {
                "runs": value.runs, "mean": value.mean, "low": value.low, "high": value.high})
                for name, value in scores.items()}
            for group, scores in summary.items()
        }
    return out
