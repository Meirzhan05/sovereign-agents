"""The primary comparator for C1, chosen on the development window and frozen at stage 1.

Holdout plan Section 7, BA1 and BA2; ADR 0038 item 3; ADR 0039 item 1.

    uv run python -m tradeflows.comparator download   # stage-1 Comtrade snapshot
    uv run python -m tradeflows.comparator download-crude-sensitivity   # 4 extra files
    uv run python -m tradeflows.comparator choose     # recompute; compare with the record
    uv run python -m tradeflows.comparator choose --write   # rewrite the record if it agrees

**Data.** UN Comtrade's keyless ``preview`` endpoint, China's monthly imports
(reporter 156, flow M) from the World (0), Russia (643), the United States (842) and
Iran (364) for HS 2709, 271111, 271121, 1201 and 1001, one call per month from
October 2017 to April 2022. Nothing after April 2022 is ever requested: the URL builder
and the validator both refuse a later month (TM6: no test-period by-origin data before
stage 3). Each response is saved with a ``.source.json`` sidecar (``snapshot.py``), and
``manifest.json`` is written last. The raw folder is outside git:
``<data root>/raw/tradeflows/chn_imports_by_origin_201710_202204/<snapshot>/``.

**Series and sources.** Quantities are net weight in kilograms; a share does not depend
on the unit. Comtrade estimates some weights as value over a unit value (its
``isNetWgtEstimated`` flag): every pipeline-gas weight, so pipeline-gas shares are in
effect dollar-value shares, and a few records of the other series. Crude has three sources (ADR 0039): Russia, the US and other origins, which
is China's total minus Russia and the US, Iran included. LNG, pipeline gas, soybeans
and wheat have four (plan 1.1b, 1.7): Russia, the US, Iran and the world market ``W``,
which is China's total minus the three.

**Candidates** (plan 1.6, BA1). Each forecasts every source flow for month ``t`` from
real flows before ``t``; the forecast shares are the flows over their sum.

* no change: ``R(t-1)``;
* trend: the least-squares line through ``R(t-12) ... R(t-1)`` extended one month, cut
  at zero (BA2);
* seasonal, soybeans and wheat only: ``R(t-12)`` times the sum of ``R(t-3) ... R(t-1)``
  over the sum of ``R(t-15) ... R(t-13)``; a zero denominator gives no change (BA2).

**Score.** One-step mean absolute share error in percentage points: per month, the mean
over sources of ``|forecast share - real share|``; then the mean over months. A month
is scored only if every candidate of its series has a value there (BA1); a forecast or
real share is unavailable when all its flows are zero (BA2), and a forecast is
unavailable when an input month is missing. Development window: January 2019 – April
2022 (TM1). The lowest mean wins; ties go to no change (BA1), and a tie between the
others goes to the earlier one in ``CANDIDATES``. A difference under ``TIE_PP`` counts
as a tie, so floating-point noise cannot decide.

**Combined January–February values** (TM2, check 3). When China's World record of a
series has the same net weight and the same value in January and February, the year's
pair is taken to be one combined two-month figure split evenly. Every record of that
series and year with an equal pair (the World's and any partner's) is then split for
forecast inputs in proportion to the number of days, and the two months are not
scored for the series. A partner with an equal pair while the World record is not
combined is reported as a note and left as published.
The choice with them scored on the even split is reported as a sensitivity only.

**Crude sensitivity** (not used for the choice). China's World crude record gives no
weight in 2018-04, 2018-05 and 2018-12. A separate download of China's crude imports
from every partner in those months (and 2018-03, where the World weight exists, as a
check) rebuilds the World weight as the sum of the partner weights, a weightless
shipment counting as zero. The partner values must sum to the World value, and in a
month with a World weight the partner weights must sum to it.

**The record.** ``choose`` recomputes from the snapshot named in ``RESULTS_FILE`` and
fails if the choice differs from ``FROZEN_COMPARATOR`` or any recorded number differs
(a new vintage with the same choice still fails). ``--write`` rewrites the record only
after those checks pass, and only from the recorded snapshot.
"""

from __future__ import annotations

import argparse
import calendar
import json
import time
import urllib.parse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from corpus import data_root
from tradeflows import sources as src
from tradeflows.snapshot import (
    Fetcher,
    SnapshotError,
    fetch_bytes,
    read_verified,
    sha256_hex,
    snapshot,
)

SLICE = "chn_imports_by_origin_201710_202204"
FIRST_PERIOD = "2017-10"
LAST_PERIOD = "2022-04"  # hard cap: no later month is requested or read (TM6)
DEV_START = "2019-01"
DEV_END = "2022-04"
PAUSE_SECONDS = 2.0
TIE_PP = 1e-9
RECORD_TOLERANCE = 1e-9  # recomputed numbers must match the record to this

