"""Monthly world prices from the World Bank Pink Sheet snapshot (no network unless asked).

    uv run python -m tradeflows.prices                     # latest saved Pink Sheet
    uv run python -m tradeflows.prices --start 2010-01 --pinksheet <file>.xlsx
    uv run python -m tradeflows.prices --download          # save today's edition first

The Pink Sheet (``CMO-Historical-Data-Monthly.xlsx``) is saved under
``<data root>/raw/pinksheet/`` as ``CMO-Historical-Data-Monthly-<YYYY-MM-DD>.xlsx`` with a
``.source.json`` sidecar (URL, publisher page, retrieval time, sha256). Its hash is
checked before it is read. ``--download`` saves a new dated copy only when that date has
none. Writes ``<data root>/tradeflows/world_prices/<snapshot date>/``:

* ``world_prices_monthly.csv``: one row per month and price series (rules below and in
  ``tradeflows/README.md``);
* ``manifest.json``: the snapshot's record, the edition, the series and their
  definitions, the conversion factors and the code commit.

Rules:

1. **Every number comes from the snapshot.** A cell the Pink Sheet marks as unavailable
   (``…``, ``...``, ``..`` or blank), and a month after the edition's latest month, is
   ``missing``: blank, never 0 and never interpolated. A published 0 would be kept as 0.
2. **Labels.** A published price is ``reported``; one the Pink Sheet's own description
   calls an estimate (Japan LNG in the edition's last two months) is ``estimated``. A
   price converted to another unit is ``estimated`` too, as converted volumes are in the
   crude table.
3. **Conversion.** Crude prices convert from US dollars per barrel to US dollars per
   metric ton at the crude table's 7.32 barrels per metric ton. Soybean and wheat
   prices are already US dollars per metric ton. Gas prices stay in US dollars per
   million British thermal units: no snapshot holds a sourced factor for tonnes of gas.
4. **Revisions.** The workbook's *Mismatch Details* sheet lists cells that differ from
   an earlier upload. Every entry, for any series, is checked against this file (one
   entry per cell, a known column and month, the current value the file holds). A
   listed cell of a chosen series is flagged ``revised_in_edition`` with the earlier
   value.
5. **Download and build check different things.** ``--download`` saves any workbook
   with the Monthly Prices and Description sheets, so a redefined edition is kept for
   a person to read. The build then refuses it until ``SERIES`` is updated.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import warnings
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from corpus import data_root
from tradeflows import BARRELS_PER_TONNE, BARRELS_PER_TONNE_SOURCE
from tradeflows.output import fmt, git_commit, to_csv, write_outputs
from tradeflows.snapshot import (
    SnapshotError,
    SnapshotRecord,
    fetch_bytes,
    read_verified,
    sidecar_path,
    snapshot,
)
from tradeflows.sources import SourceError

PINKSHEET_URL = (
    "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/"
    "related/CMO-Historical-Data-Monthly.xlsx"
)
PINKSHEET_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
PINKSHEET_STEM = "CMO-Historical-Data-Monthly"
PINKSHEET_NAME = re.compile(rf"{PINKSHEET_STEM}-(\d{{4}}-\d{{2}}-\d{{2}})\.xlsx")
PRICES_SHEET = "Monthly Prices"
DESCRIPTION_SHEET = "Description"
MISMATCH_SHEET = "Mismatch Details"
MISMATCH_HEADER = (
    "Period",
    "Commodity",
    "Current Cell",
    "Current Display",
    "Uploaded Cell",
    "Uploaded Display",
    "Difference Type",
)
MISMATCH_BLANK = "(blank)"
HEADER_ROW = 5
UNIT_ROW = 6
UNAVAILABLE = {"", "…", "...", ".."}  # the Pink Sheet's no-data marks
START = "2010-01"

BUILD_VERSION = "tradeflows-world-prices-3"

REPORTED = "reported"
ESTIMATED = "estimated"
VALUE = "value"
MISSING = "missing"
PRIMARY = "primary"
ALTERNATIVE = "alternative"

USD_PER_BBL = "USD/bbl"
USD_PER_MMBTU = "USD/mmbtu"
USD_PER_T = "USD/t"
UNIT_HEADERS = {"($/bbl)": USD_PER_BBL, "($/mmbtu)": USD_PER_MMBTU, "($/mt)": USD_PER_T}


# Sidecars known to lack a size, by sha256, with the reason. Any other sidecar must
# record one (``tradeflows.snapshot`` always does).
UNSIZED_SIDECARS = {
    "ea1c350827878ea3bbe30e3cda16a13fd3bd5b409b8458940dc94a36b5a33154": (
        "the November 1, 2026 Pink Sheet, saved with a hand-written sidecar before "
        "tradeflows.snapshot existed for it; the sha256 alone pins the file"
    ),
}


def pinksheet_dir() -> Path:
    return data_root() / "raw" / "pinksheet"


def prices_dir() -> Path:
    return data_root() / "tradeflows" / "world_prices"


@dataclass(frozen=True)
class Segment:
    """What a series measures from ``start`` (``YYYY-MM``) until the next segment.

    ``basis`` is the Description's own words for those months (its backtick degree
    mark written as °). Where it is not, ``gloss`` says why; the README lists each one.
    """

    start: str
    basis: str
    gloss: str = ""


@dataclass(frozen=True)
class Series:
    """One Pink Sheet column and the commodity it prices.

    ``description`` must appear in the Pink Sheet's own Description sheet, so a new
    edition that redefines the series stops the build until someone reads it again.
    ``segments`` restate that description month by month, earliest first. ``note`` is
    added to every row of the series.
    """

    commodity: str
    hs_codes: str
    header: str
    unit: str
    role: str
    description: str
    segments: tuple[Segment, ...]
    latest_months_estimated: int = 0
    note: str = ""


SERIES = (
    Series(
        "crude_oil",
        "2709",
        "Crude oil, Brent",
        USD_PER_BBL,
        PRIMARY,
        "Crude oil, UK Brent 38` API.",
        (Segment("1960-01", "UK Brent 38° API"),),
    ),
    Series(
        "crude_oil",
        "2709",
        "Crude oil, Dubai",
        USD_PER_BBL,
        ALTERNATIVE,
        "Crude oil, Dubai Fateh 32` API for years 1985-present; 1960-84 refer to Saudi Arabian "
        "Light, 34` API.",
        (
            Segment("1960-01", "Saudi Arabian Light, 34° API"),
            Segment("1985-01", "Dubai Fateh 32° API"),
        ),
    ),
    Series(
        "crude_oil",
        "2709",
        "Crude oil, WTI",
        USD_PER_BBL,
        ALTERNATIVE,
        "Crude oil, US, West Texas Intermediate (WTI) 40` API.",
        (Segment("1960-01", "US, West Texas Intermediate (WTI) 40° API"),),
    ),
    Series(
        "crude_oil",
        "2709",
        "Crude oil, average",
        USD_PER_BBL,
        ALTERNATIVE,
        "Crude oil, average spot price of Brent, Dubai and West Texas  Intermediate, "
        "equally weighed",
        (
            Segment(
                "1960-01",
                "average spot price of Brent, Dubai and West Texas Intermediate, equally weighed",
            ),
        ),
    ),
    Series(
        "lng",
        "271111",
        "Liquefied natural gas, Japan",
        USD_PER_MMBTU,
        PRIMARY,
        "Liquefied natural gas (Japan), LNG, import price, cif; recent two months' averages "
        "are estimates.",
        (Segment("1960-01", "LNG, import price, cif"),),
        latest_months_estimated=2,
    ),
    Series(
        "lng",
        "",
        "Natural gas, US",
        USD_PER_MMBTU,
        ALTERNATIVE,
        "Natural Gas (U.S.), spot price at Henry Hub, Louisiana",
        (Segment("1960-01", "spot price at Henry Hub, Louisiana"),),
        note=(
            "not an LNG price: Henry Hub is a US pipeline-gas hub; listed under lng only "
            "because US LNG export contracts are priced off it; no HS code"
        ),
    ),
    Series(
        "pipeline_gas",
        "271121",
        "Natural gas, Europe",
        USD_PER_MMBTU,
        PRIMARY,
        "Natural Gas (Europe), from April 2015, Netherlands Title Transfer Facility (TTF); "
        "April 2010 to March 2015, average import border price and a spot price component, "
        "including UK; during June 2000 - March 2010 prices excludes UK.",
        (
            Segment(
                "1960-01",
                "not stated in the Description",
                gloss="the Description says nothing about the months before June 2000",
            ),
            Segment("2000-06", "prices excludes UK"),
            Segment(
                "2010-04", "average import border price and a spot price component, including UK"
            ),
            Segment("2015-04", "Netherlands Title Transfer Facility (TTF)"),
        ),
    ),
    Series(
        "soybeans",
        "1201",
        "Soybeans",
        USD_PER_T,
        PRIMARY,
        "Soybeans, from January 2025, U.S. Soybeans, FOB U.S. Gulf ;January 2021-December "
        "2024, U.S Gulf Yellow Soybean #2, CIF Rotterdam; December 2007 to December 2020, "
        "U.S. No. 2 yellow meal, CIF Rotterdam; previously US origin, nearest forward.",
        (
            Segment("1960-01", "US origin, nearest forward"),
            Segment(
                "2007-12",
                "U.S. No. 2 yellow soybeans, CIF Rotterdam",
                gloss=(
                    "the Description says 'yellow meal': read as an apparent World Bank typo "
                    "and corrected, since the segments before and after are soybeans and "
                    "soybean meal has its own column and definition"
                ),
            ),
            Segment("2021-01", "U.S Gulf Yellow Soybean #2, CIF Rotterdam"),
            Segment("2025-01", "U.S. Soybeans, FOB U.S. Gulf"),
        ),
    ),
    Series(
        "wheat",
        "1001",
        "Wheat, US HRW",
        USD_PER_T,
        PRIMARY,
        "Wheat (U.S.), no. 2 hard red winter Gulf export price; June 2020 backwards, no. 1, "
        "hard red winter, ordinary protein, export price delivered at the US Gulf port for "
        "prompt or 30 days shipment",
        (
            Segment(
                "1960-01",
                "no. 1, hard red winter, ordinary protein, export price delivered at the US "
                "Gulf port for prompt or 30 days shipment",
            ),
            Segment("2020-07", "no. 2 hard red winter Gulf export price"),
        ),
    ),
    Series(
        "wheat",
        "1001",
        "Wheat, US SRW",
        USD_PER_T,
        ALTERNATIVE,
        "Wheat (U.S.), no. 2, soft red winter, export price delivered at the US Gulf port for "
        "prompt or 30 days shipment",
        (
            Segment(
                "1960-01",
                "no. 2, soft red winter, export price delivered at the US Gulf port for prompt "
                "or 30 days shipment",
            ),
        ),
    ),
)

# Conversion factors, each with its source. Prices per barrel become prices per metric
# ton by multiplying by barrels per ton; the Pink Sheet's "$/mt" is already per ton.
CONVERSIONS = {
    USD_PER_BBL: (BARRELS_PER_TONNE, BARRELS_PER_TONNE_SOURCE),
    USD_PER_T: (1.0, "The Pink Sheet's unit row: '($/mt)', US dollars per metric ton"),
}
# The bias of the crude factor for Brent. Only the litres per ton are computed, from
# Table II itself; no saved source converts API gravity to density, so the size of the
# gap for Brent is stated qualitatively.
BRENT_PER_T_NOTE = (
    "Brent per metric ton uses the UN factor for conventional crude oil of average "
    "specific gravity: 7.32 barrels or 1,164 litres per ton (Table II), about 0.86 t per "
    "cubic metre. Brent, at 38 degrees API (Pink Sheet Description), is lighter than that "
    "average, so a ton of Brent holds more than 7.32 barrels and this price per ton is "
    "biased low, by about 2.8%. Computed from the API gravity convention, specific "
    "gravity = 141.5 / (API + 131.5) = 0.835 at 38 degrees, and the 42-US-gallon barrel "
    "of 158.987 litres: 1 / (0.835 x 0.158987) = 7.53 barrels per ton, and 7.32 / 7.53 = "
    "0.972. Specific gravity is taken as tons per cubic metre; using water's density at "
    "60 F (0.999) instead changes the result by 0.1%. It is labeled estimated. Comtrade "
    "unit values per ton for light crude will sit above it by about that gap; compare "
    "per barrel where the records report barrels."
)
GAS_CONVERSION_NOTE = (
    "Gas prices stay in USD/mmbtu, the reference series' unit, so usd_per_t is blank. "
    "Gas payments convert volumes instead: bcm x tradeflows.units.MMBTU_PER_BCM (gross "
    "calorific value; accepted at TM6 stage 2, docs/research/conversion-factors-sources.md)."
)


# --- reading the workbook -------------------------------------------------------------

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_CELL = re.compile(r"([A-Z]+)(\d+)")

Cell = str | float | None


def _text(element: ET.Element) -> str:
    """The text of a string item, without phonetic runs."""
    parts = [t.text or "" for t in element.findall(f"{_MAIN}t")]
    for run in element.findall(f"{_MAIN}r"):
        parts += [t.text or "" for t in run.findall(f"{_MAIN}t")]
    return "".join(parts)


def read_sheet(data: bytes, name: str) -> dict[int, dict[str, Cell]]:
    """Cells of one worksheet by row number and column letter (standard library only).

    Text cells become ``str``, numeric cells ``float``, empty cells ``None``.
    """
    try:
        book = zipfile.ZipFile(io.BytesIO(data))
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        rels = ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))
        shared = (
            [_text(si) for si in ET.fromstring(book.read("xl/sharedStrings.xml"))]
            if "xl/sharedStrings.xml" in book.namelist()
            else []
        )
        targets = {r.get("Id"): r.get("Target", "") for r in rels.iter(f"{_PKG_REL}Relationship")}
        sheet_ids = {s.get("name"): s.get(f"{_REL}id") for s in workbook.iter(f"{_MAIN}sheet")}
        if name not in sheet_ids:
            raise SourceError(f"workbook has no sheet {name!r}")
        target = targets[sheet_ids[name]].lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        sheet = ET.fromstring(book.read(path))
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as error:
        raise SourceError(f"unreadable workbook: {error}") from error
    rows: dict[int, dict[str, Cell]] = {}
    for cell in sheet.iter(f"{_MAIN}c"):
        match = _CELL.fullmatch(cell.get("r", ""))
        if match is None:
            raise SourceError(f"cell without a reference in sheet {name!r}")
        kind = cell.get("t")
        value = cell.find(f"{_MAIN}v")
        content: Cell
        if kind == "inlineStr":
            inline = cell.find(f"{_MAIN}is")
            content = _text(inline) if inline is not None else ""
        elif value is None or value.text is None:
            content = None
        elif kind in ("str", "e"):
            content = value.text
        elif kind == "b":
            raise SourceError(f"unexpected boolean cell {cell.get('r')} in {name!r}")
        else:
            try:
                content = shared[int(value.text)] if kind == "s" else float(value.text)
            except (IndexError, ValueError) as error:
                raise SourceError(f"unreadable cell {cell.get('r')} in {name!r}") from error
        rows.setdefault(int(match.group(2)), {})[match.group(1)] = content
    return rows


@dataclass(frozen=True)
class Revision:
    """One Mismatch Details entry: the earlier upload's value for a cell, and the kind."""

    previous: float | None  # None where the earlier upload was blank
    kind: str  # the sheet's "Difference Type", e.g. "Value mismatch"


