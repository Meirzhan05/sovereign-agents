"""1.1(g) sanction behavior: compliance change and rerouting (plan 1.1g, 2.7, re-freeze 1).

``sanctions.csv`` restates plan 2.7: one row per scored link of a sanction or
restriction event with a 1.1(g) effective date, with what the engine does:

``row_id, events (;-separated), exporter, importer, commodity, effective_date
(YYYY-MM-DD), engine`` with ``engine`` one of ``text only``, ``engine-priced``
(T1, T3, T4: kept, labeled), ``excluded`` (an engine-enforced ban on the
restricted link, H2: listed, not computed) or ``engine-closed`` (a text-only
measure whose link the engine closes in most of its compliance window, T7 and S8:
listed, not computed; owner, stage 2, November 10, 2026, M2). Computed rows on the
same link whose effective dates fall in the same month give one compliance change
(R7's, R9's and R10's LNG rows; R5's, R6's and R7's crude rows in October 2025);
they are merged and their events listed together. Rows that are not computed
(``excluded``, ``engine-closed``) are never merged: each is listed with its own
reason, so H2 and S8, both on IR→CN crude in April 2026, stay two rows.

- **Compliance change**: the mean adjusted flow on the restricted link over the
  three months from the effective month, minus its mean over the three months
  before, divided by ``σ_L``, for ``R`` and, per run, ``S``.
- **Rerouting**: the share of the restricted importer's lost volume replaced
  from ``W`` or another of the four countries within three months: the sum of
  the other sources' changes in mean adjusted flow over the same windows,
  divided by the restricted link's fall. With no fall there is no lost volume
  and no share. ``W`` can now replace volume through market purchases (ADR
  0042).

``σ_L`` is the mean real flow over the 24 months before the three months before
the effective month, and TM2's January–February rule applies to every window
(README reading 25). The seasonal term is 1.0's, as in 1.1(e).
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from holdout_scoring.inputs import (
    COUNTRIES,
    ESTIMATE,
    NODES,
    OTHER,
    InputError,
    Link,
    ReferenceTable,
    ScoringRules,
    SimulatedRun,
    SimulationTable,
    _commodity,
)
from holdout_scoring.jan_feb import TM2Window, combined_years, tm2_window, window_mean
from holdout_scoring.measure_inputs import simulated_value
from holdout_scoring.months import TEST_END, add_months, month_index, months_between
from holdout_scoring.report import over_runs
from holdout_scoring.responses import adjusted, seasonal_terms
from holdout_scoring.shares import FOUR, THREE, sources

ENGINE = ("text only", "engine-priced", "excluded", "engine-closed")
NOT_COMPUTED_ENGINES = ("excluded", "engine-closed")
WINDOW = 3
SCALE_MONTHS = 24
ENGINE_PRICED_LABEL = (
    "engine-priced: the engine charges the duty; whether to trade stays a choice (1.1g)"
)
EXCLUDED_REASON = "excluded: an engine-enforced ban on the restricted link (ADR 0042; plan 1.1g)"
ENGINE_CLOSED_REASON = (
    "excluded: link engine-closed in the compliance window (stage 2, November 10, 2026; plan 1.1g)"
)
NOT_COMPUTED = dict(zip(NOT_COMPUTED_ENGINES, (EXCLUDED_REASON, ENGINE_CLOSED_REASON),
                        strict=True))


@dataclass(frozen=True)
class SanctionRow:
    row_id: str
    events: tuple[str, ...]
    link: Link
    effective_month: str
    engine: str


def sanctions_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[SanctionRow]:
    merged: dict[tuple[Link, str], SanctionRow] = {}
    # Output follows the input: a merged row sits where its first row was.
    order: list[tuple[Link, str] | SanctionRow] = []
    ids: set[str] = set()
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        rid = row["row_id"].strip()
        if not rid or rid in ids:
            raise InputError(f"{where}: row_id must be unique and not blank")
        ids.add(rid)
        exporter, importer = row["exporter"].strip(), row["importer"].strip()
        if exporter not in (*NODES, OTHER) or importer not in NODES or exporter == importer:
            raise InputError(f"{where}: unknown link {exporter}→{importer}")
        commodity = _commodity(row["commodity"], where)
        date = row["effective_date"].strip()
        try:
            year, mon, day = (int(x) for x in date.split("-"))
            if not (1 <= mon <= 12 and 1 <= day <= 31):
                raise ValueError(date)
        except ValueError as exc:
            raise InputError(f"{where}: effective_date must be YYYY-MM-DD, not {date!r}") from exc
        engine = row["engine"].strip()
        if engine not in ENGINE:
            raise InputError(f"{where}: engine must be one of {ENGINE}")
        events = tuple(e.strip() for e in row["events"].split(";") if e.strip())
        if not events:
            raise InputError(f"{where}: a row needs at least one event")
        link = (exporter, importer, commodity)
        key = (link, f"{year:04d}-{mon:02d}")
        if engine in NOT_COMPUTED_ENGINES:
            order.append(SanctionRow(rid, events, link, key[1], engine))
            continue
        if key in merged:
            old = merged[key]
            if old.engine != engine:
                raise InputError(f"{where}: merged with {old.row_id} but engine differs")
            merged[key] = SanctionRow(f"{old.row_id}+{rid}", old.events + events, link, key[1],
                                      engine)
        else:
            merged[key] = SanctionRow(rid, events, link, key[1], engine)
            order.append(key)
    return [entry if isinstance(entry, SanctionRow) else merged[entry] for entry in order]


def load_sanctions(path: Path) -> list[SanctionRow]:
    with path.open(newline="", encoding="utf-8") as handle:
        return sanctions_from_rows(csv.DictReader(handle), source=path.name)


def other_sources(link: Link, adr0039_case: str) -> tuple[str, ...]:
    """The restricted importer's other sources in the series: ``W`` and the other countries.

    For China's crude the split follows the ADR 0039 case: three sources (RU, US,
    ``OTHER``) in the fallback, four in the estimate case. Elsewhere every other
    node that can export to the importer.
    """
    exporter, importer, commodity = link
    if importer == "CN":
        split = FOUR if commodity == "crude" and adr0039_case == ESTIMATE else THREE
        return tuple(s for s in sources(commodity, split) if s != exporter)
    return tuple(s for s in (*COUNTRIES, "W") if s not in (exporter, importer))


@dataclass(frozen=True)
class Windows:
    before: TM2Window
    after: TM2Window
    scale: TM2Window


def windows(reference: ReferenceTable, row: SanctionRow) -> Windows | str:
    first = row.effective_month
    last = add_months(first, WINDOW - 1)
    if month_index(last) > month_index(TEST_END):
        return "not computed: the three months from the effective date run past August 2026"
    years = combined_years(reference, row.link)
    before_start = add_months(first, -WINDOW)
    scale_end = add_months(before_start, -1)
    out = Windows(
        before=tm2_window(months_between(before_start, add_months(first, -1)), years),
        after=tm2_window(months_between(first, last), years),
        scale=tm2_window(months_between(add_months(scale_end, -(SCALE_MONTHS - 1)), scale_end),
                         years),
    )
    if not out.before.month_count or not out.after.month_count:
        return "not computed: a window has no month left after TM2's drop"
    return out


def _months(w: TM2Window) -> list[str]:
    return [*w.months, *(f"{y}-{m}" for y in w.pairs for m in ("01", "02"))]


def _change(values: Mapping[str, float], w: Windows) -> float:
    return window_mean(values, w.after) - window_mean(values, w.before)


def _real(reference: ReferenceTable, link: Link, months: Iterable[str]) -> dict[str, float] | str:
    out: dict[str, float] = {}
    for month in months:
        value = reference.value(link, month)
        if value is None:
            return f"not computed: reference lacks {link[0]}→{link[1]} {link[2]} {month}"
        out[month] = value
    return out


def _rerouting(changes: Mapping[str, float], restricted: float) -> float | None:
    lost = -restricted
    if lost <= 0:
        return None
    return math.fsum(changes.values()) / lost


@dataclass(frozen=True)
class RowPlan:
    row: SanctionRow
    w: Windows
    scale: float
    terms: Mapping[Link, Mapping[int, float]]
    others: tuple[str, ...]


def _sim_side(plan: RowPlan, run: SimulatedRun) -> tuple[float | None, float | None]:
    months = [*_months(plan.w.before), *_months(plan.w.after)]
    link = plan.row.link
    raw = {m: simulated_value(run, link, m) for m in months}
    change = _change(adjusted(raw, plan.terms[link]), plan.w)
    others: dict[str, float] = {}
    for s in plan.others:
        other: Link = (s, link[1], link[2])
        values = {m: simulated_value(run, other, m) for m in months}
        others[s] = _change(adjusted(values, plan.terms[other]), plan.w)
    compliance = change / plan.scale if plan.scale > 0 else None
    return compliance, _rerouting(others, change)


def sanction_report(
    rows: Sequence[SanctionRow],
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
) -> dict[str, object]:
    out_rows: dict[str, object] = {}
    plans: dict[str, RowPlan] = {}
    for row in rows:
        base: dict[str, object] = {
            "events": list(row.events), "link": f"{row.link[0]}→{row.link[1]} {row.link[2]}",
            "effective_month": row.effective_month, "engine": row.engine,
        }
        if row.engine in NOT_COMPUTED:
            out_rows[row.row_id] = base | {"status": NOT_COMPUTED[row.engine]}
            continue
        w = windows(reference, row)
        if isinstance(w, str):
            out_rows[row.row_id] = base | {"status": w}
            continue
        others = other_sources(row.link, rules.adr0039_case)
        months = [*_months(w.before), *_months(w.after)]
        restricted = _real(reference, row.link, [*months, *_months(w.scale)])
        if isinstance(restricted, str):
            out_rows[row.row_id] = base | {"status": restricted}
            continue
        try:
            terms: dict[Link, Mapping[int, float]] = {
                row.link: seasonal_terms(reference, row.link)}
            other_real: dict[str, float] = {}
            for s in others:
                other: Link = (s, row.link[1], row.link[2])
                values = _real(reference, other, months)
                if isinstance(values, str):
                    raise InputError(values)
                terms[other] = seasonal_terms(reference, other)
                other_real[s] = _change(adjusted(values, terms[other]), w)
        except InputError as exc:
            out_rows[row.row_id] = base | {"status": f"not computed: {exc}"}
            continue
        scale = window_mean(restricted, w.scale)
        change = _change(adjusted(restricted, terms[row.link]), w)
        plans[row.row_id] = RowPlan(row, w, scale, terms, others)
        entry: dict[str, object] = base | {
            "status": "computed",
            "sigma_L": scale,
            "compliance_R": change / scale if scale > 0 else None,
            "difference_R": change if scale == 0 else None,
            "rerouting_R": _rerouting(other_real, change),
            "rerouting_sources": list(others),
            "windows": {"before": w.before.to_dict(), "after": w.after.to_dict(),
                        "scale": w.scale.to_dict()},
        }
        if row.engine == "engine-priced":
            entry["label"] = ENGINE_PRICED_LABEL
        out_rows[row.row_id] = entry
    conditions: dict[str, object] = {}
    for condition, mode in sorted({(c, m) for c, m, _ in simulation.runs}):
        runs = {n: r for (c, m, n), r in sorted(simulation.runs.items())
                if (c, m) == (condition, mode)}
        by_row: dict[str, object] = {}
        for rid, plan in plans.items():
            sides = {n: _sim_side(plan, run) for n, run in runs.items()}
            by_row[rid] = {
                "compliance_S": over_runs({n: v[0] for n, v in sides.items()}, "σ_L is zero"),
                "rerouting_S": over_runs({n: v[1] for n, v in sides.items()},
                                         "no lost volume on the restricted link"),
            }
        conditions[f"{condition}/{mode}"] = by_row
    return {"rows": out_rows, "conditions": conditions}
