"""1.1(e) reaction to events and 1.1(f) reaction delay, per cluster (plan 1.0, 1.1e, 1.1f).

**Seasonal term** (1.0). For a link, ``s_m`` is the mean real flow in calendar
month ``m`` over 2015–2024 minus the link's mean over all months of 2015–2024;
``x_adj(t) = x(t) − s_m(t)``, with the same ``s_m`` for ``R`` and ``S``. A link
with fewer than five years of non-zero data in 2015–2024 is not adjusted
(``s_m = 0``).

**Link scale** ``σ_L`` (1.0): the mean real flow over the 24 months before the
cluster's pre-window.

**Response** (1.1e): ``ρ = (mean x_adj over the post-window − mean x_adj over
the pre-window) / σ_L``, for ``R`` and, per run, ``S``. With ``σ_L = 0`` the
difference in link units is reported instead and the cluster leaves the
ratio. Reported per cluster:

- direction agreement of ``ρ_S`` and ``ρ_R``, ``|ρ| < 0.05`` counted as flat;
- the ratio ``ρ_S / ρ_R`` where ``ρ_R`` is not flat;
- whether ``ρ_R`` and ``ρ_S`` each match the expected direction (not for
  mixed clusters).

**Delay** (1.1f): the first month at or after the first event month in which
the adjusted flow leaves the band ``mean ± max(2 SD, 0.05 σ_L)`` of the six
months before it; delay is that month minus the first event month, censored
at six months or at August 2026, and reported as "no reaction within the
available months". Simulated minus real delay is reported.

TM2's January–February rule applies to every window (σ_L, pre, post) through
:func:`holdout_scoring.jan_feb.tm2_window`, and to the band through
:func:`holdout_scoring.jan_feb.tm2_band`. A cluster with fewer than two
post-window months left is unavailable.

Pools: the per-cluster values go into the ME3, ME4 and ME8 pools and the
re-freeze 1 sensitivity pool (:func:`holdout_scoring.clusters.pool_report`),
pooled per run, then the mean over runs with the range. Engine labels and
re-freeze 1's notes go with every cluster.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from holdout_scoring.clusters import RULE_DRIVEN, Cluster, available, pool_mean, pool_report
from holdout_scoring.inputs import (
    InputError,
    Link,
    ReferenceTable,
    ScoringRules,
    SimulatedRun,
    SimulationTable,
)
from holdout_scoring.jan_feb import (
    POST_WINDOW_MINIMUM,
    TM2Window,
    combined_years,
    tm2_band,
    tm2_window,
    window_mean,
)
from holdout_scoring.measure_inputs import simulated_value
from holdout_scoring.months import (
    TEST_END,
    add_months,
    calendar_month,
    month_index,
    months_between,
    parse_month,
)
from holdout_scoring.report import over_runs

SEASONAL_YEARS = tuple(range(2015, 2025))
SEASONAL_MIN_YEARS = 5
FLAT_RHO = 0.05
SCALE_MONTHS = 24
BAND_MONTHS = 6
DELAY_CENSOR = 6
BAND_FLOOR = 0.05
UP, DOWN, FLAT = "up", "down", "flat"
EXPECTED = {"+": UP, "-": DOWN}
NO_REACTION = "no reaction within the available months"

NOTES = (
    "supply and need reach the simulation one month after the real month (owner decision (c), "
    "now on both sides, ADR 0043), so part of a real response appears in the simulation's "
    "inputs one round late",
    "storage capacity (ADR 0045) bounds how long a seller can hold supply back and how far a "
    "buyer can stock up ahead of a measure; it matters most for Iran's crude under H1, H2 and H4",
)
RULE_DELAY_NOTE = "1.1(f): a rule-driven cluster's simulated delay is set by its rule month"


# --------------------------------------------------------------------------- seasonal, scale


def seasonal_terms(reference: ReferenceTable, link: Link) -> dict[int, float]:
    """``s_m`` per calendar month; all zero when the link is not adjusted."""
    values = {
        m: v for m, v in reference.series.get(link, {}).items()
        if parse_month(m)[0] in SEASONAL_YEARS
    }
    years = {parse_month(m)[0] for m, v in values.items() if v != 0}
    if len(years) < SEASONAL_MIN_YEARS:
        return dict.fromkeys(range(1, 13), 0.0)
    overall = math.fsum(values.values()) / len(values)
    out: dict[int, float] = {}
    for cal in range(1, 13):
        month_values = [v for m, v in values.items() if calendar_month(m) == cal]
        if not month_values:
            raise InputError(
                f"{link}: no 2015–2024 value for calendar month {cal}; the seasonal term "
                "needs one"
            )
        out[cal] = math.fsum(month_values) / len(month_values) - overall
    return out


def adjusted(values: Mapping[str, float], terms: Mapping[int, float]) -> dict[str, float]:
    return {m: v - terms[calendar_month(m)] for m, v in values.items()}


def scale_window(first_event_month: str) -> list[str]:
    """The 24 months before the pre-window (which is the three months before the first event)."""
    end = add_months(first_event_month, -4)
    return months_between(add_months(end, -(SCALE_MONTHS - 1)), end)


def _needed(window: TM2Window) -> list[str]:
    return [*window.months, *(f"{y}-{m}" for y in window.pairs for m in ("01", "02"))]


def _real_values(
    reference: ReferenceTable, link: Link, windows: Sequence[TM2Window]
) -> dict[str, float] | str:
    out: dict[str, float] = {}
    for window in windows:
        for month in _needed(window):
            value = reference.value(link, month)
            if value is None:
                return f"not computed: reference lacks {link[0]}→{link[1]} {link[2]} {month}"
            out[month] = value
    return out


def _class(rho: float, flat: float) -> str:
    if abs(rho) < flat:
        return FLAT
    return UP if rho > 0 else DOWN


# --------------------------------------------------------------------------- per cluster


@dataclass(frozen=True)
class Plan:
    """One cluster's windows, scale and real response, shared by every run."""

    cluster: Cluster
    terms: Mapping[int, float]
    pre: TM2Window
    post: TM2Window
    band: TM2Window
    search: tuple[str, ...]
    scale: float
    real_difference: float
    real_rho: float | None
    real_delay: int | None