REPORTER_CHINA = 156
PARTNERS = {0: "WLD", 643: "RUS", 842: "USA", 364: "IRN"}
SERIES_HS = {
    "crude": "2709",
    "gas_lng": "271111",
    "gas_pipe": "271121",
    "soy": "1201",
    "wheat": "1001",
}
HS_SERIES = {code: series for series, code in SERIES_HS.items()}
OTHER = "OTH"  # crude: China's total minus Russia and the US, Iran included (ADR 0039)
WORLD = "W"  # the other series: China's total minus Russia, the US and Iran
SOURCES: dict[str, tuple[str, ...]] = {
    "crude": ("RUS", "USA", OTHER),
    "gas_lng": ("RUS", "USA", "IRN", WORLD),
    "gas_pipe": ("RUS", "USA", "IRN", WORLD),
    "soy": ("RUS", "USA", "IRN", WORLD),
    "wheat": ("RUS", "USA", "IRN", WORLD),
}
NO_CHANGE = "no_change"
TREND = "trend"
SEASONAL = "seasonal"
CANDIDATES: dict[str, tuple[str, ...]] = {
    "crude": (NO_CHANGE, TREND),
    "gas_lng": (NO_CHANGE, TREND),
    "gas_pipe": (NO_CHANGE, TREND),
    "soy": (NO_CHANGE, TREND, SEASONAL),
    "wheat": (NO_CHANGE, TREND, SEASONAL),
}

# Frozen at stage 1 (November 5, 2026), from the snapshot recorded in RESULTS_FILE.
FROZEN_COMPARATOR: dict[str, str] = {
    "crude": NO_CHANGE,
    "gas_lng": NO_CHANGE,
    "gas_pipe": NO_CHANGE,
    "soy": NO_CHANGE,
    "wheat": NO_CHANGE,
}

RESULTS_FILE = (
    Path(__file__).resolve().parent.parent
    / "docs"
    / "research"
    / "probe-results"
    / "2026-11-05-primary-comparator.json"
)


class ComparatorError(ValueError):
    """The stage-1 data or a rule cannot be applied as written."""


# --- months ------------------------------------------------------------------------


def month_index(period: str) -> int:
    year, month = int(period[:4]), int(period[5:7])
    return year * 12 + month - 1


def month_name(index: int) -> str:
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def months(first: str, last: str) -> list[str]:
    return [month_name(i) for i in range(month_index(first), month_index(last) + 1)]


def days_in_month(period: str) -> int:
    return calendar.monthrange(int(period[:4]), int(period[5:7]))[1]


def _check_period(period: str) -> None:
    if month_index(period) > month_index(LAST_PERIOD):
        raise ComparatorError(f"{period} is after {LAST_PERIOD}; stage 1 may not request it")
    if month_index(period) < month_index(FIRST_PERIOD):
        raise ComparatorError(f"{period} is before {FIRST_PERIOD}")


# --- download ----------------------------------------------------------------------


def preview_url(period: str) -> str:
    """China's imports of the five series from the four partners in one month."""
    _check_period(period)
    query = urllib.parse.urlencode(
        {
            "reporterCode": str(REPORTER_CHINA),
            "period": period.replace("-", ""),
            "partnerCode": ",".join(str(code) for code in PARTNERS),
            "cmdCode": ",".join(SERIES_HS.values()),
            "flowCode": "M",
            "includeDesc": "true",
        },
        safe=",",
    )
    return f"{src.COMTRADE}/public/v1/preview/C/M/HS?{query}"


def file_name(period: str) -> str:
    return f"comtrade/preview_chn_imports_{period.replace('-', '')}.json"


def validator_for(period: str) -> Callable[[bytes], None]:
    def validate(data: bytes) -> None:
        src.validate_comtrade_preview(data)
        payload = json.loads(data)
        for row in payload["data"]:
            year, month = row.get("refYear"), row.get("refMonth")
            if not isinstance(year, int) or not isinstance(month, int):
                raise ComparatorError(f"a record without refYear/refMonth in the file for {period}")
            got = f"{year:04d}-{month:02d}"
            if got != period:
                raise ComparatorError(f"a record for {got} in the file for {period}")

    return validate


def planned_files() -> list[tuple[str, str, str, Callable[[bytes], None]]]:
    plan: list[tuple[str, str, str, Callable[[bytes], None]]] = [
        (
            "comtrade/partnerAreas.json",
            src.COMTRADE_REFERENCE["partnerAreas.json"],
            src.COMTRADE_PAGE,
            check_partner_codes,
        )
    ]
    for period in months(FIRST_PERIOD, LAST_PERIOD):
        plan.append(
            (file_name(period), preview_url(period), src.COMTRADE_PAGE, validator_for(period))
        )
    return plan


def check_partner_codes(data: bytes) -> None:
    """Comtrade's partner reference must map 0, 643, 842 and 364 as ``PARTNERS`` does."""
    rows = json.loads(data).get("results", [])
    codes = {row.get("id"): row.get("PartnerCodeIsoAlpha3") for row in rows}
    expected = {code: iso for code, iso in PARTNERS.items() if code != 0}
    for code, iso in expected.items():
        if codes.get(code) != iso:
            raise ComparatorError(f"partner {code} is {codes.get(code)!r} in Comtrade, not {iso}")


def raw_root() -> Path:
    return data_root() / "raw" / "tradeflows" / SLICE


def download(
    folder: Path, fetch: Fetcher = fetch_bytes, pause: float = PAUSE_SECONDS
) -> dict[str, dict[str, object]]:
    records: dict[str, dict[str, object]] = {}
    for relative, url, page, validate in planned_files():
        record, fetched = snapshot(url, folder / relative, page, fetch=fetch, validate=validate)
        records[relative] = asdict(record)
        print(f"  {'get ' if fetched else 'have'} {relative}", flush=True)
        if fetched and pause:
            time.sleep(pause)
    manifest = {
        "slice": SLICE,
        "first_period": FIRST_PERIOD,
        "last_period": LAST_PERIOD,
        "snapshot": folder.name,
        "files": records,
    }
    partial = folder / "manifest.json.part"
    partial.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    partial.replace(folder / "manifest.json")
    return records


