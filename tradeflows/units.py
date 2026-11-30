"""Unit conversion factors for the real-data world: the one place that holds them.

Holdout plan 1.0 fixes the units of every flow (crude in thousand barrels per day,
gas in billion cubic metres, soybeans and wheat in thousand tonnes) and requires the
factors that turn China's tonnes into those units to be fixed before any holdout run,
the same for reality and simulation (TM6, stage 2). ADR 0041 (Decision 1) adds the
factor from billion cubic metres to million British thermal units, which turns gas
volumes into payments at a $/mmbtu reference price.

Every value, its unit, the page it comes from (published by December 2024, with an
archived copy and the sha256 of the bytes read) and the alternatives considered are in
the source record ``RECORD``. During development a unit test checked that the record's
table and this module agree, and that no other module in ``tradeflows`` defines a
factor of its own; that test is not in this repository. The trade tables
(``tradeflows.table``, ``tradeflows.commodities``),
the world prices (``tradeflows.prices``) and the engine's real-unit version (ADR 0041,
not built) import the factors from here.

**Status: accepted** by the owner on November 10, 2026 (TM6 stage 2), with every
recommended choice: one world crude factor, one gas factor for LNG and pipeline gas,
and EI's 40 MJ/m³. ``STATUS`` and the record's own status line change together.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass

RECORD = "docs/research/conversion-factors-sources.md"
RECORD_VERSION = "conversion-factors-1"  # bump with any change to a value or source
STATUS = "accepted"  # owner, November 10, 2026 (TM6 stage 2)
SNAPSHOT = "raw/conversion_factors/2026-11-09"  # under corpus.data_root(), outside git

# --- The factors ------------------------------------------------------------------------

# F1. Barrels per metric ton of crude oil. UN Energy Statistics Yearbook 2021, Table II
# "Selected conversion factors for crude oil and oil products": conventional crude oil
# (average specific gravity), 7.32 barrels per metric ton. The 2021 edition was the
# current one in November 2024; the 2023 edition (PDF of December 12, 2025) states the
# same 7.32 but is not the source of record.
BARRELS_PER_TONNE = 7.32
BARRELS_PER_TONNE_SOURCE = (
    "UN Energy Statistics Yearbook 2021, Table II 'Selected conversion factors for crude "
    "oil and oil products': conventional crude oil (average specific gravity), 7.32 "
    "barrels per metric ton (unchanged in the 2023 edition)"
)

# F2. Cubic metres of natural gas per metric ton, LNG and pipeline gas alike. Canada
# Energy Regulator, Energy conversion tables, LNG section: "1.0 Cubic metres (m³)
# natural gas | 7.2487 x 10^-4 Tonnes (t) LNG"; cubic metres at 101.325 kPa and 15 °C.
# The page calls its LNG values approximations that vary with reference conditions and
# feed gas composition. The stated value is the tonnes per cubic metre; the factor used
# is its inverse (the page's own rounded inverse, 1,379.549, differs by 0.0006%).
TONNES_LNG_PER_M3_GAS = 7.2487e-4
M3_GAS_PER_TONNE = 1 / TONNES_LNG_PER_M3_GAS
M3_GAS_PER_TONNE_SOURCE = (
    "Canada Energy Regulator, Energy conversion tables, Liquefied Natural Gas (LNG): "
    "1.0 cubic metre of natural gas = 7.2487 x 10^-4 tonnes of LNG, so 1 tonne = "
    f"{M3_GAS_PER_TONNE:.1f} cubic metres of natural gas (15 °C, 101.325 kPa); "
    "approximate, varies with feed gas composition. Applied to pipeline gas too: one "
    "factor for every tonne of gas China reports, whether it travels liquefied or by "
    "pipeline"
)

# F3. Cubic metres per cubic foot of natural gas. Same page, volume section: "1.0 Cubic
# feet (cf) natural gas (@ 14.73 psia and 60° F) = 0.028317 Cubic metres (m³)
# (@ 101.325 kPaa and 15° C)". Used for EIA's million cubic feet.
M3_PER_CUBIC_FOOT = 0.028317
M3_PER_CUBIC_FOOT_SOURCE = (
    "Canada Energy Regulator, Energy conversion tables, Volume: 1.0 cubic foot of natural "
    "gas (14.73 psia, 60 °F) = 0.028317 cubic metres (101.325 kPa, 15 °C); applied to "
    "EIA's million cubic feet"
)

# F4. Million British thermal units per billion cubic metres of gas, gross calorific
# value (the basis of $/mmbtu gas prices). Energy Institute, Statistical Review of World
# Energy 2024: its gas volumes are standard cubic metres (15 °C, 1013 mbar)
# "standardised using a gross calorific value (GCV) of 40 MJ/m3". Gigajoules to mmbtu:
# Canada Energy Regulator, Energy terms, "1.0 Gigajoules (GJ) = 0.9478 Million British
# thermal units (MMBtu)". 40 MJ/m³ x 0.9478 = 0.037912 mmbtu per cubic metre.
GAS_GCV_MJ_PER_M3 = 40.0
MMBTU_PER_GJ = 0.9478
MMBTU_PER_M3_GAS = GAS_GCV_MJ_PER_M3 / 1000 * MMBTU_PER_GJ
MMBTU_PER_BCM = MMBTU_PER_M3_GAS * 1e9
MMBTU_PER_BCM_SOURCE = (
    "Energy Institute, Statistical Review of World Energy 2024: standard cubic metres "
    "(15 °C, 1013 mbar) standardised at a gross calorific value of 40 MJ/m3; Canada "
    "Energy Regulator, Energy terms: 1 GJ = 0.9478 MMBtu. 40 MJ/m3 x 0.9478 = 0.037912 "
    f"mmbtu per cubic metre, {MMBTU_PER_BCM / 1e6:.3f} million mmbtu per bcm (gross)"
)


@dataclass(frozen=True)
class Factor:
    """One factor as the source record's table states it."""

    key: str  # the record's row key, F1 ... F4
    name: str  # the constant in this module
    value: float  # the value as stated by the source (before any inverse)
    unit: str
    owner_choice: bool  # the record flags this choice as the owner's


