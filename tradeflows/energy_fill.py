"""Russia's and Iran's energy totals, January 2025 - August 2026 (owner decision B2).

The four-commodity totals table has no source for 300 cells from January 2025: Russia's
and Iran's crude oil, LNG and pipeline gas, exports and imports (240 cells), and China's
exports of the same three (60 cells). OPEC's 2026 bulletin would give the first, but it
holds 2025 crude exports by destination, so it waits for stage 3 (TM6).

The owner decided on November 12, 2026 (B2, ``docs/research/stage2-owner-decisions.md``):

(a) world totals only, from unofficial sources (company reports, the IEA's monthly
    headlines, government statements), each page checked first to show no figure by
    destination or origin; the values are labeled ``estimated``;
(b) where a series has no clean source, it repeats its 2024 monthly pattern, labeled a
    stand-in (``provisional``, with the reason).

Every candidate looked at, used or rejected, is in
``docs/research/b2-russia-iran-energy-totals-sources.md``. This module holds the values
taken from the used ones and applies both rules to the built totals rows:

* an ``Estimate`` covers a span of months with one total. It is spread over the span's
  months in the proportions of the series' own 2024 months (evenly where 2024 has no
  positive month), and each month is labeled ``estimated`` (method ``b2_estimate``);
* a month no estimate covers takes the same calendar month of 2024 (method
  ``b2_stand_in``, ``provisional``) - volumes only, no dollar value;
* a month with neither keeps no value; its row says why (method ``b2_no_value``).

Only rows the table marks ``missing`` in January 2025 - August 2026 are touched, so a
rebuilt table that fills a cell from a better source wins. China's exports are outside
B2: they keep no value, with that reason, until the owner decides.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from tradeflows import units
from tradeflows.commodities import month_range

DECISION = "owner decision B2, November 12, 2026 (docs/research/stage2-owner-decisions.md)"
RECORD = "docs/research/b2-russia-iran-energy-totals-sources.md"
RECORD_VERSION = "b2-energy-totals-1"  # bump with any change to a value or source
FILL_MONTHS = tuple(month_range("2025-01", "2026-08"))
PATTERN_YEAR = 2024

CRUDE, LNG, PIPELINE_GAS = "crude_oil", "lng", "pipeline_gas"
ENERGY = (CRUDE, LNG, PIPELINE_GAS)
FLOWS = ("import", "export")
B2_COUNTRIES = ("RUS", "IRN")

ESTIMATE_METHOD, STAND_IN_METHOD, NO_VALUE_METHOD = "b2_estimate", "b2_stand_in", "b2_no_value"
METHODS = (ESTIMATE_METHOD, STAND_IN_METHOD, NO_VALUE_METHOD)

STAND_IN_REASON = (
    "a stand-in under owner decision B2 (b): no unofficial world total for this series "
    "and month passed the check (no figure by destination or origin), so the series repeats "
    "its own {year}-{month} volume; see " + RECORD
)
NO_PATTERN_REASON = (
    "no value under owner decision B2: no unofficial world total passed the check, and the "
    "series has no {year} value to repeat (the table's {year} months are missing); see " + RECORD
)
CHINA_REASON = (
    "no value: China's crude, LNG and pipeline-gas exports from 2025 have no source in the "
    "table (GACC table (14) holds imports only), and owner decision B2 covers Russia and "
    "Iran only; an owner decision is needed; see " + RECORD
)

# Units an estimate may be stated in, per series.
UNITS = {
    CRUDE: ("Mt", "kb/d"),
    LNG: ("Mt", "bcm"),
    PIPELINE_GAS: ("bcm",),
}


class FillError(Exception):
    pass


@dataclass(frozen=True)
class Source:
    """One clean page: checked to show no 2025-2026 figure by destination or origin."""

    name: str
    url: str
    published: str  # YYYY-MM-DD
    accessed: str  # YYYY-MM-DD
    archive: str  # the saved copy, under the data root
    archive_sha256: str
    quote: str  # the sentence giving the total, as the page states it

    def describe(self) -> str:
        return (
            f"{self.name}, {self.published}, {self.url} (accessed {self.accessed}; saved copy "
            f'<data>/{self.archive}, sha256 {self.archive_sha256[:12]}): "{self.quote}"'
        )


@dataclass(frozen=True)
class Estimate:
    """One world total over consecutive months, from one clean source."""

    country: str
    flow: str
    series: str
    first: str  # YYYY-MM
    last: str  # YYYY-MM
    amount: float  # over the whole span, in ``unit``; a rate (kb/d) is the span's mean
    unit: str
    source: Source
    note: str = ""

    @property
    def months(self) -> tuple[str, ...]:
        return tuple(month_range(self.first, self.last))

    def check(self) -> None:
        if self.country not in B2_COUNTRIES or self.flow not in FLOWS:
            raise FillError(f"an estimate for {self.country} {self.flow} is outside B2")
        if self.unit not in UNITS.get(self.series, ()):
            raise FillError(f"{self.series} cannot be stated in {self.unit!r}")
        if not self.months or not set(self.months) <= set(FILL_MONTHS):
            raise FillError(f"{self.first} to {self.last} is not inside {FILL_MONTHS[0]} to "
                            f"{FILL_MONTHS[-1]}")  # fmt: skip
        if self.amount < 0:
            raise FillError("an estimate cannot be negative")
        for text in (self.source.url, self.source.archive, self.source.archive_sha256):
            if not text:
                raise FillError(f"an estimate needs a URL and a saved copy: {self.source.name}")


# The values taken from the clean sources (record, section "Used"). Every other series and
# month falls back to rule (b). Pages checked November 12, 2026, by a separate reader that
# reported only world totals; the saved copies were then scanned for a partner name next to
# a number (record, "How the pages were checked").
_SAVED = "raw/b2_energy_totals/2026-11-12/"
ESTIMATES: tuple[Estimate, ...] = (
    Estimate(
        "RUS", "export", CRUDE, "2025-01", "2025-12", 238.0, "Mt",
        Source(
            name="Alta-Soft (Interfax): Deputy Prime Minister A. Novak, 2025 results",
            url="https://www.alta.ru/external_news/126026/",
            published="2026-02-27",
            accessed="2026-11-12",
            archive=_SAVED + "alta_126026_novak_crude_2025.html",
            archive_sha256="3b0dae1d92f2584f9fc80fd9d7eb3d93acda6d71413a2c03d58ba0210ae923cc",
            quote="Экспорт нефти из России по итогам 2025 года составил 238 млн тонн",
        ),
        note=(
            "a government statement; the Ministry of Economic Development's forecast base "
            "gives 230.8 Mt (3% lower, not used); the table's 2024 months are OPEC's bulletin "
            "(226.2 Mt), a different compiler, so 2024 to 2025 is not like for like"
        ),
    ),
    Estimate(
        "RUS", "export", LNG, "2025-01", "2025-12", 30.3, "Mt",
        Source(
            name="Rossiyskaya Gazeta: the Ministry of Economic Development's forecast base",
            url="https://rg.ru/2026/05/13/pogoda-v-bochke.html",
            published="2026-05-13",
            accessed="2026-11-12",
            archive=_SAVED + "rg_2026-05-13_mer_lng_2025.html",
            archive_sha256="f42ee5ac9bdbde2d76bf3d8e3d9a8956f3a95cc722a64806bae63736c525e9b4",
            quote="с 30,3 млн тонн (около 42 млрд кубометров) в 2025 году",
        ),
        note=(
            "the base year of a ministry forecast, so an estimate; converted with the "
            "project's gas factor (41.8 bcm; the page says about 42)"
        ),
    ),
    Estimate(
        "RUS", "export", PIPELINE_GAS, "2025-01", "2025-12", 103.5, "bcm",
        Source(
            name="Ekonomichna Pravda: International Gas Union estimate",
            url="https://epravda.com.ua/rus/svit/kto-eksportiruet-bolshe-vsego-gaza-po-"
            "truboprovodam-ne-rossiya-821939/",
            published="2026-05-22",
            accessed="2026-11-12",
            archive=_SAVED + "epravda_821939_igu_pipeline_2025.html",
            archive_sha256="7a0fc5494540f3ec01a5e366968f0ae4ff009e28f242c875912d7c02f923979f",
            quote="российский экспорт составил лишь 103,5 млрд кубометров",
        ),
        note=(
            "an industry association's estimate reported by a news site; the page does not "
            "state the gas's reference conditions or whether exports to former Soviet states "
            "are included; the table's 2024 months are OPEC's gas exports less LNG"
        ),
    ),
)  # fmt: skip


# --- volumes -------------------------------------------------------------------------------


def _float(text: str) -> float | None:
    return float(text) if text not in ("", None) else None


def _volume(row: dict[str, str], series: str) -> float | None:
    """A totals row's amount in a common measure: barrels (crude) or m3 (gas)."""
    if series == CRUDE:
        bbl = _float(row.get("volume_bbl", ""))
        if bbl is not None:
            return bbl
        tonnes = _float(row.get("volume_t", ""))
        return None if tonnes is None else units.tonnes_to_barrels(tonnes)
    m3 = _float(row.get("volume_m3", ""))
    if m3 is not None:
        return m3
    tonnes = _float(row.get("volume_t", ""))
    return None if tonnes is None else units.tonnes_gas_to_m3(tonnes)


