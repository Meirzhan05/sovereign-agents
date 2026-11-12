"""ME2's estimate-based crude shares: a labeled secondary result (ADR 0039, decision b).

Only in ADR 0039's **estimate case** (a listed tanker-tracking series covers
IR→CN crude monthly from July 2023 to August 2026). Under the **fallback** the
separate links are not scored, so this result is unavailable.

**Never in C1 or C2.** The confirmatory pool and the comparator always use the
official three-source split (Russia, the US, ``OTHER``; ADR 0039 item 1). This
module builds its own reference variants and cell sets and returns a separate
result; nothing here is read by :mod:`holdout_scoring.confirmatory`.

What it computes, for China's crude on the four sources RU, US, IR, W:

- **IR→CN crude** is the estimate (the reference's ``IR→CN crude`` rows), and
  **W→CN crude** is China's customs total minus RU→CN, US→CN and the estimate
  (decision b step 3), that is ``OTHER − IR``. Given ``W→CN crude`` rows must
  agree with that; they are otherwise derived.
- **Two values** (decision b step 4). UANI is the only listed series (ADR 0039,
  owner fact of November 5, 2026), so the second value scales the series so
  that its 2025 total matches the EIA SHIP Act figure. ``W`` is derived again
  from the scaled estimate. The target is given in reference units summed over
  the twelve months of 2025 (the caller converts the published figure; this
  package fixes no unit).
- For each value: each condition and mode's pooled crude share error (ME2's
  ratio over the remaining crude months), per run with the mean and range over
  runs; and re-anchored C1 and C2 on crude only, with SS3's bootstrap at 95%,
  labeled secondary and never a claim.
- **The range:** each quantity's two values as ``[low, high]``. The
  **reference range** is the pooled share error between the two reference
  variants themselves. A condition whose mean error is below it under at least
  one value is labeled "not distinguishable from reality" (decision b step 4;
  README reading 14).

A scaled estimate larger than China's other-origins crude in some month would
make ``W`` negative; that value is then not computed, with the months listed.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from holdout_scoring.confirmatory import (
    COUNTRY,
    EMPTY_IMPORT,
    NEUTRAL,
    RE_ANCHORED,
    _secondary,
    c1_sides,
    c2_sides,
)
from holdout_scoring.inputs import (
    ESTIMATE,
    IMPORTER,
    OTHER,
    WORLD,
    Comparator,
    InputError,
    Link,
    ReferenceTable,
    ScoringRules,
    Series,
    SimulationTable,
)
from holdout_scoring.jan_feb import run_summary
from holdout_scoring.months import TEST_MONTHS, months_between
from holdout_scoring.shares import (
    FOUR,
    Cell,
    pooled,
    real_flows,
    remaining_cells,
    run_cell_errors_or_nan,
    share_error,
)

ESTIMATE_LABEL = (
    "estimate-based (decision b): four-source crude shares, secondary, never in C1 or C2 "
    "(ME2, ADR 0039)"
)
FALLBACK_REASON = (
    "not computed: ADR 0039 fallback case: IR→CN and W→CN crude are not scored separately, "
    "so there are no four-source crude shares (ADR 0039 item 5)"
)
NOT_DISTINGUISHABLE = "not distinguishable from reality (decision b step 4)"
AS_IS = "as_is"
SCALED = "scaled_to_ship_act"
SHIP_ACT_MONTHS = tuple(months_between("2025-01", "2025-12"))

IR_LINK: Link = ("IR", IMPORTER, "crude")
W_LINK: Link = (WORLD, IMPORTER, "crude")
OTHER_LINK: Link = (OTHER, IMPORTER, "crude")


def ship_act_factor(reference: ReferenceTable, ship_act_2025_total: float) -> float:
    """The factor that makes the estimate's 2025 total equal the SHIP Act figure."""
    if not math.isfinite(ship_act_2025_total) or ship_act_2025_total <= 0:
        raise InputError("the SHIP Act 2025 total must be finite and positive")
    iran = reference.series.get(IR_LINK, {})
    missing = [m for m in SHIP_ACT_MONTHS if m not in iran]
    if missing:
        raise InputError(f"the IR→CN crude estimate lacks 2025 months {missing}")
    total = math.fsum(iran[m] for m in SHIP_ACT_MONTHS)
    if total <= 0:
        raise InputError("the IR→CN crude estimate sums to zero over 2025; it cannot be scaled")
    return ship_act_2025_total / total