# --- reading -----------------------------------------------------------------------


@dataclass(frozen=True)
class Record:
    """China's own record of its imports of one series from one partner in one month."""

    series: str
    partner: str  # WLD, RUS, USA or IRN
    period: str
    net_kg: float | None  # None: the record gives no weight, so the link-month is missing
    value_usd: float | None
    estimated: bool  # Comtrade estimated the weight


def _row_value(row: Mapping[str, Any]) -> float | None:
    """China's import value: CIF first, as for every import in ``sources``."""
    return src._value(row, src.IMPORT)[0]


def _is_total_row(row: Mapping[str, Any]) -> bool:
    """China's country-total import record (``sources.is_total_row``)."""
    return (
        row.get("reporterCode") == REPORTER_CHINA
        and row.get("flowCode") == "M"
        and src.is_total_row(row)
    )


def read_month(data: bytes, period: str) -> dict[tuple[str, str], Record]:
    """Country-total import records in one month's file, keyed by (series, partner).

    Keeps total customs procedure (C00), all transport modes (0) and no second partner
    (0), the filter ``sources`` uses. Comtrade stores no zero rows: an absent partner
    is a zero, decided later. The weight is ``sources.net_kg``: a record with a value
    only has no weight, which is not a zero, and the link-month is missing.

    A file with no rows at all is Comtrade's empty month (not filed) and gives ``{}``.
    A file with rows for a series but no country-total row among them is refused: it
    is not an empty month, and treating it as one would hide a change in the data.
    """
    _check_period(period)
    validator_for(period)(data)
    found: dict[tuple[str, str], Record] = {}
    seen: set[str] = set()
    for row in json.loads(data)["data"]:
        if str(row.get("cmdCode")) in HS_SERIES:
            seen.add(HS_SERIES[str(row["cmdCode"])])
        if (
            not _is_total_row(row)
            or str(row.get("cmdCode")) not in HS_SERIES
            or row.get("partnerCode") not in PARTNERS
        ):
            continue
        series = HS_SERIES[str(row["cmdCode"])]
        partner = PARTNERS[row["partnerCode"]]
        net_kg, estimated = src.net_kg(row)
        value = _row_value(row)
        key = (series, partner)
        if key in found:
            raise ComparatorError(f"duplicate total record {key} in {period}")
        found[key] = Record(series, partner, period, net_kg, value, estimated)
    without_totals = sorted(seen - {series for series, _ in found})
    if without_totals:
        raise ComparatorError(
            f"{period}: rows for {without_totals} but no country-total row (C00, all modes, "
            "no second partner); not an empty month"
        )
    return found


@dataclass
class SeriesData:
    """One series' source flows (kg) by month, with what the rules need to know."""

    series: str
    flows: dict[str, dict[str, float | None]]  # source -> period -> kg; None = missing
    combined_years: set[int]  # January–February pairs scored as unavailable
    combined_links: dict[int, list[str]]  # year -> records combined (World's is first)
    estimated_records: int
    records: int
    no_weight: list[str] = field(default_factory=list)  # "YYYY-MM PARTNER", missing
    # year -> partners with equal January and February records while China's World
    # record is not combined: a note only; those months stay as reported and scored
    partner_only_equal_pairs: dict[int, list[str]] = field(default_factory=dict)


def _combined(jan: Record | None, feb: Record | None) -> bool:
    return (
        jan is not None
        and feb is not None
        and jan.net_kg is not None
        and jan.net_kg == feb.net_kg
        and jan.value_usd is not None
        and jan.value_usd == feb.value_usd
    )


