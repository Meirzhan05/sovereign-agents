"""Price band, size ladder, F2 forecasts and P2 payoffs (ADR 0041).

Everything here is a pure function of a country's own state, the public band
of one commodity slot and the country's own market alternative, so the live
engine and the trace validator build the same menu, and the numerical
comparator reuses the exact stored forecast vector.

- **Band (Decision 3):** five price points at 0.65, 0.82, 1.00, 1.18 and 1.35
  times the reference price ``W(t-1)``, rounded half-even to a cent.
- **Ladder (Decision 4):** four sizes per series, each three times the one
  below; the top is the largest 2019 – April 2022 link to one significant
  figure (computed in the world-inputs file). Lower steps are the top divided
  by 3, 9 and 27, rounded half-even to a whole traded unit.
- **Legality:** the buyer can pay, with any duty, and the seller can deliver
  from its sell-only stock plus any consumable stock above its own protected
  need (ADR 0043, S2). A pair closed by the access
  table (ADR 0042) offers no cell; a tariff adds a duty the importer pays on
  top of the payment (T-a, a sink), shown on the cell.
- **F2 forecasts (Decision 5):** one probability per partner, direction and
  price point; every size at that point uses the same stored probability.
- **P2 payoffs (Decision 6, a recorded deviation from ``AGENTS.md``):**
  buyer ``V_b * min(q, gap) - p * q`` with ``V_b`` the landed market price (or
  the band top with no market access, and for units beyond a market limit);
  seller ``p * q - V_s * q`` with ``V_s`` the market netback (or zero with no
  market access, and for units beyond a market limit, mirroring the buyer).
  The reserve term is zero in real-data versions.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from .m1_rules import selection_reference
from .real_units import payment_thousand_usd, stock_volume, units, value_thousand_usd
from .series_rules import spare_stock

# Percent of the reference price at each band point (ADR 0041 Decision 3): the owner's
# +/-35% of November 15, 2026. A recording keeps the band its configuration holds, so the
# earlier +/-30% band of version 11 recordings made before that date stays replayable.
BAND_PERCENTS = (65, 82, 100, 118, 135)
EARLIER_BAND_PERCENTS = (70, 85, 100, 115, 130)  # ADR 0041 as accepted, November 7, 2026
KNOWN_BANDS = (BAND_PERCENTS, EARLIER_BAND_PERCENTS)
LADDER_STEPS = 4
LADDER_RATIO = 3
DIRECTIONS = ("BUY", "SELL")
PRICE_POLICY = "world_band"
FORECAST_FORMAT = "F2"
PAYOFF_VARIANT = "P2"


def round_half_even(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def point_label(percent: int) -> str:
    """Stable label of a band point, e.g. ``P082`` for 0.82 x W."""
    return f"P{percent:03d}"


def band_prices(reference_cents: int, percents: Iterable[int] = BAND_PERCENTS) -> dict[str, int]:
    """Band point label -> price in cents."""
    if isinstance(reference_cents, bool) or not isinstance(reference_cents, int) or reference_cents < 1:
        raise ValueError("reference price must be a positive integer number of cents")
    prices: dict[str, int] = {}
    for percent in percents:
        price = round_half_even(Decimal(reference_cents) * Decimal(percent) / Decimal(100))
        if price < 1:
            raise ValueError("a band point rounds to zero cents")
        prices[point_label(percent)] = price
    if len(set(prices.values())) != len(prices):
        raise ValueError("band points must be distinct prices")
    return prices


def ladder(top: int, steps: int = LADDER_STEPS, ratio: int = LADDER_RATIO) -> tuple[int, ...]:
    """Size ladder in traded units, smallest first, from its top step."""
    if isinstance(top, bool) or not isinstance(top, int) or top < 1:
        raise ValueError("ladder top must be a positive integer")
    sizes = tuple(
        round_half_even(Decimal(top) / Decimal(ratio**power)) for power in reversed(range(steps))
    )
    if sizes[0] < 1 or len(set(sizes)) != len(sizes):
        raise ValueError(f"ladder top {top} is too small for {steps} distinct steps")
    return sizes


@dataclass(frozen=True)
class SeriesBand:
    """Public terms of one commodity slot in one month."""

    series: str
    month: str
    reference_cents: int
    sizes: tuple[int, ...]
    mmbtu_per_mcm: Decimal | None = None
    percents: tuple[int, ...] = BAND_PERCENTS  # the configuration's band (a known band)

    def __post_init__(self) -> None:
        units(self.series)
        if tuple(self.percents) not in KNOWN_BANDS:
            raise ValueError(f"band percents must be one of {KNOWN_BANDS}")
        band_prices(self.reference_cents, self.percents)
        if not self.sizes or any(
            isinstance(size, bool) or not isinstance(size, int) or size < 1 for size in self.sizes
        ):
            raise ValueError("sizes must be positive integers")
        if list(self.sizes) != sorted(set(self.sizes)):
            raise ValueError("sizes must be distinct and ascending")

    @property
    def prices(self) -> dict[str, int]:
        return band_prices(self.reference_cents, self.percents)

    @property
    def top_cents(self) -> int:
        return self.prices[point_label(self.percents[-1])]

    def payment(self, quantity: int, price_cents: int) -> int:
        return payment_thousand_usd(
            self.series, quantity, price_cents, self.month, mmbtu_per_mcm=self.mmbtu_per_mcm
        )

    def value(self, volume: int, price_cents: int) -> int:
        return value_thousand_usd(self.series, volume, price_cents, mmbtu_per_mcm=self.mmbtu_per_mcm)

    def volume(self, quantity: int) -> int:
        return stock_volume(self.series, quantity, self.month)

    def as_dict(self) -> dict[str, Any]:
        return {
            "series": self.series,
            "month": self.month,
            "reference_cents": self.reference_cents,
            "prices": self.prices,
            "sizes": list(self.sizes),
            "mmbtu_per_mcm": None if self.mmbtu_per_mcm is None else str(self.mmbtu_per_mcm),
        }


@dataclass(frozen=True)
class MarketAlternative:
    """A country's own world-market alternative in one series (ADR 0042).

    ``None`` prices mean no market access on that side. ``buy_limit`` and
    ``sell_limit`` are the stored volumes the country may buy from, or sell to,
    the market this round, where a ``limited`` row applies.
    """

    landed_cents: int | None = None
    netback_cents: int | None = None
    buy_limit: int | None = None
    sell_limit: int | None = None


NO_MARKET = MarketAlternative()

# ``(exporter, importer) -> (closed, tariff rate)`` for one series and month
# (ADR 0042 access table); ``None`` means every pair is open.
PairAccess = Callable[[str, str], tuple[bool, Decimal]]


def _pair(access: PairAccess | None, exporter: str, importer: str) -> tuple[bool, Decimal]:
    return (False, Decimal(0)) if access is None else access(exporter, importer)


def duty(payment: int, rate: Decimal) -> int:
    """The importer's duty on a payment, in $ thousand (ADR 0042 T-a: paid to a sink)."""
    return round_half_even(Decimal(payment) * rate) if rate else 0