def _span_total(estimate: Estimate) -> float:
    """The estimate's total over its span: barrels (crude) or m3 (gas)."""
    if estimate.unit == "kb/d":
        days = sum(units.days_in_month(m) for m in estimate.months)
        return estimate.amount * 1000 * days
    if estimate.unit == "Mt":
        tonnes = estimate.amount * 1e6
        if estimate.series == CRUDE:
            return units.tonnes_to_barrels(tonnes)
        return units.tonnes_gas_to_m3(tonnes)
    return estimate.amount * 1e9  # bcm


def _set_volume(row: dict[str, str], series: str, amount: float, label: str) -> None:
    """Write ``amount`` (barrels or m3) and its tonnes into a totals row."""
    if series == CRUDE:
        row["volume_bbl"] = repr(amount)
        row["volume_bbl_label"] = label
        row["volume_t"] = repr(units.barrels_to_tonnes(amount))
    else:
        row["volume_m3"] = repr(amount)
        row["volume_m3_label"] = label
        row["volume_t"] = repr(units.m3_gas_to_tonnes(amount))
    row["volume_t_label"] = "estimated"
    row["status"] = "zero" if amount == 0 else "value"


def pattern_month(month: str) -> str:
    return f"{PATTERN_YEAR}-{month[5:7]}"


