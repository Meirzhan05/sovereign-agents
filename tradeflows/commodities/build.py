"""Build the four-commodity tables from a verified raw snapshot (no network).

    uv run python -m tradeflows.commodities.build                 # latest complete snapshot
    uv run python -m tradeflows.commodities.build --snapshot 2026-11-07

Writes to ``<data root>/tradeflows/four_commodities/<snapshot>/``:

* ``by_origin_monthly.csv``: January 2010 to December 2024, one row per reporter,
  partner (the other three countries, ``WLD``, ``ROW``), flow, commodity and month;
* ``totals_monthly.csv``: each country's total imports and exports per commodity and
  month, January 2010 to August 2026 (from 2025, totals only);
* ``summary.json``: counts by method, status and label, and every missing span;
* ``manifest.json``: the files read and their hashes, the conversion factors and their
  sources, the rules and the code commit.

Every raw file is checked against its sidecar's sha256 and size and against the
manifest; unlisted files are refused. China's imports for October 2017 to April 2022
are read from the comparator session's snapshot, hash-checked the same way. Every
Comtrade record and the PSD queries pass the blindness guard again here; so do the
OPEC files (no edition after 2025) and the GACC files (index pages and table (14) only).
Each OPEC bulletin must be the file ``sources.OPEC_ASB`` was transcribed from (pinned
sha256). China's wheat-flour files must each hold China's HS 1101 world-total imports
for one period before 2025, and nothing else. A filed period counts only for the reporters whose records were downloaded.
Build from a git checkout so the manifest records the code commit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from tradeflows.commodities import (
    BARRELS_PER_TONNE,
    BARRELS_PER_TONNE_SOURCE,
    BLIND_FROM,
    BLIND_PERIODS,
    BY_ORIGIN_PERIODS,
    COMMODITIES,
    COMPARATOR_PERIODS,
    COUNTRIES,
    FIRST_PERIOD,
    LAST_BY_ORIGIN,
    M3_GAS_PER_TONNE,
    M3_GAS_PER_TONNE_SOURCE,
    M3_PER_CUBIC_FOOT,
    M3_PER_CUBIC_FOOT_SOURCE,
    SLICE,
    TOTALS_PERIODS,
    YEARS,
    build_dir,
    comparator_dir,
    raw_dir,
)
from tradeflows.commodities import resolve as rs
from tradeflows.commodities import sources as src
from tradeflows.commodities.download import JODI_YEARS, comtrade_flour_name
from tradeflows.output import git_commit, to_csv, write_outputs
from tradeflows.snapshot import SnapshotError, data_files, read_verified

BUILD_VERSION = "tradeflows-four-commodities-3"
SNAPSHOT_NAME = re.compile(r"\d{4}-\d{2}-\d{2}")
COMPARATOR_FILE = re.compile(r"comtrade/preview_chn_imports_(\d{6})\.json")
# The only GACC pages a snapshot may hold: the bulletin index pages and table (14).
GACC_FILE = re.compile(r"gacc/(index_monthly_\d{4}|table14_\d{6})\.html")
OPEC_FILE = re.compile(r"opec/asb-(\d{4})\.pdf")
# China's wheat flour: world-total imports per month or year, to 2024 (owner decision B1 (b))
FLOUR_FILE = re.compile(
    r"comtrade/flour_chn_(20(1\d|2[0-4])(0[1-9]|1[0-2])|annual_20(1\d|2[0-4]))\.json"
)


class BuildError(Exception):
    pass


def latest_snapshot(root: Path) -> Path:
    complete = sorted(
        p for p in root.iterdir()
        if p.is_dir() and SNAPSHOT_NAME.fullmatch(p.name) and (p / "manifest.json").exists()
    )  # fmt: skip
    if not complete:
        raise BuildError(f"no complete snapshot in {root}; run tradeflows.commodities.download")
    return complete[-1]


def _load_manifest(folder: Path) -> dict[str, Any]:
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BuildError(f"unreadable manifest in {folder}: {error}") from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        raise BuildError(f"malformed manifest in {folder}")
    return manifest


def read_snapshot(folder: Path) -> tuple[dict[str, bytes], dict[str, Any]]:
    """Every listed file's bytes after checking hash, size and the manifest."""
    manifest = _load_manifest(folder)
    if manifest.get("slice") != SLICE:
        raise BuildError(f"{folder} is not a {SLICE} snapshot")
    listed = manifest["files"]
    present = set(data_files(folder))
    if present != set(listed):
        extra, absent = sorted(present - set(listed)), sorted(set(listed) - present)
        raise BuildError(f"snapshot files differ from the manifest: extra {extra}, absent {absent}")
    contents = {}
    for relative, entry in listed.items():
        record, data = read_verified(folder / relative)
        if record.sha256 != entry.get("sha256"):
            raise BuildError(f"{relative} does not match the manifest's sha256")
        if record.source_url.startswith(src.COMTRADE):
            src.check_comtrade_blind(record.source_url)
        if "request_body" in entry:
            src.check_psd_blind(entry["request_body"])
        check_file_blind(relative, record.source_url, data)
        contents[relative] = data
    return contents, manifest