@dataclass(frozen=True)
class PinkSheet:
    edition: str  # the workbook's own "Updated on ..." date, ISO
    periods: list[str]  # every month in the sheet, ``YYYY-MM``, consecutive
    columns: dict[str, str]  # series header -> column letter
    units: dict[str, str]  # series header -> unit
    values: dict[str, dict[str, float | None]]  # series header -> period -> price
    descriptions: dict[str, str]  # series header -> the matching Description text
    # series header -> period -> the Mismatch Details entry; None if the sheet is absent
    revisions: dict[str, dict[str, Revision]] | None = None
    mismatch_entries: int = 0  # every listed difference, chosen series or not


_EDITION = re.compile(r"Updated on (\w+ \d{1,2}, \d{4})")
_PERIOD = re.compile(r"(\d{4})M(\d{2})")


def _clean(text: str) -> str:
    return " ".join(text.split())


def read_pinksheet(data: bytes, series: Iterable[Series] = SERIES) -> PinkSheet:
    """Read the chosen series from the Monthly Prices sheet, checking every assumption.

    The header must name each series exactly once with the expected unit; months must
    run consecutively; a cell must be a number or a no-data mark; and each series'
    definition must still read as recorded in ``SERIES``.
    """
    series = list(series)
    sheet = read_sheet(data, PRICES_SHEET)
    edition_match = None
    for top in range(1, HEADER_ROW):
        for cell in sheet.get(top, {}).values():
            if isinstance(cell, str) and (m := _EDITION.search(cell)):
                edition_match = m
    if edition_match is None:
        raise SourceError("the Monthly Prices sheet has no 'Updated on' date")
    edition = datetime.strptime(edition_match.group(1), "%B %d, %Y").strftime("%Y-%m-%d")

    header = sheet.get(HEADER_ROW, {})
    units_row = sheet.get(UNIT_ROW, {})
    columns: dict[str, str] = {}
    units: dict[str, str] = {}
    for s in series:
        found = [c for c, v in header.items() if isinstance(v, str) and v.strip() == s.header]
        if len(found) != 1:
            raise SourceError(f"the header names {s.header!r} {len(found)} times, not once")
        unit = UNIT_HEADERS.get(str(units_row.get(found[0], "")).strip())
        if unit != s.unit:
            raise SourceError(f"{s.header!r} is in {units_row.get(found[0])!r}, not {s.unit}")
        columns[s.header], units[s.header] = found[0], unit

    periods: list[str] = []
    period_rows: dict[str, int] = {}
    values: dict[str, dict[str, float | None]] = {s.header: {} for s in series}
    for number in sorted(n for n in sheet if n > UNIT_ROW):
        row = sheet[number]
        label = row.get("A")
        if label is None or (isinstance(label, str) and not label.strip()):
            continue
        match = _PERIOD.fullmatch(str(label).strip())
        if match is None:
            raise SourceError(f"row {number} is not a month: {label!r}")
        period = f"{match.group(1)}-{match.group(2)}"
        if periods and period != next_period(periods[-1]):
            raise SourceError(f"row {number} ({period}) does not follow {periods[-1]}")
        periods.append(period)
        period_rows[period] = number
        for s in series:
            values[s.header][period] = _price(row.get(columns[s.header]), s.header, period)
    if not periods:
        raise SourceError("the Monthly Prices sheet has no months")

    descriptions = read_descriptions(data, series)
    revisions, entries = read_revisions(data, series, sheet, period_rows)
    return PinkSheet(edition, periods, columns, units, values, descriptions, revisions, entries)


