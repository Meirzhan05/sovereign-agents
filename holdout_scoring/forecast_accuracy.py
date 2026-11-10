"""1.3(a) forecast accuracy (plan 1.3a, re-freeze 1).

The unit is unchanged: an initiated bilateral offer with a completed outcome,
``y = 1`` if the original terms settled directly (``offers.csv``). ``p`` is the
F2 probability the initiator stored at the offer's partner, direction and
price point (ADR 0041). Market orders and skipped slots have no row.

Reported per run, then as the mean over runs with the range:

- the Brier score ``(p − y)²`` per initiating country and pooled, with counts;
- the log score with ``p`` clipped to ``[0.01, 0.99]``;
- breakdowns per series (``scope``) and per price point (``price_point``);
- a 10-bin reliability table when there are at least 100 offers;
- a 95% interval of the pooled Brier score from 1.6's month blocks (circular
  blocks of three over the months with a scored offer, 2,000 replicates),
  since offers in one month are not independent.

The event-month split is not reported (plan 2.8). Month-level measures use the
remaining link-months as the primary result (plan 6a step 5): an offer whose
link (seller → buyer, from ``direction``) is an excluded link-month is left
out of the primary result and kept in the secondary one.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from holdout_scoring.bootstrap import MONTHS_ONLY_REPLICATES, block_draws
from holdout_scoring.forecasts import Offer, brier, log_score
from holdout_scoring.inputs import COUNTRIES, InputError, Link, ScoringRules
from holdout_scoring.months import TEST_MONTHS
from holdout_scoring.report import over_runs
from holdout_scoring.slots import EVENT_SPLIT_NOTE

RELIABILITY_MINIMUM = 100
BINS = 10


def offer_link(offer: Offer) -> Link:
    """The offer's link as seller → buyer in its series."""
    if not offer.direction or not offer.scope:
        raise InputError(f"offer seq {offer.seq} needs direction and scope for its link")
    if offer.direction == "buy":
        return (offer.responder, offer.initiator, offer.scope)
    return (offer.initiator, offer.responder, offer.scope)


def scored_offers(
    offers: Sequence[Offer], rules: ScoringRules, exclusions: bool,
    months: Sequence[str] = TEST_MONTHS,
) -> list[Offer]:
    inside = set(months)
    out = [o for o in offers if o.completed and o.month in inside]
    if exclusions and rules.excluded_link_months:
        out = [o for o in out if not rules.link_excluded(offer_link(o), o.month)]
    return out


def _scores(items: Sequence[Offer]) -> dict[str, object] | None:
    if not items:
        return None
    y = [bool(o.executed) for o in items]
    return {
        "offers": len(items),
        "brier": math.fsum(brier(o.forecast, e) for o, e in zip(items, y, strict=True))
        / len(items),
        "log": math.fsum(log_score(o.forecast, e) for o, e in zip(items, y, strict=True))
        / len(items),
    }


def reliability(items: Sequence[Offer]) -> list[dict[str, object]] | str:
    if len(items) < RELIABILITY_MINIMUM:
        return f"not reported: {len(items)} offers, fewer than {RELIABILITY_MINIMUM}"
    table: list[dict[str, object]] = []
    for b in range(BINS):
        low, high = b / BINS, (b + 1) / BINS
        inside = [o for o in items if low <= o.forecast < high or (b == BINS - 1 and o.forecast == 1)]
        table.append({
            "bin": f"[{low:.1f}, {high:.1f}{']' if b == BINS - 1 else ')'}",
            "offers": len(inside),
            "mean_forecast": math.fsum(o.forecast for o in inside) / len(inside) if inside else None,
            "settled_share": sum(1 for o in inside if o.executed) / len(inside) if inside else None,
        })
    return table


def run_scores(items: Sequence[Offer]) -> dict[str, object]:
    by_country = {c: _scores([o for o in items if o.initiator == c]) for c in COUNTRIES}
    series = sorted({o.scope for o in items})
    points = sorted({o.price_point for o in items if o.price_point is not None})
    return {
        "pooled": _scores(items),
        "by_country": by_country,
        "by_series": {s or "unscoped": _scores([o for o in items if o.scope == s])
                      for s in series},
        "by_price_point": {str(p): _scores([o for o in items if o.price_point == p])
                           for p in points},
        "reliability": reliability(items),
    }


def month_block_interval(
    per_run: Sequence[Sequence[Offer]], seed: int, replicates: int = MONTHS_ONLY_REPLICATES,
) -> dict[str, object]:
    """95% interval of the mean over runs of the pooled Brier score, months drawn in blocks."""
    months = sorted({o.month for items in per_run for o in items})
    if not months or any(not items for items in per_run):
        return {"interval": None, "reason": "not computed: a run has no scored offer"}
    index = {m: i for i, m in enumerate(months)}
    sums = np.zeros((len(per_run), len(months)))
    counts = np.zeros((len(per_run), len(months)))
    for r, items in enumerate(per_run):
        for o in items:
            sums[r, index[o.month]] += brier(o.forecast, bool(o.executed))
            counts[r, index[o.month]] += 1
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    values: list[float] = []
    redrawn = 0
    while len(values) < replicates:
        draw = block_draws(rng, len(months), 1)[0]
        s, c = sums[:, draw].sum(axis=1), counts[:, draw].sum(axis=1)
        if np.any(c == 0):
            redrawn += 1
            continue
        values.append(float(np.mean(s / c)))
    low, high = np.quantile(np.asarray(values), [0.025, 0.975])
    return {"interval": [float(low), float(high)], "replicates": replicates, "seed": seed,
            "months": len(months), "redrawn": redrawn, "block": 3}


def _brier_of(pooled: object) -> float | None:
    return float(pooled["brier"]) if isinstance(pooled, dict) else None


def accuracy_report(
    offers: Sequence[Offer], rules: ScoringRules, seed: int,
    replicates: int = MONTHS_ONLY_REPLICATES,
) -> dict[str, object]:
    out: dict[str, object] = {"event_months": EVENT_SPLIT_NOTE}
    runs: dict[tuple[str, str], dict[int, list[Offer]]] = {}
    for o in offers:
        runs.setdefault((o.condition, o.mode), {}).setdefault(o.run, []).append(o)
    for label, exclusions in (("primary", True), ("all_link_months", False)):
        conditions: dict[str, object] = {}
        for (condition, mode), by_run in sorted(runs.items()):
            try:
                items = {n: scored_offers(v, rules, exclusions)
                         for n, v in sorted(by_run.items())}
            except InputError as exc:
                conditions[f"{condition}/{mode}"] = (
                    f"not computed: {exc}; excluded link-months cannot be applied")
                continue
            per_run = {n: run_scores(v) for n, v in items.items()}
            pooled = {n: v["pooled"] for n, v in per_run.items()}
            conditions[f"{condition}/{mode}"] = {
                "per_run": per_run,
                "brier": over_runs({n: _brier_of(p) for n, p in pooled.items()},
                                   "no scored offer"),
                "interval": month_block_interval(list(items.values()), seed, replicates),
            }
        out[label] = conditions
    return out