def check_file_blind(relative: str, url: str, data: bytes) -> None:
    """The blindness guard for the files that are not Comtrade or PSD requests.

    OPEC: no bulletin after the 2025 edition (``sources.check_opec_blind``), named and
    fetched as planned. GACC: only the index pages and table (14), which holds China's
    total imports per commodity; a table page must read as table (14).
    """
    if relative.startswith("opec/"):
        match = OPEC_FILE.fullmatch(relative)
        if match is None:
            raise BuildError(f"unexpected OPEC file {relative}")
        edition = int(match.group(1))
        src.check_opec_blind(edition)
        if url != src.OPEC_ASB_URL.format(edition=edition):
            raise BuildError(f"{relative} was not fetched from OPEC's bulletin URL: {url}")
    if relative.startswith("comtrade/flour_"):
        if FLOUR_FILE.fullmatch(relative) is None:
            raise BuildError(f"unexpected flour file {relative}")
        src.check_flour_url(url)
        # Its records are read once, in ``assemble``, which reads every file this name
        # pattern allows and refuses any record other than China's world-total flour.
    if relative.startswith("gacc/"):
        if GACC_FILE.fullmatch(relative) is None:
            raise BuildError(f"{relative} is not a GACC index page or table (14)")
        if relative.startswith("gacc/table14_"):
            src.read_gacc_table(data, relative)  # refuses any other table


def _file(contents: dict[str, bytes], relative: str) -> bytes:
    try:
        return contents[relative]
    except KeyError:
        raise BuildError(
            f"the snapshot has no {relative}; it predates this build's sources (download "
            "a new snapshot or build an older commit)"
        ) from None


def read_comparator(folder: Path) -> tuple[dict[str, bytes], dict[str, str]]:
    """China's monthly imports by origin for the comparator months, hash-checked."""
    manifest = _load_manifest(folder)
    contents: dict[str, bytes] = {}
    hashes: dict[str, str] = {}
    wanted = {p.replace("-", "") for p in COMPARATOR_PERIODS}
    for relative, entry in manifest["files"].items():
        match = COMPARATOR_FILE.fullmatch(relative)
        if match is None or match.group(1) not in wanted:
            continue
        record, data = read_verified(folder / relative)
        if record.sha256 != entry.get("sha256"):
            raise BuildError(f"comparator {relative} does not match its manifest")
        url = record.source_url
        src.check_comtrade_blind(url)
        for needed in ("reporterCode=156&", "flowCode=M&", "partnerCode=0,643,842,364&"):
            if needed not in url:
                raise BuildError(f"comparator {relative} was not requested as expected: {url}")
        for hs in src.HS_CODES:
            if hs not in url:
                raise BuildError(f"comparator {relative} lacks HS {hs}: {url}")
        contents[relative] = data
        hashes[relative] = record.sha256
    found = {COMPARATOR_FILE.fullmatch(r).group(1) for r in contents}  # type: ignore[union-attr]
    if found != wanted:
        raise BuildError(f"comparator snapshot lacks months {sorted(wanted - found)}")
    return contents, hashes


