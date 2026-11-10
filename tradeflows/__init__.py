"""Monthly real-world trade tables (Milestone 5).

First slice: crude oil (HS 2709) among Russia, China and the United States, 2024.
Raw downloads live outside git under ``raw_dir()``, one dated snapshot folder per
retrieval; built tables go under ``build_dir()``. Rules are in ``tradeflows/README.md``.
The hand-written table of the 38 holdout events is ``holdout_events.json``, read by
``tradeflows.events``.
"""

from __future__ import annotations

from pathlib import Path

from corpus import data_root

# Barrels per metric ton of crude: held in ``tradeflows.units`` with every other
# conversion factor (holdout plan 1.0, TM6 stage 2; proposed until the owner accepts).
from tradeflows.units import BARRELS_PER_TONNE as BARRELS_PER_TONNE
from tradeflows.units import BARRELS_PER_TONNE_SOURCE as BARRELS_PER_TONNE_SOURCE

YEAR = 2024
HS_CODE = "2709"
COMMODITY = "crude_oil"

# UN M49 codes used by UN Comtrade, with ISO 3166-1 alpha-3 codes. The build checks
# this mapping against the snapshot of Comtrade's partnerAreas reference file.
M49_TO_ISO3 = {156: "CHN", 643: "RUS", 842: "USA"}
COUNTRIES = tuple(M49_TO_ISO3.values())


def slice_name(year: int = YEAR) -> str:
    return f"hs2709_chn_rus_usa_{year}"


def slice_raw_dir(year: int = YEAR) -> Path:
    """Dated snapshot folders for one year's slice (never inside the repository)."""
    return data_root() / "raw" / "tradeflows" / slice_name(year)


def build_dir(year: int = YEAR) -> Path:
    return data_root() / "tradeflows" / slice_name(year)


def periods(year: int = YEAR) -> list[str]:
    return [f"{year}-{month:02d}" for month in range(1, 13)]
