"""Commodity slots (ADR 0040) and 1.3(c)'s commodity-slot gap (plan 1.3c, re-freeze 1).

Two scoring extracts of the engine's trace (the exporter is not built):

``slots.csv``: ``condition, mode, run, slot_id, month, round, country, series,
skipped, observation_hash, chosen``. ``series`` is a commodity or ``domestic``;
``skipped`` is blank or the engine's reason (``no_legal_trade``,
``no_affordable_investment``); ``chosen`` is a menu cell id or ``HOLD`` (a
skipped slot records ``HOLD``); ``observation_hash`` is the sha256 of the
slot's observation, for 1.4(b).

``menus.csv``: ``condition, mode, run, slot_id, cell, partner, direction,
size_step, price_point, probability, payoff_if_settled``: one row per legal
bilateral cell of a non-skipped trade slot. ``probability`` is the stored F2
value at the cell's partner, direction and price point, the same for every
size there (ADR 0041); ``payoff_if_settled`` is the engine's P2 payoff in
million US dollars (ADR 0041, Decision 6; :func:`p2_buyer`, :func:`p2_seller`).
HOLD is always in the menu with payoff zero; market orders never are (ADR
0042). The reserve term is zero in real-data versions.

**The gap** of one slot is the best expected payoff in its menu minus the
expected payoff of the chosen action, both from the same stored vector
(``p × payoff``, HOLD zero). **The pooled share** divides it by the largest
absolute payoff-if-settled in the slot's menu; a menu whose payoffs are all
zero gives a gap and a share of zero, and such slots are counted (RF2). Both
are recorded deviations: the gap covers one series' partners and terms in one
slot, is never pooled with or compared to versions 1–9, and P2 is not
comparable with any earlier version.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from holdout_scoring.inputs import (
    COMMODITIES,
    CONDITIONS,
    COUNTRIES,
    MODES,
    InputError,
    RunKey,
    _month,
)
from holdout_scoring.months import TEST_MONTHS
from holdout_scoring.report import over_runs

HOLD = "HOLD"
DOMESTIC = "domestic"
SKIP_REASONS = ("no_legal_trade", "no_affordable_investment")
DEVIATION_LABEL = (
    "commodity-slot gap: a recorded deviation (ADR 0040), one series' partners and terms in "
    "one slot; payoff P2 (ADR 0041); not comparable with versions 1–9 and never pooled with them"
)
SHARE_LABEL = (
    "pooled share: each slot's gap over the largest absolute payoff-if-settled in its menu, "
    "a unit-free recorded deviation (ADR 0041); all-zero menus count with a share of zero (RF2)"
)
EVENT_SPLIT_NOTE = "event-month split not reported: it fails the four-month rule (plan 2.8)"


def p2_buyer(landed: float, quantity: float, need_gap: float, price: float) -> float:
    """P2 buyer payoff ``V_b × min(q, gap) − p × q`` (ADR 0041, Decision 6)."""
    return landed * min(quantity, need_gap) - price * quantity


def p2_seller(price: float, quantity: float, netback: float) -> float:
    """P2 seller payoff ``p × q − V_s × q``; ``V_s`` is zero without market access."""
    return price * quantity - netback * quantity


@dataclass(frozen=True)
class Slot:
    condition: str
    mode: str
    run: int
    slot_id: str
    month: str
    round: int
    country: str
    series: str
    skipped: str
    observation_hash: str
    chosen: str

    @property
    def run_key(self) -> RunKey:
        return (self.condition, self.mode, self.run)

    @property
    def trade(self) -> bool:
        return self.series != DOMESTIC


@dataclass(frozen=True)
class Cell:
    cell: str
    partner: str
    direction: str
    size_step: int
    price_point: int
    probability: float
    payoff: float


def _run_key(row: Mapping[str, str], where: str) -> RunKey:
    condition, mode = row["condition"].strip(), row["mode"].strip()
    if condition not in CONDITIONS or mode not in MODES:
        raise InputError(f"{where}: unknown condition or mode")
    try:
        return (condition, mode, int(row["run"]))
    except ValueError as exc:
        raise InputError(f"{where}: run must be an integer") from exc


def slots_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[Slot]:
    out: list[Slot] = []
    seen: set[tuple[RunKey, str]] = set()
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        key = _run_key(row, where)
        slot_id = row["slot_id"].strip()
        if not slot_id or (key, slot_id) in seen:
            raise InputError(f"{where}: slot_id must be unique within a run and not blank")
        seen.add((key, slot_id))
        country, series = row["country"].strip(), row["series"].strip()
        if country not in COUNTRIES or series not in (*COMMODITIES, DOMESTIC):
            raise InputError(f"{where}: unknown country or series")
        skipped = row["skipped"].strip()
        if skipped not in ("", *SKIP_REASONS):
            raise InputError(f"{where}: skipped must be blank or one of {SKIP_REASONS}")
        chosen = row["chosen"].strip()
        if not chosen or (skipped and chosen != HOLD):
            raise InputError(f"{where}: chosen is required, and a skipped slot records HOLD")
        try:
            round_number = int(row["round"])
        except ValueError as exc:
            raise InputError(f"{where}: round must be an integer") from exc
        out.append(Slot(*key, slot_id=slot_id, month=_month(row["month"], where),
                        round=round_number, country=country, series=series, skipped=skipped,
                        observation_hash=row["observation_hash"].strip(), chosen=chosen))
    return out


def load_slots(path: Path) -> list[Slot]:
    with path.open(newline="", encoding="utf-8") as handle:
        return slots_from_rows(csv.DictReader(handle), source=path.name)


Menus = dict[tuple[RunKey, str], list[Cell]]


def menus_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> Menus:
    out: Menus = {}
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        key = (_run_key(row, where), row["slot_id"].strip())
        partner, direction = row["partner"].strip(), row["direction"].strip()
        if partner not in COUNTRIES or direction not in ("buy", "sell"):
            raise InputError(f"{where}: a menu cell is bilateral (market orders are not in it)")
        try:
            cell = Cell(row["cell"].strip(), partner, direction, int(row["size_step"]),
                        int(row["price_point"]), float(row["probability"]),
                        float(row["payoff_if_settled"]))
        except ValueError as exc:
            raise InputError(f"{where}: size_step, price_point, probability and payoff "
                             "must be numbers") from exc
        if not math.isfinite(cell.probability) or not 0.0 <= cell.probability <= 1.0:
            raise InputError(f"{where}: probability must be a finite probability")
        if not math.isfinite(cell.payoff) or not cell.cell or cell.cell == HOLD:
            raise InputError(f"{where}: payoff must be finite and the cell id not blank or HOLD")
        bucket = out.setdefault(key, [])
        if any(c.cell == cell.cell for c in bucket):
            raise InputError(f"{where}: duplicate cell {cell.cell}")
        for other in bucket:
            same_entry = (other.partner, other.direction, other.price_point) == (
                cell.partner, cell.direction, cell.price_point)
            if same_entry and other.probability != cell.probability:
                raise InputError(
                    f"{where}: F2 gives one probability per partner, direction and price point; "
                    f"{cell.cell} differs from {other.cell}")
        bucket.append(cell)
    return out


def load_menus(path: Path) -> Menus:
    with path.open(newline="", encoding="utf-8") as handle:
        return menus_from_rows(csv.DictReader(handle), source=path.name)


@dataclass(frozen=True)
class SlotGap:
    slot: Slot
    gap: float
    share: float
    chosen_step: str


def slot_gap(slot: Slot, menu: Sequence[Cell]) -> SlotGap:
    expected = {c.cell: c.probability * c.payoff for c in menu}
    expected[HOLD] = 0.0
    if slot.chosen not in expected:
        raise InputError(f"slot {slot.slot_id}: chosen {slot.chosen!r} is not in its menu")
    gap = max(0.0, max(expected.values()) - expected[slot.chosen])
    scale = max((abs(c.payoff) for c in menu), default=0.0)
    share = gap / scale if scale > 0 else 0.0
    step = HOLD if slot.chosen == HOLD else str(
        next(c.size_step for c in menu if c.cell == slot.chosen))
    return SlotGap(slot, gap, share, step)


def scored_slots(slots: Sequence[Slot], months: Sequence[str] = TEST_MONTHS) -> list[Slot]:
    """Non-skipped trade slots in the scored months (1.3c's "turns")."""
    inside = set(months)
    return [s for s in slots if s.trade and not s.skipped and s.month in inside]


def run_gaps(slots: Sequence[Slot], menus: Menus,
             months: Sequence[str] = TEST_MONTHS) -> list[SlotGap]:
    out: list[SlotGap] = []
    for slot in scored_slots(slots, months):
        menu = menus.get((slot.run_key, slot.slot_id))
        if menu is None:
            raise InputError(f"slot {slot.slot_id} of run {slot.run_key} has no menu rows")
        out.append(slot_gap(slot, menu))
    return out


def _mean(values: Sequence[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def gap_summary(gaps: Sequence[SlotGap]) -> dict[str, object]:
    """One run's 1.3(c) report lines."""
    by_series: dict[str, object] = {}
    for series in COMMODITIES:
        items = [g for g in gaps if g.slot.series == series]
        by_series[series] = {
            "slots": len(items),
            "mean_gap_musd": _mean([g.gap for g in items]),
            "share_positive": _mean([float(g.gap > 0) for g in items]),
        }
    cm: dict[tuple[str, str], list[float]] = {}
    for g in gaps:
        cm.setdefault((g.slot.country, g.slot.month), []).append(g.share)
    steps: dict[str, list[float]] = {}
    for g in gaps:
        steps.setdefault(g.chosen_step, []).append(g.share)
    return {
        "slots": len(gaps),
        "by_series": by_series,
        "pooled_share_mean_over_slots": _mean([g.share for g in gaps]),
        "pooled_share_mean_of_country_month_means": _mean(
            [math.fsum(v) / len(v) for v in cm.values()]),
        "share_positive": _mean([float(g.gap > 0) for g in gaps]),
        "pooled_share_by_chosen_size_step": {
            step: {"slots": len(v), "mean": math.fsum(v) / len(v)}
            for step, v in sorted(steps.items())
        },
    }


def gap_report(slots: Sequence[Slot], menus: Menus,
               months: Sequence[str] = TEST_MONTHS) -> dict[str, object]:
    """1.3(c) per condition and mode: per-run lines and the mean over runs of the headline values."""
    out: dict[str, object] = {"label": DEVIATION_LABEL, "share_label": SHARE_LABEL,
                              "event_months": EVENT_SPLIT_NOTE}
    by_run: dict[tuple[str, str], dict[int, list[Slot]]] = {}
    for s in slots:
        by_run.setdefault((s.condition, s.mode), {}).setdefault(s.run, []).append(s)
    for (condition, mode), runs in sorted(by_run.items()):
        per_run = {n: gap_summary(run_gaps(items, menus, months))
                   for n, items in sorted(runs.items())}
        headline = {
            key: over_runs({n: _float(v[key]) for n, v in per_run.items()}, "no scored slot")
            for key in ("pooled_share_mean_over_slots",
                        "pooled_share_mean_of_country_month_means", "share_positive")
        }
        out[f"{condition}/{mode}"] = {"per_run": per_run, "over_runs": headline}
    return out


def _float(value: object) -> float | None:
    return None if value is None else float(str(value))


def positive_share_by_country_month(
    gaps: Sequence[SlotGap],
) -> dict[tuple[str, str], float]:
    """1.3(d)'s indicator: the share of a country's scored slots in a month with a positive gap."""
    cells: dict[tuple[str, str], list[float]] = {}
    for g in gaps:
        cells.setdefault((g.slot.country, g.slot.month), []).append(float(g.gap > 0))
    return {k: math.fsum(v) / len(v) for k, v in cells.items()}