def _price(cell: Cell, header: str, period: str) -> float | None:
    if cell is None or (isinstance(cell, str) and cell.strip() in UNAVAILABLE):
        return None
    if isinstance(cell, float) and math.isfinite(cell):
        return cell
    raise SourceError(f"{header} {period}: {cell!r} is neither a price nor a no-data mark")


def read_descriptions(data: bytes, series: Iterable[Series] = SERIES) -> dict[str, str]:
    """Each series' definition, as the Description sheet states it."""
    texts = [
        _clean(cell)
        for row in read_sheet(data, DESCRIPTION_SHEET).values()
        for cell in row.values()
        if isinstance(cell, str)
    ]
    found = {}
    for s in series:
        matches = [t for t in texts if t == _clean(s.description)]
        if not matches:
            raise SourceError(
                f"the Description sheet no longer defines {s.header!r} as recorded; "
                "read the new definition and update SERIES"
            )
        found[s.header] = matches[0]
    return found


def read_revisions(
    data: bytes,
    series: Iterable[Series],
    prices_sheet: dict[int, dict[str, Cell]],
    period_rows: dict[str, int],
) -> tuple[dict[str, dict[str, Revision]] | None, int]:
    """The Mismatch Details entries for the chosen series, and the count of all entries.

    The sheet is undocumented, so every entry, for any series, is checked: the header
    row; a commodity that names exactly one Monthly Prices column (surrounding spaces
    ignored); a month of the sheet; the column letter of "Current Cell"; one entry per
    cell; and, above all, that "Current Display" is the value this file holds. Its row
    numbers are not checked; in the October 2 edition "Current Cell" is one row below
    this file's row for the month, and "Uploaded Cell" matches it. Returns ``(None, 0)``
    when the workbook has no such sheet.
    """
    try:
        sheet = read_sheet(data, MISMATCH_SHEET)
    except SourceError as error:
        if "has no sheet" in str(error):
            return None, 0
        raise
    letters = "ABCDEFG"
    header = [
        n for n, row in sheet.items() if tuple(row.get(c) for c in letters) == MISMATCH_HEADER
    ]
    if len(header) != 1:
        raise SourceError(f"the {MISMATCH_SHEET} sheet has no single header row {MISMATCH_HEADER}")
    headers: dict[str, list[str]] = {}
    for column, name in prices_sheet.get(HEADER_ROW, {}).items():
        if isinstance(name, str) and name.strip():
            headers.setdefault(name.strip(), []).append(column)
    chosen = {s.header for s in series}
    found: dict[str, dict[str, Revision]] = {h: {} for h in chosen}
    seen: set[tuple[str, str]] = set()
    entries = 0
    for number in sorted(n for n in sheet if n > header[0]):
        period_cell, commodity, current_cell, current, _, previous, kind = (
            sheet[number].get(c) for c in letters
        )
        if period_cell is None and commodity is None:
            continue
        entries += 1
        name = str(commodity or "").strip()
        where = f"{MISMATCH_SHEET} row {number} ({commodity!r} {period_cell})"
        columns = headers.get(name, [])
        if len(columns) != 1:
            raise SourceError(
                f"{where}: names {len(columns)} Monthly Prices columns, not one; "
                "read the sheet again"
            )
        match = _PERIOD.fullmatch(str(period_cell).strip())
        period = f"{match.group(1)}-{match.group(2)}" if match else ""
        if period not in period_rows:
            raise SourceError(f"{where}: not a month of the Monthly Prices sheet")
        if (name, period) in seen:
            raise SourceError(f"{where}: lists the same cell a second time")
        seen.add((name, period))
        cell = _CELL.fullmatch(str(current_cell))
        if cell is None or cell.group(1) != columns[0]:
            raise SourceError(f"{where}: {current_cell!r} is not in column {columns[0]}")
        held = _price(prices_sheet[period_rows[period]].get(columns[0]), name, period)
        listed = _display(current, where)
        if (held is None) != (listed is None) or (
            held is not None and listed is not None and not math.isclose(held, listed)
        ):
            raise SourceError(f"{where}: lists {current!r} as current but the file holds {held}")
        if name in chosen:
            found[name][period] = Revision(_display(previous, where), str(kind or ""))
    return found, entries


