"""Snapshot the raw files for the four-commodity tables (outside git).

    uv run python -m tradeflows.commodities.download                # today's UTC date
    uv run python -m tradeflows.commodities.download --snapshot 2026-11-05

Files go to ``<data root>/raw/tradeflows/four_commodities/<snapshot>/``, each with a
``.source.json`` sidecar (URL, publisher page, retrieval time, sha256, size). A file
already in the snapshot is not fetched again, so an interrupted run can be rerun.
``manifest.json`` is written last and marks the snapshot complete. No source needs a
key. About 540 requests, two seconds apart (roughly 25 minutes, more with quota waits).

Every request passes the blindness guard first (``sources.check_comtrade_blind``,
``sources.check_psd_blind``): nothing split by partner is requested for any month from
January 2025. China's imports by origin for October 2017 to April 2022 are not
requested here: the comparator session's snapshot already holds them, and the build
reads them from there. Partner mirrors (every reporter's records with Russia or Iran)
stop at 2024; no OPEC bulletin after the 2025 edition is requested. China's wheat flour
(HS 1101) is requested as its world-total imports only, 2010 to 2024.
"""

from __future__ import annotations

import argparse
import functools
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tradeflows.commodities import (
    BLIND_PERIODS,
    BY_ORIGIN_PERIODS,
    COMMODITIES,
    COMPARATOR_PERIODS,
    M49_TO_ISO3,
    SLICE,
    WORLD_M49,
    YEARS,
    raw_dir,
)
from tradeflows.commodities import sources as src
from tradeflows.snapshot import USER_AGENT, Fetcher, Validator, fetch_bytes, snapshot

PAUSE_SECONDS = 2.0
JODI_YEARS = range(2010, 2016)  # China's Comtrade gap (2012-10 to 2015-12) and Russia's 2010-2012


@dataclass(frozen=True)
class Planned:
    relative: str
    url: str
    page: str
    validate: Validator
    body: dict[str, Any] | None = None  # a POST request's JSON body


def comtrade_monthly_name(period: str) -> str:
    return f"comtrade/monthly_{period.replace('-', '')}.json"


def comtrade_chn_exports_name(period: str) -> str:
    return f"comtrade/monthly_chn_exports_{period.replace('-', '')}.json"


def comtrade_annual_name(year: int) -> str:
    return f"comtrade/annual_{year}.json"


def comtrade_totals_name(period: str) -> str:
    return f"comtrade/totals_usa_{period.replace('-', '')}.json"


def comtrade_flour_name(period: str) -> str:
    """China's HS 1101 world-total imports: ``YYYY-MM`` monthly or ``YYYY`` annual."""
    if len(period) == 4:
        return f"comtrade/flour_chn_annual_{period}.json"
    return f"comtrade/flour_chn_{period.replace('-', '')}.json"


def gacc_index_name(year: int) -> str:
    return f"gacc/index_monthly_{year}.html"


def gacc_table_name(period: str) -> str:
    return f"gacc/table14_{period.replace('-', '')}.html"