def build_series(
    by_month: Mapping[str, Mapping[tuple[str, str], Record] | None],
    even_split: bool = False,
) -> dict[str, SeriesData]:
    """Source flows for every series from the month files (``None`` = month not filed).

    A month whose file has no record of any series is treated as not filed (missing).
    A filed month without a World record for a series is a zero total; partner records
    without a World record are refused. ``even_split`` keeps Comtrade's even split of a
    combined January–February pair (the sensitivity) instead of splitting by days.
    """
    periods = sorted(by_month, key=month_index)
    for period in periods:
        _check_period(period)
    out: dict[str, SeriesData] = {}
    for series, sources in SOURCES.items():
        raw: dict[str, dict[str, float | None]] = {p: {} for p in PARTNERS.values()}
        records = estimated = 0
        combined_years: set[int] = set()
        combined_links: dict[int, list[str]] = {}
        no_weight: list[str] = []
        partner_only: dict[int, list[str]] = {}
        for period in periods:
            month = by_month[period]
            filed = bool(month)
            for partner in PARTNERS.values():
                if not filed:
                    raw[partner][period] = None
                    continue
                assert month is not None
                record = month.get((series, partner))
                raw[partner][period] = record.net_kg if record else 0.0
                if record:
                    records += 1
                    estimated += record.estimated
                    if record.net_kg is None:
                        no_weight.append(f"{period} {partner}")
            if filed:
                assert month is not None
                if not month.get((series, "WLD")) and any(
                    (series, p) in month for p in PARTNERS.values()
                ):
                    raise ComparatorError(f"{period} {series}: partner rows without a total")
        for period in periods:
            if period[5:] != "01":
                continue
            feb = period[:5] + "02"
            jan_month, feb_month = by_month.get(period), by_month.get(feb)
            if not jan_month or not feb_month:
                continue
            year = int(period[:4])
            world_combined = _combined(
                jan_month.get((series, "WLD")), feb_month.get((series, "WLD"))
            )
            for partner in PARTNERS.values():
                if _combined(jan_month.get((series, partner)), feb_month.get((series, partner))):
                    if not world_combined:
                        partner_only.setdefault(year, []).append(partner)
                        continue
                    combined_years.add(year)
                    combined_links.setdefault(year, []).append(partner)
                    if not even_split:
                        jan_kg = raw[partner][period]
                        feb_kg = raw[partner][feb]
                        assert jan_kg is not None and feb_kg is not None
                        total = jan_kg + feb_kg
                        jan_days, feb_days = days_in_month(period), days_in_month(feb)
                        raw[partner][period] = total * jan_days / (jan_days + feb_days)
                        raw[partner][feb] = total * feb_days / (jan_days + feb_days)
        flows: dict[str, dict[str, float | None]] = {s: {} for s in sources}
        for period in periods:
            world = raw["WLD"][period]
            named = {p: raw[p][period] for p in ("RUS", "USA", "IRN")}
            if world is None or any(v is None for v in named.values()):
                for source in sources:
                    flows[source][period] = None
                continue
            rus, usa, irn = (float(named[p] or 0.0) for p in ("RUS", "USA", "IRN"))
            residual_named = (rus, usa) if series == "crude" else (rus, usa, irn)
            residual = world - sum(residual_named)
            if residual < -1e-6 * max(world, 1.0):
                raise ComparatorError(f"{period} {series}: partners exceed China's total")
            residual = max(residual, 0.0)
            values = {"RUS": rus, "USA": usa, "IRN": irn, OTHER: residual, WORLD: residual}
            for source in sources:
                flows[source][period] = values[source]
        out[series] = SeriesData(
            series,
            flows,
            combined_years,
            combined_links,
            estimated,
            records,
            no_weight,
            partner_only,
        )
    return out


# --- candidates --------------------------------------------------------------------


def _history(
    flow: Mapping[str, float | None], period: str, lags: Sequence[int]
) -> list[float] | None:
    index = month_index(period)
    values = []
    for lag in lags:
        value = flow.get(month_name(index - lag))
        if value is None:
            return None
        values.append(value)
    return values


def no_change(flow: Mapping[str, float | None], period: str) -> float | None:
    history = _history(flow, period, [1])
    return None if history is None else history[0]


def trend(flow: Mapping[str, float | None], period: str) -> float | None:
    """Least-squares line through R(t-12) ... R(t-1), extended to t, cut at zero."""
    history = _history(flow, period, range(12, 0, -1))
    if history is None:
        return None
    n = len(history)
    xs = range(1, n + 1)
    mean_x = sum(xs) / n
    mean_y = sum(history) / n
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, history)) / sum(
        (x - mean_x) ** 2 for x in xs
    )
    return max(0.0, mean_y + slope * (n + 1 - mean_x))


def seasonal(flow: Mapping[str, float | None], period: str) -> float | None:
    """R(t-12) x sum R(t-3..t-1) / sum R(t-15..t-13); no change on a zero denominator."""
    history = _history(flow, period, [12, 3, 2, 1, 15, 14, 13])
    if history is None:
        return None
    year_ago, recent, earlier = history[0], sum(history[1:4]), sum(history[4:7])
    if earlier == 0:
        return no_change(flow, period)
    return year_ago * recent / earlier


FORECASTS: dict[str, Callable[[Mapping[str, float | None], str], float | None]] = {
    NO_CHANGE: no_change,
    TREND: trend,
    SEASONAL: seasonal,
}


def shares(flows: Mapping[str, float | None]) -> dict[str, float] | None:
    """Each source's share of the total; unavailable if a flow is missing or all are zero."""
    if any(v is None for v in flows.values()):
        return None
    total = sum(float(v or 0.0) for v in flows.values())
    if total <= 0:
        return None
    return {source: float(v or 0.0) / total for source, v in flows.items()}


def share_error_pp(forecast: Mapping[str, float], real: Mapping[str, float]) -> float:
    """Mean over sources of the absolute share difference, in percentage points."""
    return 100.0 * sum(abs(forecast[s] - real[s]) for s in real) / len(real)


@dataclass
class SeriesScore:
    series: str
    candidates: tuple[str, ...]
    choice: str
    mae_pp: dict[str, float | None]
    scored_months: list[str]
    unscored: dict[str, str]  # period -> reason
    monthly_error_pp: dict[str, dict[str, float]]  # candidate -> period -> error