def _response(values: Mapping[str, float], pre: TM2Window, post: TM2Window) -> float:
    return window_mean(values, post) - window_mean(values, pre)


def _rho_class(difference: float, rho: float | None) -> str:
    """The flat rule on ``ρ``; with ``σ_L = 0`` only an exact zero is flat (README reading 23)."""
    if rho is None:
        return _class(difference, 0.0) if difference != 0 else FLAT
    return _class(rho, FLAT_RHO)


def _delay(values: Mapping[str, float], plan_band: TM2Window, search: Sequence[str],
           scale: float, first: str) -> int | None:
    band = [values[m] for m in plan_band.months]
    mean = math.fsum(band) / len(band)
    sd = math.sqrt(math.fsum((v - mean) ** 2 for v in band) / (len(band) - 1))
    half = max(2 * sd, BAND_FLOOR * scale)
    for month in search:
        if abs(values[month] - mean) > half:
            return month_index(month) - month_index(first)
    return None


def plan_cluster(reference: ReferenceTable, cluster: Cluster) -> Plan | str:
    """Windows and the real side, or why the cluster is not computed."""
    years = combined_years(reference, cluster.link)
    pre = tm2_window(cluster.pre_window, years)
    post = tm2_window(cluster.post_window, years)
    if post.month_count < POST_WINDOW_MINIMUM:
        return "unavailable: fewer than two post-window months (1.1e, after TM2's drop)"
    scale_w = tm2_window(scale_window(cluster.first_event_month), years)
    first = cluster.first_event_month
    band = tm2_band(months_between(add_months(first, -BAND_MONTHS), add_months(first, -1)), years)
    last = add_months(first, DELAY_CENSOR - 1)
    if month_index(last) > month_index(TEST_END):
        last = TEST_END
    search = tm2_band(months_between(first, last), years).months
    if len(band.months) < 2:
        return "not computed: the 1.1(f) band has fewer than two months after TM2's drop"
    raw = _real_values(reference, cluster.link, (pre, post, scale_w))
    band_raw = _real_values(reference, cluster.link,
                            (band, TM2Window(tuple(search), tuple(search), (), ())))
    if isinstance(raw, str):
        return raw
    if isinstance(band_raw, str):
        return band_raw
    try:
        terms = seasonal_terms(reference, cluster.link)
    except InputError as exc:
        return f"not computed: {exc}"
    scale = window_mean(raw, scale_w)
    values = adjusted(raw | band_raw, terms)
    difference = _response(values, pre, post)
    rho = difference / scale if scale > 0 else None
    return Plan(cluster, terms, pre, post, band, tuple(search), scale, difference, rho,
                _delay(values, band, search, scale, first))


