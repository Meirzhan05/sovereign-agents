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
from tradeflows import energy_fill, units
from tradeflows.commodities import month_range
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
BAND_MULTIPLES = (0.70, 0.85, 1.00, 1.15, 1.30)  # ADR 0041 Decision 3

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

    def __init__(self, rows: list[dict[str, str]], allowed: set[str]) -> None:
        self.allowed = allowed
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
            reason="the table's row has a value in dollars but no volume",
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


PHYSICAL_REASON = (
    "ADR 0042 Decision 5: each physical-connectivity row cites a page published by "
    "December 2024; none is recorded yet"
)
NO_PIPELINE = (("USA", "CHN"), ("IRN", "CHN"), ("USA", "RUS"), ("USA", "IRN"), ("RUS", "IRN"))


def physical_rules(window: Window) -> list[Rule]:
    rules = []
    for a, b in NO_PIPELINE:
        for exporter, importer in ((a, b), (b, a)):
            rules.append(
                Rule("no_pipeline", "physical", exporter, importer, PIPELINE_GAS, "closed",
                     None, PROVISIONAL, f"ADR 0042 Decision 5: no pipeline between {a} and {b}",
                     PHYSICAL_REASON, window.rounds[0])
            )  # fmt: skip
    for importer in (*(c for c in COUNTRIES if c != "IRN"), WORLD):
        rules.append(
            Rule("no_iran_lng_export", "physical", "IRN", importer, LNG, "closed", None,
                 PROVISIONAL, "ADR 0042 Decision 5: Iran has no liquefaction plant",
                 PHYSICAL_REASON, window.rounds[0])
        )  # fmt: skip
    return rules


def policy_rules(window: Window) -> list[Rule]:
    """Rows ADR 0042 sets without a recorded text yet: they enter labeled provisional."""
    start = window.rounds[0]
    rules = [
        Rule("iran_crude_to_w_closed", "in_force", "IRN", WORLD, CRUDE, "closed", None,
             PROVISIONAL, "ADR 0042 Decision 5 (sanctioned sellers): Iran's crude to W closed",
             "ADR 0042 Decision 5: a page published by December 2024 must support the "
             "closed row before it is frozen; none is recorded yet", start)
    ]  # fmt: skip
    for series in SERIES:
        rules.append(
            Rule("china_tariff_on_us_in_force", "in_force", "USA", "CHN", series, "open", None,
                 PROVISIONAL,
                 f"ADR 0042 Decision 5: China's tariffs on US goods in force at {start}",
                 "any additional Chinese tariff on this US good in force at the first warm-up "
                 "month is not confirmed from a recorded legal text, so the row is entered as "
                 "open and labeled (ADR 0042 Decision 5)", start)
        )  # fmt: skip
    if window.kind == HOLDOUT:
        rules.append(
            Rule("russia_crude_discount", "in_force", "RUS", WORLD, CRUDE, "discounted", None,
                 PROVISIONAL, "ADR 0042 Decision 5 (sanctioned sellers): Russia's crude "
                 "netback discounted by delta", DELTA_REASON, start)
        )  # fmt: skip
    return rules


DELTA_REASON = (
    "ADR 0042 Decision 5: one delta for Russian crude from a page published by December "
    "2024 (for example Russia's Ministry of Finance Urals price against Brent, or an EIA "
    "or IEA statement of the discount); none is recorded yet"
)

# ADR 0042 Decision 6: the events the engine enforces. Each binds from its rule month.
HORMUZ_CLOSURE = ("H1", "H4")
IRAN_CHINA_CLOSURE = ("H1", "H2", "H4")
LIFTS = {"H3": ("H1", "H2")}
CHINA_TARIFFS = ("T1", "T3", "T4", "T5", "T6")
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
                         PROVISIONAL, source(event) + "; limit (1 - g_k) x the buyer's lagged need, "
                         "converted to stored units (kb, mcm or kt) for the round month",
                         G_REASON, event.rule_month, ends.get(key, ""), (key,))
                )  # fmt: skip
    for key in CHINA_TARIFFS:
        event = by_id[key]
        for code in event.products:
            if code not in HS_TO_SERIES:
                continue
            rules.append(
                Rule(f"event_{key}", "dated", "USA", "CHN", HS_TO_SERIES[code], "tariff", None,
                     PROVISIONAL, source(event) + "; China's rate on the US good, set, raised, "
                     "lowered or lifted per the event's notice",
                     "the rate comes from the rule table (ADR 0042 Decision 5), which is not "
                     "built yet", event.rule_month, "", (key,))
            )  # fmt: skip
    return rules


def access_table(window: Window, rules: list[Rule]) -> dict[str, Any]:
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
        best = deciding[0]
        parameters = {r.value for r in deciding}
        parameter = best.value if len(parameters) == 1 else None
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