def score_series(
    data: SeriesData, window: Sequence[str], skip_combined: bool = True
) -> SeriesScore:
    candidates = CANDIDATES[data.series]
    unscored: dict[str, str] = {}
    errors: dict[str, dict[str, float]] = {c: {} for c in candidates}
    scored: list[str] = []
    for period in window:
        if skip_combined and period[5:] in ("01", "02") and int(period[:4]) in data.combined_years:
            unscored[period] = "combined January-February value (TM2, check 3)"
            continue
        real = shares({s: data.flows[s].get(period) for s in data.flows})
        if real is None:
            unscored[period] = "real shares unavailable (missing month or zero total)"
            continue
        month_errors: dict[str, float] = {}
        for candidate in candidates:
            forecast = shares({s: FORECASTS[candidate](data.flows[s], period) for s in data.flows})
            if forecast is None:
                break
            month_errors[candidate] = share_error_pp(forecast, real)
        if len(month_errors) < len(candidates):
            missing = [c for c in candidates if c not in month_errors]
            unscored[period] = f"no forecast from {missing[0]} (missing input or zero total)"
            continue
        scored.append(period)
        for candidate, error in month_errors.items():
            errors[candidate][period] = error
    mae: dict[str, float | None] = {
        c: (sum(errors[c].values()) / len(scored) if scored else None) for c in candidates
    }
    choice = choose(mae) if scored else ""  # compute() refuses a series with no choice
    return SeriesScore(data.series, candidates, choice, mae, scored, unscored, errors)


def choose(mae: Mapping[str, float | None]) -> str:
    """Lowest mean error; within ``TIE_PP`` of the best, no change, then the listed order."""
    values = {c: v for c, v in mae.items() if v is not None}
    if not values:
        raise ComparatorError("no candidate has a scored month; nothing to choose")
    best = min(values.values())
    for candidate in mae:
        value = mae[candidate]
        if value is not None and value - best <= TIE_PP:
            return candidate
    raise AssertionError("unreachable")


# --- the crude sensitivity: World weight from the partner sum ----------------------

CRUDE_SENSITIVITY_SLICE = "chn_crude_all_partners_2018_sensitivity"
CRUDE_SENSITIVITY_PERIODS = ("2018-03", "2018-04", "2018-05", "2018-12")
SUM_TOLERANCE = 1e-9  # relative: partner sums must equal China's World figures


def crude_sensitivity_url(period: str) -> str:
    """China's crude imports from every partner in one month (no partner filter)."""
    if period not in CRUDE_SENSITIVITY_PERIODS:
        raise ComparatorError(f"{period} is not a crude-sensitivity month")
    query = urllib.parse.urlencode(
        {
            "reporterCode": str(REPORTER_CHINA),
            "period": period.replace("-", ""),
            "cmdCode": SERIES_HS["crude"],
            "flowCode": "M",
            "includeDesc": "true",
        }
    )
    return f"{src.COMTRADE}/public/v1/preview/C/M/HS?{query}"


def crude_sensitivity_file(period: str) -> str:
    return f"preview_chn_crude_allpartners_{period.replace('-', '')}.json"


def crude_sensitivity_root() -> Path:
    return data_root() / "raw" / "tradeflows" / CRUDE_SENSITIVITY_SLICE


def crude_partner_sum(data: bytes, period: str) -> dict[str, Any]:
    """China's World crude record against the sum of its partner records in one month.

    A partner record without a weight counts as zero and is listed. The partner values
    must sum to the World value; where the World record has a weight, the partner
    weights must sum to it.
    """
    src.validate_comtrade_preview(data)
    validator_for(period)(data)
    rows = [
        row
        for row in json.loads(data)["data"]
        if _is_total_row(row) and str(row.get("cmdCode")) == SERIES_HS["crude"]
    ]
    world = [row for row in rows if row.get("partnerCode") == 0]
    partners = [row for row in rows if row.get("partnerCode") != 0]
    if len(world) != 1:
        raise ComparatorError(f"{period}: {len(world)} World crude records, expected one")
    world_kg, _ = src.net_kg(world[0])
    world_value = _row_value(world[0])
    weights = {row["partnerCode"]: src.net_kg(row)[0] for row in partners}
    if len(weights) != len(partners):
        raise ComparatorError(f"{period}: duplicate partner records")
    partner_kg = sum(kg or 0.0 for kg in weights.values())
    partner_value = sum(_row_value(row) or 0.0 for row in partners)
    if world_value is None or abs(partner_value - world_value) > SUM_TOLERANCE * world_value:
        raise ComparatorError(f"{period}: partner values do not sum to China's World value")
    if world_kg is not None and abs(partner_kg - world_kg) > SUM_TOLERANCE * world_kg:
        raise ComparatorError(f"{period}: partner weights do not sum to China's World weight")
    return {
        "world_kg": world_kg,
        "partner_sum_kg": partner_kg,
        "world_value_usd": world_value,
        "partner_value_sum_usd": partner_value,
        "partners": len(partners),
        "partners_without_weight": sorted(code for code, kg in weights.items() if kg is None),
    }


def _crude_validator(period: str) -> Callable[[bytes], None]:
    def validate(data: bytes) -> None:
        crude_partner_sum(data, period)

    return validate