def _real_entry(plan: Plan) -> dict[str, object]:
    cluster = plan.cluster
    real_class = _rho_class(plan.real_difference, plan.real_rho)
    entry: dict[str, object] = {
        "sigma_L": plan.scale,
        "rho_R": plan.real_rho,
        "difference_R": plan.real_difference if plan.real_rho is None else None,
        "class_R": real_class,
        "real_matches_expected": (None if cluster.expected == "mixed"
                                  else real_class == EXPECTED[cluster.expected]),
        "delay_R": plan.real_delay if plan.real_delay is not None else NO_REACTION,
        "windows": {"pre": plan.pre.to_dict(), "post": plan.post.to_dict(),
                    "band": plan.band.to_dict(), "search": list(plan.search)},
        "seasonally_adjusted": any(v != 0 for v in plan.terms.values()),
    }
    return entry


def run_values(plan: Plan, run: SimulatedRun) -> dict[str, float | None]:
    """One run's values for one cluster; ``None`` where a value does not exist."""
    cluster = plan.cluster
    months = {*_needed(plan.pre), *_needed(plan.post), *plan.band.months, *plan.search}
    raw = {m: simulated_value(run, cluster.link, m) for m in months}
    values = adjusted(raw, plan.terms)
    difference = _response(values, plan.pre, plan.post)
    rho = difference / plan.scale if plan.scale > 0 else None
    sim_class = _rho_class(difference, rho)
    real_class = _rho_class(plan.real_difference, plan.real_rho)
    ratio = None
    if plan.real_rho is not None and rho is not None and real_class != FLAT:
        ratio = rho / plan.real_rho
    delay = _delay(values, plan.band, plan.search, plan.scale, cluster.first_event_month)
    return {
        "rho_S": rho,
        "difference_S": difference if rho is None else None,
        "direction_agreement": float(sim_class == real_class),
        "ratio": ratio,
        "sim_matches_expected": (None if cluster.expected == "mixed"
                                 else float(sim_class == EXPECTED[cluster.expected])),
        "delay_S": None if delay is None else float(delay),
        "delay_difference": (None if delay is None or plan.real_delay is None
                             else float(delay - plan.real_delay)),
    }


POOLED = ("direction_agreement", "ratio", "sim_matches_expected", "delay_difference")


def event_report(
    clusters: Sequence[Cluster],
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
    tm2_unavailable: Sequence[str] = (),
) -> dict[str, object]:
    """1.1(e) and (f) per cluster and per condition/mode, with every pool's mean over runs."""
    skip = set(rules.unavailable_clusters) | set(tm2_unavailable)
    plans: dict[str, Plan] = {}
    per_cluster: dict[str, object] = {}
    for cluster in clusters:
        labels = list(cluster.labels())
        if not available(cluster, skip):
            per_cluster[cluster.cluster_id] = {"status": "unavailable", "labels": labels}
            continue
        plan = plan_cluster(reference, cluster)
        if isinstance(plan, str):
            per_cluster[cluster.cluster_id] = {"status": plan, "labels": labels}
            continue
        plans[cluster.cluster_id] = plan
        entry = _real_entry(plan) | {"status": "computed", "labels": labels}
        if cluster.engine_label == RULE_DRIVEN:
            entry["note"] = RULE_DELAY_NOTE
        per_cluster[cluster.cluster_id] = entry
    pools = pool_report(clusters, rules, tm2_unavailable=tm2_unavailable)["pools"]
    assert isinstance(pools, dict)
    conditions: dict[str, object] = {}
    for condition, mode in sorted({(c, m) for c, m, _ in simulation.runs}):
        runs = {n: r for (c, m, n), r in sorted(simulation.runs.items())
                if (c, m) == (condition, mode)}
        values = {n: {cid: run_values(plan, run) for cid, plan in plans.items()}
                  for n, run in runs.items()}
        clusters_out: dict[str, object] = {}
        for cid, plan in plans.items():
            response = "rho_S" if plan.scale > 0 else "difference_S"
            reasons = {"ratio": "ρ_R is flat or σ_L is zero",
                       "sim_matches_expected": "mixed cluster",
                       "delay_difference": "no reaction within the available months"}
            clusters_out[cid] = {
                name: over_runs({n: values[n][cid][name] for n in runs}, reasons.get(name, ""))
                for name in (response, *POOLED)
            } | {"delay_S": {str(n): (NO_REACTION if values[n][cid]["delay_S"] is None
                                      else values[n][cid]["delay_S"]) for n in runs}}
        pooled: dict[str, object] = {}
        for name in POOLED:
            pooled[name] = {
                pool: over_runs({
                    n: pool_mean(ids, {cid: values[n].get(cid, {}).get(name) for cid in ids}).mean
                    for n in runs
                }, "no cluster in the pool has a value")
                for pool, ids in pools.items()
            }
        conditions[f"{condition}/{mode}"] = {"clusters": clusters_out, "pools": pooled}
    return {"clusters": per_cluster, "pools": pools, "conditions": conditions,
            "notes": list(NOTES)}