def _display(cell: Cell, where: str) -> float | None:
    if isinstance(cell, str) and cell.strip() == MISMATCH_BLANK:
        return None
    if isinstance(cell, float) and math.isfinite(cell):
        return cell
    raise SourceError(f"{where}: {cell!r} is neither a number nor {MISMATCH_BLANK!r}")


_MONTH = re.compile(r"(\d{4})-(\d{2})")


def check_month(text: str) -> str:
    """``text`` if it is a real ``YYYY-MM`` month (month 01 to 12), else ValueError."""
    match = _MONTH.fullmatch(text)
    if match is None or not 1 <= int(match.group(2)) <= 12:
        raise ValueError(f"not a month (YYYY-MM, month 01 to 12): {text!r}")
    return text


def next_period(period: str) -> str:
    year, month = int(period[:4]), int(period[5:])
    return f"{year + month // 12}-{month % 12 + 1:02d}"


def month_range(start: str, end: str) -> list[str]:
    """Every month from ``start`` to ``end``, both included; ``start`` must not be later."""
    check_month(start)
    check_month(end)
    if start > end:
        raise ValueError(f"the first month {start} is after the last month {end}")
    out = [start]
    while out[-1] < end:
        out.append(next_period(out[-1]))
    return out


# --- the price table ------------------------------------------------------------------


