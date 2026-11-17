"""Build the world-inputs file of one window for configuration version 11 (Milestone 6).

    uv run python -m tradeflows.world_inputs --window development --download-legal
    uv run python -m tradeflows.world_inputs --window development
    uv run python -m tradeflows.world_inputs --name trial --kind development \\
        --warmup 2021-07:2021-12 --run 2022-01:2022-04 --base 2020-07:2021-06

Reads the built four-commodity tables (``totals_monthly.csv``, ``by_origin_monthly.csv``),
the world prices (``world_prices_monthly.csv`` and its manifest), the legal texts saved
by ``--download-legal`` and, for holdout windows, the holdout event table. Conversion
factors and payments come from ``tradeflows.units`` (stage-2 record). Writes
``<data root>/world_inputs/world_inputs_<window>_<build date>.json`` (``SOVEREIGN_DATA_DIR``
sets the data root). No network except ``--download-legal``.

What the file holds (ADRs 0041-0045 as accepted November 7, amended November 8, 2026;
rules in ``tradeflows/README.md``, section "World inputs"):

* need and sell amount per country, series and round month ``t``: the country's total
  imports and exports of month ``t-1`` (ADR 0043 Decision 2, S2); Russia's and Iran's
  energy totals from 2025, which the table lacks, are filled by ``energy_fill`` (owner
  decision B2);
* ``W(t-1)`` per series and round month: the Pink Sheet primary series of month ``t-1``
  (ADR 0041 Decision 2), with the soybean basis break labeled;
* the size ladder (ADR 0041 Decision 4), the price band (Decision 3), the transport
  half-spread ``tau_k`` (ADR 0042 Decision 2) and, for holdout windows, ``g_k`` (ADR 0042
  Decision 6);
* the starting treasury per country (ADR 0041 Decision 7 as amended November 8);
* storage capacity per country and series, gas shared (ADR 0045);
* the access table, one row per directed pair, series and round month that is not
  plain open (ADR 0042 Decision 5);
* the conversion factors used (``tradeflows.units``; provisional while that record is
  proposed), and every provisional value with its reason.

Every value is a *cell*: ``value``, ``unit``, ``label`` (``reported``, ``mirror``,
``estimated`` or ``provisional``) and ``source``; a provisional cell also has a
``reason``. ``provisional_count`` counts the provisional cells. A holdout run must refuse
to start while it is above zero (owner decision, November 9, 2026).

Months the file may read: the base months, and month ``t-1`` for every round ``t``. A
round's cell never reads month ``t`` or later.
"""

from __future__ import annotations

import argparse
import csv
import functools
import gzip
import hashlib
import html
import io
import json
import re
import statistics
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from typing import Any

from corpus import data_root
from tradeflows import energy_fill, pipeline_spread, seasonal, units, wasde
from tradeflows.commodities import month_range
from tradeflows.commodities import sources as commodity_sources
from tradeflows.events import EVENTS_FILE, Event, load_events, table_identity
from tradeflows.output import git_commit
from tradeflows.snapshot import USER_AGENT, SnapshotError, read_verified, sha256_hex, snapshot

FORMAT = "sovereign-agents-world-inputs-1"
CONFIG_VERSION = 11

COUNTRIES = ("CHN", "USA", "RUS", "IRN")
WORLD = "W"  # the passive world market (ADR 0042)
NODES = (*COUNTRIES, WORLD)
CRUDE, LNG, PIPELINE_GAS, SOYBEANS, WHEAT = "crude_oil", "lng", "pipeline_gas", "soybeans", "wheat"
SERIES = (CRUDE, LNG, PIPELINE_GAS, SOYBEANS, WHEAT)
GAS = (LNG, PIPELINE_GAS)
STORAGE_GROUPS = {CRUDE: (CRUDE,), "gas": GAS, SOYBEANS: (SOYBEANS,), WHEAT: (WHEAT,)}
HS_TO_SERIES = {
    "2709": CRUDE,
    "271111": LNG,
    "271121": PIPELINE_GAS,
    "1201": SOYBEANS,
    "1001": WHEAT,
}

REPORTED, MIRROR, ESTIMATED, PROVISIONAL = "reported", "mirror", "estimated", "provisional"
LABELS = (REPORTED, MIRROR, ESTIMATED, PROVISIONAL)
LABEL_RANK = {REPORTED: 0, MIRROR: 1, ESTIMATED: 2, PROVISIONAL: 3}

# Units of ADR 0041 Decision 1. Flows: crude as a rate for the month (kb/d), gas and
# grains as monthly volumes. Stocks and capacities: crude in kb (a volume).
FLOW_UNIT = {CRUDE: "kb/d", LNG: "bcm", PIPELINE_GAS: "bcm", SOYBEANS: "kt", WHEAT: "kt"}
STOCK_UNIT = {CRUDE: "kb", "gas": "bcm", SOYBEANS: "kt", WHEAT: "kt"}
MILLION_USD = "USD million"

DEVELOPMENT, HOLDOUT, COMPARISON = "development", "holdout", "comparison"
KINDS = (DEVELOPMENT, HOLDOUT, COMPARISON)
DEVELOPMENT_SPAN = ("2019-01", "2022-04")  # TM1: development-window months
LADDER_SPAN = ("2019-01", "2022-04")  # ADR 0041 Decision 4
MARGIN_YEARS = (2015, 2021)  # ADR 0042 Decision 2
LADDER_STEPS, LADDER_RATIO = 4, 3
BAND_MULTIPLES = (0.65, 0.82, 1.00, 1.18, 1.35)  # ADR 0041 Decision 3, owner November 15, 2026

TOTALS_FILE = "totals_monthly.csv"
BY_ORIGIN_FILE = "by_origin_monthly.csv"
PRICES_FILE = "world_prices_monthly.csv"


class BuildError(Exception):
    pass


# --- months ------------------------------------------------------------------------------


def previous_month(month: str) -> str:
    year, number = int(month[:4]), int(month[5:7])
    return f"{year - 1:04d}-12" if number == 1 else f"{year:04d}-{number - 1:02d}"


def days_in(month: str) -> int:
    return units.days_in_month(month)


def _span(text: str) -> list[str]:
    """``YYYY-MM:YYYY-MM`` (or one month) as the list of months."""
    first, _, last = text.partition(":")
    months = month_range(first, last or first)
    if not months:
        raise BuildError(f"empty month span {text!r}")
    return months


# --- the window --------------------------------------------------------------------------


@dataclass(frozen=True)
class Window:
    name: str
    kind: str
    warmup: tuple[str, ...]
    run: tuple[str, ...]
    base: tuple[str, ...]

    @property
    def rounds(self) -> tuple[str, ...]:
        return (*self.warmup, *self.run)

    @property
    def run_length(self) -> int:
        """Rounds in the run, warm-up included: every round draws on the treasury."""
        return len(self.rounds)

    def check(self) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", self.name):
            raise BuildError(f"window name {self.name!r}: lower-case letters, digits, - and _")
        if self.kind not in KINDS:
            raise BuildError(f"window kind {self.kind!r}: one of {', '.join(KINDS)}")
        for label, months in (("warm-up", self.warmup), ("run", self.run), ("base", self.base)):
            if not months:
                raise BuildError(f"the window has no {label} months")
            if list(months) != month_range(months[0], months[-1]):
                raise BuildError(f"the {label} months are not consecutive")
        if month_range(self.warmup[0], self.run[-1]) != list(self.rounds):
            raise BuildError("the run months must follow the warm-up months directly")
        if self.base[-1] >= self.warmup[0]:
            raise BuildError("every base month must come before the first warm-up month")
        if self.kind == DEVELOPMENT and not (
            DEVELOPMENT_SPAN[0] <= previous_month(self.rounds[0])
            and self.rounds[-1] <= DEVELOPMENT_SPAN[1]
        ):
            raise BuildError(
                f"a development window's rounds and their t-1 months lie in "
                f"{DEVELOPMENT_SPAN[0]} to {DEVELOPMENT_SPAN[1]} (TM1)"
            )
        if self.kind != HOLDOUT and self.rounds[-1] >= "2025-01":
            raise BuildError("only a holdout window may reach 2025 or later")

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "warmup": [self.warmup[0], self.warmup[-1]],
            "run": [self.run[0], self.run[-1]],
            "base": [self.base[0], self.base[-1]],
            "rounds": list(self.rounds),
            "run_length": self.run_length,
            "run_length_definition": (
                "the number of rounds the engine plays, warm-up rounds included "
                f"({len(self.warmup)} warm-up + {len(self.run)} run = {self.run_length}); "
                "one round per month"
            ),
            "base_definition": (
                "the months before the first warm-up month that size the treasury and the "
                "storage capacities (ADR 0041 Decision 7, ADR 0045 Decision 2)"
            ),
        }


def _window(name: str, kind: str, warmup: str, run: str, base: str) -> Window:
    return Window(name, kind, tuple(_span(warmup)), tuple(_span(run)), tuple(_span(base)))


# The owner's November 9, 2026 development window for the Milestone 6 timed run, and the
# holdout window of plan 1.0 (warm-up July - December 2024, test January 2025 - August 2026).
PRESETS = {
    "development": _window(
        "development", DEVELOPMENT, "2021-07:2021-12", "2022-01:2022-04", "2020-07:2021-06"
    ),
    "holdout": _window("holdout", HOLDOUT, "2024-07:2024-12", "2025-01:2026-08", "2023-07:2024-06"),
}


# --- cells -------------------------------------------------------------------------------


def cell(
    value: Any, unit: str, label: str, source: str, reason: str = "", **extra: Any
) -> dict[str, Any]:
    """One value with its unit, label and source; a provisional one needs a reason."""
    if label not in LABELS:
        raise BuildError(f"unknown label {label!r}")
    if label == PROVISIONAL and not reason:
        raise BuildError(f"a provisional cell needs a reason: {source}")
    if label != PROVISIONAL and value is None:
        raise BuildError(f"only a provisional cell may have no value: {source}")
    out: dict[str, Any] = {"value": value, "unit": unit, "label": label, "source": source}
    if reason:
        out["reason"] = reason
    out.update(extra)
    return out


def worst(labels: Iterable[str]) -> str:
    return max(labels, key=LABEL_RANK.__getitem__, default=ESTIMATED)


def _round(value: float, places: int = 6) -> float:
    return float(Decimal(repr(value)).quantize(Decimal(1).scaleb(-places), ROUND_HALF_EVEN))


def one_significant_figure(value: float) -> float:
    if value <= 0:
        raise BuildError("the ladder's top step must be positive")
    exponent = Decimal(repr(value)).adjusted()
    rounded = Decimal(repr(value)).scaleb(-exponent).quantize(Decimal(1), ROUND_HALF_EVEN)
    return float(rounded.scaleb(exponent))


# --- reading inputs ----------------------------------------------------------------------


@dataclass
class Sources:
    """Where the inputs are; every file read is hashed into ``read``."""

    tables: Path  # a four-commodity build folder
    prices: Path  # a world-prices build folder
    legal: Path  # the folder ``--download-legal`` saves into
    events: Path = EVENTS_FILE
    seasonal: Path | None = None  # a seasonal-profile download folder (ADR 0043 Decision 5)
    pipeline_spread: Path | None = None  # pipeline-gas CIF/FOB records (ADR 0042 Decision 2)
    read: dict[str, dict[str, Any]] = field(default_factory=dict)

    def load(self, path: Path, role: str) -> bytes:
        try:
            data = path.read_bytes()
        except OSError as error:
            raise BuildError(f"cannot read {path}: {error}") from error
        self.read[shown(path)] = {"role": role, "sha256": sha256_hex(data), "bytes": len(data)}
        return data

    def load_verified(self, path: Path, role: str) -> tuple[str, bytes]:
        """A snapshot file checked against its sidecar; returns (source URL, bytes)."""
        try:
            record, data = read_verified(path)
        except SnapshotError as error:
            raise BuildError(str(error)) from error
        self.read[shown(path)] = {
            "role": role,
            "sha256": record.sha256,
            "bytes": len(data),
            "source_url": record.source_url,
            "retrieved": record.retrieved,
        }
        return record.source_url, data


def shown(path: Path) -> str:
    """A path as recorded: relative to the data root (``<data>/...``) when inside it."""
    try:
        return "<data>/" + path.resolve().relative_to(data_root().resolve()).as_posix()
    except ValueError:
        return str(path)


