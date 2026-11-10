"""Link-level realism: 1.1(a) direction, 1.1(c) level and 1.1(d) month-to-month change.

Plan 1.1, as revised in re-freeze 1 (``docs/research/holdout-refreeze-1.md``).
The definitions are unchanged; re-freeze 1 adds what is reported with them.

**Scored months of a link.** A test month counts for a link when its series is
available (stage-3 rules), the month is not half of a combined January–February
value (TM2 check 3) and, in the primary result, the link-month is not excluded
for a known event (plan 6a step 5). The secondary result keeps the excluded
link-months. A missing reference value that no rule declares is an error
(README reading 8).

- **1.1(a)** The real direction is *active* if ``R > 0`` in at least half of
  the link's scored months; the simulated one if ``S > 0`` in at least half of
  the same months. Per commodity a 2×2 table, the direction accuracy and the
  disagreeing links. Reported with it: the round-trip rule (ADR 0040), the
  re-exported volume (:func:`re_exports`), the resolution (the smallest size
  step per series, ADR 0041), and that the ``W`` links are decided by market
  orders (ADR 0042).
- **1.1(c)** Per active link, the mean over its scored months of
  ``|log(1+S) − log(1+R)|``.
- **1.1(d)** Per active link, the sign of ``ΔS(t)`` against ``ΔR(t)`` in three
  classes (up, down, flat: ``|Δ|`` under 5% of the link's real mean over its
  scored months); sign accuracy over link-months; the Pearson correlation of
  ``ΔS`` and ``ΔR`` per link with its number of months. A link whose flat band
  is smaller than the series' smallest size step carries that note.
- **Input-dominated links** (owner choice RF4), flagged in (c) and (d), never
  removed: a link-month is flagged when the access table leaves the exporter
  no other open destination for the series, or when the link's real flow over
  July 2023 – June 2024 was at least half of the exporter's sell amount over
  the same months.

Every value is computed per run; a condition is the mean over its runs with
the range (plan 1.0), with per-run values kept.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from holdout_scoring.inputs import (
    COUNTRIES,
    InputError,
    Link,
    ReferenceTable,
    ScoringRules,
    SimulatedRun,
    SimulationTable,
)
from holdout_scoring.measure_inputs import (
    AccessTable,
    MeasureInputs,
    SellAmounts,
    simulated_value,
)
from holdout_scoring.months import TEST_MONTHS, add_months, months_between
from holdout_scoring.report import over_runs
from holdout_scoring.shares import COMBINED_REASON

ROUND_TRIP_RULE = (
    "no opposite-direction trade on the same pair, series and round after a settled one "
    "(ADR 0040): a link cannot look active through round trips; re-exports stay legal"
)
W_LINK_NOTE = "W links (W→CN, US→W, W→US crude) are decided by the countries' market orders (ADR 0042)"
RE_EXPORT_LABEL = (
    "upper bound min(bought, sold) per country, series and month, the engine's measure "
    "(ADR 0040 implementation); it also counts a country selling its own stock"
)
FLAT_SHARE = 0.05
FLAG_WINDOW = tuple(months_between("2023-07", "2024-06"))
"""RF4: the flow criterion's months, all before the test window."""
FLAG_SHARE = 0.5
INPUT_DOMINATED_NOTE = (
    "input-dominated (RF4): the exporter's total is an input under Option A, so this "
    "link-month's level and change are largely the input; flagged, not removed"
)

ACTIVE = "active"
INACTIVE = "inactive"
UP, DOWN, FLAT = "up", "down", "flat"


def _link_name(link: Link) -> str:
    exporter, importer, commodity = link
    return f"{exporter}→{importer} {commodity}"


@dataclass(frozen=True)
class LinkMonths:
    link: Link
    months: tuple[str, ...]
    dropped: Mapping[str, str]


