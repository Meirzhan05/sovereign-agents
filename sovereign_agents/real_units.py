"""Real units of configuration version 11 (ADR 0041, Decision 1).

The engine keeps every balance an integer so that settlement conserves
exactly and no rounding accumulates across rounds. The integer storage units
are fixed here and only converted for display:

| Series         | Traded as         | Stored as        | Shown as | Price unit |
|----------------|-------------------|------------------|----------|------------|
| crude_oil      | kb/d for a month  | kb               | kb, kb/d | $/bbl      |
| pipeline_gas   | million m3 (mcm)  | mcm              | bcm      | $/mmbtu    |
| lng            | million m3 (mcm)  | mcm              | bcm      | $/mmbtu    |
| soybeans       | kt                | kt               | kt       | $/t        |
| wheat          | kt                | kt               | kt       | $/t        |

Money is stored in thousand US dollars and shown in million US dollars, the
ADR's unit. Prices are stored in US cents per price unit.

Crude is traded as a rate but stored as a volume (ADR 0041 Decision 1, PR #62
clarification): ``x`` kb/d in a month of ``n`` days moves ``x * n`` kb. A
payment or a valuation is computed once from the stored volume and rounded
half-even to a whole thousand dollars, so both sides of a trade move the same
integer.

The bcm-to-mmbtu factor (ADR 0041 Decision 1) has no sourced value yet. It is
passed in from the world-inputs file, where it is labeled provisional until
stage 2 fixes it, and never defaulted here.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

CRUDE = "crude_oil"
PIPELINE_GAS = "pipeline_gas"
LNG = "lng"
SOYBEANS = "soybeans"
WHEAT = "wheat"
SERIES = (CRUDE, LNG, PIPELINE_GAS, SOYBEANS, WHEAT)
GAS_SERIES = (LNG, PIPELINE_GAS)


@dataclass(frozen=True)
class SeriesUnits:
    """Storage and display units of one traded series."""

    series: str
    trade_unit: str
    stock_unit: str
    display_unit: str
    price_unit: str
    rate: bool  # traded as a rate per day (crude), stored as a volume

    @property
    def display_divisor(self) -> int:
        """Stored units per displayed unit (1,000 mcm per bcm for gas)."""
        return 1000 if self.series in GAS_SERIES else 1


UNITS: dict[str, SeriesUnits] = {
    CRUDE: SeriesUnits(CRUDE, "kb/d", "kb", "kb", "$/bbl", True),
    PIPELINE_GAS: SeriesUnits(PIPELINE_GAS, "mcm", "mcm", "bcm", "$/mmbtu", False),
    LNG: SeriesUnits(LNG, "mcm", "mcm", "bcm", "$/mmbtu", False),
    SOYBEANS: SeriesUnits(SOYBEANS, "kt", "kt", "kt", "$/t", False),
    WHEAT: SeriesUnits(WHEAT, "kt", "kt", "kt", "$/t", False),
}


def units(series: str) -> SeriesUnits:
    try:
        return UNITS[series]
    except KeyError:
        raise ValueError(f"unknown series {series!r}; expected one of {', '.join(SERIES)}") from None


def check_month(month: str) -> tuple[int, int]:
    """Parse ``YYYY-MM`` strictly."""
    if not isinstance(month, str) or len(month) != 7 or month[4] != "-":
        raise ValueError(f"month must be YYYY-MM, got {month!r}")
    year, number = month[:4], month[5:]
    if not (year.isdigit() and number.isdigit()) or not 1 <= int(number) <= 12:
        raise ValueError(f"month must be YYYY-MM, got {month!r}")
    return int(year), int(number)


def days_in_month(month: str) -> int:
    year, number = check_month(month)
    return calendar.monthrange(year, number)[1]


def previous_month(month: str) -> str:
    year, number = check_month(month)
    return f"{year - 1}-12" if number == 1 else f"{year}-{number - 1:02d}"


def next_month(month: str) -> str:
    year, number = check_month(month)
    return f"{year + 1}-01" if number == 12 else f"{year}-{number + 1:02d}"


def month_range(start: str, count: int) -> tuple[str, ...]:
    """``count`` consecutive months from ``start``."""
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("month count must be a nonnegative integer")
    months, month = [], start
    check_month(start)
    for _ in range(count):
        months.append(month)
        month = next_month(month)
    return tuple(months)


def stock_volume(series: str, quantity: int, month: str) -> int:
    """Stored volume moved by a traded quantity in ``month``.

    Crude quantities are kb/d and move ``quantity * days`` kb; other series
    are already monthly volumes.
    """
    _positive_or_zero(quantity, "quantity")
    return quantity * days_in_month(month) if units(series).rate else quantity


def _positive_or_zero(value: int, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _factor(series: str, mmbtu_per_mcm: Decimal | None) -> Decimal:
    if series not in GAS_SERIES:
        return Decimal(1)
    if mmbtu_per_mcm is None:
        raise ValueError("gas valuation needs the mmbtu-per-mcm factor from the world inputs")
    factor = Decimal(mmbtu_per_mcm)
    if not factor.is_finite() or factor <= 0:
        raise ValueError("mmbtu-per-mcm factor must be positive and finite")
    return factor


def value_thousand_usd(
    series: str, volume: int, price_cents: int, *, mmbtu_per_mcm: Decimal | None = None
) -> int:
    """Value of a stored volume at a price, in whole thousand US dollars.

    - crude: kb x $/bbl = $ thousand (1,000 bbl per kb);
    - grains: kt x $/t = $ thousand (1,000 t per kt);
    - gas: mcm x mmbtu/mcm x $/mmbtu / 1,000 = $ thousand.

    Rounded half-even once, so a payment is one integer moved by both sides.
    """
    units(series)
    _positive_or_zero(volume, "volume")
    _positive_or_zero(price_cents, "price_cents")
    dollars_thousand = Decimal(volume) * Decimal(price_cents) / Decimal(100)
    if series in GAS_SERIES:
        dollars_thousand = dollars_thousand * _factor(series, mmbtu_per_mcm) / Decimal(1000)
    return int(dollars_thousand.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def payment_thousand_usd(
    series: str,
    quantity: int,
    price_cents: int,
    month: str,
    *,
    mmbtu_per_mcm: Decimal | None = None,
) -> int:
    """Payment for a traded quantity at a price in ``month``, in $ thousand."""
    return value_thousand_usd(
        series, stock_volume(series, quantity, month), price_cents, mmbtu_per_mcm=mmbtu_per_mcm
    )


def million_usd(thousand_usd: int) -> str:
    """Display a stored $ thousand amount in $ million, three decimals."""
    return f"{Decimal(thousand_usd) / Decimal(1000):.3f}"


def dollars(price_cents: int) -> str:
    """Display a stored price in dollars, two decimals."""
    return f"{Decimal(price_cents) / Decimal(100):.2f}"


def display_quantity(series: str, quantity: int) -> str:
    """Display a stored or traded quantity in its display unit."""
    divisor = units(series).display_divisor
    if divisor == 1:
        return str(quantity)
    return f"{Decimal(quantity) / Decimal(divisor):.3f}"
