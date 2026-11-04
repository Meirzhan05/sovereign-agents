"""Build the monthly crude table from a verified raw snapshot (no network).

    uv run python -m tradeflows.build                    # latest complete 2024 snapshot
    uv run python -m tradeflows.build --snapshot 2026-11-01 --year 2024 --pinksheet <file>

Writes to ``<data root>/tradeflows/hs2709_chn_rus_usa_<year>/<snapshot>/``:

* ``crude_monthly.csv``: one row per reporter, partner, flow and month (rules in
  ``tradeflows.table`` and ``tradeflows/README.md``), with the month's Brent price from
  the saved World Bank Pink Sheet (``tradeflows.prices``) joined on the month;
* ``eia_check.csv``: EIA's monthly barrels beside the Comtrade records for the same links;
* ``summary.json``: annual totals per link (values split by basis), label counts and
  the months where an importer's zero overrides an exporter's recorded shipment;
* ``manifest.json``: the snapshot's files and hashes, the Pink Sheet's record, the
  factor, the rules and the code commit.

Every raw file, and the Pink Sheet, is checked against its recorded sha256 before it is read. Outputs are
written beside their targets and moved into place only when the whole build succeeds.
An existing build that joined a different Pink Sheet is never overwritten: the folder
is named after the trade snapshot only, so its manifest is what says which file it
holds. "Different" means a different sha256, so a byte-different re-upload of the same
edition is refused too, even if its prices are the same: the folder must name the
exact file it was built from. A folder without a manifest is an interrupted build and
may be rebuilt.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from typing import Any

from tradeflows import (
    BARRELS_PER_TONNE,
    BARRELS_PER_TONNE_SOURCE,
    COMMODITY,
    COUNTRIES,
    M49_TO_ISO3,
    YEAR,
    build_dir,
    periods,
    prices,
    slice_name,
    slice_raw_dir,
)
from tradeflows import sources as src
from tradeflows.output import git_commit, to_csv, write_outputs
from tradeflows.snapshot import SnapshotError, SnapshotRecord, data_files, verify
from tradeflows.sources import EXPORT, IMPORT, Observation, SourceError
from tradeflows.table import CONFLICT_NOTE, Row, build_table

BUILD_VERSION = "tradeflows-crude-slice-3"
RULES = [
    "The importer's record wins: if the importer filed the month its record is used, "
    "otherwise the exporter's; the losing record is kept in the other_* columns.",
    "Labels: reported (the row's own reporter's record), mirror (the partner's record), "
    "estimated (converted between tonnes and barrels, or flagged estimated by the reporter).",
    "A country that filed the month with no record for the partner is a zero; a record with "
    "no usable amount is unavailable and the other country's record is used; if neither "
    "country has a usable answer, the row is missing (blank numbers, never 0). An "
    "importer's zero that overrides an exporter's recorded shipment is noted and counted.",
    f"Tonnes and barrels convert at {BARRELS_PER_TONNE} barrels per metric ton.",
    "Values are US dollars as recorded, with the basis of the Comtrade field used: CIF "
    "(cifvalue), FOB (fobvalue) or primary (primaryValue, basis unstated). Values are "
    "never converted or filled.",
    "Countries are ISO 3166-1 alpha-3 codes; the product is HS 2709 (crude_oil).",
    "world_price_* is the month's Brent price from the saved World Bank Pink Sheet, "
    "joined on the month: USD per barrel as published, and USD per metric ton at "
    f"{BARRELS_PER_TONNE} barrels per ton (estimated, biased low for Brent). A month the "
    "edition does not publish is missing: blank, never filled. "
    "world_price_revised_in_edition and world_price_previous_upload come from the "
    "workbook's Mismatch Details sheet.",
]


SNAPSHOT_NAME = re.compile(r"\d{4}-\d{2}-\d{2}")


def latest_snapshot(raw: Path) -> Path:
    """The complete snapshot with the latest date name (``YYYY-MM-DD``).

    Folders with any other name are ignored here; pass them with ``--snapshot``.
    """
    complete = sorted(
        p
        for p in raw.glob("*")
        if SNAPSHOT_NAME.fullmatch(p.name) and (p / "manifest.json").exists()
    )
    if not complete:
        raise SnapshotError(f"no complete snapshot under {raw}; run tradeflows.download first")
    return complete[-1]


def verified_files(folder: Path, year: int) -> dict[str, dict[str, Any]]:
    """Check the manifest's year, every listed file's hash, and that nothing is unlisted."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("year") != year or manifest.get("slice") != slice_name(year):
        raise SnapshotError(
            f"{folder} holds {manifest.get('slice')} ({manifest.get('year')}), not {year}"
        )
    files: dict[str, dict[str, Any]] = manifest["files"]
    for relative, recorded in files.items():
        if asdict(verify(folder / relative)) != recorded:
            raise SnapshotError(f"{relative} sidecar differs from the manifest")
    unlisted = set(data_files(folder)) - set(files)  # paths only; listed files are hashed above
    if unlisted:
        raise SnapshotError(f"{sorted(unlisted)} in the snapshot but not in its manifest")
    return files