def usd_per_bbl_to_usd_per_t(price: float, factor: float = BARRELS_PER_TONNE) -> float:
    """A price per barrel times barrels per metric ton is a price per metric ton."""
    return price * factor


@dataclass(frozen=True)
class PriceRow:
    period: str
    commodity: str
    hs_codes: str
    series: str
    role: str
    status: str
    price: float | None
    unit: str
    price_label: str
    usd_per_t: float | None
    usd_per_t_label: str
    usd_per_bbl: float | None
    usd_per_bbl_label: str
    basis: str
    revised_in_edition: str  # "yes" if Mismatch Details lists this cell, else ""
    previous_upload_price: float | None  # the earlier upload's value it lists
    source: str
    source_file: str
    note: str

    @staticmethod
    def columns() -> list[str]:
        return [f.name for f in fields(PriceRow)]


def basis_for(s: Series, period: str) -> str:
    current = ""
    for segment in s.segments:
        if segment.start <= period:
            current = segment.basis
    return current


def price_rows(
    sheet: PinkSheet,
    months: Iterable[str],
    source_file: str,
    series: Iterable[Series] = SERIES,
) -> list[PriceRow]:
    """One row per month and series, in month order, the primary series first."""
    series = sorted(series, key=lambda s: (s.commodity, s.role != PRIMARY))
    first, latest = sheet.periods[0], sheet.periods[-1]
    # "Recent two months" are the edition's last two months, published or not, so a
    # month marked unavailable at the end does not move the label to an earlier month.
    estimated = {
        s.header: set(sheet.periods[-s.latest_months_estimated :])
        if s.latest_months_estimated
        else set()
        for s in series
    }
    revisions = sheet.revisions or {}
    out = []
    for period in months:
        for s in series:
            price = sheet.values[s.header].get(period)
            revision = revisions.get(s.header, {}).get(period)
            notes = []
            if period < first:
                notes.append(f"before this edition's first month ({first})")
            elif period > latest:
                notes.append(f"after this edition's latest month ({latest})")
            elif price is None:
                notes.append("the Pink Sheet marks this month as unavailable")
            label = (
                "" if price is None else ESTIMATED if period in estimated[s.header] else REPORTED
            )
            if period in estimated[s.header] and price is not None:
                notes.append("the Pink Sheet describes the latest two months as estimates")
            usd_per_t: float | None = None
            usd_per_bbl: float | None = None
            per_t_label = per_bbl_label = ""
            if price is not None and s.unit == USD_PER_BBL:
                usd_per_bbl, per_bbl_label = price, label
                usd_per_t, per_t_label = usd_per_bbl_to_usd_per_t(price), ESTIMATED
            elif price is not None and s.unit == USD_PER_T:
                usd_per_t, per_t_label = price, label
            if s.unit == USD_PER_MMBTU and price is not None:
                notes.append("no sourced factor to tonnes")
            if revision is not None:
                earlier = MISMATCH_BLANK if revision.previous is None else fmt(revision.previous)
                notes.append(f"{MISMATCH_SHEET}: {revision.kind}, earlier upload {earlier}")
            if s.note:
                notes.append(s.note)
            out.append(
                PriceRow(
                    period=period,
                    commodity=s.commodity,
                    hs_codes=s.hs_codes,
                    series=s.header,
                    role=s.role,
                    status=MISSING if price is None else VALUE,
                    price=price,
                    unit=s.unit,
                    price_label=label,
                    usd_per_t=usd_per_t,
                    usd_per_t_label=per_t_label,
                    usd_per_bbl=usd_per_bbl,
                    usd_per_bbl_label=per_bbl_label,
                    basis=basis_for(s, period),
                    revised_in_edition="yes" if revision else "",
                    previous_upload_price=revision.previous if revision else None,
                    source=(
                        f"World Bank Pink Sheet, {PRICES_SHEET}, '{s.header}' "
                        f"(column {sheet.columns[s.header]}), edition of {sheet.edition}"
                    ),
                    source_file=source_file,
                    note="; ".join(notes),
                )
            )
    return out