def buyer_payoff(
    band: SeriesBand, volume: int, payment: int, gap: int, market: MarketAlternative
) -> int:
    """``V_b * min(q, gap) - p * q`` in $ thousand (P2)."""
    useful = min(volume, max(0, gap))
    if market.landed_cents is None:
        return band.value(useful, band.top_cents) - payment
    at_market = useful if market.buy_limit is None else min(useful, max(0, market.buy_limit))
    return (
        band.value(at_market, market.landed_cents)
        + band.value(useful - at_market, band.top_cents)
        - payment
    )


def seller_payoff(band: SeriesBand, volume: int, payment: int, market: MarketAlternative) -> int:
    """``p * q - V_s * q`` in $ thousand (P2).

    ``V_s = 0`` with no market access, and for units beyond a market sell
    limit: the market could not have absorbed them (ADR 0041 Decision 6
    states this for the buyer's limit; the seller's mirrors it).
    """
    if market.netback_cents is None:
        return payment
    at_market = volume if market.sell_limit is None else min(volume, max(0, market.sell_limit))
    return payment - band.value(at_market, market.netback_cents)


def size_label(size_index: int) -> str:
    """Label of a ladder step, ``S1`` for the smallest."""
    return f"S{size_index + 1}"


def action_id(direction: str, series: str, partner: str, size_index: int, point: str) -> str:
    return f"{direction}_{series.upper()}_{partner}_{size_label(size_index)}_{point}"