def assemble(contents: dict[str, bytes], comparator: dict[str, bytes]) -> rs.Inputs:
    inputs = rs.Inputs()
    filed: dict[str, set[tuple[str, str]]] = {"M": set(), "A": set()}
    for iso3 in COUNTRIES:
        for frequency in ("M", "A"):
            data = _file(contents, f"comtrade/availability_{frequency}_{iso3}.json")
            filed[frequency].update(p for p in src.read_comtrade_availability(data) if p[0] == iso3)
    src.check_partner_codes(_file(contents, "comtrade/partnerAreas.json"))
    src.check_quantity_units(_file(contents, "comtrade/QuantityUnits.json"))
    # (reporter, period) whose records were downloaded: a filed period counts (a missing
    # record read as a zero) only then. From 2025 only the US's world totals were
    # requested, so another country's 2025 filing must not turn into zeros.
    downloaded: dict[str, set[tuple[str, str]]] = {"M": set(), "A": set()}
    for relative, data in sorted(contents.items()):
        name = relative.split("/")[-1]
        if not relative.startswith("comtrade/") or not re.match(r"(monthly|annual|totals)_", name):
            continue
        frequency = "A" if name.startswith("annual_") else "M"
        records = src.read_comtrade(data, relative)
        inputs.add_records(records, frequency)
        period = re.search(r"(\d{6}|\d{4})\.json$", name).group(1)  # type: ignore[union-attr]
        key = f"{period[:4]}-{period[4:]}" if len(period) == 6 else period
        if name.startswith("monthly_chn_exports_"):
            if any(r.reporter != "CHN" or r.flow != src.EXPORT for r in records):
                raise BuildError(f"{relative} holds records other than China's exports")
            inputs.files[("CHN", src.EXPORT, key)] = relative
            downloaded["M"].add(("CHN", key))
            continue
        reporters = ("USA",) if name.startswith("totals_usa_") else COUNTRIES
        if any(r.reporter not in reporters for r in records):
            raise BuildError(f"{relative} holds records of reporters it was not requested for")
        for iso3 in reporters:
            downloaded[frequency].add((iso3, key))
            for flow in (src.IMPORT, src.EXPORT):
                inputs.files.setdefault((iso3, flow, key), relative)
    # China's wheat flour (HS 1101), world-total imports, 2010-2024 (owner decision B1 (b))
    flour_names = {comtrade_flour_name(p): p for p in [*BY_ORIGIN_PERIODS, *map(str, YEARS)]}
    unread = sorted(r for r in contents if r.startswith("comtrade/flour_") and r not in flour_names)
    if unread:
        raise BuildError(f"flour files outside the planned periods: {unread}")
    if not any(r in contents for r in flour_names):
        raise BuildError(
            "the snapshot has no China wheat-flour (HS 1101) files: owner decision B1 (b), "
            "November 12, 2026, adds them from the 2026-11-12 snapshot on. Build an older "
            "snapshot from its own commit (the one its tables' manifest names)"
        )
    for relative, period in flour_names.items():
        records = src.read_comtrade_flour(_file(contents, relative), relative)
        if any(r.period != period for r in records):
            raise BuildError(f"{relative} holds a record for another period")
        inputs.add_records(records, "M" if len(period) == 7 else "A")
        inputs.flour_files[period] = relative
    for relative, data in sorted(comparator.items()):
        records = src.read_comtrade(data, f"comparator:{relative}")
        if any(r.reporter != "CHN" or r.flow != src.IMPORT for r in records):
            raise BuildError(f"comparator {relative} holds records other than China's imports")
        inputs.add_records(records, "M")
        period = COMPARATOR_FILE.fullmatch(relative).group(1)  # type: ignore[union-attr]
        inputs.files[("CHN", src.IMPORT, f"{period[:4]}-{period[4:]}")] = f"comparator:{relative}"
    # the comparator months: China's imports from the comparator, its exports from
    # monthly_chn_exports_*, the other reporters from monthly_*
    for frequency in ("M", "A"):
        target = inputs.filed_monthly if frequency == "M" else inputs.filed_annual
        target.update(filed[frequency] & downloaded[frequency])
    for period in BLIND_PERIODS:
        relative = f"gacc/table14_{period.replace('-', '')}.html"
        found, lines = src.read_gacc_table(_file(contents, relative), relative)
        if found != period:
            raise BuildError(f"{relative} holds {found}, not {period}")
        inputs.gacc[period] = lines
    for year in JODI_YEARS:
        relative = f"jodi/primary_{year}.csv"
        for jodi in src.read_jodi(_file(contents, relative), relative):
            inputs.jodi[(jodi.country, jodi.flow, jodi.period)] = jodi
    for commodity in COMMODITIES:
        if not commodity.psd_code:
            continue
        spans = src.read_psd_availability(
            _file(contents, f"psd/availability_{commodity.name}.json")
        )
        for country, country_spans in spans.items():
            inputs.psd_years[(commodity.name, country)] = country_spans
        relative = f"psd/query_{commodity.name}.json"
        for psd in src.read_psd_query(_file(contents, relative), relative):
            inputs.psd[(psd.country, psd.flow, commodity.name, psd.market_year)] = psd
    for series, (flow, commodity_name, _title) in src.EIA_NG_SERIES.items():
        relative = f"eia/{series}.html"
        for period, mmcf in src.read_eia_ng(_file(contents, relative), series).items():
            if FIRST_PERIOD <= period <= TOTALS_PERIODS[-1]:
                inputs.eia[("USA", flow, commodity_name, period)] = (mmcf, relative)
    for edition in src.OPEC_ASB_EDITIONS:
        relative = src.opec_asb_name(edition)
        src.check_opec_pdf(edition, hashlib.sha256(_file(contents, relative)).hexdigest())
    for figure in src.OPEC_ASB:
        key = (figure.country, figure.flow, figure.product, figure.year)
        if key in inputs.opec:
            raise BuildError(f"two OPEC figures for {key}")
        inputs.opec[key] = figure
    for partner, years in src.MIRROR_YEARS.items():
        for year in years:
            relative = src.comtrade_mirror_name(partner, year)
            data = _file(contents, relative)
            for mirror in src.read_comtrade_mirror(data, relative, partner, year):
                inputs.mirror[(mirror.country, mirror.flow, mirror.commodity, year)] = mirror
    src.read_cer_factor(_file(contents, "cer/conversion-tables.html"))
    src.read_cer_cubic_foot(_file(contents, "cer/conversion-tables.html"))
    return inputs