# --- joining prices to a monthly table ------------------------------------------------

JOIN_COLUMNS = [
    "world_price_series",
    "world_price_status",
    "world_price_usd_per_bbl",
    "world_price_usd_per_bbl_label",
    "world_price_usd_per_t",
    "world_price_usd_per_t_label",
    "world_price_revised_in_edition",
    "world_price_previous_upload",
]


def primary_series(commodity: str, series: Iterable[Series] = SERIES) -> Series:
    found = [s for s in series if s.commodity == commodity and s.role == PRIMARY]
    if len(found) != 1:
        raise ValueError(f"{commodity} has {len(found)} primary price series, not one")
    return found[0]


def primary_by_month(rows: Iterable[PriceRow], commodity: str) -> dict[str, PriceRow]:
    found: dict[str, PriceRow] = {}
    for row in rows:
        if row.commodity == commodity and row.role == PRIMARY:
            if row.period in found:
                raise SourceError(f"two primary {commodity} prices for {row.period}")
            found[row.period] = row
    return found


def join_prices(
    records: Iterable[dict[str, Any]], prices: dict[str, PriceRow], series: str
) -> list[dict[str, Any]]:
    """Add the month's world price to each record (a dict with a ``period``).

    A month with no published price gets status ``missing`` and blank numbers, the
    same as a month the price table does not cover. ``world_price_previous_upload`` is
    the earlier upload's value in the series' own unit, where Mismatch Details lists one.
    """
    out = []
    for record in records:
        price = prices.get(record["period"])
        out.append(
            {
                **record,
                "world_price_series": series,
                "world_price_status": price.status if price else MISSING,
                "world_price_usd_per_bbl": price.usd_per_bbl if price else None,
                "world_price_usd_per_bbl_label": price.usd_per_bbl_label if price else "",
                "world_price_usd_per_t": price.usd_per_t if price else None,
                "world_price_usd_per_t_label": price.usd_per_t_label if price else "",
                "world_price_revised_in_edition": price.revised_in_edition if price else "",
                "world_price_previous_upload": price.previous_upload_price if price else None,
            }
        )
    return out