def planned_files(current_year: int) -> list[Planned]:
    """Every file except GACC's monthly tables, whose links come from the index pages."""
    page = src.COMTRADE_PAGE
    plan = [
        Planned("comtrade/partnerAreas.json", src.COMTRADE_REFERENCE["partnerAreas.json"],
                page, src.check_partner_codes),
        Planned("comtrade/QuantityUnits.json", src.COMTRADE_REFERENCE["QuantityUnits.json"],
                page, src.check_quantity_units),
    ]  # fmt: skip
    for m49, iso3 in M49_TO_ISO3.items():
        for frequency in ("M", "A"):
            plan.append(
                Planned(
                    f"comtrade/availability_{frequency}_{iso3}.json",
                    src.comtrade_availability_url(frequency, m49),
                    page,
                    src.validate_comtrade_json,
                )
            )
    comparator = set(COMPARATOR_PERIODS)
    china = next(m49 for m49, iso3 in M49_TO_ISO3.items() if iso3 == "CHN")
    others = tuple(m49 for m49 in M49_TO_ISO3 if m49 != china)
    for period in BY_ORIGIN_PERIODS:
        if period in comparator:
            # China's imports for these months are in the comparator snapshot.
            url = src.comtrade_url("M", period, reporters=others)
            plan.append(Planned(comtrade_monthly_name(period), url, page,
                                src.validate_comtrade_preview))  # fmt: skip
            url = src.comtrade_url("M", period, reporters=(china,), flows="X")
            plan.append(Planned(comtrade_chn_exports_name(period), url, page,
                                src.validate_comtrade_preview))  # fmt: skip
        else:
            url = src.comtrade_url("M", period)
            plan.append(Planned(comtrade_monthly_name(period), url, page,
                                src.validate_comtrade_preview))  # fmt: skip
    for year in YEARS:
        url = src.comtrade_url("A", str(year))
        plan.append(Planned(comtrade_annual_name(year), url, page, src.validate_comtrade_preview))
    # China's wheat flour (HS 1101), world-total imports only, 2010-2024 (owner decision
    # B1 (b), November 12, 2026)
    for period in BY_ORIGIN_PERIODS:
        plan.append(Planned(comtrade_flour_name(period), src.comtrade_flour_url("M", period),
                            page, src.validate_comtrade_flour))  # fmt: skip
    for year in YEARS:
        plan.append(Planned(comtrade_flour_name(str(year)), src.comtrade_flour_url("A", str(year)),
                            page, src.validate_comtrade_flour))  # fmt: skip
    for partner, years in src.MIRROR_YEARS.items():
        for year in years:
            plan.append(Planned(src.comtrade_mirror_name(partner, year),
                                src.comtrade_mirror_url(partner, year), page,
                                src.validate_comtrade_preview))  # fmt: skip
    usa = next(m49 for m49, iso3 in M49_TO_ISO3.items() if iso3 == "USA")
    for period in BLIND_PERIODS:
        url = src.comtrade_url("M", period, reporters=(usa,), partners=(WORLD_M49,))
        plan.append(Planned(comtrade_totals_name(period), url, page, src.validate_comtrade_preview))
    for year in sorted({int(p[:4]) for p in BLIND_PERIODS}):
        plan.append(
            Planned(gacc_index_name(year), src.gacc_index_url(year, current_year),
                    src.GACC_PAGE, src.validate_gacc_index)
        )  # fmt: skip
    for year in JODI_YEARS:
        plan.append(Planned(f"jodi/primary_{year}.csv", src.jodi_url(year), src.JODI_PAGE,
                            src.validate_jodi))  # fmt: skip
    for commodity in COMMODITIES:
        if not commodity.psd_code:
            continue
        plan.append(
            Planned(f"psd/availability_{commodity.name}.json",
                    src.psd_availability_url(commodity.psd_code), src.PSD_PAGE,
                    src.validate_psd_availability)
        )  # fmt: skip
        plan.append(
            Planned(f"psd/query_{commodity.name}.json", src.PSD_QUERY_URL, src.PSD_PAGE,
                    src.validate_psd_query, body=src.psd_query_body(commodity.psd_code))
        )  # fmt: skip
    for series in src.EIA_NG_SERIES:
        url = src.eia_ng_url(series)
        plan.append(Planned(f"eia/{series}.html", url, url,
                            functools.partial(_validate_eia, series)))  # fmt: skip
    for edition in src.OPEC_ASB_EDITIONS:
        plan.append(Planned(src.opec_asb_name(edition), src.opec_asb_url(edition),
                            src.OPEC_ASB_PAGE, src.validate_pdf))  # fmt: skip
    plan.append(Planned("cer/conversion-tables.html", src.CER_URL, src.CER_URL, src.validate_cer))
    plan.append(
        Planned("unsd/energy_statistics_yearbook_2023_table_ii.pdf", src.UNSD_FACTORS_URL,
                src.UNSD_FACTORS_PAGE, src.validate_pdf)
    )  # fmt: skip
    for planned in plan:
        check_planned(planned)
    return plan


def _validate_eia(series: str, data: bytes) -> None:
    src.read_eia_ng(data, series)