def _spans(months: list[str]) -> list[str]:
    """Consecutive months as ``first..last`` strings."""
    spans: list[list[str]] = []
    for m in sorted(months):
        if spans and rs._add_months(spans[-1][1], 1) == m:
            spans[-1][1] = m
        else:
            spans.append([m, m])
    return [a if a == b else f"{a}..{b}" for a, b in spans]


def summarize(by_origin: list[rs.Row], totals: list[dict[str, object]]) -> dict[str, Any]:
    def counts(rows: list[dict[str, object]]) -> dict[str, int]:
        c = Counter(
            f"{r['commodity']}|{r['method'] or '-'}|{r['status']}|{r['volume_t_label'] or '-'}"
            for r in rows
        )
        return dict(sorted(c.items()))

    origin_dicts = [r.__dict__ for r in by_origin]
    missing: dict[str, list[str]] = defaultdict(list)
    for r in by_origin:
        if r.status == rs.MISSING:
            missing[f"{r.commodity} {r.reporter}>{r.partner} {r.flow}"].append(r.period)
    missing_totals: dict[str, list[str]] = defaultdict(list)
    for t in totals:
        if t["status"] == rs.MISSING:
            missing_totals[f"{t['commodity']} {t['country']} {t['flow']}"].append(str(t["period"]))
    return {
        "by_origin_rows": len(by_origin),
        "totals_rows": len(totals),
        "by_origin_counts": counts(origin_dicts),
        "totals_counts": counts(totals),
        "by_origin_missing": {k: _spans(v) for k, v in sorted(missing.items())},
        "totals_missing": {k: _spans(v) for k, v in sorted(missing_totals.items())},
    }