# --- snapshots ------------------------------------------------------------------------


def latest_pinksheet(folder: Path) -> Path:
    """The saved Pink Sheet with the latest date in its name and a sidecar.

    A file without a sidecar is an interrupted download: skipped, with a warning.
    """
    saved = []
    for path in sorted(folder.glob(f"{PINKSHEET_STEM}-*.xlsx")):
        if not PINKSHEET_NAME.fullmatch(path.name):
            continue
        if not sidecar_path(path).exists():
            warnings.warn(f"skipping {path}: no sidecar (an interrupted download?)", stacklevel=2)
            continue
        saved.append(path)
    if not saved:
        raise SnapshotError(f"no saved Pink Sheet under {folder}; run with --download")
    return saved[-1]


def snapshot_date(path: Path) -> str:
    match = PINKSHEET_NAME.fullmatch(path.name)
    if match is None:
        raise SnapshotError(f"{path.name} is not named {PINKSHEET_STEM}-YYYY-MM-DD.xlsx")
    return match.group(1)


def load_pinksheet(path: Path) -> tuple[SnapshotRecord, PinkSheet]:
    """Check the saved file against its sidecar, then parse the bytes that were checked."""
    record, data = read_verified(path, UNSIZED_SIDECARS)
    return record, read_pinksheet(data)