def read_snapshot(
    folder: Path, year: int
) -> tuple[list[Observation], set[tuple[str, str]], dict[str, str]]:
    src.check_partner_codes((folder / "comtrade/partnerAreas.json").read_bytes())
    src.check_quantity_units((folder / "comtrade/QuantityUnits.json").read_bytes())
    filed: set[tuple[str, str]] = set()
    for iso3 in M49_TO_ISO3.values():
        filed |= src.read_comtrade_availability(
            (folder / f"comtrade/availability_{iso3}.json").read_bytes()
        )
    observations: list[Observation] = []
    month_files = {}
    for period in periods(year):
        relative = f"comtrade/preview_hs2709_{period.replace('-', '')}.json"
        month = src.read_comtrade_preview((folder / relative).read_bytes(), relative)
        if any(o.period != period for o in month):
            raise src.SourceError(f"{relative} holds records for another month")
        observations += month
        month_files[period] = relative
    return observations, filed, month_files


def eia_check(
    folder: Path, observations: list[Observation], rows: list[Row], year: int
) -> list[dict[str, Any]]:
    own = {(o.reporter, o.partner, o.flow, o.period): o for o in observations}
    table = {(r.reporter, r.partner, r.flow, r.period): r for r in rows}
    out = []
    for series, (exporter, importer, _title) in src.EIA_SERIES.items():
        _, values = src.read_eia_leaf((folder / f"eia/{series}.html").read_bytes())
        for period in periods(year):
            eia = values.get(period)
            exp = own.get((exporter, importer, EXPORT, period))
            imp = own.get((importer, exporter, IMPORT, period))
            row = table[(exporter, importer, EXPORT, period)]
            out.append(
                {
                    "period": period,
                    "exporter": exporter,
                    "importer": importer,
                    "eia_series": series,
                    "eia_bbl": None if eia is None else eia * 1000,
                    "comtrade_exporter_bbl": exp.barrels if exp else None,
                    "comtrade_importer_bbl": imp.barrels if imp else None,
                    "table_status": row.status,
                    "table_bbl": row.volume_bbl,
                }
            )
    return out


def summarize(rows: list[Row]) -> dict[str, Any]:
    links: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "months_value": 0,
            "months_zero": 0,
            "months_missing": 0,
            "volume_t": 0.0,
            "volume_bbl": 0.0,
            "value_usd_by_basis": Counter(),
            "record_of": Counter(),
            "zero_overrides_shipment": [],
        }
    )
    labels: Counter[str] = Counter()
    for row in rows:
        for label in (row.volume_t_label, row.volume_bbl_label, row.value_usd_label):
            labels[label or "blank"] += 1
        if row.flow != IMPORT:
            continue  # each shipment once, from the importer's row
        link = links[f"{row.partner}->{row.reporter}"]
        link[f"months_{row.status}"] += 1
        link["record_of"][row.record_of or "none"] += 1
        for key in ("volume_t", "volume_bbl"):
            link[key] += getattr(row, key) or 0.0
        if row.value_usd:  # CIF, FOB and unstated bases are kept apart, never added
            link["value_usd_by_basis"][row.value_basis] += row.value_usd
        if CONFLICT_NOTE in row.note:
            link["zero_overrides_shipment"].append(row.period)
    return {
        "links": {
            name: {
                **link,
                "value_usd_by_basis": dict(link["value_usd_by_basis"]),
                "record_of": dict(link["record_of"]),
                "zero_overrides_shipment_count": len(link["zero_overrides_shipment"]),
            }
            for name, link in sorted(links.items())
        },
        "label_counts": dict(labels),
    }


class BuildError(Exception):
    """A build that would replace one made from different inputs."""


def check_same_pinksheet(out: Path, record: SnapshotRecord, edition: str) -> None:
    """Refuse to overwrite a build in ``out`` that joined a different Pink Sheet.

    A build from before the prices join (no ``pinksheet`` in its manifest) may be
    replaced: it holds no world price that the new build would change. So may a folder
    with no manifest, which ``write_outputs`` leaves only when a build was interrupted.
    """
    path = out / "manifest.json"
    if not path.exists():
        return
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BuildError(f"unreadable {path}: {error}") from error
    if not isinstance(old, dict):
        raise BuildError(f"{path} is not a build manifest; move or remove {out} first")
    recorded = old.get("pinksheet")
    if recorded is None:
        return
    if not isinstance(recorded, dict) or not isinstance(recorded.get("sha256"), str):
        raise BuildError(
            f"{path} records the Pink Sheet as {recorded!r}, not as a file and its sha256; "
            f"move or remove {out} first"
        )
    if recorded["sha256"] == record.sha256:
        return
    where = old.get("pinksheet_path") or str(prices.pinksheet_dir() / str(recorded.get("file")))
    raise BuildError(
        f"{out} was built with the Pink Sheet {recorded.get('file')} (edition "
        f"{old.get('pinksheet_edition')}, sha256 {recorded['sha256'][:12]}...), not "
        f"{record.file} (edition {edition}, sha256 {record.sha256[:12]}...). To rebuild "
        f"it as it was, pass --pinksheet {where}; to join the other file, move or remove "
        f"{out} first."
    )