FACTORS = (
    Factor("F1", "BARRELS_PER_TONNE", BARRELS_PER_TONNE, "bbl per t (crude)", True),
    Factor("F2", "TONNES_LNG_PER_M3_GAS", TONNES_LNG_PER_M3_GAS, "t per m3 (gas)", True),
    Factor("F3", "M3_PER_CUBIC_FOOT", M3_PER_CUBIC_FOOT, "m3 per cf (gas)", False),
    Factor("F4a", "GAS_GCV_MJ_PER_M3", GAS_GCV_MJ_PER_M3, "MJ per m3, gross (gas)", True),
    Factor("F4b", "MMBTU_PER_GJ", MMBTU_PER_GJ, "mmbtu per GJ", False),
)

# --- Conversions to the plan's units (holdout plan 1.0) ----------------------------------


def days_in_month(period: str) -> int:
    """Calendar days in ``YYYY-MM``."""
    return calendar.monthrange(int(period[:4]), int(period[5:7]))[1]


def tonnes_to_barrels(tonnes: float) -> float:
    return tonnes * BARRELS_PER_TONNE


def barrels_to_tonnes(barrels: float) -> float:
    return barrels / BARRELS_PER_TONNE


def barrels_to_kbd(barrels: float, days: int) -> float:
    """A month's barrels as thousand barrels per day, the monthly average."""
    return barrels / days / 1000


def tonnes_crude_to_kbd(tonnes: float, days: int) -> float:
    """China's crude in tonnes for a month of ``days`` days, in kb/d."""
    return barrels_to_kbd(tonnes_to_barrels(tonnes), days)


def kbd_to_kb(kbd: float, days: int) -> float:
    """A rate held for a month is a volume: ``x`` kb/d over ``days`` days moves x x days kb
    (ADR 0041, "Stocks are volumes")."""
    return kbd * days


def tonnes_gas_to_m3(tonnes: float) -> float:
    return tonnes * M3_GAS_PER_TONNE


def m3_gas_to_tonnes(m3: float) -> float:
    return m3 * TONNES_LNG_PER_M3_GAS


def tonnes_gas_to_bcm(tonnes: float) -> float:
    """China's LNG or pipeline gas in tonnes, in billion cubic metres."""
    return tonnes_gas_to_m3(tonnes) / 1e9


def cubic_feet_to_m3(cubic_feet: float) -> float:
    return cubic_feet * M3_PER_CUBIC_FOOT


def bcm_to_mmbtu(bcm: float) -> float:
    return bcm * MMBTU_PER_BCM


def tonnes_to_kt(tonnes: float) -> float:
    return tonnes / 1000


# --- Payments in real units (ADR 0041, Decision 1), million US dollars --------------------


def crude_payment_musd(kbd: float, days: int, usd_per_bbl: float) -> float:
    """kb/d x days in month x $/bbl / 1,000 = $ million."""
    return kbd * days * usd_per_bbl / 1000


def gas_payment_musd(bcm: float, usd_per_mmbtu: float) -> float:
    """bcm x mmbtu per bcm x $/mmbtu, in $ million (pipeline gas and LNG alike)."""
    return bcm_to_mmbtu(bcm) * usd_per_mmbtu / 1e6


def bulk_payment_musd(kt: float, usd_per_t: float) -> float:
    """kt x $/t / 1,000 = $ million (soybeans and wheat)."""
    return kt * usd_per_t / 1000