def link_months(
    reference: ReferenceTable,
    rules: ScoringRules,
    link: Link,
    months: Sequence[str] = TEST_MONTHS,
    exclusions: bool = True,
) -> LinkMonths:
    """The link's scored months (primary with ``exclusions``, secondary without)."""
    kept: list[str] = []
    dropped: dict[str, str] = {}
    commodity = link[2]
    for month in months:
        if rules.series_unavailable(commodity, month):
            dropped[month] = "series unavailable (stage-3 rule)"
        elif exclusions and rules.link_excluded(link, month):
            dropped[month] = "excluded link-month"
        elif (link, month) in reference.combined:
            dropped[month] = COMBINED_REASON
        elif reference.value(link, month) is None:
            raise InputError(
                f"reference lacks {_link_name(link)} {month}; a missing value must be declared "
                "unavailable by the stage-3 rules, not dropped silently"
            )
        else:
            kept.append(month)
    return LinkMonths(link, tuple(kept), dropped)


def _real(reference: ReferenceTable, link: Link, month: str) -> float:
    value = reference.value(link, month)
    if value is None:
        raise InputError(f"reference lacks {_link_name(link)} {month}")
    return value


def real_direction(reference: ReferenceTable, scored: LinkMonths) -> str | None:
    """``active`` if ``R > 0`` in at least half the scored months; None with no month."""
    if not scored.months:
        return None
    positive = sum(1 for m in scored.months if _real(reference, scored.link, m) > 0)
    return ACTIVE if 2 * positive >= len(scored.months) else INACTIVE


def simulated_direction(run: SimulatedRun, scored: LinkMonths) -> str | None:
    if not scored.months:
        return None
    positive = sum(1 for m in scored.months if simulated_value(run, scored.link, m) > 0)
    return ACTIVE if 2 * positive >= len(scored.months) else INACTIVE


# --------------------------------------------------------------------------- 1.1(a)


def direction_run(
    reference: ReferenceTable, run: SimulatedRun, scored: Sequence[LinkMonths]
) -> dict[str, object]:
    """One run's 2×2 tables per commodity, direction accuracy and disagreeing links."""
    tables: dict[str, dict[str, int]] = {}
    disagree: list[str] = []
    unavailable: list[str] = []
    agree = total = 0
    for item in scored:
        real = real_direction(reference, item)
        sim = simulated_direction(run, item)
        if real is None or sim is None:
            unavailable.append(_link_name(item.link))
            continue
        table = tables.setdefault(item.link[2], {
            "real active, sim active": 0, "real active, sim inactive": 0,
            "real inactive, sim active": 0, "real inactive, sim inactive": 0,
        })
        table[f"real {real}, sim {sim}"] += 1
        total += 1
        if real == sim:
            agree += 1
        else:
            disagree.append(f"{_link_name(item.link)}: real {real}, simulated {sim}")
    per_commodity = {
        k: (t["real active, sim active"] + t["real inactive, sim inactive"]) / sum(t.values())
        for k, t in tables.items()
    }
    return {
        "tables": tables,
        "accuracy_by_commodity": per_commodity,
        "accuracy": agree / total if total else None,
        "links": total,
        "disagreeing": disagree,
        "unavailable_links": unavailable,
    }


def re_exports(run: SimulatedRun, months: Sequence[str] = TEST_MONTHS) -> list[dict[str, object]]:
    """Re-exported volume per country, series and month: ``min(bought, sold)``, an upper bound.

    ``bought`` sums every simulated flow into the country (bilateral and
    ``W→c``), ``sold`` every flow out of it (bilateral and ``c→W``). Only
    positive values are listed.
    """
    bought: dict[tuple[str, str, str], float] = {}
    sold: dict[tuple[str, str, str], float] = {}
    inside = set(months)
    for (exporter, importer, commodity), series in run.series.items():
        for month, value in series.items():
            if month not in inside:
                continue
            if importer in COUNTRIES:
                key = (importer, commodity, month)
                bought[key] = bought.get(key, 0.0) + value
            if exporter in COUNTRIES:
                key = (exporter, commodity, month)
                sold[key] = sold.get(key, 0.0) + value
    out: list[dict[str, object]] = []
    for key in sorted(set(bought) & set(sold)):
        volume = min(bought[key], sold[key])
        if volume > 0:
            out.append({"country": key[0], "commodity": key[1], "month": key[2],
                        "volume": volume})
    return out


