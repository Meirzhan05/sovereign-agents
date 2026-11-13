"""Monthly real series, the two stock streams and storage of version 11 (ADRs 0043, 0045).

Pure functions of the configuration and one country's own state, so the live
engine and the trace validator apply the same inputs, sales and discards.

- **Inputs (ADR 0043 Decisions 1-3, S2 and Option A):** each round month gives
  every country and series a *need* (last month's real total imports) and a
  *sell amount* (last month's real total exports), in stored units (kb, mcm,
  kt), each with its source label. They are applied once at round start.
  Nothing the countries do changes them; there are no random events and no
  investment.
- **Two streams (S2):** the sell amount enters a *sell-only stock* that can be
  sold but never consumed. Purchases enter the *consumable stock*, which meets
  the need and can be re-exported above the protected need. A sale takes the
  sell-only stock first.
- **Storage (ADR 0045):** one fixed capacity per storage cell, crude oil, gas
  (LNG and pipeline gas together), soybeans and wheat, in stored units. At
  round end, after consumption, stock above capacity is discarded, an explicit
  sink: a shared gas excess is split in proportion to each series' stock, and
  within a series the sell-only stock goes first.
- **Re-anchored runs (plan 1.6, RF1):** both stocks are reset to zero at each
  round start, before the month's inputs.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .real_units import GAS_SERIES, month_range

# Source labels of an input cell, as the world-inputs builder writes them.
INPUT_LABELS = ("reported", "mirror", "estimated", "provisional")
# Labels a country sees as "(estimate)": anything but the country's own
# official monthly total.
ESTIMATE_LABELS = frozenset(INPUT_LABELS) - {"reported"}
ANCHORING_MODES = ("free_running", "re_anchored")
STORAGE_CELLS = ("crude_oil", "gas", "soybeans", "wheat")
DEFAULT_STORAGE_MONTHS = 3
DEFAULT_STORAGE_LABEL = (
    "provisional: about 90 days (ADR 0045's default), three times the run's mean "
    "monthly need plus sell amount"
)
SYNTHETIC_INPUT_LABEL = "provisional"
MAX_AMOUNT = 10**13


def storage_cell(series: str) -> str:
    """The storage cell holding a series: LNG and pipeline gas share ``gas``."""
    return "gas" if series in GAS_SERIES else series


def cell_series(cell: str, resources: Iterable[str]) -> tuple[str, ...]:
    return tuple(series for series in resources if storage_cell(series) == cell)


def _amount(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_AMOUNT:
        raise ValueError(f"{label} must be an integer from 0 to {MAX_AMOUNT}")
    return value


def validate_series_inputs(
    value: Any, countries: Iterable[str], resources: Iterable[str], months: Iterable[str]
) -> dict[str, dict[str, dict[str, dict[str, Any]]]]:
    """``country -> series -> month -> {need, sell, label}``, covering every run month."""
    countries, resources, months = tuple(countries), tuple(resources), tuple(months)
    if not isinstance(value, Mapping) or set(value) != set(countries):
        raise ValueError("series_inputs must name every country")
    result: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    for code in countries:
        by_series = value[code]
        if not isinstance(by_series, Mapping) or set(by_series) != set(resources):
            raise ValueError(f"series_inputs.{code} must name every version 11 series")
        result[code] = {}
        for series in resources:
            by_month = by_series[series]
            if not isinstance(by_month, Mapping) or not set(months) <= set(by_month):
                raise ValueError(f"series_inputs.{code}.{series} must cover every run month")
            result[code][series] = {}
            for month in sorted(by_month):
                cell = by_month[month]
                where = f"series_inputs.{code}.{series}.{month}"
                if not isinstance(cell, Mapping) or set(cell) != {"need", "sell", "label"}:
                    raise ValueError(f"{where} has exactly need, sell and label")
                if cell["label"] not in INPUT_LABELS:
                    raise ValueError(f"{where}.label must be one of {INPUT_LABELS}")
                result[code][series][month] = {
                    "need": _amount(cell["need"], f"{where}.need"),
                    "sell": _amount(cell["sell"], f"{where}.sell"),
                    "label": cell["label"],
                }
    return result


def validate_storage(
    value: Any, countries: Iterable[str]
) -> dict[str, dict[str, dict[str, Any]]]:
    """``country -> cell -> {value, label}``, one capacity per storage cell."""
    countries = tuple(countries)
    if not isinstance(value, Mapping) or set(value) != set(countries):
        raise ValueError("storage_capacity must name every country")
    result: dict[str, dict[str, dict[str, Any]]] = {}
    for code in countries:
        cells = value[code]
        if not isinstance(cells, Mapping) or set(cells) != set(STORAGE_CELLS):
            raise ValueError(f"storage_capacity.{code} must name {STORAGE_CELLS}")
        result[code] = {}
        for cell in STORAGE_CELLS:
            entry = cells[cell]
            where = f"storage_capacity.{code}.{cell}"
            if not isinstance(entry, Mapping) or set(entry) != {"value", "label"}:
                raise ValueError(f"{where} has exactly value and label")
            if not isinstance(entry["label"], str) or not entry["label"].strip():
                raise ValueError(f"{where}.label must be a nonempty string")
            result[code][cell] = {"value": _amount(entry["value"], where), "label": entry["label"]}
    return result


def synthetic_inputs(
    profiles: Mapping[str, Any], resources: Iterable[str], start_month: str, rounds: int
) -> dict[str, dict[str, dict[str, dict[str, Any]]]]:
    """The test world's inputs: each profile's constant need and sell amount, provisional."""
    months = month_range(start_month, rounds)
    return {
        code: {
            series: {
                month: {"need": int(profile.needs[series]), "sell": int(profile.production[series]),
                        "label": SYNTHETIC_INPUT_LABEL}
                for month in months
            }
            for series in resources
        }
        for code, profile in profiles.items()
    }


def default_storage(
    inputs: Mapping[str, Mapping[str, Mapping[str, Mapping[str, Any]]]],
    resources: Iterable[str],
    months: Iterable[str],
) -> dict[str, dict[str, dict[str, Any]]]:
    """Provisional capacities when none are supplied: about 90 days of flow.

    Each cell holds three times its mean monthly need plus sell amount over the
    run months, from the run's own inputs (rounded down), so a run with real
    inputs never gets the test world's capacities.
    """
    resources, months = tuple(resources), tuple(months)
    return {
        code: {
            cell: {
                "value": DEFAULT_STORAGE_MONTHS * sum(
                    int(by_series[series][month]["need"]) + int(by_series[series][month]["sell"])
                    for series in cell_series(cell, resources)
                    for month in months
                ) // len(months),
                "label": DEFAULT_STORAGE_LABEL,
            }
            for cell in STORAGE_CELLS
        }
        for code, by_series in inputs.items()
    }


def spare_stock(state: Mapping[str, Any], series: str) -> int:
    """What a country may sell: its sell-only stock plus consumable stock above its need."""
    sell_only = int(state.get("sell_stock", {}).get(series, 0))
    return sell_only + max(0, int(state["reserves"][series]) - int(state["needs"][series]))


def withdraw(state: dict[str, Any], series: str, volume: int) -> int:
    """Remove a sold volume: the sell-only stock first, then the consumable stock.

    Returns the part taken from the consumable stock: the exact re-export, since
    the country's own supply is all in the sell-only stock.
    """
    if volume > spare_stock(state, series):
        raise ValueError("a sale would take stock the seller must keep")
    from_sell_only = 0
    streams = state.get("sell_stock")
    if streams is not None:
        from_sell_only = min(volume, int(streams[series]))
        streams[series] -= from_sell_only
    reexported = volume - from_sell_only
    state["reserves"][series] -= reexported
    return reexported


def apply_storage(
    state: dict[str, Any], capacity: Mapping[str, Mapping[str, Any]], resources: Iterable[str]
) -> tuple[dict[str, int], dict[str, int]]:
    """Discard stock above each cell's capacity; returns ``(discarded, from sell-only)``.

    A shared cell's excess is split in proportion to each series' stock, by
    largest remainder, so the parts sum exactly and none exceeds its stock.
    """
    resources = tuple(resources)
    discarded = {series: 0 for series in resources}
    sell_only = {series: 0 for series in resources}
    streams = state["sell_stock"]
    for cell in STORAGE_CELLS:
        members = cell_series(cell, resources)
        held = {series: int(state["reserves"][series]) + int(streams[series]) for series in members}
        total = sum(held.values())
        excess = max(0, total - int(capacity[cell]["value"]))
        if not excess:
            continue
        shares = {series: excess * held[series] // total for series in members}
        leftover = excess - sum(shares.values())
        by_remainder = sorted(members, key=lambda s: (-(excess * held[s] % total), s))
        for series in by_remainder:
            if not leftover:
                break
            if shares[series] < held[series]:
                shares[series] += 1
                leftover -= 1
        for series, amount in shares.items():
            first = min(amount, int(streams[series]))
            streams[series] -= first
            state["reserves"][series] -= amount - first
            discarded[series] = amount
            sell_only[series] = first
    return discarded, sell_only