def gacc_tables(folder: Path) -> list[Planned]:
    """Table (14) for each blind month, from the saved index pages."""
    plan = []
    for year in sorted({int(p[:4]) for p in BLIND_PERIODS}):
        links = src.gacc_table_links((folder / gacc_index_name(year)).read_bytes())
        for period in BLIND_PERIODS:
            if int(period[:4]) != year:
                continue
            month = int(period[5:7])
            if month not in links:
                raise src.SourceError(f"GACC has no table (14) link for {period} yet")
            plan.append(Planned(gacc_table_name(period), links[month], src.GACC_PAGE,
                                src.validate_gacc_table))  # fmt: skip
    return plan


def check_planned(planned: Planned) -> None:
    """The blindness guard, applied to every request before it is made."""
    if planned.url.startswith(src.COMTRADE):
        src.check_comtrade_blind(planned.url)
    if planned.relative.startswith("comtrade/flour_"):
        src.check_flour_url(planned.url)
    if planned.body is not None:
        src.check_psd_blind(planned.body)
    if planned.relative.startswith("opec/"):
        src.check_opec_blind(int(planned.relative.split("-")[1][:4]))


def post_json(url: str, body: dict[str, Any]) -> bytes:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data: bytes = response.read()
        return data


PostFetcher = Callable[[str, dict[str, Any]], bytes]


def _post_with(post: PostFetcher, body: dict[str, Any], url: str) -> bytes:
    return post(url, body)


QUOTA_WAITS = (60, 120, 300, 600, 900)  # seconds; Comtrade's keyless quota is a rolling window


def patient(fetch: Fetcher, sleep: Callable[[float], None] = time.sleep) -> Fetcher:
    """Retry a Comtrade "403 Quota Exceeded" after waiting; any other error is raised."""

    def fetch_patiently(url: str) -> bytes:
        for wait in (*QUOTA_WAITS, None):
            try:
                return fetch(url)
            except urllib.error.HTTPError as error:
                if error.code != 403 or "quota" not in str(error.reason).lower() or wait is None:
                    raise
                print(f"  quota exceeded; waiting {wait} s", flush=True)
                sleep(wait)
        raise AssertionError("unreachable")

    return fetch_patiently


def download(
    folder: Path,
    current_year: int,
    fetch: Fetcher = fetch_bytes,
    post: PostFetcher = post_json,
    pause: float = PAUSE_SECONDS,
) -> dict[str, dict[str, object]]:
    records: dict[str, dict[str, object]] = {}

    def run(plan: list[Planned]) -> None:
        for planned in plan:
            check_planned(planned)
            body = planned.body
            getter: Fetcher = (
                patient(fetch) if body is None else functools.partial(_post_with, post, body)
            )
            record, fetched = snapshot(
                planned.url, folder / planned.relative, planned.page,
                fetch=getter, validate=planned.validate,
            )  # fmt: skip
            entry: dict[str, object] = dict(asdict(record))
            if body is not None:
                entry["request_body"] = body
            records[planned.relative] = entry
            print(f"  {'get ' if fetched else 'have'} {planned.relative}", flush=True)
            if fetched and pause:
                time.sleep(pause)

    run(planned_files(current_year))
    run(gacc_tables(folder))
    manifest = {
        "slice": SLICE,
        "snapshot": folder.name,
        "gacc_current_year": current_year,
        "blind_from": BLIND_PERIODS[0],
        "files": records,
    }
    partial = folder / "manifest.json.part"
    partial.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    partial.replace(folder / "manifest.json")
    return records


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    today = datetime.now(timezone.utc)
    parser.add_argument("--snapshot", default=today.strftime("%Y-%m-%d"),
                        help="snapshot folder name (default: today's UTC date)")  # fmt: skip
    parser.add_argument("--raw", type=Path, help="raw folder (default: in the data root)")
    args = parser.parse_args(argv)
    folder = (args.raw or raw_dir()) / args.snapshot
    print(folder, flush=True)
    records = download(folder, current_year=int(args.snapshot[:4]))
    print(f"  {len(records)} files; manifest written")


if __name__ == "__main__":
    main()