def estimate_reference(
    reference: ReferenceTable, factor: float = 1.0, tolerance: float = 1e-9
) -> ReferenceTable | str:
    """The reference with IR→CN crude = ``factor`` × the estimate and W→CN crude = OTHER − IR.

    Returns the reason instead when the estimate exceeds China's other-origins
    crude in some month (``W`` would be negative).
    """
    iran = reference.series.get(IR_LINK, {})
    other = reference.series.get(OTHER_LINK, {})
    if not iran:
        raise InputError("the estimate case needs IR→CN crude rows (the tanker-tracking estimate)")
    if not other:
        raise InputError("the estimate case needs OTHER→CN crude (or TOTAL→CN crude rows)")
    given_w = reference.series.get(W_LINK, {})
    new_ir: Series = {}
    new_w: Series = {}
    short: list[str] = []
    for month in sorted(iran):
        estimate = factor * iran[month]
        new_ir[month] = estimate
        if month not in other:
            continue
        remainder = other[month] - estimate
        if remainder < -tolerance * max(1.0, other[month]):
            short.append(month)
            continue
        remainder = max(0.0, remainder)
        if factor == 1.0 and month in given_w and abs(given_w[month] - remainder) > max(
            tolerance, 1e-9 * other[month]
        ):
            raise InputError(
                f"W→CN crude {month} disagrees with TOTAL − RU − US − the IR estimate "
                "(decision b step 3)"
            )
        new_w[month] = remainder
    if short:
        which = "the estimate" if factor == 1.0 else "the scaled estimate"
        return (
            f"not computed: {which} exceeds China's other-origins crude in {', '.join(short)}, "
            "so W→CN crude would be negative (decision b step 3)"
        )
    series = dict(reference.series)
    series[IR_LINK] = new_ir
    series[W_LINK] = new_w
    combined = {(lk, m) for lk, m in reference.combined if lk != W_LINK}
    combined |= {
        (W_LINK, m) for m in new_w
        if (OTHER_LINK, m) in reference.combined or (IR_LINK, m) in reference.combined
    }
    return ReferenceTable(series=series, source_sha256=reference.source_sha256,
                          combined=frozenset(combined))


def _variant(
    reference: ReferenceTable, simulation: SimulationTable, rules: ScoringRules,
    comparator: Comparator, name: str, seed: int, replicates: int,
) -> tuple[dict[str, Any], dict[str, float | None], dict[str, float | None],
           dict[str, set[Cell]]]:
    cell_set = remaining_cells(reference, rules, TEST_MONTHS, ("crude",), FOUR)
    dropped = {f"{k} {m}": v for (k, m), v in sorted(cell_set.dropped.items())}
    base: dict[str, Any] = {
        "cells": len(cell_set.cells),
        "months": list(cell_set.months_with_value()),
        "cells_dropped": dropped,
    }
    if not cell_set.cells:
        return base | {"status": "not computed: no remaining crude month"}, {}, {}, {}
    # A17 (owner, stage 2, November 10, 2026). Each condition's value is pooled over the
    # months none of that condition's own runs left empty, so all its runs share one cell
    # set; the comparisons below drop months through their own sides, and the range's
    # reference gap is taken on each condition's months.
    by_condition: dict[str, dict[int, list[float]]] = {}
    for key in sorted(simulation.runs):
        by_condition.setdefault(f"{key[0]}/{key[1]}", {})[key[2]] = run_cell_errors_or_nan(
            reference, simulation.runs[key], cell_set)
    per_condition: dict[str, dict[int, float | None]] = {}
    dropped_cells: dict[str, set[Cell]] = {}
    empty_report: dict[str, dict[str, str]] = {}
    for condition, runs in by_condition.items():
        empty: dict[int, list[str]] = {}
        for run, errors in runs.items():
            for j, e in enumerate(errors):
                if math.isnan(e):
                    empty.setdefault(j, []).append(f"{condition}, run {run}")
        dropped_cells[condition] = {cell_set.cells[j] for j in empty}
        if empty:
            empty_report[condition] = {
                f"{cell_set.cells[j][0]} {cell_set.cells[j][1]}": EMPTY_IMPORT + "; ".join(r)
                for j, r in sorted(empty.items())
            }
        per_condition[condition] = {}
        for run, errors in runs.items():
            kept = [e for j, e in enumerate(errors) if j not in empty]
            per_condition[condition][run] = pooled(kept) if kept else None
    base["dropped_for_empty_import"] = empty_report
    summaries = {k: run_summary(v) for k, v in sorted(per_condition.items())}
    comparisons = [
        _secondary(sides, f"estimate-based crude, four sources ({name})", RE_ANCHORED,
                   sides.cells, TEST_MONTHS, seed, replicates, False, ESTIMATE_LABEL)
        for sides in (c1_sides(reference, simulation, comparator, cell_set),
                      c2_sides(reference, simulation, cell_set, RE_ANCHORED))
    ]
    means: dict[str, float | None] = {
        k: None if any(v is None for v in runs.values())
        else math.fsum(v for v in runs.values() if v is not None) / len(runs)
        for k, runs in per_condition.items()
    }
    differences = {c.comparison: (None if c.result is None else c.result.difference)
                   for c in comparisons}
    return (
        base | {"status": "computed", "conditions": summaries,
                "comparisons": [c.to_dict() for c in comparisons]},
        means,
        differences,
        dropped_cells,
    )