# --------------------------------------------------------------------------- flags


def flag_link_months(
    reference: ReferenceTable,
    link: Link,
    months: Sequence[str],
    access: AccessTable | None,
    sell: SellAmounts | None,
) -> dict[str, list[str]] | str:
    """RF4's input-dominated flag: month -> reasons; a string when it cannot be computed.

    Only links whose exporter is one of the four countries can be flagged: ``W``
    and the merged ``OTHER`` link have no single exporter with a sell amount
    (README reading 19).
    """
    exporter, _, commodity = link
    if exporter not in COUNTRIES:
        return {}
    if access is None or sell is None:
        return "not computed: needs the access table and the sell amounts (RF4)"
    flow_total = 0.0
    sell_total = 0.0
    for month in FLAG_WINDOW:
        flow = reference.value(link, month)
        amount = sell.value(exporter, commodity, month)
        if flow is None or amount is None:
            return (f"not computed: no {'real flow' if flow is None else 'sell amount'} for "
                    f"{_link_name(link)} {month} (RF4's July 2023 – June 2024 window)")
        flow_total += flow
        sell_total += amount
    by_flow = sell_total > 0 and flow_total >= FLAG_SHARE * sell_total
    out: dict[str, list[str]] = {}
    for month in months:
        reasons: list[str] = []
        if not access.other_open_destination(link, month):
            reasons.append("no other open destination for the series in the access table")
        if by_flow:
            reasons.append("real flow July 2023 – June 2024 at least half of the sell amount")
        if reasons:
            out[month] = reasons
    return out


# --------------------------------------------------------------------------- 1.1(c), (d)


def _sign(delta: float, band: float) -> str:
    if abs(delta) < band:
        return FLAT
    return UP if delta > 0 else DOWN


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    n = len(xs)
    if n < 2:
        return None
    mx, my = math.fsum(xs) / n, math.fsum(ys) / n
    sxy = math.fsum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    sxx = math.fsum((x - mx) ** 2 for x in xs)
    syy = math.fsum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    return sxy / math.sqrt(sxx * syy)


def _previous_usable(
    reference: ReferenceTable, rules: ScoringRules, link: Link, month: str, exclusions: bool
) -> bool:
    """``t − 1`` gives a usable ``ΔR(t)``: a value, not combined, not ruled out (reading 21)."""
    previous = add_months(month, -1)
    if rules.series_unavailable(link[2], previous) or (link, previous) in reference.combined:
        return False
    if exclusions and rules.link_excluded(link, previous):
        return False
    return reference.value(link, previous) is not None


@dataclass(frozen=True)
class LinkPlan:
    """What (c) and (d) need about one active link, computed once for every run."""

    scored: LinkMonths
    change_months: tuple[str, ...]
    real_mean: float
    flags: Mapping[str, list[str]] | str


def level_and_change_run(
    reference: ReferenceTable, run: SimulatedRun, plans: Sequence[LinkPlan],
) -> dict[str, object]:
    level: dict[str, float] = {}
    change: dict[str, dict[str, object]] = {}
    hits = months_counted = 0
    for plan in plans:
        link = plan.scored.link
        name = _link_name(link)
        level[name] = math.fsum(
            abs(math.log1p(simulated_value(run, link, m)) - math.log1p(_real(reference, link, m)))
            for m in plan.scored.months
        ) / len(plan.scored.months)
        band = FLAT_SHARE * plan.real_mean
        ds: list[float] = []
        dr: list[float] = []
        link_hits = 0
        for month in plan.change_months:
            previous = add_months(month, -1)
            d_sim = simulated_value(run, link, month) - simulated_value(run, link, previous)
            d_real = _real(reference, link, month) - _real(reference, link, previous)
            ds.append(d_sim)
            dr.append(d_real)
            link_hits += _sign(d_sim, band) == _sign(d_real, band)
        hits += link_hits
        months_counted += len(plan.change_months)
        change[name] = {
            "months": len(plan.change_months),
            "sign_accuracy": link_hits / len(plan.change_months) if plan.change_months else None,
            "pearson": _pearson(ds, dr),
        }
    return {
        "level": level,
        "level_mean": math.fsum(level.values()) / len(level) if level else None,
        "change": change,
        "sign_accuracy": hits / months_counted if months_counted else None,
        "link_months": months_counted,
    }