def _csv(data: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"))))


def _float(text: str) -> float | None:
    return float(text) if text not in ("", None) else None


class Totals:
    """``totals_monthly.csv``, read only at the months the window allows."""

    def __init__(
        self,
        rows: list[dict[str, str]],
        allowed: set[str],
        mirror: Callable[[str, int], list[commodity_sources.MirrorSum] | None] | None = None,
    ) -> None:
        self.allowed = allowed
        # (country, year) -> the partners' annual records with the country, if downloaded
        self.mirror = mirror or (lambda country, year: None)
        self.rows: dict[tuple[str, str, str, str], dict[str, str]] = {}
        for row in rows:
            if row["period"] in allowed:
                key = (row["period"], row["country"], row["flow"], row["commodity"])
                self.rows[key] = row

    def get(self, month: str, country: str, flow: str, series: str) -> dict[str, str] | None:
        if month not in self.allowed:
            raise BuildError(f"month {month} is not visible to this window")
        return self.rows.get((month, country, flow, series))


def volume(row: dict[str, str], series: str, month: str) -> tuple[float, str] | None:
    """The row's amount in the flow unit of ``series`` and its label; None if blank.

    Crude: barrels (else tonnes x ``units.BARRELS_PER_TONNE``, estimated) to kb/d over the
    month's days. Gas: cubic metres (else tonnes x ``units.M3_GAS_PER_TONNE``, estimated) to
    bcm. Grains: tonnes to kt. The factors are ``tradeflows.units``'s.
    """
    if series == CRUDE:
        bbl = _float(row["volume_bbl"])
        if bbl is not None:
            return bbl / 1000 / days_in(month), row["volume_bbl_label"]
        tonnes = _float(row["volume_t"])
        if tonnes is None:
            return None
        return units.tonnes_crude_to_kbd(tonnes, days_in(month)), ESTIMATED
    if series in GAS:
        m3 = _float(row["volume_m3"])
        if m3 is not None:
            return m3 / 1e9, row["volume_m3_label"]
        tonnes = _float(row["volume_t"])
        if tonnes is None:
            return None
        return units.tonnes_gas_to_bcm(tonnes), ESTIMATED
    tonnes = _float(row["volume_t"])
    return (units.tonnes_to_kt(tonnes), row["volume_t_label"]) if tonnes is not None else None


# Why a total built by spreading an annual figure is provisional (ADR 0043 Decisions 4, 5).
SPREAD_REASONS = {
    "annual_spread": (
        "an annual Comtrade total spread evenly over the months; ADR 0043 Decision 5 spreads "
        "annual values by the 2015-2021 mirror-data seasonal profile, which is not built "
        "(the snapshot holds partners' mirrors only by year)"
    ),
    "opec_asb": (
        "an OPEC Annual Statistical Bulletin figure spread evenly over the year; the edition "
        "holding this year was published after the month, so it is not an estimate as "
        "published before month t (ADR 0043 Decision 4), and no such vintage (EIA STEO or "
        "International Energy Statistics) is downloaded"
    ),
    "opec_asb_less_lng": (
        "an OPEC Annual Statistical Bulletin gas figure less LNG, spread evenly; a later "
        "vintage than ADR 0043 Decision 4 allows, and no vintage source is downloaded"
    ),
    "psd_spread": (
        "a USDA PSD marketing-year total (October 2026 download) spread evenly: a later "
        "vintage than ADR 0043 Decision 4 allows (the WASDE edition published before month "
        "t is not downloaded), and not Decision 5's seasonal profile"
    ),
}


def total_cell(row: dict[str, str] | None, series: str, month: str, what: str) -> dict[str, Any]:
    """A need or sell amount from one totals row, labeled by the rules above."""
    unit = FLOW_UNIT[series]
    if row is not None and row["status"] == "missing" and row["method"] in energy_fill.METHODS:
        return cell(
            None,
            unit,
            PROVISIONAL,
            f"{TOTALS_FILE}: {what}, {month}; {energy_fill.DECISION}",
            reason=row["note"],
            source_month=month,
            table_method=row["method"],
        )
    if row is None or row["status"] == "missing":
        return cell(
            None,
            unit,
            PROVISIONAL,
            f"{TOTALS_FILE}: {what}, {month}",
            reason=(
                "no total in the four-commodity table, and no vintage source (EIA STEO, "
                "WASDE/PSD edition published before month t; ADR 0043 Decision 4) is "
                "downloaded"
            ),
            source_month=month,
        )
    amount = volume(row, series, month)
    method = row["method"]
    table: dict[str, Any] = {
        "source_month": month,
        "table_method": method,
        "table_status": row["status"],
        "table_volume_label": "",
    }
    if row["note"]:
        table["table_note"] = row["note"]
    source = f"{TOTALS_FILE}: {what}, {month}; {row['source']} ({row['source_file']})"
    if amount is None:
        return cell(
            None,
            unit,
            PROVISIONAL,
            source,
            reason=VALUE_ONLY_REASON,
            **table,
        )
    value, label = amount
    table["table_volume_label"] = label
    if series == CRUDE:
        table["source_volume_kb"] = _round(value * days_in(month), 3)
    value = _round(value)
    if method == "partner_mirror":
        return cell(value, unit, MIRROR, source, **table)
    if method == energy_fill.STAND_IN_METHOD:
        return cell(value, unit, PROVISIONAL, source, reason=row["note"], **table)
    if method in SPREAD_REASONS and (method != "annual_spread" or value != 0):
        return cell(value, unit, PROVISIONAL, source, reason=SPREAD_REASONS[method], **table)
    if label not in (REPORTED, ESTIMATED, MIRROR):
        return cell(value, unit, PROVISIONAL, source, reason=f"table label {label!r}", **table)
    return cell(value, unit, label, source, **table)


# ADR 0043 Decision 4 for the OPEC-bulletin cells (owner decision, November 15, 2026): EIA's
# archived editions give no export or import totals for Russia or Iran, so a round uses the
# latest Annual Statistical Bulletin published before its first day, and that edition's
# figure for the cell's year or, if the edition does not yet hold that year, its latest year.
# An edition covers the years before its own, so a round uses the previous year's figure only
# once that year's edition is out: the 2021 edition launched on September 30, 2021, so rounds
# of July - September 2021 use the 2020 edition's 2019 figure and rounds from October 2021
# its 2020 figure. Transcribed from each edition: see
# docs/research/m6-sources-2026-11-15/opec-vintages.md.
OPEC_METHODS = ("opec_asb", "opec_asb_less_lng")
OPEC_PRODUCT = {CRUDE: "crude_oil", PIPELINE_GAS: "natural_gas"}
# edition -> launch date (opec-vintages.md gives the page for each)
EDITION_PUBLISHED: dict[int, str] = {
    2019: "2019-06-03",
    2020: "2020-07-13",
    2021: "2021-09-30",
    2022: "2022-06-28",
    2023: "2023-07-11",
    2024: "2024-07-02",
    2025: "2025-07-02",
}
# (country, flow, product, edition, year) -> (amount, table, printed page); crude in 1,000
# b/d, natural gas (pipeline and LNG together) in million standard cubic metres
OPEC_VINTAGE: dict[tuple[str, str, str, int, int], tuple[float, str, int]] = {
    ("RUS", "export", "crude_oil", 2019, 2017): (5_061.5, "5.3", 60),
    ("RUS", "export", "crude_oil", 2019, 2018): (5_069.1, "5.3", 60),
    ("IRN", "export", "crude_oil", 2019, 2017): (2_125.0, "5.3", 60),
    ("IRN", "export", "crude_oil", 2019, 2018): (1_849.6, "5.3", 60),
    ("RUS", "export", "natural_gas", 2019, 2017): (228_320, "9.4", 117),
    ("RUS", "export", "natural_gas", 2019, 2018): (251_295, "9.4", 117),
    ("IRN", "export", "natural_gas", 2019, 2017): (12_927, "9.4", 117),
    ("IRN", "export", "natural_gas", 2019, 2018): (12_327, "9.4", 117),
    ("RUS", "import", "natural_gas", 2019, 2017): (18_150, "9.5", 118),
    ("RUS", "import", "natural_gas", 2019, 2018): (19_203, "9.5", 118),
    ("IRN", "import", "natural_gas", 2019, 2017): (4_731, "9.5", 118),
    ("IRN", "import", "natural_gas", 2019, 2018): (6_000, "9.5", 118),
    ("RUS", "export", "crude_oil", 2020, 2018): (5_206.8, "5.2", 48),
    ("RUS", "export", "crude_oil", 2020, 2019): (5_253.0, "5.2", 48),
    ("IRN", "export", "crude_oil", 2020, 2018): (1_849.6, "5.2", 48),
    ("IRN", "export", "crude_oil", 2020, 2019): (651.1, "5.2", 48),
    ("RUS", "export", "natural_gas", 2020, 2018): (248_570, "9.4", 80),
    ("RUS", "export", "natural_gas", 2020, 2019): (260_883, "9.4", 80),
    ("IRN", "export", "natural_gas", 2020, 2018): (12_327, "9.4", 80),
    ("IRN", "export", "natural_gas", 2020, 2019): (8_800, "9.4", 80),
    ("RUS", "import", "natural_gas", 2020, 2018): (15_100, "9.5", 81),
    ("RUS", "import", "natural_gas", 2020, 2019): (14_659, "9.5", 81),
    ("IRN", "import", "natural_gas", 2020, 2018): (6_000, "9.5", 81),
    ("IRN", "import", "natural_gas", 2020, 2019): (1_000, "9.5", 81),
    ("RUS", "export", "crude_oil", 2021, 2019): (5_253.0, "5.2", 48),
    ("RUS", "export", "crude_oil", 2021, 2020): (4_653.5, "5.2", 48),
    ("IRN", "export", "crude_oil", 2021, 2019): (651.1, "5.2", 48),
    ("IRN", "export", "crude_oil", 2021, 2020): (404.5, "5.2", 48),
    ("RUS", "import", "crude_oil", 2021, 2019): (0.0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2021, 2020): (0.0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2021, 2019): (262_400, "9.4", 80),
    ("RUS", "export", "natural_gas", 2021, 2020): (199_928, "9.4", 80),
    ("IRN", "export", "natural_gas", 2021, 2019): (12_350, "9.4", 80),
    ("IRN", "export", "natural_gas", 2021, 2020): (12_670, "9.4", 80),
    ("RUS", "import", "natural_gas", 2021, 2019): (19_000, "9.5", 81),
    ("RUS", "import", "natural_gas", 2021, 2020): (18_735, "9.5", 81),
    ("IRN", "import", "natural_gas", 2021, 2019): (1_270, "9.5", 81),
    ("IRN", "import", "natural_gas", 2021, 2020): (1_270, "9.5", 81),
    ("RUS", "export", "crude_oil", 2022, 2020): (4_617, "5.2", 48),
    ("RUS", "export", "crude_oil", 2022, 2021): (4_510, "5.2", 48),
    ("IRN", "export", "crude_oil", 2022, 2020): (404, "5.2", 48),
    ("IRN", "export", "crude_oil", 2022, 2021): (763, "5.2", 48),
    ("RUS", "import", "crude_oil", 2022, 2020): (0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2022, 2021): (0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2022, 2020): (239_450, "9.4", 80),
    ("RUS", "export", "natural_gas", 2022, 2021): (247_100, "9.4", 80),
    ("IRN", "export", "natural_gas", 2022, 2020): (11_520, "9.4", 80),
    ("IRN", "export", "natural_gas", 2022, 2021): (18_425, "9.4", 80),
    ("RUS", "import", "natural_gas", 2022, 2020): (8_590, "9.5", 81),
    ("RUS", "import", "natural_gas", 2022, 2021): (9_100, "9.5", 81),
    ("IRN", "import", "natural_gas", 2022, 2020): (20, "9.5", 81),
    ("IRN", "import", "natural_gas", 2022, 2021): (0, "9.5", 81),
    ("RUS", "export", "crude_oil", 2023, 2021): (4_510, "5.2", 48),
    ("RUS", "export", "crude_oil", 2023, 2022): (4_780, "5.2", 48),
    ("IRN", "export", "crude_oil", 2023, 2021): (763, "5.2", 48),
    ("IRN", "export", "crude_oil", 2023, 2022): (901, "5.2", 48),
    ("RUS", "import", "crude_oil", 2023, 2021): (0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2023, 2022): (0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2023, 2021): (242_810, "9.4", 80),
    ("RUS", "export", "natural_gas", 2023, 2022): (184_400, "9.4", 80),
    ("IRN", "export", "natural_gas", 2023, 2021): (18_425, "9.4", 80),
    ("IRN", "export", "natural_gas", 2023, 2022): (18_794, "9.4", 80),
    ("RUS", "import", "natural_gas", 2023, 2021): (9_100, "9.5", 81),
    ("RUS", "import", "natural_gas", 2023, 2022): (8_700, "9.5", 81),
    ("IRN", "import", "natural_gas", 2023, 2021): (0, "9.5", 81),
    ("IRN", "import", "natural_gas", 2023, 2022): (0, "9.5", 81),
    ("RUS", "export", "crude_oil", 2024, 2022): (4_780, "5.2", 48),
    ("RUS", "export", "crude_oil", 2024, 2023): (4_586, "5.2", 48),
    ("IRN", "export", "crude_oil", 2024, 2022): (901, "5.2", 48),
    ("IRN", "export", "crude_oil", 2024, 2023): (1_323, "5.2", 48),
    ("RUS", "import", "crude_oil", 2024, 2022): (0, "5.6", 54),
    ("RUS", "import", "crude_oil", 2024, 2023): (0, "5.6", 54),
    ("RUS", "export", "natural_gas", 2024, 2022): (169_940, "9.3", 78),
    ("RUS", "export", "natural_gas", 2024, 2023): (175_745, "9.3", 78),
    ("IRN", "export", "natural_gas", 2024, 2022): (18_794, "9.3", 78),
    ("IRN", "export", "natural_gas", 2024, 2023): (12_927, "9.3", 78),
    ("RUS", "import", "natural_gas", 2024, 2022): (8_350, "9.4", 79),
    ("RUS", "import", "natural_gas", 2024, 2023): (4_494, "9.4", 79),
    ("IRN", "import", "natural_gas", 2024, 2022): (0, "9.4", 79),
    ("IRN", "import", "natural_gas", 2024, 2023): (0, "9.4", 79),
    # the 2025 edition, transcribed for the tables (tradeflows.commodities.sources)
    **{
        (f.country, f.flow, f.product, f.edition, f.year): (f.amount, f.table, f.page)
        for f in commodity_sources.OPEC_ASB
        if f.edition == 2025
    },
}  # fmt: skip


def opec_edition_before(month: str) -> int | None:
    """The latest bulletin edition published before the first day of ``month``."""
    before = [e for e, day in EDITION_PUBLISHED.items() if day < f"{month}-01"]
    return max(before) if before else None


VALUE_ONLY_NOTE = (
    "the month has a dollar value but no volume; the year's LNG its partners recorded (a "
    "lower bound) is split among such months by value, the tables' own fallback for LNG "
    "(tradeflows.commodities.resolve, step 5)"
)


def value_only_months(
    totals: Totals, country: str, flow: str, series: str, year: int
) -> dict[str, float]:
    """Months of ``year`` whose row has a dollar value but no volume, with the value."""
    out = {}
    for month in month_range(f"{year:04d}-01", f"{year:04d}-12"):
        if month not in totals.allowed:
            continue
        row = totals.get(month, country, flow, series)
        if row is None or row["status"] != "value" or volume(row, series, month) is not None:
            continue
        value = _float(row.get("value_usd", ""))
        if value:
            out[month] = value
    return out


def lng_from_mirror(
    totals: Totals, country: str, flow: str, month: str
) -> tuple[float, str] | None:
    """A value-only LNG month's volume in bcm from the partners' annual records: the year's
    partner tonnes less the months with a volume, split among value-only months by value."""
    year = int(month[:4])
    sums = totals.mirror(country, year)
    if sums is None:
        return None
    found = [m for m in sums if m.commodity == LNG and m.flow == flow]
    if not found:
        return None
    mirror = found[0]
    with_volume = 0.0
    for m in month_range(f"{year:04d}-01", f"{year:04d}-12"):
        if m not in totals.allowed:
            return None  # the whole year must be visible to the window
        row = totals.get(m, country, flow, LNG)
        got = volume(row, LNG, m) if row is not None and row["status"] != "missing" else None
        if got is not None:
            with_volume += got[0]
    only = value_only_months(totals, country, flow, LNG, year)
    if month not in only:
        return None
    if mirror.tonnes == 0 and mirror.without_weight == 0:
        # Owner decision, November 16, 2026: partners recorded no LNG with the country that
        # year, so a value-only month counts as zero (Russia's 2020 months: $15,000, $12,000).
        note = (
            f"{VALUE_ONLY_NOTE}: no partner recorded LNG with {country} in {year} "
            f"({mirror.source_file}), so the month counts as 0 though it has a value of "
            f"${only[month]:,.0f} (owner decision, November 16, 2026)"
        )
        return 0.0, note
    partner_bcm = units.tonnes_gas_to_bcm(mirror.tonnes)
    rest = partner_bcm - with_volume
    if rest <= 0:
        # The partners recorded no more than the months with a volume already hold, so the
        # mirror cannot size this month: it stays provisional rather than zero.
        return None
    share = only[month] / sum(only.values())
    note = (
        f"{VALUE_ONLY_NOTE}: {mirror.tonnes / 1000:,.1f} kt from {mirror.reporters} reporters "
        f"({mirror.source_file}), less {with_volume:,.4f} bcm in months with a volume, times "
        f"this month's value share {share:.3f}"
    )
    return rest * share, note


def opec_vintage(
    found: dict[str, Any], totals: Totals, country: str, flow: str, series: str,
    source_month: str, as_of: str,
) -> dict[str, Any]:  # fmt: skip
    """Replace an OPEC-bulletin cell by the figure published before ``as_of`` (the round
    month), or leave it as it is (provisional) when no such figure is transcribed."""
    if found.get("table_method") not in OPEC_METHODS or series not in OPEC_PRODUCT:
        return found
    edition = opec_edition_before(as_of)
    if edition is None:
        return found
    year = min(int(source_month[:4]), edition - 1)
    figure = OPEC_VINTAGE.get((country, flow, OPEC_PRODUCT[series], edition, year))
    if figure is None:
        return found
    amount, table, page = figure
    citation = (
        f"OPEC Annual Statistical Bulletin {edition} (published {EDITION_PUBLISHED[edition]}), "
        f"Table {table}, p. {page}: {amount:,} for {year}"
    )
    if series == CRUDE:
        value = _round(amount)  # an annual mean in 1,000 b/d is already kb/d
        note = "an annual mean rate used as the month's rate"
    else:
        lng = 0.0
        for month in month_range(f"{year:04d}-01", f"{year:04d}-12"):
            row = totals.get(month, country, flow, LNG)
            got = (
                volume(row, LNG, month) if row is not None and row["status"] != "missing" else None
            )
            if got is None:
                filled = lng_from_mirror(totals, country, flow, month)
                got = (filled[0], ESTIMATED) if filled is not None else None
            if got is None:  # the LNG to subtract is not known for every month of the year
                return {
                    **found,
                    "reason": (
                        f"{found['reason']}; the bulletin edition {edition} figure for {year} "
                        f"cannot replace it: {country}'s LNG {flow}s of {month} have no volume "
                        "in the table, so the LNG to subtract is unknown"
                    ),
                }
            lng += got[0]
        value = _round(max(amount / 1000 - lng, 0.0) / 12)  # bcm per month
        note = f"pipeline gas and LNG together, minus {year}'s LNG {lng:,.3f} bcm, spread evenly"
    out = cell(
        value, found["unit"], ESTIMATED,
        f"{citation}; {note} (ADR 0043 Decision 4, owner November 15, 2026)",
        source_month=source_month, table_method=found.get("table_method"),
        vintage_edition=edition, vintage_year=year, table_value=found.get("value"),
    )  # fmt: skip
    if series == CRUDE:
        out["source_volume_kb"] = _round(value * days_in(source_month), 3)
    return out


# ADR 0043 Decision 5: Iran's annual totals spread by the 2015-2021 partner-data seasonal
# profile (``tradeflows.seasonal``) instead of equal twelfths.
WHOLE_YEAR_SPREAD = re.compile(r"minus the 0 months already resolved, spread evenly over 12 months")


def seasonal_cell(
    found: dict[str, Any], country: str, flow: str, series: str, source_month: str,
    profiles: dict[tuple[str, str], seasonal.Profile] | None,
) -> dict[str, Any]:  # fmt: skip
    """An even twelfth of an annual total, re-spread by the cell's seasonal profile.

    Applies only to a provisional ``annual_spread`` cell of Iran whose table note says the
    whole year was spread over 12 months; anything else is returned unchanged."""
    if (
        profiles is None
        or country != seasonal.COUNTRY
        or found.get("table_method") != "annual_spread"
        or found["label"] != PROVISIONAL
        or found["value"] is None
        or not WHOLE_YEAR_SPREAD.search(found.get("table_note", ""))
    ):
        return found
    profile = profiles.get((series, flow))
    if profile is None:
        return {
            **found,
            "reason": f"{found['reason']}; no partner recorded this series with Iran in "
            f"{seasonal.YEARS[0]}-{seasonal.YEARS[-1]}, so no seasonal profile exists",
        }
    share = profile.shares[int(source_month[5:7])]
    if series == CRUDE:  # spread in barrels, then divided by the month's days
        kb = float(found["source_volume_kb"]) * 12 * share
        value = kb / days_in(source_month)
    else:
        value = float(found["value"]) * 12 * share
    out = {k: v for k, v in found.items() if k not in ("reason", "label", "value", "source")}
    out.update(
        value=_round(value),
        label=ESTIMATED,
        source=(
            f"{found['source']}; the annual total re-spread by the {seasonal.YEARS[0]}-"
            f"{seasonal.YEARS[-1]} partner-data seasonal profile, share {share:.4f} for "
            f"month {source_month[5:7]} over {len(profile.years)} years (ADR 0043 Decision 5)"
        ),
        even_twelfth=found["value"],
        seasonal_share=_round(share, 6),
    )
    if series == CRUDE:
        out["source_volume_kb"] = _round(kb, 3)
    return out


PSD_SPREAD_NOTE = re.compile(
    r"minus the (\d+) months already resolved, spread evenly over (\d+) months"
)
LAST_COMPLETE_NOTE = re.compile(r"marketing year (\d{4})-\d\d to \d{4}-\d\d, the last complete one")
WASDE_TITLES = {WHEAT: "World Wheat Supply and Use", SOYBEANS: "World Soybean Supply and Use"}
WASDE_NAMES = {"RUS": "Russia", "CHN": "China"}


def wasde_vintage(
    found: dict[str, Any], totals: Totals, country: str, flow: str, series: str,
    source_month: str, as_of: str,
) -> dict[str, Any]:  # fmt: skip
    """Replace a PSD-spread cell by the WASDE edition published before ``as_of``: Russia's
    wheat, and from the 2024-2026 editions China's wheat and soybeans (``wasde.TABLES``).

    ADR 0043 Decision 4 (owner, November 15, 2026). The edition's marketing-year total
    (million tonnes, over the table's marketing year) minus the months of that year the table already holds from
    monthly data (as ``tradeflows.commodities.resolve`` step 7 does), spread evenly over the
    other months of the year. The cell stays provisional, with a reason added, when the
    table's count of resolved months does not match the months this step can see and subtract
    (those up to the source month); it stays as it is when no edition lists that year."""
    table = wasde.TABLES.get((country, series))
    if (
        table is None
        or found.get("table_method") != "psd_spread"
        or found.get("value") is None
    ):
        return found
    start, data = table
    year = wasde.marketing_year(source_month, start)
    # Owner decision B1 (c), November 12, 2026: a month of 2024 whose marketing year runs
    # past 2024-12 uses the last complete marketing year's total over 12 months.
    complete = LAST_COMPLETE_NOTE.search(found.get("table_note", ""))
    if complete:
        first_year = int(complete.group(1))
        year = f"{first_year}/{(first_year + 1) % 100:02d}"
    edition = wasde.edition_before(as_of)
    figures = data.get((edition, year)) if edition else None
    if edition is None or figures is None:
        return found
    total_kt = (figures[0] if flow == "export" else figures[1]) * 1000
    first = int(year[:4])
    resolved: list[float] = []
    last = month_range(f"{first}-{start:02d}", f"{first + 1}-12")[11]
    for month in month_range(f"{first}-{start:02d}", last):
        if month > source_month or month not in totals.allowed:
            continue
        row = totals.get(month, country, flow, series)
        if row is None or row["status"] == "missing" or row["method"] == "psd_spread":
            continue
        got = volume(row, series, month)
        if got is not None:
            resolved.append(got[0])
    number = wasde.all_editions()[edition][0]
    match = PSD_SPREAD_NOTE.search(found.get("table_note", ""))
    if complete:
        resolved = []  # B1 (c): the whole year, divided evenly over its 12 months
    elif match is None or int(match.group(1)) != len(resolved):
        return {
            **found,
            "reason": (
                f"{found['reason']}; WASDE-{number} ({edition}) cannot replace it: the "
                f"table's note does not match the {len(resolved)} months of {year} this "
                "step can subtract"
            ),
        }
    open_months = 12 - len(resolved)
    value = _round(max(total_kt - sum(resolved), 0.0) / open_months)
    side = "exports" if flow == "export" else "imports"
    source = (
        f"USDA WASDE-{number} (released {edition}), {WASDE_TITLES[series]}, "
        f"{WASDE_NAMES[country]} {side} {year}: {total_kt / 1000:g} million t ({wasde.url(edition)}); minus "
        f"{sum(resolved):,.3f} kt of the {len(resolved)} months already resolved, spread "
        f"evenly over {open_months} months (ADR 0043 Decision 4, owner November 15, 2026)"
    )
    return cell(
        value, found["unit"], ESTIMATED, source,
        source_month=source_month, table_method=found.get("table_method"),
        vintage_edition=number, vintage_date=edition, vintage_year=year,
        table_value=found.get("value"),
    )  # fmt: skip


VALUE_ONLY_REASON = "the table's row has a value in dollars but no volume"


def unit_value_cell(
    found: dict[str, Any], totals: Totals, row: dict[str, str], country: str, flow: str,
    series: str, month: str,
) -> dict[str, Any]:  # fmt: skip
    """A value-only month's volume from the country's own unit value: its latest earlier
    month (up to 12 back) of the same flow and series with both a value and a volume
    (holdout work, November 17, 2026; flagged for the owner in the readiness report)."""
    value = _float(row.get("value_usd", ""))
    if not value:
        return found
    earlier = month_range(f"{int(month[:4]) - 1}{month[4:]}", previous_month(month))
    for prior in reversed(earlier):
        if prior not in totals.allowed:
            continue
        other = totals.get(prior, country, flow, series)
        if other is None or other["status"] == "missing":
            continue
        got = volume(other, series, prior)
        other_value = _float(other.get("value_usd", ""))
        if got is None or not other_value or not got[0]:
            continue
        amount = got[0] * (value / other_value)
        if series == CRUDE:  # kb/d depends on the month's days
            amount = amount * days_in(prior) / days_in(month)
        kept = {k: v for k, v in found.items() if k not in ("value", "label", "reason", "source")}
        return {**kept, "value": _round(amount), "label": ESTIMATED,
                "source": f"{found['source']}; volume = this month's value ${value:,.0f} at "
                          f"{prior}'s unit value (${other_value:,.0f} for {got[0]:g} "
                          f"{FLOW_UNIT[series]}), the latest earlier month with both"}
    return found


# Owner decisions of November 17, 2026 for the holdout window (recorded deviations):
# H1 B2 stand-ins for Russia's and Iran's energy totals count as estimates; H2 China's
# crude, LNG and pipeline-gas exports from 2025 are zero; H3 Iran's crude imports are
# zero; H4 (PSD_ACCEPTED) Iran's soybeans and wheat use the October 2026 PSD download.
HOLDOUT_DECISIONS = "owner decision {code}, November 17, 2026 ({what}; a recorded deviation)"


def holdout_decision_cell(
    found: dict[str, Any], country: str, flow: str, series: str
) -> dict[str, Any]:
    if found["label"] != PROVISIONAL:
        return found
    kept = {k: v for k, v in found.items() if k not in ("value", "label", "reason", "source")}
    method = found.get("table_method")
    if method == energy_fill.STAND_IN_METHOD and found["value"] is not None:
        note = HOLDOUT_DECISIONS.format(code="H1", what="the B2 stand-in counts as an estimate")
        return {**kept, "value": found["value"], "label": ESTIMATED,
                "source": f"{found['source']}; {note}"}
    zero = None
    if country == "CHN" and flow == "export" and series in energy_fill.ENERGY and (
            method == energy_fill.NO_VALUE_METHOD):
        zero = HOLDOUT_DECISIONS.format(code="H2", what="China's energy exports set to zero")
    elif country == "IRN" and flow == "import" and series == CRUDE and found["value"] is None:
        zero = HOLDOUT_DECISIONS.format(code="H3", what="Iran's crude imports set to zero")
    if zero is None:
        return found
    return {**kept, "value": 0, "label": ESTIMATED, "source": f"{found['source']}; {zero}"}


def flow_cell(
    totals: Totals, row: dict[str, str] | None, country: str, flow: str, series: str,
    month: str, as_of: str, profiles: dict[tuple[str, str], seasonal.Profile] | None,
) -> dict[str, Any]:  # fmt: skip
    """A need or sell amount: the table's total, re-spread by Iran's seasonal profile
    (ADR 0043 Decision 5) and replaced by the OPEC edition published before ``as_of``
    (Decision 4), where those rules apply."""
    found = total_cell(row, series, month, f"{country} {flow}s of {series}")
    if series == LNG and found["label"] == PROVISIONAL and found["value"] is None:
        filled = lng_from_mirror(totals, country, flow, month)
        if filled is not None:
            kept = {
                k: v for k, v in found.items() if k not in ("value", "label", "reason", "source")
            }
            found = {
                **kept, "value": _round(filled[0]), "label": ESTIMATED,
                "source": f"{found['source']}; {filled[1]}",
            }  # fmt: skip
    if found["value"] is None and found.get("reason") == VALUE_ONLY_REASON and row is not None:
        found = unit_value_cell(found, totals, row, country, flow, series, month)
    found = seasonal_cell(found, country, flow, series, month, profiles)
    if (
        found.get("table_method") == "psd_spread"
        and found["label"] == PROVISIONAL
        and found["value"] is not None
        and (country, series) in PSD_ACCEPTED
    ):
        kept = {k: v for k, v in found.items() if k not in ("label", "reason", "source")}
        found = {**kept, "label": ESTIMATED,
                 "source": f"{found['source']}; {PSD_ACCEPTED[(country, series)]}"}
    found = holdout_decision_cell(found, country, flow, series)
    found = opec_vintage(found, totals, country, flow, series, month, as_of)
    return wasde_vintage(found, totals, country, flow, series, month, as_of)


@dataclass(frozen=True)
class Price:
    month: str
    value: float | None
    unit: str
    label: str
    series: str
    basis: str
    source: str
    note: str


def read_prices(data: bytes) -> dict[tuple[str, str], Price]:
    prices = {}
    for row in _csv(data):
        if row["role"] != "primary":
            continue
        prices[(row["commodity"], row["period"])] = Price(
            row["period"],
            _float(row["price"]),
            row["unit"],
            row["price_label"],
            row["series"],
            row["basis"],
            f"{row['source']} ({row['source_file']})",
            row["note"],
        )
    return prices


# --- conversion factors ------------------------------------------------------------------


def page_text(data: bytes) -> str:
    text = re.sub(r"<[^>]+>", " ", data.decode("utf-8", errors="replace"))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


FACTORS_PENDING = (
    f"the stage-2 conversion factors ({units.RECORD}, {units.RECORD_VERSION}) are "
    f"{units.STATUS}, awaiting the owner's acceptance"
)


def factor_label() -> tuple[str, str]:
    """The label of a value that rests on a ``tradeflows.units`` factor, and its reason."""
    if units.STATUS == "accepted":
        return ESTIMATED, ""
    return PROVISIONAL, FACTORS_PENDING


def conversion_factors() -> dict[str, Any]:
    """The factors from ``tradeflows.units`` (holdout plan 1.0 TM6 stage 2; ADR 0041
    Decision 1), provisional until the owner accepts the source record."""
    label, reason = factor_label()
    record = {"record": units.RECORD, "record_version": units.RECORD_VERSION}
    return {
        "status": units.STATUS,
        **record,
        "mmbtu_per_bcm": cell(
            _round(units.MMBTU_PER_BCM, 1),
            "mmbtu per bcm (gross)",
            label,
            units.MMBTU_PER_BCM_SOURCE,
            reason,
            mmbtu_per_mcm=_round(units.MMBTU_PER_BCM / 1000, 3),
            **record,
        ),
        "barrels_per_tonne": cell(
            units.BARRELS_PER_TONNE,
            "bbl per t",
            label,
            units.BARRELS_PER_TONNE_SOURCE,
            reason,
            **record,
        ),
        "m3_gas_per_tonne": cell(
            _round(units.M3_GAS_PER_TONNE, 3),
            "m3 per t",
            label,
            units.M3_GAS_PER_TONNE_SOURCE,
            reason,
            **record,
        ),
    }


# --- legal texts -------------------------------------------------------------------------


@dataclass(frozen=True)
class LegalText:
    """A legal text the access table relies on, saved with a sidecar.

    ``phrase`` must appear in the saved text (whitespace normalized) for the row to be
    built; ``from_month`` is the first month it binds. ``events`` names the window
    event whose text announces a dated row (``development_event_texts.json``, ADR 0044
    Decision 6); a row in force at the first warm-up month is base access and has none.
    """

    key: str
    title: str
    url: str
    page: str
    file: str
    phrase: str
    exporter: str
    importer: str
    series: tuple[str, ...]
    from_month: str
    events: tuple[str, ...] = ()


def legal_texts(window: Window) -> list[LegalText]:
    version = f"{window.warmup[0]}-01"  # the regulation as in force at the first warm-up month
    return [
        LegalText(
            "us_iran_import_prohibition",
            "31 CFR 560.201, Prohibited importation of goods or services from Iran "
            f"(eCFR, as in force on {version})",
            "https://www.ecfr.gov/api/versioner/v1/full/"
            f"{version}/title-31.xml?part=560&section=560.201",
            "https://www.ecfr.gov/current/title-31/subtitle-B/chapter-V/part-560/"
            "subpart-B/section-560.201",
            f"ecfr_31cfr560.201_{version}.xml",
            "the importation into the United States of any goods or services of Iranian "
            "origin or owned or controlled by the Government of Iran",
            "IRN",
            "USA",
            SERIES,
            window.warmup[0],
        ),
        LegalText(
            "us_russia_energy_import_ban",
            "Executive Order 14066 of March 8, 2022, Section 1(a)(i) (87 FR 13625, March 10, 2022)",
            "https://www.federalregister.gov/documents/full_text/text/2022/03/10/2022-05232.txt",
            "https://www.federalregister.gov/documents/2022/03/10/2022-05232/"
            "prohibiting-certain-imports-and-new-investments-with-respect-to-continued-"
            "russian-federation-efforts",
            "fr_2022-05232_eo14066.txt",
            "the importation into the United States of the following products of Russian "
            "Federation origin: crude oil; petroleum; petroleum fuels, oils, and products of "
            "their distillation; liquefied natural gas",
            "RUS",
            "USA",
            (CRUDE, LNG),
            "2022-03",
            ("D1",),
        ),
    ]


def fetch_compressed(url: str) -> bytes:
    """GET with gzip allowed (the eCFR API refuses uncompressed responses)."""
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        data: bytes = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
        return data


def download_legal(
    window: Window, folder: Path, fetch: Callable[[str], bytes] = fetch_compressed
) -> list[str]:
    saved = []
    for text in legal_texts(window):

        def validate(data: bytes, text: LegalText = text) -> None:
            if text.phrase not in page_text(data):
                raise BuildError(f"{text.url} does not state the expected text")

        _, fetched = snapshot(
            text.url, folder / text.file, text.page, fetch=fetch, validate=validate
        )
        saved.append(f"{'get ' if fetched else 'have'} {text.file}")
    return saved


def legal_rules(window: Window, sources: Sources) -> list[Rule]:
    rules = []
    for text in legal_texts(window):
        if text.from_month > window.rounds[-1]:
            continue
        path = sources.legal / text.file
        url, data = sources.load_verified(path, f"legal text: {text.title}")
        if text.phrase not in page_text(data):
            raise BuildError(f"{path} does not state the expected text")
        source = (
            f"{text.title}: '{text.phrase}' ({url}; sha256 {sources.read[shown(path)]['sha256']})"
        )
        for series in text.series:
            origin = "in_force" if text.from_month <= window.warmup[0] else "dated"
            rules.append(
                Rule(text.key, origin, text.exporter, text.importer, series, "closed", None,
                     REPORTED, source, "", max(text.from_month, window.rounds[0]),
                     events=text.events if origin == "dated" else ())
            )  # fmt: skip
    return rules


# --- the access table --------------------------------------------------------------------

STATE_RANK = {"open": 0, "tariff": 1, "discounted": 2, "limited": 3, "closed": 4}
# States that carry a number: a tariff rate, a market limit or a netback discount.
# The same strings as the engine's ``sovereign_agents.market_rules.PARAMETER_UNITS``
# (a test checks it). A limit is in the engine's stock units, not a need's flow
# units: crude kb (a kb/d need times the days of the month), gas mcm (not bcm).
PARAMETER_UNIT = {
    "tariff": "ad valorem rate (0.25 is 25%; rates of 1 or more are allowed)",
    "discounted": "share of W",
    "limited": "stored units of the series in the round (kb, mcm or kt)",
}


@dataclass(frozen=True)
class Rule:
    """One ground for an access state, from ``start`` to before ``end`` (blank: no end)."""

    key: str
    origin: str  # physical, in_force or dated (ADR 0042 Decision 5)
    exporter: str
    importer: str
    series: str
    state: str
    value: float | None
    label: str
    source: str
    reason: str
    start: str
    end: str = ""
    events: tuple[str, ...] = ()

    def months(self, rounds: Iterable[str]) -> Iterator[str]:
        for month in rounds:
            if month >= self.start and (not self.end or month < self.end):
                yield month


ACCESS_DOC = "docs/research/m6-sources-2026-11-15/access.md"
TARIFF_DOC = "docs/research/m6-sources-2026-11-15/china-tariffs.md"
# Each country's complete list of pipeline-gas partners on an EIA page published by December
# 2024; a pair is closed where neither list names the other (ADR 0042 Decision 5).
PIPELINE_LISTS = (
    "EIA pipeline-partner lists, partner absent: Iran CAB, October 10, 2024 (Turkiye, Iraq, "
    "Armenia, Azerbaijan, Turkmenistan only); China CAB, September 30, 2020 (Central Asia, "
    "Burma, Russia); Russia CAB, December 13, 2021; Today in Energy, September 25, 2024 (the "
    f"US: Canada and Mexico only); {ACCESS_DOC}"
)
IRAN_NO_LNG = (
    "EIA Iran CAB, October 10, 2024: Iran trades all of its natural gas via pipelines (no "
    f"LNG export; the July 2021 CAB says the same); {ACCESS_DOC}"
)
IRAN_CRUDE_BUYERS = (
    "EIA Iran CAB, July 16, 2021: nearly all crude exports to China and Syria in 2020; EIA "
    f"Iran CAB, October 10, 2024: China took nearly 90% in 2023; {ACCESS_DOC}"
)
NO_PIPELINE = (("USA", "CHN"), ("IRN", "CHN"), ("USA", "RUS"), ("USA", "IRN"), ("RUS", "IRN"))


def physical_rules(window: Window) -> list[Rule]:
    rules = []
    for a, b in NO_PIPELINE:
        for exporter, importer in ((a, b), (b, a)):
            rules.append(
                Rule("no_pipeline", "physical", exporter, importer, PIPELINE_GAS, "closed",
                     None, ESTIMATED, f"ADR 0042 Decision 5: no pipeline between {a} and {b}; "
                     + PIPELINE_LISTS, "", window.rounds[0])
            )  # fmt: skip
    for importer in (*(c for c in COUNTRIES if c != "IRN"), WORLD):
        rules.append(
            Rule("no_iran_lng_export", "physical", "IRN", importer, LNG, "closed", None,
                 ESTIMATED, "ADR 0042 Decision 5: Iran has no liquefaction plant; " + IRAN_NO_LNG,
                 "", window.rounds[0])
        )  # fmt: skip
    return rules


# China's additional tariff on US goods (State Council Tariff Commission notices), the same
# on July 1, 2021 and July 1, 2024; no exclusion list covered these lines on either date.
CHINA_TARIFF_IN_FORCE = {
    CRUDE: (0.025, "27090000: 2019 No. 4 Annex 1 item 1191 (5% from September 1, 2019), "
                   "halved by 2020 No. 1 from February 14, 2020"),
    LNG: (0.25, "27111100: 2019 No. 3 Annex 1 item 239 (25% from June 1, 2019)"),
    PIPELINE_GAS: (0.25, "27112100: 2018 No. 7 annex item 52 (25% from August 23, 2018)"),
    SOYBEANS: (0.275, "12019010 (yellow soybeans): 2018 No. 5 List 1 item 451 (25% from July 6, "
                      "2018) plus 2019 No. 4 Annex 1 item 980 (5%, halved to 2.5% by 2020 No. 1)"),
    WHEAT: (0.25, "10011900, 10019900: 2018 No. 5 List 1 items 432, 433 (25% from July 6, 2018)"),
}  # fmt: skip
TARIFF_DATES = ("2021-07", "2024-07")


def policy_rules(window: Window) -> list[Rule]:
    """Rows ADR 0042 sets from measures in force at the first warm-up month."""
    start = window.rounds[0]
    rules = [
        Rule("iran_crude_to_w_closed", "in_force", "IRN", WORLD, CRUDE, "closed", None,
             ESTIMATED, "ADR 0042 Decision 5 (sanctioned sellers): Iran's crude to W closed; "
             + IRAN_CRUDE_BUYERS, "", start)
    ]  # fmt: skip
    first = start  # the first warm-up month
    confirmed = first in TARIFF_DATES
    for series in SERIES:
        rate, basis = CHINA_TARIFF_IN_FORCE[series]
        if confirmed:
            rules.append(
                Rule("china_tariff_on_us_in_force", "in_force", "USA", "CHN", series, "tariff",
                     rate, ESTIMATED, f"ADR 0042 Decision 5: China's additional tariff on US "
                     f"goods in force at {first}: {basis}; {TARIFF_DOC}", "", start)
            )  # fmt: skip
        else:
            rules.append(
                Rule("china_tariff_on_us_in_force", "in_force", "USA", "CHN", series, "open",
                     None, PROVISIONAL,
                     f"ADR 0042 Decision 5: China's tariffs on US goods in force at {first}",
                     f"the additional rate is confirmed only for {', '.join(TARIFF_DATES)} "
                     f"({TARIFF_DOC}); this window starts in {first}", start)
            )  # fmt: skip
    if window.kind == HOLDOUT:
        rules.append(
            Rule("russia_crude_discount", "in_force", "RUS", WORLD, CRUDE, "discounted", DELTA,
                 ESTIMATED, "ADR 0042 Decision 5 (sanctioned sellers): Russia's crude netback "
                 "discounted by delta; " + DELTA_SOURCE, "", start)
        )  # fmt: skip
    return rules


DELTA = 0.14  # ADR 0042 Decision 5, owner November 15, 2026
DELTA_SOURCE = (
    "ADR 0042 Decision 5: delta = 0.14, the July-November 2024 mean (13.9%) of 1 - the Economy "
    "Ministry's monthly Urals tax price / Dated Brent (NSD), each month from a page published "
    "in 2024: Urals 74.01, 70.27, 63.57, 64.72, 63.48 $/bbl (Interfax, August 1, 2024; Reuters "
    "via The Moscow Times, September 6, October 3, November 5 and December 9, 2024); "
    "docs/research/m6-sources-2026-11-15/delta-2024-pages.md"
)

# ADR 0042 Decision 6: the events the engine enforces. Each binds from its rule month.
HORMUZ_CLOSURE = ("H1", "H4")
IRAN_CHINA_CLOSURE = ("H1", "H2", "H4")
LIFTS = {"H3": ("H1", "H2")}
CHINA_TARIFFS = ("T1", "T3", "T4", "T5", "T6")
# ADR 0042 Decision 6: g_k, each buyer's 2024 import share by weight from origins exporting
# through the Strait of Hormuz (Bahrain, Iran, Iraq, Kuwait, Qatar, Saudi Arabia, United
# Arab Emirates). UN Comtrade annual HS imports by partner, 2024, downloaded November 17,
# 2026 (public preview API); saved copies and sha256 in
# docs/research/hormuz-shares-2024.md. Russia and Iran report no 2024 imports; partners'
# exports to them show Kazakhstan's crude to Russia only, so their shares are zero.
G_SHARES = {
    "CHN": {CRUDE: 0.369, LNG: 0.2506},
    "USA": {CRUDE: 0.0807, LNG: 0.0},
    "RUS": {CRUDE: 0.0, LNG: 0.0},
    "IRN": {CRUDE: 0.0, LNG: 0.0},
}
G_SOURCE = "UN Comtrade 2024 imports by partner, by weight; docs/research/hormuz-shares-2024.md"
G_REASON = (
    "g_k is the buyer's 2024 import share from origins exporting through the Strait of "
    "Hormuz (ADR 0042 Decision 6); the four-commodity tables hold only the four countries, "
    "WLD and ROW, so no Gulf-origin share can be computed"
)


def event_rules(window: Window, events: list[Event]) -> list[Rule]:
    by_id = {e.id: e for e in events}
    needed = {*HORMUZ_CLOSURE, *IRAN_CHINA_CLOSURE, *LIFTS, *CHINA_TARIFFS}
    absent = sorted(needed - set(by_id))
    if absent:
        raise BuildError(f"the event table lacks enforced events {absent}")
    for key in sorted(needed):
        event = by_id[key]
        if not event.informs_by(event.rule_month):
            raise BuildError(
                f"{key} binds in {event.rule_month} before its text informs (ADR 0036)"
            )
    ends: dict[str, str] = {}
    for lifter, lifted in LIFTS.items():
        for key in lifted:
            ends[key] = by_id[lifter].rule_month

    def source(event: Event) -> str:
        return f"holdout event {event.id}, rule month {event.rule_month} (ADR 0036, ADR 0042 Decision 6)"

    rules = []
    for key in IRAN_CHINA_CLOSURE:
        event = by_id[key]
        rules.append(
            Rule(f"event_{key}", "dated", "IRN", "CHN", CRUDE, "closed", None, ESTIMATED,
                 source(event), "", event.rule_month, ends.get(key, ""), (key,))
        )  # fmt: skip
    for key in HORMUZ_CLOSURE:
        event = by_id[key]
        for buyer in COUNTRIES:
            for series in (CRUDE, LNG):
                rules.append(
                    Rule(f"event_{key}", "dated", WORLD, buyer, series, "limited", None,
                         ESTIMATED, source(event) + "; limit (1 - g_k) x the buyer's lagged need, "
                         f"converted to stored units (kb, mcm or kt) for the round month; g_k = "
                         f"{G_SHARES[buyer][series]:g}, {G_SOURCE}",
                         "", event.rule_month, ends.get(key, ""), (key,))
                )  # fmt: skip
    for series, steps in china_tariff_steps(by_id).items():
        for i, (keys, month, rate, note) in enumerate(steps):
            end = steps[i + 1][1] if i + 1 < len(steps) else ""
            rules.append(
                Rule(f"event_{'_'.join(keys)}", "dated", "USA", "CHN", series, "tariff", rate,
                     ESTIMATED, "; ".join(source(by_id[k]) for k in keys) + f"; China's total "
                     f"additional rate on the US good: {note}; rule table {TARIFF_RULE_TABLE}",
                     "", month, end, keys)
            )  # fmt: skip
    return rules


# The rule table for China's tariffs on US goods (ADR 0042 Decision 5), from the frozen
# event texts (holdout_events.json). Each step gives China's total additional rate on the
# US good from the event's rule month: the rate in force at the first warm-up month
# (CHINA_TARIFF_IN_FORCE), plus T1's or T3's additions while in force, plus the rate on all
# US goods (125% from T4, 10% from T5). T6 lifts T3's list and keeps the 10%.
TARIFF_RULE_TABLE = "china-us-tariffs-holdout-1"
FENTANYL_REPLY = {CRUDE: 0.10, LNG: 0.15}  # T1, 2025 No. 1
MARCH_LIST = {SOYBEANS: 0.10, WHEAT: 0.15}  # T3, 2025 No. 2; lifted by T6
ALL_GOODS = {"T4": 1.25, "T5": 0.10}  # rate on all US goods after the event


def china_tariff_steps(
    by_id: dict[str, Event],
) -> dict[str, list[tuple[tuple[str, ...], str, float, str]]]:
    """Per series, China's rate on the US good from each rule month that changes it, with
    every event whose measure the rate includes, in rule-month order."""
    steps: dict[str, list[tuple[tuple[str, ...], str, float, str]]] = {}
    ordered = sorted(CHINA_TARIFFS, key=lambda k: (by_id[k].rule_month, CHINA_TARIFFS.index(k)))
    for series in SERIES:
        base = CHINA_TARIFF_IN_FORCE[series][0]
        fentanyl = march = all_goods = 0.0
        all_key = ""
        found: list[tuple[tuple[str, ...], str, float, str]] = []
        for key in ordered:
            event = by_id[key]
            if not any(HS_TO_SERIES.get(code) == series for code in event.products):
                continue
            if key == "T1":
                fentanyl = FENTANYL_REPLY.get(series, 0.0)
            elif key == "T3":
                march = MARCH_LIST.get(series, 0.0)
            elif key in ALL_GOODS:
                all_goods, all_key = ALL_GOODS[key], key
            elif key == "T6":
                march = 0.0
            rate = round(base + fentanyl + march + all_goods, 4)
            events = tuple(k for k, on in (("T1", fentanyl), ("T3", march), (all_key, all_goods))
                           if k and on) or (key,)
            if key == "T6":
                events = tuple(sorted({*events, "T6"}))
            note = (f"{base:g} in force + {fentanyl:g} (T1) + {march:g} (T3) "
                    f"+ {all_goods:g} (all US goods) = {rate:g}")
            step = (events, event.rule_month, rate, note)
            if found and found[-1][1] == event.rule_month:
                found[-1] = step  # several events in one rule month: the last state
            else:
                found.append(step)
        if found:
            steps[series] = found
    return steps


def hormuz_limit(need: dict[str, Any]) -> Callable[[str, str, str], float | None]:
    """ADR 0042 Decision 6: (1 - g_k) x the buyer's lagged need in stored units."""
    def limit(buyer: str, series: str, month: str) -> float | None:
        found = need.get(buyer, {}).get(series, {}).get(month)
        if found is None or found["value"] is None or found["label"] == PROVISIONAL:
            return None
        scale = days_in(month) if series == CRUDE else 1000
        return _round((1 - G_SHARES[buyer][series]) * found["value"] * scale, 3)
    return limit


def access_table(
    window: Window, rules: list[Rule],
    limit_of: Callable[[str, str, str], float | None] | None = None,
) -> dict[str, Any]:
    """One row per directed pair, series and round month with a ground that is not plain open.

    The most restrictive ground sets the state (closed > limited > discounted > tariff >
    open); among grounds with that state the best-labeled one sets the label. Tariffs in
    force together are listed by event.
    """
    grounds: dict[tuple[str, str, str, str], list[Rule]] = {}
    for rule in rules:
        for month in rule.months(window.rounds):
            grounds.setdefault((rule.exporter, rule.importer, rule.series, month), []).append(rule)
    rows = []
    for (exporter, importer, series, month), found in sorted(grounds.items()):
        top = max(STATE_RANK[r.state] for r in found)
        deciding = sorted(
            (r for r in found if STATE_RANK[r.state] == top), key=lambda r: LABEL_RANK[r.label]
        )
        if top == STATE_RANK["tariff"]:
            # A dated tariff step replaces the rate in force before it (rule table).
            latest = max(r.start for r in deciding)
            deciding = [r for r in deciding if r.start == latest]
        best = deciding[0]
        parameters = {r.value for r in deciding}
        parameter = best.value if len(parameters) == 1 else None
        if best.state == "limited" and parameter is None and limit_of is not None and (
                exporter == WORLD and set(best.events) <= set(HORMUZ_CLOSURE)):
            parameter = limit_of(importer, series, month)
        needs_parameter = best.state in PARAMETER_UNIT
        label = PROVISIONAL if needs_parameter and parameter is None else best.label
        reason = best.reason
        if label == PROVISIONAL and not reason:
            reason = "the grounds disagree on the parameter; see grounds"
        events = sorted({e for r in deciding for e in r.events})
        row = cell(
            best.state,
            "access state",
            label,
            best.source,
            reason=reason,
            exporter=exporter,
            importer=importer,
            series=series,
            month=month,
            parameter=parameter,
            parameter_unit=PARAMETER_UNIT.get(best.state, ""),
            grounds=[
                {"rule": r.key, "origin": r.origin, "state": r.state, "label": r.label}
                for r in found
            ],
        )
        if events:
            row["events"] = events
        rows.append(row)
    return {
        "default_state": "open",
        "default_rule": (
            "any directed pair, series and round month not listed is open; W is the passive "
            "world market (exporter W: the market sells; importer W: it buys)"
        ),
        "states": {
            "open": "no effect",
            "tariff": "the importer pays p x (1 + parameter); the duty goes to a sink (T-a)",
            "limited": "the market supplies or absorbs at most parameter stored units (kb, mcm "
            "or kt) in the round",
            "discounted": "the seller's market netback is W x (1 - tau - parameter)",
            "closed": "no trade",
        },
        "rows": rows,
    }


# --- the size ladder and the transport spread --------------------------------------------


def ladder(by_origin: list[dict[str, str]]) -> dict[str, Any]:
    """ADR 0041 Decision 4: top = the largest monthly flow on any link among the four in
    January 2019 - April 2022, to one significant figure; three times smaller per step.
    Links are read from the importer's row (flow ``import``), whichever record filled it."""
    months = set(month_range(*LADDER_SPAN))
    best: dict[str, tuple[float, dict[str, str], str]] = {}
    for row in by_origin:
        if (
            row["period"] not in months
            or row["flow"] != "import"
            or row["reporter"] not in COUNTRIES
            or row["partner"] not in COUNTRIES
            or row["status"] != "value"
        ):
            continue
        amount = volume(row, row["commodity"], row["period"])
        if amount is None:
            continue
        if row["commodity"] not in best or amount[0] > best[row["commodity"]][0]:
            best[row["commodity"]] = (amount[0], row, amount[1])
    out = {}
    for series in SERIES:
        if series not in best:
            out[series] = cell(
                None, FLOW_UNIT[series], PROVISIONAL, f"{BY_ORIGIN_FILE}, {LADDER_SPAN}",
                reason="no flow on any link among the four countries in the span",
            )  # fmt: skip
            continue
        largest, row, label = best[series]
        top = one_significant_figure(largest)
        steps = [_round(top / LADDER_RATIO**k) for k in reversed(range(LADDER_STEPS))]
        link = f"{row['partner']}->{row['reporter']} {row['period']}"
        spread = row["method"] in SPREAD_REASONS
        out[series] = cell(
            steps,
            FLOW_UNIT[series],
            PROVISIONAL if spread else ESTIMATED,
            (
                f"{BY_ORIGIN_FILE}: largest link among the four in {LADDER_SPAN[0]} to "
                f"{LADDER_SPAN[1]}, {link}, {_round(largest)} {FLOW_UNIT[series]} "
                f"({row['source']}; method {row['method']}, volume label {label}), rounded "
                f"to one significant figure (ADR 0041 Decision 4)"
            ),
            reason=SPREAD_REASONS[row["method"]] if spread else "",
            top=top,
            largest_link=link,
            largest_flow=_round(largest),
        )
    return out


def _own_record(row: dict[str, str], who: str) -> tuple[float, float] | None:
    """(US dollars, tonnes) of ``who``'s own monthly record on this row, if any."""
    if row["method"] != "monthly":
        return None
    if row["record_of"] == who and row["status"] == "value":
        value, tonnes = _float(row["value_usd"]), _float(row["volume_t"])
    elif row["other_record_of"] == who and row["other_status"] == "value":
        value, tonnes = _float(row["other_value_usd"]), _float(row["other_volume_t"])
    else:
        return None
    if not value or not tonnes:
        return None
    return value, tonnes


def transport_spread(
    by_origin: list[dict[str, str]], pipeline: pipeline_spread.Result | None = None
) -> dict[str, Any]:
    """ADR 0042 Decision 2: tau_k = half the median CIF/FOB margin, 2015-2021.

    For each partner-year: China's CIF import unit value from the partner (its own
    monthly records, summed over the year) divided by the partner's FOB export unit
    value to China (its own monthly records), where both reported that year. The
    margin is that ratio minus one; tau_k is half its median over partner-years.

    Pipeline gas, when ``pipeline`` is given: the partner-years of
    ``tradeflows.pipeline_spread`` instead (annual records, China's five pipeline
    suppliers, weights not estimated by Comtrade), since the four countries give none.
    """
    years = range(MARGIN_YEARS[0], MARGIN_YEARS[1] + 1)
    sums: dict[tuple[str, str, int, str], list[float]] = {}
    for row in by_origin:
        if (
            row["reporter"] != "CHN"
            or row["flow"] != "import"
            or row["partner"] not in COUNTRIES
            or int(row["period"][:4]) not in years
        ):
            continue
        key = (row["commodity"], row["partner"], int(row["period"][:4]))
        for who, side in (("CHN", "cif"), (row["partner"], "fob")):
            record = _own_record(row, who)
            if record is not None:
                total = sums.setdefault((*key, side), [0.0, 0.0])
                total[0] += record[0]
                total[1] += record[1]
    out = {}
    for series in SERIES:
        ratios: list[dict[str, Any]] = []
        for partner in COUNTRIES[1:]:
            for year in years:
                cif = sums.get((series, partner, year, "cif"))
                fob = sums.get((series, partner, year, "fob"))
                if cif and fob:
                    ratios.append(
                        {"partner": partner, "year": year,
                         "ratio": _round((cif[0] / cif[1]) / (fob[0] / fob[1]))}
                    )  # fmt: skip
        source = (
            f"{BY_ORIGIN_FILE}: China's own monthly CIF import records and the partner's "
            f"own monthly export records (the losing record kept in other_*, FOB by "
            f"Comtrade's export valuation), summed by partner-year, {years[0]}-{years[-1]}"
        )
        if series == PIPELINE_GAS and pipeline is not None:
            out[series] = _pipeline_spread_cell(pipeline)
            continue
        if not ratios:
            out[series] = cell(
                None, "share of W", PROVISIONAL, source,
                reason="no partner-year in which both China and the partner reported this "
                "series monthly to Comtrade",
            )  # fmt: skip
            continue
        median = statistics.median(float(r["ratio"]) for r in ratios)
        tau = _round((median - 1) / 2)
        extra: dict[str, Any] = {"partner_years": ratios, "median_ratio": _round(median)}
        if tau < 0:
            out[series] = cell(
                tau, "share of W", PROVISIONAL, source,
                reason="the median CIF/FOB ratio is below 1, so the half-margin is negative; "
                "ADR 0042 assumes a positive transport cost",
                **extra,
            )  # fmt: skip
        else:
            out[series] = cell(tau, "share of W", ESTIMATED, source, **extra)
    return out


PIPELINE_SPREAD_SOURCE = (
    f"Comtrade annual records, HS {pipeline_spread.HS}, {pipeline_spread.YEARS[0]}-"
    f"{pipeline_spread.YEARS[-1]}: China's CIF imports from Kazakhstan, Uzbekistan, "
    "Turkmenistan, Myanmar and Russia against each partner's FOB exports to China; ADR 0042 "
    "Decision 2 says 'a partner', so China's pipeline suppliers outside the four countries "
    "count; a partner-year needs both records with net weights that Comtrade did not "
    "estimate; docs/research/m6-sources-2026-11-15/pipeline-gas-spread.md"
)


# Owner decision, November 16, 2026 (option 1 of the source note
# docs/research/m6-sources-2026-11-15/pipeline-gas-spread.md): with no usable Comtrade
# pair, pipeline gas takes an engineering estimate, a recorded deviation from ADR 0042
# Decision 2's CIF/FOB rule.
PIPELINE_ENGINEERING_RATE = Decimal("0.02")  # half-margin per 1,000 km
PIPELINE_ENGINEERING_KM = 1833  # Turkmen-Uzbek border to Khorgos (China's border)
PIPELINE_ENGINEERING_SOURCE = (
    "engineering estimate (owner decision, November 16, 2026; a recorded deviation from "
    "ADR 0042 Decision 2): Kaufmann and Feizlmayr (ILF Consulting), Oil & Gas Journal, "
    "March 8, 2004, Turkmenistan-Shanghai pipeline transport cost $1.43/MMBtu over "
    "6,300 km, about 4% of a $5.75/MMBtu border price per 1,000 km, so a 2% half-margin "
    "per 1,000 km; times the 1,833 km of the Central Asia-China pipeline from the "
    "Turkmen-Uzbek border to Khorgos (Global Energy Monitor, Central Asia-China Gas "
    "Pipeline). Russia's pipeline gas is priced at the Chinese border, so this is an "
    "upper reading for that route. Notes: docs/research/m6-sources-2026-11-15/"
    "band-delta.md item 3 and pipeline-gas-spread.md"
)


def _pipeline_engineering_cell(trade_check: dict[str, Any]) -> dict[str, Any]:
    tau = _round(float(PIPELINE_ENGINEERING_RATE * PIPELINE_ENGINEERING_KM / 1000))
    return cell(
        tau, "share of W", ESTIMATED, PIPELINE_ENGINEERING_SOURCE,
        rate_per_1000_km=str(PIPELINE_ENGINEERING_RATE), route_km=PIPELINE_ENGINEERING_KM,
        # Kept for the record under ``trade_label``: a nested ``label`` of "provisional"
        # would count as an open value.
        trade_data_check={
            **{k: v for k, v in trade_check.items() if k != "label"},
            "trade_label": trade_check["label"],
        },
    )  # fmt: skip


def _pipeline_spread_cell(result: pipeline_spread.Result) -> dict[str, Any]:
    trade = _pipeline_trade_cell(result)
    if trade["label"] == PROVISIONAL:
        return _pipeline_engineering_cell(trade)
    return trade


def _pipeline_trade_cell(result: pipeline_spread.Result) -> dict[str, Any]:
    ratios = [{k: r[k] for k in ("partner", "year", "ratio")} for r in result.partner_years]
    extra: dict[str, Any] = {"partner_years": result.partner_years, "excluded": result.excluded}
    if not ratios:
        return cell(
            None, "share of W", PROVISIONAL, PIPELINE_SPREAD_SOURCE,
            reason="no partner-year in which China's and the partner's records both have a "
            "net weight that Comtrade did not estimate", **extra,
        )  # fmt: skip
    median = statistics.median(float(r["ratio"]) for r in ratios)
    tau = _round((median - 1) / 2)
    extra["median_ratio"] = _round(median)
    if tau < 0:
        used = ", ".join(f"{r['partner']} {r['year']}" for r in ratios)
        return cell(
            tau, "share of W", PROVISIONAL, PIPELINE_SPREAD_SOURCE,
            reason=f"the median CIF/FOB ratio of the {len(ratios)} partner-years with "
            f"weights that Comtrade did not estimate ({used}) is {median:.4f}, below 1, so "
            "the half-margin is negative; ADR 0042 assumes a positive transport cost. "
            "Every other candidate partner-year is in 'excluded' with its reason",
            **extra,
        )  # fmt: skip
    return cell(tau, "share of W", ESTIMATED, PIPELINE_SPREAD_SOURCE, **extra)


# --- treasury and storage ----------------------------------------------------------------


def import_bill(
    row_cell: dict[str, Any], series: str, month: str, price: Price | None
) -> float | None:
    """The month's import bill at its own reference price, in US$ million (the payments
    of ``tradeflows.units``, ADR 0041 Decision 1)."""
    if row_cell["value"] is None or price is None or price.value is None:
        return None
    amount = float(row_cell["value"])
    if series == CRUDE:
        return units.crude_payment_musd(amount, days_in(month), price.value)
    if series in GAS:
        return units.gas_payment_musd(amount, price.value)
    return units.bulk_payment_musd(amount, price.value)


def treasury(
    window: Window,
    totals: Totals,
    prices: dict[tuple[str, str], Price],
    earlier: list[str],
    profiles: dict[tuple[str, str], seasonal.Profile] | None = None,
) -> dict[str, Any]:
    """ADR 0041 Decision 7 as amended November 8, 2026.

    2 x run length x the mean monthly import bill at reference prices over the base
    months. A month's bill is its imports times that month's own Pink Sheet price, the
    price the engine pairs with that need in the next round (need(m) at W(m)). Months
    with no import total are left out of the series' mean and the months used are
    recorded. A series with no such month among the base months uses the latest months
    before them that have one (as many as there are base months), labeled provisional.
    """

    def bills(
        country: str, series: str, months: Iterable[str]
    ) -> list[tuple[str, float, dict[str, Any]]]:
        found = []
        for month in months:
            row = totals.get(month, country, "import", series)
            flow = flow_cell(
                totals, row, country, "import", series, month, window.rounds[0], profiles
            )
            bill = import_bill(flow, series, month, prices.get((series, month)))
            if bill is not None:
                found.append((month, bill, flow))
            if len(found) == len(window.base):
                break
        return found

    out = {}
    for country in COUNTRIES:
        components: dict[str, Any] = {}
        total, labels, reasons = 0.0, [ESTIMATED], []
        for series in SERIES:
            used = bills(country, series, window.base)
            fallback = not used
            if fallback:
                used = bills(country, series, reversed(earlier))
                labels.append(PROVISIONAL)
                reasons.append(
                    f"{series}: no base month has an import total and a price; the latest "
                    "earlier months with one are used (ADR 0041 Decision 7)"
                )
            if not used:
                reasons.append(f"{series}: no month with an import total and a price")
                components[series] = {"mean_bill": None, "months_used": []}
                continue
            for month, _, flow in used:
                labels.append(flow["label"])
                if flow["label"] == PROVISIONAL:
                    reasons.append(f"{series} {month}: {flow['reason']}")
            if series in GAS:
                factor, why = factor_label()
                labels.append(factor)
                if why:
                    reasons.append(f"{series}: the gas bill uses the mmbtu-per-bcm factor; {why}")
            mean = sum(bill for _, bill, _ in used) / len(used)
            total += mean
            components[series] = {
                "mean_bill": _round(mean, 3),
                "months_used": sorted(month for month, _, _ in used),
                "months_count": len(used),
                "fallback": fallback,
            }
        label = worst(labels)
        out[country] = cell(
            _round(2 * window.run_length * total, 3),
            MILLION_USD,
            label,
            (
                f"2 x run length {window.run_length} x mean monthly import bill "
                f"{_round(total, 3)} (the sum over series of each series' mean bill over the "
                f"months used; imports from {TOTALS_FILE} at the Pink Sheet primary price of "
                "the same month; gas at tradeflows.units' mmbtu-per-bcm factor)"
            ),
            reason="; ".join(dict.fromkeys(reasons)) if label == PROVISIONAL else "",
            mean_monthly_bill=_round(total, 3),
            components=components,
        )
    return out


# ADR 0045's days of use per cell (Proposed values, November 5, 2026), with the label each
# takes until the table is frozen. Figures are from docs/research/m6-storage-capacity-sources.md.
SOURCES_DOC = "docs/research/m6-sources-2026-11-15/storage.md"
# Rechecked on its page by a separate search, November 15, 2026; the owner accepted that
# recheck in place of ADR 0045's second reader (decision of November 15, 2026).
CHECKED = f"rechecked on its page, November 15, 2026 ({SOURCES_DOC})"
# Owner decision, November 15, 2026: where no WASDE edition lists the country, the October
# 2026 PSD download is accepted, a recorded deviation from ADR 0045 Decision 3's vintage.
PSD_DEVIATION = (
    "October 2026 PSD download, accepted by the owner on November 15, 2026 as a recorded "
    "deviation from the vintage rule: no WASDE edition lists this country and series"
)
PSD_DEVIATION_H4 = PSD_DEVIATION.replace("November 15", "November 17")
# need and sell spread from the PSD download, accepted by the owner
PSD_ACCEPTED = {
    ("RUS", SOYBEANS): PSD_DEVIATION,
    ("IRN", SOYBEANS): PSD_DEVIATION_H4,  # holdout decision H4
    ("IRN", WHEAT): PSD_DEVIATION_H4,
}
DEFAULT = "ADR 0045 Decision 4: 90 days of use, default, no published figure"
# US split: NASS Grain Stocks, January 12, 2024: capacity on-farm 13,592 + off-farm 11,875.9
# million bu; December 1, 2023 stocks (thousand bu) corn 12,168,869, sorghum 188,345, oats
# 62,576, barley 142,171, all wheat 1,410,254, soybeans 2,999,949; 27.2155 kg/bu.
# China split: more than 700 Mt all-grain capacity, end 2023 (CGTN/Xinhua, June 2, 2024),
# by WASDE-655 (December 2024) 2023/24 ending stocks: wheat 134.50, coarse grains 213.55,
# rice 103.00, soybeans 43.31 Mt. Russia split: more than 166 Mt (Interfax, February 14,
# 2024), by WASDE-655 wheat 11.69 and coarse grains 1.71 Mt and PSD soybeans 0.544 Mt.
DAYS: dict[tuple[str, str], tuple[float, str, str, str]] = {
    # (country, group): (days, basis, source, reason; blank reason = not provisional)
    ("USA", CRUDE): (86, "capacity", "SPR authorized 714 Mb plus commercial working capacity "
                     "683.7 Mb (EIA, March 31, 2024) over 2024 refinery input 16,225 kb/d; "
                     + CHECKED, ""),
    ("USA", "gas"): (51, "capacity", "EIA design working gas 4,666 Bcf (November 2023) over 2024 "
                     "consumption 33,056 Bcf; " + CHECKED, ""),
    ("USA", SOYBEANS): (682, "capacity_split", "all-grain capacity 25,467.9 million bu (NASS, "
                        "January 12, 2024) times the soybean share of December 1, 2023 stocks "
                        "(0.17676) = 122.51 Mt, over WASDE-655 2023/24 use 65.59 Mt; " + CHECKED, ""),
    ("USA", WHEAT): (697, "capacity_split", "all-grain capacity 25,467.9 million bu (NASS, "
                     "January 12, 2024) times the wheat share of December 1, 2023 stocks "
                     "(0.08309) = 57.59 Mt, over WASDE-655 2023/24 use 30.16 Mt; " + CHECKED, ""),
    ("CHN", CRUDE): (90, "default", DEFAULT + " (the 2017 inventory of 37.73 Mt is about 19 "
                     "days of 2023 crude runs, a lower bound, not a capacity)", ""),
    ("CHN", "gas"): (28, "capacity", "more than 30 bcm design working gas (China Energy News, "
                     "June 17, 2024) over 2023 apparent use 394.5 bcm (NDRC via Qianzhan, "
                     "April 30, 2024); " + CHECKED, ""),
    ("CHN", SOYBEANS): (184, "capacity_split", "more than 700 Mt all-grain capacity times the "
                        "soybean share of WASDE-655 2023/24 stocks (0.0876) = 61.33 Mt, over "
                        "use 121.80 Mt; " + CHECKED, ""),
    ("CHN", WHEAT): (453, "capacity_split", "more than 700 Mt all-grain capacity times the wheat "
                     "share of WASDE-655 2023/24 stocks (0.2721) = 190.45 Mt, over use 153.50 "
                     "Mt; " + CHECKED, ""),
    ("RUS", CRUDE): (27, "capacity", "Transneft tank capacity more than 24 million m3 for crude "
                     "and products (Argus, March 31, 2021, citing a Transneft presentation), an "
                     "upper bound for crude, over 2023 primary refining 275 Mt (5.52 mb/d; "
                     "Novak via TASS); " + CHECKED, ""),
    ("RUS", "gas"): (54, "proxy", "Gazprom record working-gas inventory 72.662 bcm (Interfax, "
                     "October 28, 2022) over 2023 domestic use 495.6 bcm (GECF via Trend, "
                     "December 20, 2024); " + CHECKED, ""),
    ("RUS", SOYBEANS): (360, "capacity_split", "more than 166 Mt all-grain capacity times the "
                        "soybean share of stocks (0.0390) = 6.48 Mt, over PSD use 6.57 Mt; "
                        + PSD_DEVIATION, ""),
    ("RUS", WHEAT): (1302, "capacity_split", "more than 166 Mt all-grain capacity times the "
                     "wheat share of stocks (0.8383) = 139.17 Mt, over WASDE-655 2023/24 use "
                     "39.00 Mt; " + CHECKED, ""),
    ("IRN", CRUDE): (90, "default", DEFAULT, ""),
    ("IRN", "gas"): (5, "capacity", "Sarajeh and Shourijeh D 3.25 bcm (Trend, March 14, 2022) "
                     "over 249 bcm use in the year to March 19, 2024 (NIGC via Tehran Times, "
                     "April 3, 2024); " + CHECKED, ""),
    ("IRN", SOYBEANS): (58, "lower_bound", "PSD 2023/24 ending stocks 0.430 Mt over use "
                        "2.705 Mt; " + PSD_DEVIATION, ""),
    ("IRN", WHEAT): (452, "capacity", "21.41 Mt wheat storage (Government Trading Corporation "
                     "via IRNA, November 7, 2022) over PSD 2023/24 use 17.3 Mt; " + CHECKED
                     + "; use: " + PSD_DEVIATION, ""),
}  # fmt: skip


def storage(
    window: Window,
    totals: Totals,
    profiles: dict[tuple[str, str], seasonal.Profile] | None = None,
) -> dict[str, Any]:
    """ADR 0045: days of use x the cell's mean daily need plus sell amount over the base
    months, in stock units (kb, bcm, kt). Gas: one capacity for LNG and pipeline gas."""
    out: dict[str, Any] = {}
    for country in COUNTRIES:
        out[country] = {}
        for group, members in STORAGE_GROUPS.items():
            days, basis, figure, days_reason = DAYS[(country, group)]
            daily: list[float] = []
            used: list[str] = []
            labels: list[str] = []
            reasons: list[str] = []
            for month in window.base:
                flows = [
                    (s, flow_cell(totals, totals.get(month, country, flow, s), country, flow,
                                  s, month, window.rounds[0], profiles))
                    for s in members
                    for flow in ("import", "export")
                ]  # fmt: skip
                if any(f["value"] is None for _, f in flows):
                    continue
                # crude is already a daily rate (kb/d); gas and grains are monthly volumes
                per_day = sum(
                    float(f["value"]) if s == CRUDE else float(f["value"]) / days_in(month)
                    for s, f in flows
                )
                flows_only = [f for _, f in flows]
                daily.append(per_day)
                used.append(month)
                labels.extend(f["label"] for f in flows_only)
                reasons.extend(f["reason"] for f in flows_only if f["label"] == PROVISIONAL)
            days_label = PROVISIONAL if days_reason else ESTIMATED
            days_cell = cell(
                days, "days of use", days_label, f"ADR 0045, Proposed values: {figure}",
                reason=days_reason, basis=basis,
            )  # fmt: skip
            unit = STOCK_UNIT[group]
            if not daily:
                out[country][group] = cell(
                    None, unit, PROVISIONAL, "no base month with every flow",
                    reason="no base month has the need and sell amounts", days=days_cell,
                )  # fmt: skip
                continue
            mean = sum(daily) / len(daily)
            label = worst([days_label, *labels])
            reason = "; ".join(dict.fromkeys(([days_reason] if days_reason else []) + reasons))
            out[country][group] = cell(
                _round(days * mean, 6),
                unit,
                label,
                (
                    f"{days} days x mean daily (need + sell) {_round(mean, 6)} {unit}/day over "
                    f"{len(used)} base months ({', '.join(members)})"
                ),
                reason=reason if label == PROVISIONAL else "",
                days=days_cell,
                mean_daily_flow=_round(mean, 6),
                months_used=used,
                series=list(members),
            )
    return out


# --- the build ---------------------------------------------------------------------------


def walk_cells(node: Any, path: str = "") -> Iterator[tuple[str, dict[str, Any]]]:
    """Every cell in the document, with its path."""
    if isinstance(node, dict):
        if {"value", "unit", "label", "source"} <= node.keys():
            yield path, node
        for key, child in node.items():
            if isinstance(child, (dict, list)):
                yield from walk_cells(child, f"{path}.{key}" if path else str(key))
    elif isinstance(node, list):
        for index, child in enumerate(node):
            yield from walk_cells(child, f"{path}[{index}]")


def content_hash(document: dict[str, Any]) -> str:
    body = {k: v for k, v in document.items() if k not in ("content_sha256", "built")}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build(window: Window, sources: Sources, built: str = "") -> dict[str, Any]:
    window.check()
    rounds = window.rounds
    lagged = [previous_month(t) for t in rounds]
    earlier = month_range("2010-01", previous_month(window.base[0]))
    allowed = set(window.base) | set(lagged) | set(earlier)

    # Owner decision B2: Russia's and Iran's 2025-2026 energy totals, filled before the
    # month filter (a stand-in reads 2024, before every month it fills).
    total_rows = energy_fill.fill(_csv(sources.load(sources.tables / TOTALS_FILE, "totals")))
    totals = Totals(total_rows, allowed)
    by_origin = _csv(sources.load(sources.tables / BY_ORIGIN_FILE, "by-origin"))
    prices_all = read_prices(sources.load(sources.prices / PRICES_FILE, "world prices"))
    prices = {k: v for k, v in prices_all.items() if k[1] in allowed}
    profiles = (
        seasonal.load_folder(sources.seasonal, sources.load_verified)
        if sources.seasonal is not None
        else None
    )
    pipeline = (
        pipeline_spread.load_folder(sources.pipeline_spread, sources.load_verified)
        if sources.pipeline_spread is not None
        else None
    )
    price_manifest = json.loads(sources.load(sources.prices / "manifest.json", "prices manifest"))
    table_manifest = json.loads(sources.load(sources.tables / "manifest.json", "tables manifest"))
    snapshot_dir = table_manifest.get("snapshot")
    snapshot_files: dict[str, str] = table_manifest.get("files", {})

    @functools.cache
    def mirror(country: str, year: int) -> list[commodity_sources.MirrorSum] | None:
        """The partners' annual records with ``country`` in the tables' snapshot: only a
        file the tables manifest lists, with the sha256 it recorded."""
        name = commodity_sources.comtrade_mirror_name(country, year)
        if name not in snapshot_files:
            return None  # the tables were built without this partner mirror
        path = Path(snapshot_dir or "") / name
        if not snapshot_dir or not path.exists():
            raise BuildError(
                f"the tables manifest lists {name}, but its snapshot file {path} is missing; "
                "the value-only LNG months need it (copy the snapshot or rebuild the tables)"
            )
        _, data = sources.load_verified(path, "partner mirror (value-only LNG months)")
        if sha256_hex(data) != snapshot_files[name]:
            raise BuildError(f"{path} does not match the sha256 the tables manifest recorded")
        return commodity_sources.read_comtrade_mirror(data, path.name, country, year)

    totals.mirror = mirror

    need: dict[str, Any] = {}
    sell: dict[str, Any] = {}
    for country in COUNTRIES:
        need[country], sell[country] = {}, {}
        for series in SERIES:
            need[country][series], sell[country][series] = {}, {}
            for t, source in zip(rounds, lagged):
                for flow, out in (("import", need), ("export", sell)):
                    row = totals.get(source, country, flow, series)
                    out[country][series][t] = flow_cell(
                        totals, row, country, flow, series, source, t, profiles
                    )

    world_price: dict[str, Any] = {}
    for series in SERIES:
        months = {}
        for t, source in zip(rounds, lagged):
            p = prices.get((series, source))
            if p is None or p.value is None:
                months[t] = cell(
                    None, "", PROVISIONAL, f"{PRICES_FILE}: {series}, {source}",
                    reason="no primary Pink Sheet price for the month", source_month=source,
                )  # fmt: skip
                continue
            months[t] = cell(
                p.value, p.unit, p.label if p.label in LABELS else PROVISIONAL, p.source,
                reason="" if p.label in LABELS else f"price label {p.label!r}",
                source_month=source, basis=p.basis, **({"note": p.note} if p.note else {}),
            )  # fmt: skip
        first = prices_all.get((series, lagged[0]))
        entry: dict[str, Any] = {
            "series": first.series if first else "",
            "reference": "W(t-1): the primary Pink Sheet series of month t-1 (ADR 0041 Decision 2)",
            "months": months,
        }
        if series == SOYBEANS:
            entry["basis_break"] = {
                "month": "2025-01",
                "from": "U.S Gulf Yellow Soybean #2, CIF Rotterdam",
                "to": "U.S. Soybeans, FOB U.S. Gulf",
                "in_window": any(m >= "2025-01" for m in lagged)
                and any(m < "2025-01" for m in lagged),
                "rule": "used as published, labeled; there is no overlap to splice on (ADR 0041 "
                "Decision 2)",
                "bases_in_window": sorted({c["basis"] for c in months.values() if "basis" in c}),
            }
        if series == PIPELINE_GAS:
            entry["proxy"] = "Europe TTF as a pipeline-gas proxy (ADR 0041 Decision 2)"
        world_price[series] = entry

    rules = physical_rules(window) + policy_rules(window) + legal_rules(window, sources)
    events_identity: dict[str, str] | None = None
    if window.kind == HOLDOUT:
        events = load_events(sources.events)
        rules += event_rules(window, events)
        events_identity = table_identity(sources.events)
        sources.read[shown(sources.events)] = {
            "role": "holdout event table",
            "sha256": sha256_hex(sources.events.read_bytes()),
        }

    parameters: dict[str, Any] = {
        "band": cell(
            list(BAND_MULTIPLES), "multiple of W(t-1)", ESTIMATED,
            "ADR 0041 Decision 3, width set by the owner on November 15, 2026: +/-35%, points "
            "rounded to whole percents. The largest discount found, January 2019 - April 2022: "
            "Urals delivered NWE $34.85/bbl below Dated Brent ($99.90) on April 8, 2022, 34.9% "
            "(IEA Oil Market Report, April 13, 2022); docs/research/m6-sources-2026-11-15/band-delta.md",
        ),
        "ladder": ladder(by_origin),
        "transport_half_spread": transport_spread(by_origin, pipeline),
        "delta_russia_crude": cell(
            DELTA, "share of W", ESTIMATED, DELTA_SOURCE,
            applied_in_window=window.kind == HOLDOUT,
        ),
        "reserve_weight": cell(
            0, "points per buffer unit", ESTIMATED, "ADR 0041 Decision 6: w = 0 in real-data "
            "versions until a separate ADR adopts stock targets",
        ),
    }  # fmt: skip
    if window.kind == HOLDOUT:
        parameters["g_k"] = {
            buyer: {
                s: cell(G_SHARES[buyer][s], "share of lagged need", ESTIMATED,
                        f"ADR 0042 Decision 6; {G_SOURCE}")
                for s in (CRUDE, LNG)
            }
            for buyer in COUNTRIES
        }  # fmt: skip

    commit, dirty = git_commit()
    document: dict[str, Any] = {
        "format": FORMAT,
        "config_version": CONFIG_VERSION,
        "window": window.describe(),
        "units": {
            "flow": FLOW_UNIT,
            "stock": STOCK_UNIT,
            "money": MILLION_USD,
            "crude": "need and sell amounts are kb/d for the month (ADR 0041 Decision 1); "
            "x kb/d in a month of n days moves x * n kb; source_volume_kb is month t-1's volume",
        },
        "labels": {
            REPORTED: "as the source reports it",
            MIRROR: "from partners' records",
            ESTIMATED: "converted, derived or computed by an accepted rule",
            PROVISIONAL: "no source yet, or a source that does not meet the accepted rule; "
            "see reason. A holdout run refuses to start while any remain.",
        },
        "conversion_factors": conversion_factors(),
        "need": need,
        "sell": sell,
        "world_price": world_price,
        "parameters": parameters,
        "treasury": treasury(window, totals, prices, earlier, profiles),
        "storage_capacity": storage(window, totals, profiles),
        "access": access_table(window, rules, hormuz_limit(need)),
    }
    provisional = []
    for path, found in walk_cells(document):
        if found["label"] == PROVISIONAL:
            provisional.append({"path": path, "reason": found["reason"]})
    summary: dict[str, int] = {}
    for item in provisional:
        section = item["path"].split(".")[0].split("[")[0]
        summary[section] = summary.get(section, 0) + 1
    document["provisional_count"] = len(provisional)
    document["provisional_by_section"] = dict(sorted(summary.items()))
    document["provisional"] = provisional
    document["manifest"] = {
        "sources": dict(sorted(sources.read.items())),
        "tables_build": {
            "build_version": table_manifest.get("build_version"),
            "snapshot": table_manifest.get("snapshot"),
            "code_commit": table_manifest.get("code_commit"),
        },
        "prices_build": {
            "build_version": price_manifest.get("build_version"),
            "edition": price_manifest.get("edition"),
            "pinksheet": price_manifest.get("pinksheet"),
            "code_commit": price_manifest.get("code_commit"),
        },
        "events_table": events_identity,
        "b2_energy_fill": {
            **energy_fill.summary(total_rows),
            "record": energy_fill.RECORD,
            "decision": energy_fill.DECISION,
        },
        "months_read": {
            "base": [window.base[0], window.base[-1]],
            "lagged": [lagged[0], lagged[-1]],
            "treasury_fallback_limit": previous_month(window.base[0]),
            "ladder": list(LADDER_SPAN),
            "transport_spread_years": list(MARGIN_YEARS),
        },
        "code_commit": commit,
        "code_dirty": dirty,
    }
    document["built"] = built
    document["content_sha256"] = content_hash(document)
    return document


# --- command line ------------------------------------------------------------------------


def latest(folder: Path) -> Path:
    found = sorted(
        p for p in folder.iterdir() if p.is_dir() and (p / "manifest.json").exists()
    ) if folder.exists() else []  # fmt: skip
    if not found:
        raise BuildError(f"no built folder with a manifest in {folder}")
    return found[-1]


def latest_complete(folder: Path) -> Path | None:
    """The latest download in ``folder`` with a manifest, or None. A download writes its
    manifest last, so an interrupted one (or a stray file) is not picked."""
    try:
        return latest(folder)
    except BuildError:
        return None


def latest_seasonal() -> Path | None:
    """The latest seasonal-profile download, or None (the cells then stay provisional)."""
    return latest_complete(data_root() / seasonal.FOLDER)


def latest_pipeline_spread() -> Path | None:
    """The latest pipeline-gas spread download, or None (the cell then stays provisional)."""
    return latest_complete(data_root() / pipeline_spread.FOLDER)


def output_path(window: Window, built: str) -> Path:
    return data_root() / "world_inputs" / f"world_inputs_{window.name}_{built}.json"


def write(document: dict[str, Any], target: Path, force: bool = False) -> bool:
    """Write atomically; refuse to replace a different file of the same name."""
    if target.exists():
        old = json.loads(target.read_text(encoding="utf-8"))
        if old.get("content_sha256") == document["content_sha256"]:
            return False
        if not force:
            raise BuildError(f"{target} exists with different content; pass --force")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", "utf-8")
    partial.replace(target)
    return True


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--window", choices=sorted(PRESETS), help="a preset window")
    parser.add_argument("--name", help="a custom window's name")
    parser.add_argument("--kind", choices=KINDS, default=DEVELOPMENT)
    parser.add_argument("--warmup", help="YYYY-MM:YYYY-MM")
    parser.add_argument("--run", help="YYYY-MM:YYYY-MM")
    parser.add_argument("--base", help="YYYY-MM:YYYY-MM")
    parser.add_argument("--tables", type=Path, help="four-commodity build folder (default latest)")
    parser.add_argument("--prices", type=Path, help="world-prices build folder (default latest)")
    parser.add_argument("--legal", type=Path, help="legal-text folder")
    parser.add_argument("--events", type=Path, default=EVENTS_FILE)
    parser.add_argument(
        "--seasonal", type=Path, help="seasonal-profile folder (default latest, if any)"
    )
    parser.add_argument(
        "--pipeline-spread", type=Path,
        help="pipeline-gas CIF/FOB download folder (default latest, if any)",
    )  # fmt: skip
    parser.add_argument("--download-legal", action="store_true", help="save the legal texts")
    parser.add_argument("--force", action="store_true", help="replace a different same-day file")
    args = parser.parse_args(argv)

    if args.window:
        window = PRESETS[args.window]
    elif args.name and args.warmup and args.run and args.base:
        window = _window(args.name, args.kind, args.warmup, args.run, args.base)
    else:
        parser.error("give --window, or --name with --warmup, --run and --base")
    window.check()
    legal = args.legal or data_root() / "raw" / "world_inputs" / "legal"
    if args.download_legal:
        for line in download_legal(window, legal):
            print(f"  {line}")
        return
    sources = Sources(
        tables=args.tables or latest(data_root() / "tradeflows" / "four_commodities"),
        prices=args.prices or latest(data_root() / "tradeflows" / "world_prices"),
        legal=legal,
        events=args.events,
        seasonal=args.seasonal or latest_seasonal(),
        pipeline_spread=args.pipeline_spread or latest_pipeline_spread(),
    )
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    document = build(window, sources, built)
    target = output_path(window, built)
    wrote = write(document, target, args.force)
    print(target, "(written)" if wrote else "(unchanged)")
    print(f"  content sha256 {document['content_sha256']}")
    print(f"  provisional cells: {document['provisional_count']}")
    for section, count in document["provisional_by_section"].items():
        print(f"    {section}: {count}")


if __name__ == "__main__":
    main()
