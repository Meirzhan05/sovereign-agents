"""Monthly trade tables for the four commodities (crude oil, LNG and pipeline gas,
soybeans, wheat) among China, the US, Russia, Iran and the rest of the world.

Two tables, built from one dated raw snapshot (rules in ``tradeflows/README.md``,
section "Four commodities"):

* ``by_origin_monthly.csv``: January 2010 to December 2024, one row per reporter,
  partner, flow, commodity and month, partners being the other three countries, the
  reporter's world total (``WLD``) and the rest of the world (``ROW``, derived).
* ``totals_monthly.csv``: each country's total imports and exports per commodity and
  month, January 2010 to August 2026. From 2025 it holds totals only.

**Blindness (holdout plan, TM6).** The holdout's scoring data are downloaded only
after the runs. No trade value split by partner may be downloaded for any month from
January 2025: every 2025-2026 request asks for a world total only. ``sources.check_blind``
enforces this on every planned request and every record read.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import tradeflows
from corpus import data_root

SLICE = "four_commodities"

FIRST_PERIOD = "2010-01"
LAST_BY_ORIGIN = "2024-12"  # the last month any by-origin value may come from
BLIND_FROM = "2025-01"  # from here on, totals only (holdout plan TM6)
LAST_TOTALS = "2026-08"  # the holdout window's last month

# UN M49 codes used by Comtrade, with ISO 3166-1 alpha-3 codes.
M49_TO_ISO3 = {156: "CHN", 842: "USA", 643: "RUS", 364: "IRN"}
ISO3_TO_M49 = {iso3: m49 for m49, iso3 in M49_TO_ISO3.items()}
COUNTRIES = tuple(M49_TO_ISO3.values())
WORLD_M49 = 0
WORLD = "WLD"  # a reporter's trade with the world: its total
REST = "ROW"  # derived: the world total minus the other three countries
PARTNERS = (*COUNTRIES, WORLD, REST)

# The months of China's imports by origin that the comparator session downloaded
# (raw/tradeflows/chn_imports_by_origin_201710_202204). They are read from that snapshot,
# hash-checked, and not downloaded again.
COMPARATOR_SLICE = "chn_imports_by_origin_201710_202204"
COMPARATOR_SNAPSHOT = "2026-11-05"
COMPARATOR_FIRST = "2017-10"
COMPARATOR_LAST = "2022-04"


@dataclass(frozen=True)
class Commodity:
    name: str
    hs_code: str
    unit: str  # the native volume column besides tonnes: "bbl", "m3" or ""
    gacc_row: str  # the row name in GACC's monthly bulletin table (14)
    jodi_product: str = ""  # JODI-Oil product code, crude only
    psd_code: str = ""  # USDA PSD commodity code, food only


COMMODITIES = (
    Commodity("crude_oil", "2709", "bbl", "Crude petroleum oils", jodi_product="CRUDEOIL"),
    Commodity("lng", "271111", "m3", "Natural gases in liquefied state"),
    Commodity("pipeline_gas", "271121", "m3", "Natural gases in gaseous state"),
    Commodity("soybeans", "1201", "", "Soya beans", psd_code="2222000"),
    Commodity("wheat", "1001", "", "Wheat and wheat flour", psd_code="0410000"),
)
# China's wheat imports change definition at the first holdout month: HS 1001 (wheat and
# meslin, no flour) to 2024, GACC's row "Wheat and wheat flour" (HS 1001 and 1101) from
# 2025. Table (14) has no wheat-only row. Flagged on every such row and in the sources
# document; whether to adjust it is the owner's decision (not decided).
WHEAT_DEFINITION_BREAK = (
    "definition break: from 2025 China's wheat is GACC's 'Wheat and wheat flour' (HS 1001 "
    "and 1101); to 2024 it is HS 1001 without flour"
)
BY_HS = {c.hs_code: c for c in COMMODITIES}
BY_NAME = {c.name: c for c in COMMODITIES}

# --- Conversion factors (fixed before any holdout run: holdout plan 1.0, TM6 stage 2) --

# The crude slice's factor (one constant for both slices), cited with this snapshot's file.
BARRELS_PER_TONNE = tradeflows.BARRELS_PER_TONNE
BARRELS_PER_TONNE_SOURCE = (
    f"{tradeflows.BARRELS_PER_TONNE_SOURCE} (unsd/energy_statistics_yearbook_2023_table_ii.pdf)"
)
# Canada Energy Regulator, Energy conversion tables, Liquefied Natural Gas (LNG):
# "1.0 Cubic metres (m³) natural gas | 7.2487 x 10^-4 Tonnes (t) LNG". The build reads
# the number from the saved page and refuses a page that no longer states it. Cubic
# metres at 101.325 kPa and 15 °C (the page's volume table). The page says the values
# are approximations that vary with reference conditions and feed gas composition.
TONNES_LNG_PER_M3_GAS = 7.2487e-4
M3_GAS_PER_TONNE = 1 / TONNES_LNG_PER_M3_GAS
M3_GAS_PER_TONNE_SOURCE = (
    "Canada Energy Regulator, Energy conversion tables, Liquefied Natural Gas (LNG): "
    "1.0 cubic metre of natural gas = 7.2487 x 10^-4 tonnes of LNG, so 1 tonne = "
    f"{M3_GAS_PER_TONNE:.1f} cubic metres of natural gas (15 °C, 101.325 kPa); "
    "approximate, varies with feed gas composition (cer/conversion-tables.html). Applied "
    "to pipeline gas too: a tonne of gas of the same composition is the same volume "
    "whether it travels liquefied or by pipeline"
)
# The same page's volume table: "1.0 Cubic feet (cf) natural gas (@ 14.73 psia and 60° F) =
# 0.028317 Cubic metres (m³) (@ 101.325 kPaa and 15° C)". Used for EIA's US gas totals.
M3_PER_CUBIC_FOOT = 0.028317
M3_PER_CUBIC_FOOT_SOURCE = (
    "Canada Energy Regulator, Energy conversion tables, Volume: 1.0 cubic foot of natural "
    "gas (14.73 psia, 60 °F) = 0.028317 cubic metres (101.325 kPa, 15 °C) "
    "(cer/conversion-tables.html); applied to EIA's million cubic feet"
)
GACC_QUANTITY_TONNES = 10_000  # GACC's quantity unit "10000T"
GACC_VALUE_USD = 1_000  # GACC's "Unit:US$1,000"
PSD_TONNES = 1_000  # PSD's "(1000 MT)"


def month_range(first: str, last: str) -> list[str]:
    year, month = int(first[:4]), int(first[5:7])
    end = (int(last[:4]), int(last[5:7]))
    months = []
    while (year, month) <= end:
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


BY_ORIGIN_PERIODS = month_range(FIRST_PERIOD, LAST_BY_ORIGIN)
TOTALS_PERIODS = month_range(FIRST_PERIOD, LAST_TOTALS)
BLIND_PERIODS = month_range(BLIND_FROM, LAST_TOTALS)
COMPARATOR_PERIODS = month_range(COMPARATOR_FIRST, COMPARATOR_LAST)
YEARS = list(range(int(FIRST_PERIOD[:4]), int(LAST_BY_ORIGIN[:4]) + 1))


def raw_dir() -> Path:
    return data_root() / "raw" / "tradeflows" / SLICE


def build_dir() -> Path:
    return data_root() / "tradeflows" / SLICE


def comparator_dir() -> Path:
    return data_root() / "raw" / "tradeflows" / COMPARATOR_SLICE / COMPARATOR_SNAPSHOT