def transport_spread(by_origin: list[dict[str, str]]) -> dict[str, Any]:
    """ADR 0042 Decision 2: tau_k = half the median CIF/FOB margin, 2015-2021.

    For each partner-year: China's CIF import unit value from the partner (its own
    monthly records, summed over the year) divided by the partner's FOB export unit
    value to China (its own monthly records), where both reported that year. The
    margin is that ratio minus one; tau_k is half its median over partner-years.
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
            flow = total_cell(row, series, month, f"{country} imports of {series}")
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
RECHECK = (
    "ADR 0045: every storage figure is rechecked on its page by a second reader before it "
    "enters the capacity table; not done yet"
)
PSD_VINTAGE = (
    "a lower bound from ending stocks in the October 2026 PSD download; ADR 0045 Decision 3 "
    "replaces it with the WASDE edition published by December 2024"
)
SPLIT = (
    "ADR 0045 Decision 3: the confirmed all-grain capacity split by each crop's share of "
    "stocks is computed at stage 2 and is not yet; the value is the ending-stocks lower bound "
    "from the October 2026 PSD download (a post-2024 vintage)"
)
OPEN_GAS = (
    "ADR 0045: domestic gas use on a page dated 2024 or earlier is still to source, so days "
    "of use cannot be computed; the value is Decision 4's 90-day default"
)
DEFAULT = "ADR 0045 Decision 4: 90 days of use, default, no published figure"
DAYS: dict[tuple[str, str], tuple[float, str, str, str]] = {
    # (country, group): (days, basis, source, reason; blank reason = not provisional)
    ("USA", CRUDE): (86, "capacity", "SPR authorized 714 Mb plus commercial working capacity "
                     "683.7 Mb (EIA, March 31, 2024) over 2024 refinery input 16,225 kb/d", RECHECK),
    ("USA", "gas"): (51, "capacity", "EIA design working gas 4,666 Bcf (November 2023) over 2024 "
                     "consumption 33,056 Bcf", RECHECK),
    ("USA", SOYBEANS): (52, "lower_bound", "PSD 2023/24 ending stocks 9.319 Mt over use "
                        "65.361 Mt", SPLIT),
    ("USA", WHEAT): (229, "lower_bound", "PSD 2023/24 ending stocks 18.954 Mt over use "
                     "30.18 Mt", SPLIT),
    ("CHN", CRUDE): (90, "default", DEFAULT + " (the 2017 inventory of 37.73 Mt is about 19 "
                     "days of 2023 crude runs, a lower bound, not a capacity)", ""),
    ("CHN", "gas"): (28, "capacity", "more than 30 bcm design working gas (China Energy News, "
                     "June 17, 2024) over 2023 apparent use 394.5 bcm", RECHECK),
    ("CHN", SOYBEANS): (130, "lower_bound", "PSD 2023/24 ending stocks 43.311 Mt over use "
                        "121.8 Mt", PSD_VINTAGE),
    ("CHN", WHEAT): (320, "lower_bound", "PSD 2023/24 ending stocks 134.523 Mt over use "
                     "153.5 Mt", PSD_VINTAGE),
    ("RUS", CRUDE): (90, "default", DEFAULT, ""),
    ("RUS", "gas"): (90, "open", "Gazprom record working-gas inventory 72.66 bcm (Interfax, "
                     "October 28, 2022), domestic use not sourced", OPEN_GAS),
    ("RUS", SOYBEANS): (30, "lower_bound", "PSD 2023/24 ending stocks 0.544 Mt over use "
                        "6.57 Mt (all-grain capacity more than 166 Mt, Interfax, February 14, "
                        "2024, not yet split)", SPLIT),
    ("RUS", WHEAT): (109, "lower_bound", "PSD 2023/24 ending stocks 11.688 Mt over use "
                     "39.0 Mt (all-grain capacity more than 166 Mt, not yet split)", SPLIT),
    ("IRN", CRUDE): (90, "default", DEFAULT, ""),
    ("IRN", "gas"): (90, "open", "Sarajeh and Shourijeh D 3.25 bcm (Trend, March 14, 2022), "
                     "domestic use not sourced", OPEN_GAS),
    ("IRN", SOYBEANS): (58, "lower_bound", "PSD 2023/24 ending stocks 0.430 Mt over use "
                        "2.705 Mt", PSD_VINTAGE),
    ("IRN", WHEAT): (452, "capacity", "21.41 Mt wheat storage (Government Trading Corporation "
                     "via IRNA, November 7, 2022) over PSD 2023/24 use 17.3 Mt", RECHECK + "; "
                     "and the use figure is from the October 2026 PSD download"),
}  # fmt: skip


def storage(window: Window, totals: Totals) -> dict[str, Any]:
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
                    (s, total_cell(totals.get(month, country, flow, s), s, month,
                                   f"{country} {flow}s of {s}"))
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
    price_manifest = json.loads(sources.load(sources.prices / "manifest.json", "prices manifest"))
    table_manifest = json.loads(sources.load(sources.tables / "manifest.json", "tables manifest"))

    need: dict[str, Any] = {}
    sell: dict[str, Any] = {}
    for country in COUNTRIES:
        need[country], sell[country] = {}, {}
        for series in SERIES:
            need[country][series], sell[country][series] = {}, {}
            for t, source in zip(rounds, lagged):
                for flow, out in (("import", need), ("export", sell)):
                    row = totals.get(source, country, flow, series)
                    out[country][series][t] = total_cell(
                        row, series, source, f"{country} {flow}s of {series}"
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
            list(BAND_MULTIPLES), "multiple of W(t-1)", PROVISIONAL,
            "ADR 0041 Decision 3: +/-30% in 15% steps",
            reason="the width must be confirmed from the largest discount to the reference "
            "price for any of the four countries' exports in January 2019 - April 2022, on a "
            "page published by April 2022; not sourced yet",
        ),
        "ladder": ladder(by_origin),
        "transport_half_spread": transport_spread(by_origin),
        "delta_russia_crude": cell(
            None, "share of W", PROVISIONAL, "ADR 0042 Decision 5", reason=DELTA_REASON,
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
                s: cell(None, "share of lagged need", PROVISIONAL, "ADR 0042 Decision 6",
                        reason=G_REASON)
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
        "treasury": treasury(window, totals, prices, earlier),
        "storage_capacity": storage(window, totals),
        "access": access_table(window, rules),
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