def counter_cells(
    original: Mapping[str, Any],
    recipient: str,
    own_state: Mapping[str, Any],
    band: SeriesBand,
    market: MarketAlternative = NO_MARKET,
) -> dict[str, dict[str, Any]]:
    """The recipient's counter menu: same pair, series and direction, any other
    size and band point it can itself fulfil (ADR 0041: counters use the same
    points). ``payoff`` is the recipient's own P2 payoff, kept for evaluation
    and never shown in an observation.
    """
    result: dict[str, dict[str, Any]] = {}
    for size_index, quantity in enumerate(band.sizes):
        volume = band.volume(quantity)
        for point, price in band.prices.items():
            if size_index == original["size_index"] and point == original["point"]:
                continue
            payment = band.payment(quantity, price)
            rate = Decimal(str(original.get("tariff_rate", "0")))
            terms = {
                "action_id": f"COUNTER_{size_label(size_index)}_{point}",
                "kind": "counter",
                "partner": original["partner"],
                "buyer": original["buyer"],
                "seller": original["seller"],
                "resource": original["resource"],
                "direction": original["direction"],
                "quantity": quantity,
                "volume": volume,
                "size_index": size_index,
                "point": point,
                "unit_price": price,
                "payment": payment,
                "duty": duty(payment, rate),
                "tariff_rate": str(rate),
            }
            if not terms_feasible(own_state, terms, recipient):
                continue
            terms["payoff"] = float(terms_payoff(own_state, terms, recipient, band, market))
            result[terms["action_id"]] = terms
    return dict(sorted(result.items()))


def terms_feasible(state: Mapping[str, Any], terms: Mapping[str, Any], actor: str) -> bool:
    """Own feasibility of a party to the terms: buyer pays (with any duty), seller keeps its need."""
    if terms["buyer"] == actor:
        return int(state["credits"]) >= int(terms["payment"]) + int(terms.get("duty", 0))
    return int(terms["volume"]) <= spare_stock(state, terms["resource"])


def terms_payoff(
    state: Mapping[str, Any],
    terms: Mapping[str, Any],
    actor: str,
    band: SeriesBand,
    market: MarketAlternative = NO_MARKET,
) -> int:
    """P2 payoff of either party to concrete terms, in $ thousand."""
    series = terms["resource"]
    if terms["buyer"] == actor:
        gap = int(state["needs"][series]) - int(state["reserves"][series])
        paid = int(terms["payment"]) + int(terms.get("duty", 0))
        return buyer_payoff(band, int(terms["volume"]), paid, gap, market)
    return seller_payoff(band, int(terms["volume"]), int(terms["payment"]), market)


def forecast_key(partner: str, direction: str, point: str) -> str:
    """F2 forecast key: one probability per partner, direction and price point."""
    return f"{partner}_{direction}_{point}"


def legal_cells(
    actor: str,
    own_state: Mapping[str, Any],
    partners: Iterable[str],
    band: SeriesBand,
    market: MarketAlternative = NO_MARKET,
    access: PairAccess | None = None,
) -> dict[str, dict[str, Any]]:
    """The legal menu of one commodity slot, HOLD included, sorted by ID.

    Uses only the actor's own state: credits in $ thousand, ``reserves``,
    ``sell_stock`` and ``needs`` in stored units, and its own pairs in the
    access table.
    """
    series = band.series
    credits = int(own_state["credits"])
    stock = int(own_state["reserves"][series])
    need = int(own_state["needs"][series])
    gap = max(0, need - stock)
    spare = spare_stock(own_state, series)
    cells: dict[str, dict[str, Any]] = {"HOLD": {"action_id": "HOLD", "payoff": 0.0}}
    for partner in partners:
        if partner == actor:
            continue
        routes = {
            "BUY": _pair(access, partner, actor),
            "SELL": _pair(access, actor, partner),
        }
        for size_index, quantity in enumerate(band.sizes):
            volume = band.volume(quantity)
            for point, price in band.prices.items():
                payment = band.payment(quantity, price)
                for direction in DIRECTIONS:
                    closed, rate = routes[direction]
                    if closed:
                        continue
                    paid_duty = duty(payment, rate)
                    if direction == "BUY" and credits < payment + paid_duty:
                        continue
                    if direction == "SELL" and volume > spare:
                        continue
                    payoff = (
                        buyer_payoff(band, volume, payment + paid_duty, gap, market)
                        if direction == "BUY"
                        else seller_payoff(band, volume, payment, market)
                    )
                    action = action_id(direction, series, partner, size_index, point)
                    cells[action] = {
                        "action_id": action,
                        "partner": partner,
                        "resource": series,
                        "direction": direction,
                        "quantity": quantity,
                        "volume": volume,
                        "size_index": size_index,
                        "point": point,
                        "unit_price": price,
                        "payment": payment,
                        "duty": paid_duty,
                        "tariff_rate": str(rate),
                        "payoff": float(payoff),
                    }
    return dict(sorted(cells.items()))