# --------------------------------------------------------------------------- report


def _summaries(per_run: Mapping[int, Mapping[str, object]], key: str) -> dict[str, object]:
    values: dict[int, float | None] = {}
    for run, result in per_run.items():
        value = result[key]
        values[run] = None if value is None else float(str(value))
    return over_runs(values, "no scored link-month")


def link_report(
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
    links: Sequence[Link],
    measure_inputs: MeasureInputs,
    access: AccessTable | None = None,
    sell: SellAmounts | None = None,
    months: Sequence[str] = TEST_MONTHS,
) -> dict[str, object]:
    """1.1(a), (c) and (d) for every condition and mode, primary and secondary results."""
    out: dict[str, object] = {
        "round_trip_rule": ROUND_TRIP_RULE,
        "w_links": W_LINK_NOTE,
        "resolution": {k: v for k, v in sorted(measure_inputs.smallest_step.items())},
        "resolution_note": "simulated flows are sums of size steps (ADR 0041); "
                           "the smallest step of each series is the simulation's resolution",
    }
    for label, exclusions in (("primary", True), ("all_link_months", False)):
        scored = [link_months(reference, rules, lk, months, exclusions) for lk in links]
        plans: list[LinkPlan] = []
        real: dict[str, object] = {}
        notes: dict[str, str] = {}
        flags: dict[str, object] = {}
        for item in scored:
            direction = real_direction(reference, item)
            real[_link_name(item.link)] = direction
            if direction != ACTIVE:
                continue
            mean = math.fsum(_real(reference, item.link, m) for m in item.months) / len(item.months)
            change_months = tuple(
                m for m in item.months
                if _previous_usable(reference, rules, item.link, m, exclusions)
            )
            flag = flag_link_months(reference, item.link, item.months, access, sell)
            plans.append(LinkPlan(item, change_months, mean, flag))
            step = measure_inputs.smallest_step[item.link[2]]
            if FLAT_SHARE * mean < step:
                notes[_link_name(item.link)] = (
                    f"flat band {FLAT_SHARE * mean:g} is smaller than the smallest size step "
                    f"{step:g}: a non-zero simulated change smaller than one step cannot occur"
                )
            if flag:
                flags[_link_name(item.link)] = flag
        conditions: dict[str, object] = {}
        for condition, mode in sorted({(c, m) for c, m, _ in simulation.runs}):
            per_run_a: dict[int, dict[str, object]] = {}
            per_run_cd: dict[int, dict[str, object]] = {}
            exports: dict[int, list[dict[str, object]]] = {}
            for (c, m, number), run in sorted(simulation.runs.items()):
                if (c, m) != (condition, mode):
                    continue
                per_run_a[number] = direction_run(reference, run, scored)
                per_run_cd[number] = level_and_change_run(reference, run, plans)
                exports[number] = re_exports(run, months)
            conditions[f"{condition}/{mode}"] = {
                "direction": {"per_run": per_run_a,
                              "accuracy": _summaries(per_run_a, "accuracy")},
                "re_exports": {"label": RE_EXPORT_LABEL,
                               "per_run": {str(r): v for r, v in exports.items()}},
                "level": {"per_run": {r: v["level"] for r, v in per_run_cd.items()},
                          "mean_over_links": _summaries(per_run_cd, "level_mean")},
                "change": {"per_run": {r: v["change"] for r, v in per_run_cd.items()},
                           "sign_accuracy": _summaries(per_run_cd, "sign_accuracy")},
            }
        out[label] = {
            "real_direction": real,
            "scored_months": {_link_name(i.link): len(i.months) for i in scored},
            "resolution_notes_1_1d": notes,
            "input_dominated": {"note": INPUT_DOMINATED_NOTE, "links": flags},
            "conditions": conditions,
        }
    return out