def validate_pinksheet(data: bytes) -> None:
    """Whether the bytes are a Pink Sheet workbook at all; nothing about its contents.

    The series definitions are checked when the file is built, not here, so an edition
    that redefines a series is still saved for a person to read.
    """
    for name in (PRICES_SHEET, DESCRIPTION_SHEET):
        read_sheet(data, name)


def download_pinksheet(folder: Path, date: str, fetch: Any = fetch_bytes) -> tuple[Path, bool]:
    """Save the current edition as ``<stem>-<date>.xlsx`` unless that date is saved."""
    target = folder / f"{PINKSHEET_STEM}-{date}.xlsx"
    _, fetched = snapshot(
        PINKSHEET_URL,
        target,
        PINKSHEET_PAGE,
        fetch=fetch,
        validate=validate_pinksheet,
        unsized=UNSIZED_SIDECARS,
    )
    return target, fetched


# --- build ----------------------------------------------------------------------------


def manifest(
    record: SnapshotRecord, sheet: PinkSheet, months: list[str], rows: list[PriceRow]
) -> dict[str, Any]:
    commit, dirty = git_commit()
    return {
        "build_version": BUILD_VERSION,
        "pinksheet": asdict(record),
        "edition": sheet.edition,
        "edition_latest_month": sheet.periods[-1],
        "months": [months[0], months[-1]] if months else [],
        "series": [
            {
                "commodity": s.commodity,
                "hs_codes": s.hs_codes,
                "series": s.header,
                "column": sheet.columns[s.header],
                "unit": s.unit,
                "role": s.role,
                "note": s.note,
                "pinksheet_description": sheet.descriptions[s.header],
                "segments": [asdict(segment) for segment in s.segments],
            }
            for s in SERIES
        ],
        "conversions": {
            f"{unit} to {USD_PER_T}": {
                "factor": factor,
                "source": source,
                **({"note": BRENT_PER_T_NOTE} if unit == USD_PER_BBL else {}),
            }
            for unit, (factor, source) in CONVERSIONS.items()
        },
        "gas": GAS_CONVERSION_NOTE,
        "mismatch_details": {
            "sheet_present": sheet.revisions is not None,
            "entries": sheet.mismatch_entries,
            "chosen_series_cells": {
                header: {period: asdict(r) for period, r in by_period.items()}
                for header, by_period in (sheet.revisions or {}).items()
                if by_period
            },
        },
        "unsized_sidecar_reason": UNSIZED_SIDECARS.get(record.sha256, ""),
        "rows": len(rows),
        "missing_rows": sum(r.status == MISSING for r in rows),
        "code_commit": commit,
        "code_dirty": dirty,
    }


def build(path: Path, out: Path, start: str = START, end: str | None = None) -> list[PriceRow]:
    record, sheet = load_pinksheet(path)
    months = month_range(start, end or sheet.periods[-1])
    rows = price_rows(sheet, months, path.name)
    outputs = {
        "world_prices_monthly.csv": to_csv(PriceRow.columns(), [asdict(r) for r in rows]),
        "manifest.json": json.dumps(manifest(record, sheet, months, rows), indent=2) + "\n",
    }
    write_outputs(out, outputs)
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--pinksheet", type=Path, help="saved file (default: the latest)")
    parser.add_argument("--start", default=START, help=f"first month (default {START})")
    parser.add_argument("--end", help="last month (default: the edition's latest month)")
    parser.add_argument(
        "--download",
        action="store_true",
        help="save today's edition first (UTC date), unless today's copy exists",
    )
    args = parser.parse_args(argv)
    folder = pinksheet_dir()
    try:
        if args.download:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            target, fetched = download_pinksheet(folder, today)
            print(f"{'saved' if fetched else 'have'} {target}")
        path = args.pinksheet or latest_pinksheet(folder)
        out = prices_dir() / snapshot_date(path)
        rows = build(path, out, args.start, args.end)
    except (SourceError, SnapshotError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")
    print(f"built {out}: {len(rows)} rows, {sum(r.status == MISSING for r in rows)} missing")
    for commodity in sorted({r.commodity for r in rows}):
        primary = [r for r in rows if r.commodity == commodity and r.role == PRIMARY]
        latest = [r for r in primary if r.status == VALUE][-1:]
        if latest:
            r = latest[0]
            print(f"  {commodity}: {r.series}, {r.period} {fmt(r.price)} {r.unit}")


if __name__ == "__main__":
    main()