def forecast_keys(cells: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """F2 keys the actor must forecast: every legal partner, direction and point."""
    return sorted(
        {
            forecast_key(cell["partner"], cell["direction"], cell["point"])
            for action, cell in cells.items()
            if action != "HOLD"
        }
    )


def expand_forecast(
    cells: Mapping[str, Mapping[str, Any]], forecast: Mapping[str, float]
) -> dict[str, float]:
    """Per-cell probabilities from the stored F2 vector; HOLD always settles."""
    expanded = {"HOLD": 1.0}
    for action, cell in cells.items():
        if action == "HOLD":
            continue
        key = forecast_key(cell["partner"], cell["direction"], cell["point"])
        expanded[action] = float(forecast[key])
    return expanded


def validate_forecast(cells: Mapping[str, Mapping[str, Any]], forecast: Any) -> dict[str, float]:
    """Exact F2 key set with finite probabilities in [0, 1]."""
    keys = forecast_keys(cells)
    if not isinstance(forecast, Mapping) or sorted(forecast) != keys:
        raise ValueError("forecast must contain exactly one probability per partner, direction and price point")
    result: dict[str, float] = {}
    for key in keys:
        value = forecast[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"forecast {key} must be a number")
        number = float(value)
        if not (number == number and 0.0 <= number <= 1.0):
            raise ValueError(f"forecast {key} must be a finite probability in [0, 1]")
        result[key] = number
    return result


def resolve_selection(cells: Mapping[str, Mapping[str, Any]], choice: Any) -> str:
    """Map a factored reply (partner, direction, size, price point) to a menu cell.

    The reply names one of each factor, or ``{"action": "HOLD"}``. ``size``
    is a size label ``S1``–``S4`` (smallest first). A combination that is not
    on the legal menu is rejected.
    """
    if not isinstance(choice, Mapping):
        raise ValueError("selection must be an object")
    if choice.get("action") == "HOLD" and set(choice) == {"action"}:
        return "HOLD"
    expected = {"partner", "direction", "size", "price_point"}
    if set(choice) != expected:
        raise ValueError("selection must name partner, direction, size and price_point, or HOLD")
    for action, cell in cells.items():
        if action == "HOLD":
            continue
        if (
            cell["partner"] == choice["partner"]
            and cell["direction"] == choice["direction"]
            and size_label(cell["size_index"]) == choice["size"]
            and cell["point"] == choice["price_point"]
        ):
            return action
    raise ValueError("selected combination is not on the legal menu")


def selection_reference_f2(
    cells: Mapping[str, Mapping[str, Any]], forecast: Mapping[str, float], chosen: str
) -> dict[str, Any]:
    """The numerical comparator on the exact stored F2 vector.

    Adds the slot's unit-free gap: the gap divided by the largest absolute
    payoff in the menu (ADR 0041 "Reporting the gap"), zero for an all-zero
    menu.
    """
    expanded = expand_forecast(cells, forecast)
    reference = selection_reference({action: dict(cell) for action, cell in cells.items()}, expanded, chosen)
    scale = max((abs(float(cell["payoff"])) for cell in cells.values()), default=0.0)
    reference["selection_gap_share"] = reference["selection_gap"] / scale if scale else 0.0
    reference["forecast_format"] = FORECAST_FORMAT
    return reference