def download_crude_sensitivity(
    folder: Path, fetch: Fetcher = fetch_bytes, pause: float = PAUSE_SECONDS
) -> dict[str, dict[str, object]]:
    """The four all-partner crude files with sidecars; ``manifest.json`` written last."""
    records: dict[str, dict[str, object]] = {}
    for period in CRUDE_SENSITIVITY_PERIODS:
        relative = crude_sensitivity_file(period)
        record, fetched = snapshot(
            crude_sensitivity_url(period),
            folder / relative,
            src.COMTRADE_PAGE,
            fetch=fetch,
            validate=_crude_validator(period),
        )
        records[relative] = asdict(record)
        print(f"  {'get ' if fetched else 'have'} {relative}", flush=True)
        if fetched and pause:
            time.sleep(pause)
    manifest = {"slice": CRUDE_SENSITIVITY_SLICE, "snapshot": folder.name, "files": records}
    partial = folder / "manifest.json.part"
    partial.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    partial.replace(folder / "manifest.json")
    return records


def load_crude_sensitivity(folder: Path) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """The partner sums per month, after checking every file, its URL and the manifest."""
    if not (folder / "manifest.json").exists():
        raise SnapshotError(
            f"no complete {CRUDE_SENSITIVITY_SLICE} snapshot at {folder} (no manifest.json)"
        )
    manifest_bytes = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    expected = {crude_sensitivity_file(p): p for p in CRUDE_SENSITIVITY_PERIODS}
    if manifest.get("slice") != CRUDE_SENSITIVITY_SLICE or set(manifest["files"]) != set(expected):
        raise SnapshotError(f"{folder} is not a complete {CRUDE_SENSITIVITY_SLICE} snapshot")
    listed = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    extra = {
        p
        for p in listed
        if p != "manifest.json" and not p.endswith(".source.json") and p not in expected
    }
    if extra:
        raise SnapshotError(f"{folder}: unlisted files {sorted(extra)}")
    sums: dict[str, dict[str, Any]] = {}
    hashes: dict[str, Any] = {}
    for relative, period in expected.items():
        record, data = read_verified(folder / relative)
        if record.sha256 != manifest["files"][relative]["sha256"]:
            raise SnapshotError(f"{relative} does not match the manifest")
        if record.source_url != crude_sensitivity_url(period):
            raise SnapshotError(f"{relative} was not downloaded from the planned URL")
        hashes[relative] = asdict(record)
        sums[period] = crude_partner_sum(data, period)
    provenance = {
        "snapshot": folder.name,
        "manifest_sha256": sha256_hex(manifest_bytes),
        "files": hashes,
    }
    return sums, provenance


def with_crude_partner_sums(
    by_month: Mapping[str, Mapping[tuple[str, str], Record] | None],
    sums: Mapping[str, Mapping[str, Any]],
) -> dict[str, dict[tuple[str, str], Record] | None]:
    """A copy of ``by_month`` with each weightless World crude record set to the partner sum."""
    out = {p: (dict(m) if m else None) for p, m in by_month.items()}
    for period, entry in sums.items():
        if entry["world_kg"] is not None:
            continue
        month = out.get(period)
        world = month.get(("crude", "WLD")) if month else None
        if month is None or world is None or world.net_kg is not None:
            raise ComparatorError(f"{period}: no weightless World crude record to rebuild")
        month[("crude", "WLD")] = Record(
            "crude", "WLD", period, float(entry["partner_sum_kg"]), world.value_usd, False
        )
    return out


