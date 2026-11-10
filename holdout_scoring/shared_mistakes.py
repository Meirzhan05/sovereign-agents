"""1.3(d) shared mistakes (plan 1.3d, re-freeze 1; ADR 0030 for the base model).

For each pair of countries, per run:

- the Pearson correlation across months of their mean forecast errors ``p − y``
  (completed initiated offers, 1.3a's unit);
- the Pearson correlation across months of their positive-gap indicators,
  now the share of a country's non-skipped trade slots that month with a
  positive commodity-slot gap (re-freeze 1).

A country with no value in a month (no completed offer, or no non-skipped
trade slot) has none that month: the month leaves that country's pairs, and
the number of months used is reported. Each condition is the mean over its
runs with the range; **excess shared error** is a tuned condition's mean
correlation minus the untuned base model's in all four seats.

Also listed per run: the months in which more than half of the trade slots of
each of at least three countries have a positive gap (owner choice RF3).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from itertools import combinations

from holdout_scoring.forecasts import Offer
from holdout_scoring.links import pearson
from holdout_scoring.months import TEST_MONTHS
from holdout_scoring.report import over_runs
from holdout_scoring.slots import Menus, Slot, positive_share_by_country_month, run_gaps

BASE = "untuned"
RF3_COUNTRIES = 3
RF3_SHARE = 0.5
PAIRS = tuple(combinations(("CN", "US", "RU", "IR"), 2))

CountryMonth = Mapping[tuple[str, str], float]


def mean_errors(offers: Sequence[Offer], months: Sequence[str] = TEST_MONTHS) -> dict[
        tuple[str, str], float]:
    """Mean ``p − y`` per initiating country and month."""
    inside = set(months)
    cells: dict[tuple[str, str], list[float]] = {}
    for o in offers:
        if o.completed and o.month in inside:
            cells.setdefault((o.initiator, o.month), []).append(
                o.forecast - (1.0 if o.executed else 0.0))
    return {k: math.fsum(v) / len(v) for k, v in cells.items()}


def pair_correlation(values: CountryMonth, a: str, b: str,
                     months: Sequence[str] = TEST_MONTHS) -> tuple[float | None, int]:
    used = [m for m in months if (a, m) in values and (b, m) in values]
    corr = pearson([values[(a, m)] for m in used], [values[(b, m)] for m in used])
    return corr, len(used)


def rf3_months(shares: CountryMonth, months: Sequence[str] = TEST_MONTHS) -> list[str]:
    return [m for m in months
            if sum(1 for c in ("CN", "US", "RU", "IR") if shares.get((c, m), 0.0) > RF3_SHARE)
            >= RF3_COUNTRIES]


def shared_report(
    offers: Sequence[Offer], slots: Sequence[Slot], menus: Menus,
    months: Sequence[str] = TEST_MONTHS,
) -> dict[str, object]:
    keys = sorted({(o.condition, o.mode, o.run) for o in offers}
                  | {(s.condition, s.mode, s.run) for s in slots})
    per: dict[tuple[str, str], dict[int, dict[str, object]]] = {}
    for condition, mode, run in keys:
        run_offers = [o for o in offers if (o.condition, o.mode, o.run) == (condition, mode, run)]
        run_slots = [s for s in slots if (s.condition, s.mode, s.run) == (condition, mode, run)]
        errors = mean_errors(run_offers, months)
        shares = positive_share_by_country_month(run_gaps(run_slots, menus, months))
        entry: dict[str, object] = {}
        for a, b in PAIRS:
            e, ne = pair_correlation(errors, a, b, months)
            g, ng = pair_correlation(shares, a, b, months)
            entry[f"{a}-{b}"] = {"error_correlation": e, "error_months": ne,
                                 "gap_correlation": g, "gap_months": ng}
        entry["rf3_months"] = rf3_months(shares, months)
        per.setdefault((condition, mode), {})[run] = entry
    out: dict[str, object] = {}
    means: dict[tuple[str, str, str, str], float | None] = {}
    for (condition, mode), runs in sorted(per.items()):
        summary: dict[str, dict[str, object]] = {}
        for a, b in PAIRS:
            pair = f"{a}-{b}"
            for measure in ("error_correlation", "gap_correlation"):
                values: dict[int, float | None] = {}
                for n, entry in runs.items():
                    item = entry[pair]
                    assert isinstance(item, dict)
                    values[n] = item[measure]
                s = over_runs(values, "a constant series or fewer than two months")
                summary.setdefault(pair, {})[measure] = s
                mean = s["mean"]
                means[(condition, mode, pair, measure)] = (
                    None if mean is None else float(str(mean)))
        out[f"{condition}/{mode}"] = {"per_run": runs, "pairs": summary}
    excess: dict[str, dict[str, dict[str, float | None]]] = {}
    for (condition, mode, pair, measure), value in sorted(means.items()):
        if condition == BASE:
            continue
        base = means.get((BASE, mode, pair, measure))
        excess.setdefault(f"{condition}/{mode}", {}).setdefault(pair, {})[measure] = (
            None if value is None or base is None else value - base)
    out["excess_over_untuned"] = excess
    return out