def build(raw: Path, out_root: Path, comparator: Path) -> Path:
    contents, manifest = read_snapshot(raw)
    comparator_contents, comparator_hashes = read_comparator(comparator)
    inputs = assemble(contents, comparator_contents)
    by_origin, totals = rs.build_tables(inputs, BY_ORIGIN_PERIODS, TOTALS_PERIODS)
    for row in by_origin:
        if row.period > LAST_BY_ORIGIN:
            raise BuildError(f"by-origin row after {LAST_BY_ORIGIN}: {row}")
    summary = summarize(by_origin, totals)
    commit, dirty = git_commit()
    out_manifest = {
        "build_version": BUILD_VERSION,
        "slice": SLICE,
        "snapshot": str(raw),
        "files": {k: v["sha256"] for k, v in sorted(manifest["files"].items())},
        "comparator_snapshot": str(comparator),
        "comparator_files": comparator_hashes,
        "by_origin_months": [BY_ORIGIN_PERIODS[0], BY_ORIGIN_PERIODS[-1]],
        "totals_months": [TOTALS_PERIODS[0], TOTALS_PERIODS[-1]],
        "blind_from": BLIND_FROM,
        "blindness": (
            "No file in the snapshot holds a trade value split by partner for any month "
            f"from {BLIND_FROM}: every Comtrade request and record for those months is the "
            "world total (partnerCode 0), PSD queries ask only for attributes 57 and 88 "
            "(Imports, Exports), GACC pages are table (14), totals per commodity, partner "
            "mirrors stop at 2024 and OPEC bulletins at the 2025 edition (data to 2024)."
        ),
        "conversions": {
            "barrels_per_tonne_crude": BARRELS_PER_TONNE,
            "barrels_per_tonne_crude_source": BARRELS_PER_TONNE_SOURCE,
            "cubic_metres_gas_per_tonne": M3_GAS_PER_TONNE,
            "cubic_metres_gas_per_tonne_source": M3_GAS_PER_TONNE_SOURCE,
            "cubic_metres_per_cubic_foot": M3_PER_CUBIC_FOOT,
            "cubic_metres_per_cubic_foot_source": M3_PER_CUBIC_FOOT_SOURCE,
            "eia_units": "million cubic feet (US natural gas totals)",
            "gacc_units": "quantity in 10,000 tonnes, value in US$1,000",
            "psd_units": "1,000 metric tons",
            "jodi_units": "KTONS (1,000 metric tons) and KBBL (1,000 barrels)",
            "opec_units": "crude 1,000 b/d (times the days of the year); natural gas "
            "million standard cubic metres (reference conditions not stated)",
        },
        "rules": rs.__doc__,
        "code_commit": commit,
        "code_uncommitted_changes": dirty,
    }
    out = out_root / raw.name
    write_outputs(
        out,
        {
            "by_origin_monthly.csv": to_csv(rs.Row.columns(), [r.__dict__ for r in by_origin]),
            "totals_monthly.csv": to_csv(rs.TOTALS_COLUMNS, totals),
            "summary.json": json.dumps(summary, indent=2) + "\n",
            "manifest.json": json.dumps(out_manifest, indent=2) + "\n",
        },
    )
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--snapshot", help="snapshot folder name (default: the latest)")
    parser.add_argument("--raw", type=Path, help="raw folder (default: in the data root)")
    parser.add_argument("--out", type=Path, help="output root (default: in the data root)")
    parser.add_argument("--comparator", type=Path, help="comparator snapshot folder")
    args = parser.parse_args(argv)
    root = args.raw or raw_dir()
    try:
        raw = root / args.snapshot if args.snapshot else latest_snapshot(root)
        out = build(raw, args.out or build_dir(), args.comparator or comparator_dir())
    except (BuildError, SnapshotError, src.SourceError, src.BlindnessError) as error:
        sys.exit(f"build failed: {error}")
    print(out)
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    print(f"  {summary['by_origin_rows']} by-origin rows, {summary['totals_rows']} total rows")


if __name__ == "__main__":
    main()