# --- the fill ------------------------------------------------------------------------------


Key = tuple[str, str, str, str]  # (period, country, flow, commodity)


def _key(row: dict[str, str]) -> Key:
    return (row["period"], row["country"], row["flow"], row["commodity"])


def _weights(estimate: Estimate, pattern: dict[str, float | None]) -> dict[str, float]:
    """Each month's share of the estimate: the 2024 same-month volumes, else even."""
    raw = {m: pattern.get(pattern_month(m)) for m in estimate.months}
    if all(v is not None for v in raw.values()) and sum(v or 0 for v in raw.values()) > 0:
        total = sum(v or 0 for v in raw.values())
        return {m: (v or 0) / total for m, v in raw.items()}
    return {m: 1 / len(estimate.months) for m in estimate.months}


def fill(
    rows: Iterable[dict[str, str]], estimates: Iterable[Estimate] | None = None
) -> list[dict[str, str]]:
    """The totals rows with every missing B2 cell filled or explained.

    Returns new row dicts; the input is not changed. Rows that are not ``missing`` stay
    as they are, whatever their month.
    """
    rows = [dict(r) for r in rows]
    by_key = {_key(r): r for r in rows}
    estimates = list(ESTIMATES if estimates is None else estimates)
    covered: dict[Key, tuple[Estimate, float]] = {}
    for estimate in estimates:
        estimate.check()
        pattern = {
            m: (_volume(r, estimate.series) if r["status"] != "missing" else None)
            for m in month_range(f"{PATTERN_YEAR}-01", f"{PATTERN_YEAR}-12")
            if (r := by_key.get((m, estimate.country, estimate.flow, estimate.series)))
        }
        total = _span_total(estimate)
        for month, share in _weights(estimate, pattern).items():
            key = (month, estimate.country, estimate.flow, estimate.series)
            if key in covered:
                raise FillError(f"two estimates cover {key}")
            covered[key] = (estimate, total * share)

    for row in rows:
        period, country, flow, series = _key(row)
        if period not in FILL_MONTHS or series not in ENERGY or row["status"] != "missing":
            continue
        if country == "CHN" and flow == "export":
            row.update(method=NO_VALUE_METHOD, note=CHINA_REASON)
            continue
        if country not in B2_COUNTRIES:
            continue
        row.update(value_usd="", value_usd_label="", value_basis="")
        if (period, country, flow, series) in covered:
            estimate, amount = covered[(period, country, flow, series)]
            _set_volume(row, series, amount, "estimated")
            span = f"{estimate.first} to {estimate.last}"
            row.update(
                method=ESTIMATE_METHOD,
                source=estimate.source.describe(),
                source_file=estimate.source.archive,
                note=(
                    f"B2 (a): {estimate.amount:,} {estimate.unit} over {span}, a world total "
                    f"spread by the series' {PATTERN_YEAR} monthly pattern"
                    + (f"; {estimate.note}" if estimate.note else "")
                ),
            )
            continue
        base = by_key.get((pattern_month(period), country, flow, series))
        pattern_amount = _volume(base, series) if base and base["status"] != "missing" else None
        if base is None or pattern_amount is None:
            row.update(method=NO_VALUE_METHOD, note=NO_PATTERN_REASON.format(year=PATTERN_YEAR))
            continue
        _set_volume(row, series, pattern_amount, "estimated")
        row.update(
            method=STAND_IN_METHOD,
            source=f"the table's own {pattern_month(period)} row ({base['method']}): "
            f"{base['source']}",
            source_file=base.get("source_file", ""),
            note=STAND_IN_REASON.format(year=PATTERN_YEAR, month=period[5:7]),
        )
    return rows


def summary(rows: Iterable[dict[str, str]]) -> dict[str, Any]:
    """Counts of the filled window's energy cells by method, for the record and tests."""
    counts: dict[str, int] = {}
    for row in rows:
        if (
            row["period"] in FILL_MONTHS
            and row["commodity"] in ENERGY
            and (row["method"] in METHODS)
        ):
            counts[row["method"]] = counts.get(row["method"], 0) + 1
    return {"record_version": RECORD_VERSION, "cells": dict(sorted(counts.items()))}