def build(folder: Path, out: Path, year: int, pinksheet: Path) -> dict[str, Any]:
    files = verified_files(folder, year)
    pinksheet_record, sheet = prices.load_pinksheet(pinksheet)
    check_same_pinksheet(out, pinksheet_record, sheet.edition)
    observations, filed, month_files = read_snapshot(folder, year)
    rows = build_table(observations, filed, COUNTRIES, periods(year), month_files=month_files)
    brent = prices.primary_by_month(
        prices.price_rows(sheet, periods(year), pinksheet.name), COMMODITY
    )
    series = prices.primary_series(COMMODITY).header
    records = prices.join_prices([asdict(r) for r in rows], brent, series)
    check = eia_check(folder, observations, rows, year)
    summary = summarize(rows)
    commit, dirty = git_commit()
    manifest = {
        "build_version": BUILD_VERSION,
        "slice": slice_name(year),
        "year": year,
        "snapshot": str(folder),
        "raw_files": files,
        "pinksheet": asdict(pinksheet_record),
        "pinksheet_path": str(pinksheet.resolve()),
        "pinksheet_edition": sheet.edition,
        "world_price_series": series,
        "world_price_months_missing": sorted(
            p for p, r in brent.items() if r.status == prices.MISSING
        ),
        "barrels_per_tonne": BARRELS_PER_TONNE,
        "barrels_per_tonne_source": BARRELS_PER_TONNE_SOURCE,
        "world_price_usd_per_t_note": prices.BRENT_PER_T_NOTE,
        "world_price_mismatch_details": {
            "sheet_present": sheet.revisions is not None,
            "entries": sheet.mismatch_entries,
            "series_cells": {
                period: asdict(revision)
                for period, revision in sorted((sheet.revisions or {}).get(series, {}).items())
            },
        },
        "rules": RULES,
        "filed_months": sorted(f"{c} {p}" for c, p in filed if p.startswith(str(year))),
        "rows": len(rows),
        "code_commit": commit,
        "code_dirty": dirty,
    }
    outputs = {
        "crude_monthly.csv": to_csv(Row.columns() + prices.JOIN_COLUMNS, records),
        "eia_check.csv": to_csv(list(check[0]), check),
        "summary.json": json.dumps(summary, indent=2) + "\n",
        "manifest.json": json.dumps(manifest, indent=2) + "\n",
    }
    write_outputs(out, outputs)
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--snapshot", help="snapshot folder name (default: latest complete)")
    parser.add_argument("--year", type=int, default=YEAR, help=f"calendar year (default {YEAR})")
    parser.add_argument(
        "--raw", type=Path, help="slice raw folder (default: the year's folder in the data root)"
    )
    parser.add_argument(
        "--pinksheet", type=Path, help="saved World Bank Pink Sheet (default: the latest)"
    )
    args = parser.parse_args(argv)
    raw = args.raw or slice_raw_dir(args.year)
    folder = raw / args.snapshot if args.snapshot else latest_snapshot(raw)
    out = build_dir(args.year) / folder.name
    pinksheet = args.pinksheet
    if pinksheet is None:
        try:
            pinksheet = prices.latest_pinksheet(prices.pinksheet_dir())
        except SnapshotError:
            parser.exit(
                1,
                f"error: no saved Pink Sheet under {prices.pinksheet_dir()}. Save one with "
                "`uv run python -m tradeflows.prices --download`, or pass --pinksheet <file>.\n",
            )
    try:
        summary = build(folder, out, args.year, pinksheet)
    except (BuildError, SnapshotError, SourceError) as error:
        parser.exit(1, f"error: {error}\n")
    print(f"built {out}")
    for link, totals in summary["links"].items():
        print(
            f"  {link}: {totals['volume_t'] / 1e6:.2f} Mt, {totals['volume_bbl'] / 1e6:.1f} Mbbl, "
            + (
                ", ".join(
                    f"${usd / 1e9:.2f} bn {basis}"
                    for basis, usd in sorted(totals["value_usd_by_basis"].items())
                )
                or "no value"
            )
            + f"; months value/zero/missing "
            f"{totals['months_value']}/{totals['months_zero']}/{totals['months_missing']}; "
            f"zero overriding a shipment: {totals['zero_overrides_shipment_count']}"
        )


if __name__ == "__main__":
    main()