def _range(values: list[float | None]) -> list[float] | None:
    if any(v is None for v in values):
        return None
    present = [v for v in values if v is not None]
    return [min(present), max(present)]


def estimate_based_crude(
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
    comparator: Comparator,
    *,
    ship_act_2025_total: float | None,
    seed: int,
    replicates: int,
) -> dict[str, Any]:
    """ME2's estimate-based crude secondary, or the reason it is unavailable."""
    if rules.adr0039_case != ESTIMATE:
        return {"available": False, "reason": FALLBACK_REASON, "label": ESTIMATE_LABEL}
    if ship_act_2025_total is None:
        raise InputError(
            "the estimate case needs the EIA SHIP Act 2025 total in reference units "
            "(decision b step 4: the second value)"
        )
    factor = ship_act_factor(reference, ship_act_2025_total)
    simulation.check_runs((COUNTRY, NEUTRAL), RE_ANCHORED)
    variants: Mapping[str, ReferenceTable | str] = {
        AS_IS: estimate_reference(reference, 1.0),
        SCALED: estimate_reference(reference, factor),
    }
    results: dict[str, Any] = {}
    means: dict[str, dict[str, float | None]] = {}
    differences: dict[str, dict[str, float | None]] = {}
    empties: dict[str, dict[str, set[Cell]]] = {}
    for name, table in variants.items():
        if isinstance(table, str):
            results[name] = {"status": table}
            continue
        results[name], means[name], differences[name], empties[name] = _variant(
            table, simulation, rules, comparator, name, seed, replicates)
    report: dict[str, Any] = {
        "available": True,
        "label": ESTIMATE_LABEL,
        "ship_act_2025_total": ship_act_2025_total,
        "scale_factor": factor,
        "values": results,
    }
    as_is, scaled = variants[AS_IS], variants[SCALED]
    computed = all(results[n].get("status") == "computed" for n in (AS_IS, SCALED))
    if not computed or isinstance(as_is, str) or isinstance(scaled, str):
        report["range"] = "not computed: one of the two values is not computed"
        return report
    common = sorted(
        set(remaining_cells(as_is, rules, TEST_MONTHS, ("crude",), FOUR).cells)
        & set(remaining_cells(scaled, rules, TEST_MONTHS, ("crude",), FOUR).cells)
    )
    gaps = {cell: share_error(real_flows(scaled, cell, FOUR), real_flows(as_is, cell, FOUR))
            for cell in common}
    reference_range = pooled(list(gaps.values()))
    conditions: dict[str, Any] = {}
    for key in sorted(means[AS_IS]):
        pair = [means[AS_IS].get(key), means[SCALED].get(key)]
        span = _range(pair)
        # The reference gap on the months this condition's values use (A17).
        dropped = empties[AS_IS].get(key, set()) | empties[SCALED].get(key, set())
        own = [gap for cell, gap in gaps.items() if cell not in dropped]
        own_range = pooled(own) if own else None
        labels = []
        if span is not None and own_range is not None and span[0] < own_range:
            labels.append(NOT_DISTINGUISHABLE)
        conditions[key] = {"range": span, "reference_range_pp": own_range, "labels": labels}
    report["range"] = {
        "reference_range_pp": reference_range,
        "conditions": conditions,
        "comparisons": {
            name: _range([differences[AS_IS].get(name), differences[SCALED].get(name)])
            for name in sorted(differences[AS_IS])
        },
    }
    return report
