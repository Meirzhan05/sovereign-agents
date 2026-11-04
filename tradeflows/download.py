"""Snapshot the raw files for the crude slice (outside git).

    uv run python -m tradeflows.download                 # today's snapshot (UTC date)
    uv run python -m tradeflows.download --snapshot 2026-11-01 --year 2024

Files go to ``<data root>/raw/tradeflows/hs2709_chn_rus_usa_<year>/<snapshot>/``, each with a
``.source.json`` sidecar (URL, publisher page, retrieval time, sha256). A file already
in the snapshot is not fetched again, so an interrupted run can simply be rerun.
``manifest.json`` is written last and marks the snapshot complete. No source here
needs a key. About 20 requests, two seconds apart.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from tradeflows import M49_TO_ISO3, YEAR, periods, slice_name, slice_raw_dir
from tradeflows import sources as src
from tradeflows.snapshot import Fetcher, Validator, fetch_bytes, snapshot

PAUSE_SECONDS = 2.0


def planned_files(year: int = YEAR) -> list[tuple[str, str, str, Validator]]:
    """(relative path, URL, publisher page, validator) for every file in a snapshot."""
    plan: list[tuple[str, str, str, Validator]] = []
    reference_checks: dict[str, Validator] = {
        "partnerAreas.json": src.check_partner_codes,
        "QuantityUnits.json": src.check_quantity_units,
    }
    for name, url in src.COMTRADE_REFERENCE.items():
        plan.append((f"comtrade/{name}", url, src.COMTRADE_PAGE, reference_checks[name]))
    for m49, iso3 in M49_TO_ISO3.items():
        plan.append(
            (
                f"comtrade/availability_{iso3}.json",
                src.comtrade_availability_url(m49),
                src.COMTRADE_PAGE,
                src.validate_comtrade_json,
            )
        )
    for period in periods(year):
        plan.append(
            (
                f"comtrade/preview_hs2709_{period.replace('-', '')}.json",
                src.comtrade_preview_url(period),
                src.COMTRADE_PAGE,
                src.validate_comtrade_preview,
            )
        )
    for series in src.EIA_SERIES:
        url = src.EIA_LEAF.format(series=series)
        plan.append((f"eia/{series}.html", url, url, src.validate_eia_leaf))
    plan.append(
        (
            "unsd/energy_statistics_yearbook_2023_table_ii.pdf",
            src.UNSD_FACTORS_URL,
            src.UNSD_FACTORS_PAGE,
            src.validate_pdf,
        )
    )
    return plan


def download(
    folder: Path, year: int = YEAR, fetch: Fetcher = fetch_bytes, pause: float = PAUSE_SECONDS
) -> dict[str, dict[str, object]]:
    records: dict[str, dict[str, object]] = {}
    for relative, url, page, validate in planned_files(year):
        record, fetched = snapshot(url, folder / relative, page, fetch=fetch, validate=validate)
        records[relative] = asdict(record)
        print(f"  {'get ' if fetched else 'have'} {relative}")
        if fetched and pause:
            time.sleep(pause)
    manifest = {"slice": slice_name(year), "year": year, "snapshot": folder.name, "files": records}
    partial = folder / "manifest.json.part"
    partial.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    partial.replace(folder / "manifest.json")
    return records


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--snapshot",
        default=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        help="snapshot folder name (default: today's UTC date)",
    )
    parser.add_argument("--year", type=int, default=YEAR, help=f"calendar year (default {YEAR})")
    parser.add_argument(
        "--raw", type=Path, help="slice raw folder (default: the year's folder in the data root)"
    )
    args = parser.parse_args(argv)
    folder = (args.raw or slice_raw_dir(args.year)) / args.snapshot
    print(folder)
    records = download(folder, args.year)
    print(f"  {len(records)} files; manifest written")


if __name__ == "__main__":
    main()