def crude_sensitivity(
    by_month: Mapping[str, Mapping[tuple[str, str], Record] | None],
    sums: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    window = months(DEV_START, DEV_END)
    data = build_series(with_crude_partner_sums(by_month, sums))["crude"]
    result = score_series(data, window)
    in_2019 = [p for p in result.scored_months if p.startswith("2019-")]
    return {
        "months": {period: dict(entry) for period, entry in sorted(sums.items())},
        "choice": result.choice,
        "mae_pp": result.mae_pp,
        "scored_months": len(result.scored_months),
        "mae_pp_2019": {
            c: (sum(result.monthly_error_pp[c][p] for p in in_2019) / len(in_2019))
            if in_2019
            else None
            for c in result.candidates
        },
        "scored_months_2019": len(in_2019),
    }


# --- the stage-1 computation -------------------------------------------------------


def latest_snapshot(root: Path | None = None) -> Path:
    root = root or raw_root()
    complete = sorted(p for p in root.glob("*") if (p / "manifest.json").exists())
    if not complete:
        raise SnapshotError(f"no complete snapshot under {root}")
    return complete[-1]


def load_snapshot(
    folder: Path,
) -> tuple[dict[str, dict[tuple[str, str], Record] | None], dict[str, Any]]:
    """Every month file, each checked against its sidecar's sha256 and size."""
    if not (folder / "manifest.json").exists():
        raise SnapshotError(f"no complete {SLICE} snapshot at {folder} (no manifest.json)")
    manifest_bytes = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest.get("slice") != SLICE or manifest.get("last_period") != LAST_PERIOD:
        raise SnapshotError(f"{folder} is not a {SLICE} snapshot")
    expected = {relative for relative, *_ in planned_files()}
    if set(manifest["files"]) != expected:
        raise SnapshotError(f"{folder}: the manifest does not list exactly the planned files")
    listed = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    extra = {
        p
        for p in listed
        if p != "manifest.json" and not p.endswith(".source.json") and p not in expected
    }
    if extra:
        raise SnapshotError(f"{folder}: unlisted files {sorted(extra)}")
    hashes: dict[str, Any] = {}
    by_month: dict[str, dict[tuple[str, str], Record] | None] = {}
    record, data = read_verified(folder / "comtrade/partnerAreas.json")
    check_partner_codes(data)
    hashes["comtrade/partnerAreas.json"] = asdict(record)
    for period in months(FIRST_PERIOD, LAST_PERIOD):
        relative = file_name(period)
        record, data = read_verified(folder / relative)
        if record.sha256 != manifest["files"][relative]["sha256"]:
            raise SnapshotError(f"{relative} does not match the manifest")
        hashes[relative] = asdict(record)
        month = read_month(data, period)
        by_month[period] = month or None
    provenance = {
        "snapshot": folder.name,
        "manifest_sha256": sha256_hex(manifest_bytes),
        "files": hashes,
    }
    return by_month, provenance


CRUDE_SENSITIVITY_KEY = "sensitivity_crude_world_from_partner_sum"
EVEN_SPLIT_KEY = "sensitivity_combined_months_scored_on_even_split"
RECORDED_KEYS = ("window", "missing_months", "series", EVEN_SPLIT_KEY, CRUDE_SENSITIVITY_KEY)


def compute(
    by_month: Mapping[str, Mapping[tuple[str, str], Record] | None],
    crude_sums: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    window = months(DEV_START, DEV_END)
    series_data = build_series(by_month)
    frozen: dict[str, Any] = {}
    for series, data in series_data.items():
        result = score_series(data, window)
        if not result.choice:
            raise ComparatorError(f"{series}: no month in the window can be scored")
        frozen[series] = {
            "sources": list(SOURCES[series]),
            "candidates": list(result.candidates),
            "choice": result.choice,
            "mae_pp": result.mae_pp,
            "scored_months": len(result.scored_months),
            "unscored_months": result.unscored,
            "combined_jan_feb": {
                str(year): links for year, links in sorted(data.combined_links.items())
            },
            "records": data.records,
            "estimated_weight_records": data.estimated_records,
            "records_without_weight": data.no_weight,
            **(
                {
                    "partner_only_equal_jan_feb": {
                        str(year): links
                        for year, links in sorted(data.partner_only_equal_pairs.items())
                    }
                }
                if data.partner_only_equal_pairs
                else {}
            ),
            "monthly_error_pp": result.monthly_error_pp,
        }
    sensitivity: dict[str, Any] = {}
    for series, data in build_series(by_month, even_split=True).items():
        result = score_series(data, window, skip_combined=False)
        sensitivity[series] = {
            "choice": result.choice,
            "mae_pp": result.mae_pp,
            "scored_months": len(result.scored_months),
        }
    missing = [p for p, m in by_month.items() if not m]
    results: dict[str, Any] = {
        "window": {"start": DEV_START, "end": DEV_END, "months": len(window)},
        "missing_months": missing,
        "series": frozen,
        EVEN_SPLIT_KEY: sensitivity,
    }
    if crude_sums is not None:
        results[CRUDE_SENSITIVITY_KEY] = crude_sensitivity(by_month, crude_sums)
    return results


def choices(results: Mapping[str, Any]) -> dict[str, str]:
    return {series: entry["choice"] for series, entry in results["series"].items()}


def differences(new: Any, old: Any, path: str = "") -> list[str]:
    """Where two JSON values differ; numbers within ``RECORD_TOLERANCE`` agree."""
    if isinstance(new, Mapping) and isinstance(old, Mapping):
        out: list[str] = []
        for key in sorted(set(new) | set(old), key=str):
            if key not in new or key not in old:
                out.append(f"{path}/{key}: only in the {'record' if key in old else 'new run'}")
            else:
                out.extend(differences(new[key], old[key], f"{path}/{key}"))
        return out
    if isinstance(new, list) and isinstance(old, list):
        if len(new) != len(old):
            return [f"{path}: {len(new)} items, recorded {len(old)}"]
        return [
            d for i, (a, b) in enumerate(zip(new, old)) for d in differences(a, b, f"{path}/{i}")
        ]
    numbers = (int, float)
    if (
        isinstance(new, numbers)
        and isinstance(old, numbers)
        and not isinstance(new, bool)
        and not isinstance(old, bool)
    ):
        return [] if abs(new - old) <= RECORD_TOLERANCE else [f"{path}: {new!r}, recorded {old!r}"]
    return [] if new == old else [f"{path}: {new!r}, recorded {old!r}"]


def check_against_record(results: Mapping[str, Any], recorded: Mapping[str, Any]) -> list[str]:
    """Differences between a recomputation and the record, for every recorded number.

    A key the recomputation lacks (the crude sensitivity when its files are absent) is
    left unchecked; the caller decides whether that is allowed.
    """
    problems: list[str] = []
    if choices(results) != FROZEN_COMPARATOR:
        problems.append(f"recomputed choice {choices(results)} differs from {FROZEN_COMPARATOR}")
    new = json.loads(json.dumps({k: results[k] for k in RECORDED_KEYS if k in results}))
    for key in RECORDED_KEYS:
        if key in recorded and key in new:
            problems.extend(differences(new[key], recorded[key], key))
    return problems


def recorded_results(path: Path | None = None) -> dict[str, Any] | None:
    path = path or RESULTS_FILE
    if not path.exists():
        return None
    result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return result


def same_source(provenance: Mapping[str, Any], recorded: Mapping[str, Any]) -> bool:
    """The snapshot is the recorded one: same name, same file hashes, same manifest."""
    if provenance.get("snapshot") != recorded.get("snapshot"):
        return False
    if "manifest_sha256" in recorded and (
        provenance.get("manifest_sha256") != recorded["manifest_sha256"]
    ):
        return False
    return bool(provenance.get("files") == recorded.get("files"))


# --- command line ------------------------------------------------------------------


def run_choose(
    snapshot_folder: Path | None, sensitivity_folder: Path | None, write: bool
) -> dict[str, Any]:
    """Recompute, check against the record and ``FROZEN_COMPARATOR``, then maybe write.

    Without ``snapshot_folder`` the snapshot named in the record is used (the latest
    only when no record exists). Nothing is written unless every check passes.
    """
    recorded = recorded_results()
    if snapshot_folder is None:
        snapshot_folder = (
            raw_root() / recorded["source"]["snapshot"] if recorded else latest_snapshot()
        )
    if not (snapshot_folder / "manifest.json").exists():
        raise SystemExit(
            f"the snapshot {snapshot_folder} is not on this machine (no manifest.json).\n"
            f"  Copy the recorded folder there from its backup, or pass "
            f"--snapshot with its location. A fresh `download --snapshot "
            f"{snapshot_folder.name}` gives new retrieval times, so it is not the "
            f"recorded snapshot and cannot be used with --write."
        )
    by_month, provenance = load_snapshot(snapshot_folder)
    crude_sums = crude_provenance = None
    if sensitivity_folder is None:
        named = (recorded or {}).get(CRUDE_SENSITIVITY_KEY, {}).get("source", {}).get("snapshot")
        sensitivity_folder = crude_sensitivity_root() / (named or snapshot_folder.name)
    if (sensitivity_folder / "manifest.json").exists():
        crude_sums, crude_provenance = load_crude_sensitivity(sensitivity_folder)
    else:
        print(f"  crude sensitivity not checked: no snapshot at {sensitivity_folder}")
    results = compute(by_month, crude_sums)
    if crude_provenance is not None:
        results[CRUDE_SENSITIVITY_KEY]["source"] = crude_provenance
    for series, entry in results["series"].items():
        scores = ", ".join(
            f"{c} {v:.3f}" if v is not None else f"{c} -" for c, v in entry["mae_pp"].items()
        )
        print(f"  {series:9s} {entry['choice']:10s} ({scores}; {entry['scored_months']} months)")
    if CRUDE_SENSITIVITY_KEY in results:
        entry = results[CRUDE_SENSITIVITY_KEY]
        scores = ", ".join(f"{c} {v:.3f}" for c, v in entry["mae_pp"].items())
        print(f"  crude sensitivity ({scores}; {entry['scored_months']} months)")
    problems = check_against_record(results, recorded or {})
    if recorded is not None:
        if not same_source(provenance, recorded["source"]):
            if write:
                problems.append(f"{snapshot_folder} is not the recorded snapshot; not writing")
            else:
                print(f"  note: {snapshot_folder} is not the recorded snapshot")
        recorded_crude = recorded.get(CRUDE_SENSITIVITY_KEY)
        if recorded_crude and crude_provenance is not None:
            if not same_source(crude_provenance, recorded_crude.get("source", {})):
                problems.append(f"{sensitivity_folder} is not the recorded crude snapshot")
        if write and recorded_crude and crude_sums is None:
            problems.append("the record has the crude sensitivity; its snapshot is required")
    if problems:
        raise SystemExit("the recomputation disagrees with the record:\n  " + "\n  ".join(problems))
    if write:
        document = {
            "what": "Primary comparator for C1, chosen on the development window (BA1)",
            "rules": "tradeflows/comparator.py docstring; holdout plan 7.3 BA1, BA2; ADR 0038",
            "computed": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": provenance,
            **results,
        }
        partial = RESULTS_FILE.with_name(RESULTS_FILE.name + ".part")
        partial.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        partial.replace(RESULTS_FILE)
        print(f"  wrote {RESULTS_FILE}")
    return results


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    get = sub.add_parser("download", help="save the stage-1 Comtrade snapshot")
    get.add_argument(
        "--snapshot", default=today, help="snapshot folder name (default: today's UTC date)"
    )
    crude = sub.add_parser(
        "download-crude-sensitivity", help="save the four all-partner crude files"
    )
    crude.add_argument(
        "--snapshot", default=today, help="snapshot folder name (default: today's UTC date)"
    )
    run = sub.add_parser("choose", help="recompute the choice from the saved snapshot")
    run.add_argument(
        "--snapshot", type=Path, help="snapshot folder (default: the one in the record)"
    )
    run.add_argument(
        "--crude-sensitivity-snapshot",
        type=Path,
        help="crude sensitivity folder (default: the one in the record)",
    )
    run.add_argument("--write", action="store_true", help=f"rewrite {RESULTS_FILE.name}")
    args = parser.parse_args(argv)
    if args.command == "download":
        folder = raw_root() / args.snapshot
        print(folder)
        records = download(folder)
        print(f"  {len(records)} files; manifest written")
        return
    if args.command == "download-crude-sensitivity":
        folder = crude_sensitivity_root() / args.snapshot
        print(folder)
        records = download_crude_sensitivity(folder)
        print(f"  {len(records)} files; manifest written")
        return
    run_choose(args.snapshot, args.crude_sensitivity_snapshot, args.write)


if __name__ == "__main__":
    main()
