"""The passive world market and the access table of configuration version 11 (ADR 0042).

Pure functions of the configuration, the month and one country's own state, so
the live engine and the trace validator compute the same prices, menus and
settlements.

- **Market step (Decision 1, MA):** after the commodity phases, each country
  sends one order per series: buy, sell or nothing, in whole steps of the
  series' smallest ladder size. No forecast and no comparator.
- **Prices (Decision 2):** landed buy price ``W(t-1) * (1 + tau)`` and netback
  sell price ``W(t-1) * (1 - tau - delta)``, rounded half-even to a cent, with
  ``delta`` the seller's discount where a ``discounted`` row applies.
- **Limits (Decision 3, L1):** no general limit; a ``limited`` row caps the
  stored volume the market supplies to, or absorbs from, one country in the
  round.
- **Access (Decision 5):** one state per directed pair, series and month:
  ``open``, ``tariff`` (the importer pays ``p * (1 + r)``; the duty goes to an
  explicit sink, T-a), ``limited``, ``discounted`` or ``closed``. ``W`` is the
  market at either end. A pair with no row is open.

The market is an explicit external source and sink of goods and dollars; the
engine records every market order, so conservation still closes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .band_rules import SeriesBand, duty, round_half_even
from .real_units import check_month
from .series_rules import spare_stock, withdraw

WORLD = "W"
MARKET_POLICY = "passive_world_market"
ACCESS_STATES = ("open", "tariff", "discounted", "limited", "closed")
# States carrying a parameter, and its unit.
PARAMETER_UNITS = {
    "tariff": "ad valorem rate (0.25 is 25%; rates of 1 or more are allowed)",
    "discounted": "share of W",
    # The engine's stock units (``real_units.UNITS[series].stock_unit``), not the
    # flow units of a need: crude kb (not kb/d), gas mcm (not bcm), grains kt.
    "limited": "stored units of the series in the round (kb, mcm or kt)",
}
ORDER_SIDES = ("BUY", "SELL", "NONE")
# A bound on one order's steps, far above any credit or stock limit.
MAX_ORDER_STEPS = 10**7


def _decimal(text: Any, label: str) -> Decimal:
    if not isinstance(text, str):
        raise ValueError(f"{label} must be a decimal string")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ValueError(f"{label} must be a decimal string") from None
    if not value.is_finite() or value < 0:
        raise ValueError(f"{label} must be a finite nonnegative decimal")
    return value


def parse_share(text: Any, label: str) -> Decimal:
    """A decimal string in ``[0, 1)``: a transport half-spread or a netback discount."""
    value = _decimal(text, label)
    if value >= 1:
        raise ValueError(f"{label} must be a share in [0, 1)")
    return value


def parse_rate(text: Any, label: str) -> Decimal:
    """A nonnegative ad valorem rate; tariffs of 100% or more are real (ADR 0042, T3-T6)."""
    return _decimal(text, label)


@dataclass(frozen=True)
class AccessRow:
    """One access state for a directed pair and series, from ``start`` to before ``end``."""

    exporter: str
    importer: str
    series: str
    state: str
    parameter: str | None
    start: str
    end: str | None
    label: str
    source: str
    # ADR 0044 Decision 5: the events whose texts announced this row. The country
    # whose own menu or market request the row changes sees them beside the effect.
    events: tuple[str, ...] = ()

    def applies(self, month: str) -> bool:
        return self.start <= month and (self.end is None or month < self.end)

    def as_dict(self) -> dict[str, Any]:
        return {
            "exporter": self.exporter,
            "importer": self.importer,
            "series": self.series,
            "state": self.state,
            "parameter": self.parameter,
            "start": self.start,
            "end": self.end,
            "label": self.label,
            "source": self.source,
            # Left out when empty, so tables written before the field round-trip.
            **({"events": list(self.events)} if self.events else {}),
        }


ROW_FIELDS = frozenset(AccessRow.__dataclass_fields__)
REQUIRED_ROW_FIELDS = ROW_FIELDS - {"events"}


def access_row(value: Mapping[str, Any], countries: Iterable[str], series: Iterable[str]) -> AccessRow:
    """Validate one access row given as a mapping."""
    if not isinstance(value, Mapping) or not REQUIRED_ROW_FIELDS <= set(value) <= ROW_FIELDS:
        raise ValueError(
            f"an access row has the fields {sorted(REQUIRED_ROW_FIELDS)} and may name events"
        )
    events = value.get("events", [])
    if (not isinstance(events, (list, tuple)) or ("events" in value and not events)
            or any(not isinstance(e, str) or not e.strip() for e in events)
            or len(set(events)) != len(events)):
        raise ValueError("an access row's events are a non-empty list of distinct event IDs")
    codes = set(countries)
    nodes = codes | {WORLD}
    row = AccessRow(**{key: value[key] for key in REQUIRED_ROW_FIELDS}, events=tuple(events))
    if row.exporter not in nodes or row.importer not in nodes or row.exporter == row.importer:
        raise ValueError("an access row names two different countries or W")
    if row.series not in set(series):
        raise ValueError(f"access row series {row.series!r} is not traded")
    if row.state not in ACCESS_STATES:
        raise ValueError(f"access state must be one of {ACCESS_STATES}")
    check_month(row.start)
    if row.end is not None:
        check_month(row.end)
        if row.end <= row.start:
            raise ValueError("an access row ends after it starts")
    for text, name in ((row.label, "label"), (row.source, "source")):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"an access row needs a {name}")
    if row.state in PARAMETER_UNITS:
        if row.parameter is None:
            raise ValueError(f"a {row.state} row needs a parameter")
        if row.state == "limited":
            if (not isinstance(row.parameter, str) or not row.parameter.isdigit()
                    or str(int(row.parameter)) != row.parameter):
                raise ValueError("a limit is a whole number of stored units")
        elif row.state == "tariff":
            parse_rate(row.parameter, "tariff parameter")
        else:
            parse_share(row.parameter, f"{row.state} parameter")
    elif row.parameter is not None:
        raise ValueError(f"a {row.state} row takes no parameter")
    if row.state == "tariff" and row.importer == WORLD:
        raise ValueError("a tariff is paid by an importing country, not by W")
    if row.state == "discounted" and row.importer != WORLD:
        raise ValueError("a discount applies to a seller's market netback (importer W)")
    if row.state == "limited" and WORLD not in (row.exporter, row.importer):
        raise ValueError("a limit applies to market orders (W at one end)")
    return row


def access_rows(
    values: Iterable[Mapping[str, Any]], countries: Iterable[str], series: Iterable[str]
) -> tuple[AccessRow, ...]:
    """Validate a table: no two rows may apply to one pair, series and month."""
    countries, series = tuple(countries), tuple(series)
    rows = tuple(access_row(value, countries, series) for value in values)
    by_key: dict[tuple[str, str, str], list[AccessRow]] = {}
    for row in rows:
        by_key.setdefault((row.exporter, row.importer, row.series), []).append(row)
    for found in by_key.values():
        found.sort(key=lambda row: row.start)
        for earlier, later in zip(found, found[1:]):
            if earlier.end is None or earlier.end > later.start:
                raise ValueError(
                    f"access rows overlap for {earlier.exporter}->{earlier.importer} "
                    f"{earlier.series} from {later.start}"
                )
    return rows


@dataclass(frozen=True)
class Access:
    state: str
    parameter: str | None = None
    events: tuple[str, ...] = ()

    @property
    def closed(self) -> bool:
        return self.state == "closed"

    @property
    def tariff_rate(self) -> Decimal:
        return Decimal(self.parameter) if self.state == "tariff" and self.parameter else Decimal(0)

    @property
    def discount(self) -> Decimal:
        return Decimal(self.parameter) if self.state == "discounted" and self.parameter else Decimal(0)

    @property
    def limit(self) -> int | None:
        return int(self.parameter) if self.state == "limited" and self.parameter else None


OPEN = Access("open")


def access_state(
    rows: Iterable[AccessRow], exporter: str, importer: str, series: str, month: str
) -> Access:
    for row in rows:
        if (row.exporter, row.importer, row.series) == (exporter, importer, series) and row.applies(month):
            return Access(row.state, row.parameter, row.events)
    return OPEN


@dataclass(frozen=True)
class MarketTerms:
    """One country's market terms in one series this round, from its own access row."""

    series: str
    step_quantity: int
    buy_cents: int | None
    sell_cents: int | None
    tariff_rate: Decimal
    buy_limit: int | None
    sell_limit: int | None
    # The events of the actor's own rows with W (ADR 0044 Decision 5).
    buy_events: tuple[str, ...] = ()
    sell_events: tuple[str, ...] = ()


def market_terms(
    actor: str, band: SeriesBand, tau: Decimal, rows: Iterable[AccessRow]
) -> MarketTerms:
    rows = tuple(rows)
    inbound = access_state(rows, WORLD, actor, band.series, band.month)
    outbound = access_state(rows, actor, WORLD, band.series, band.month)
    reference = Decimal(band.reference_cents)
    buy = None if inbound.closed else round_half_even(reference * (1 + tau))
    sell = None
    if not outbound.closed:
        netback = round_half_even(reference * (1 - tau - outbound.discount))
        sell = netback if netback >= 1 else None
    return MarketTerms(
        series=band.series,
        step_quantity=band.sizes[0],
        buy_cents=buy,
        sell_cents=sell,
        tariff_rate=inbound.tariff_rate,
        buy_limit=inbound.limit,
        sell_limit=outbound.limit,
        buy_events=inbound.events,
        sell_events=outbound.events,
    )


def landed_with_duty(terms: MarketTerms) -> int | None:
    """The buyer's market cost per unit with its duty, for P2's ``V_b``."""
    if terms.buy_cents is None:
        return None
    return round_half_even(Decimal(terms.buy_cents) * (1 + terms.tariff_rate))


def order_cost(band: SeriesBand, terms: MarketTerms, steps: int) -> tuple[int, int, int, int]:
    """``(quantity, volume, payment, duty)`` of a market purchase of ``steps`` steps."""
    assert terms.buy_cents is not None
    quantity = steps * terms.step_quantity
    payment = band.payment(quantity, terms.buy_cents)
    return quantity, band.volume(quantity), payment, duty(payment, terms.tariff_rate)


def order_receipt(band: SeriesBand, terms: MarketTerms, steps: int) -> tuple[int, int, int]:
    """``(quantity, volume, receipt)`` of a market sale of ``steps`` steps."""
    assert terms.sell_cents is not None
    quantity = steps * terms.step_quantity
    return quantity, band.volume(quantity), band.payment(quantity, terms.sell_cents)


def max_buy_steps(band: SeriesBand, terms: MarketTerms, credits: int) -> int:
    """Largest affordable purchase within any limit (payments rise with steps)."""
    if terms.buy_cents is None:
        return 0

    def fits(steps: int) -> bool:
        _quantity, volume, payment, paid_duty = order_cost(band, terms, steps)
        within = terms.buy_limit is None or volume <= terms.buy_limit
        return within and payment + paid_duty <= credits

    if not fits(1):
        return 0
    low, high = 1, 2
    while high <= MAX_ORDER_STEPS and fits(high):
        low, high = high, high * 2
    high = min(high, MAX_ORDER_STEPS + 1)
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


def max_sell_steps(band: SeriesBand, terms: MarketTerms, spare: int) -> int:
    """Largest sale from the seller's spare stock (``series_rules.spare_stock``), within any limit."""
    if terms.sell_cents is None:
        return 0
    per_step = band.volume(terms.step_quantity)
    room = max(0, spare)
    if terms.sell_limit is not None:
        room = min(room, terms.sell_limit)
    return min(room // per_step, MAX_ORDER_STEPS)


def order_bounds(
    band: SeriesBand, terms: MarketTerms, state: Mapping[str, Any]
) -> tuple[int, int]:
    series = band.series
    return (
        max_buy_steps(band, terms, int(state["credits"])),
        max_sell_steps(band, terms, spare_stock(state, series)),
    )


def validate_orders(
    data: Any,
    bands: Mapping[str, SeriesBand],
    terms: Mapping[str, MarketTerms],
    bounds: Mapping[str, tuple[int, int]],
    credits: int,
) -> list[dict[str, Any]]:
    """Check a market reply and price its orders; refuse anything not settleable.

    The reply has one order per series: ``{"side": BUY|SELL|NONE, "steps": n}``.
    ``bounds`` are the ``order_bounds`` of each series for the same state, and
    ``credits`` the credits held before the step: purchases are paid from them
    (sales do not fund them), so a refused reply moves nothing. Zero steps on
    any side is no order, as is NONE.
    """
    if not isinstance(data, Mapping) or set(data) != {"orders", "explanation"}:
        raise ValueError("market reply must contain exactly orders and explanation")
    if not isinstance(data["explanation"], str) or len(data["explanation"]) > 500:
        raise ValueError("market explanation must be text of at most 500 characters")
    orders = data["orders"]
    if not isinstance(orders, Mapping) or set(orders) != set(bands):
        raise ValueError("market orders must name every traded series once")
    priced: list[dict[str, Any]] = []
    spent = 0
    for series in sorted(bands):
        order = orders[series]
        if not isinstance(order, Mapping) or set(order) != {"side", "steps"}:
            raise ValueError(f"market order for {series} must contain side and steps")
        side, steps = order["side"], order["steps"]
        if side not in ORDER_SIDES:
            raise ValueError(f"market order side for {series} must be BUY, SELL or NONE")
        if isinstance(steps, bool) or not isinstance(steps, int) or steps < 0:
            raise ValueError(f"market order steps for {series} must be a nonnegative integer")
        if side == "NONE":
            if steps != 0:
                raise ValueError(f"a NONE market order for {series} has 0 steps")
            continue
        if steps == 0:
            continue
        band, own = bands[series], terms[series]
        buy_most, sell_most = bounds[series]
        if side == "BUY":
            if steps > buy_most:
                raise ValueError(f"market purchase of {series} exceeds its access, limit or credits")
            quantity, volume, payment, paid_duty = order_cost(band, own, steps)
            spent += payment + paid_duty
            assert own.buy_cents is not None
            priced.append({"series": series, "side": side, "steps": steps, "quantity": quantity,
                           "volume": volume, "unit_price": own.buy_cents, "payment": payment,
                           "duty": paid_duty})
        else:
            if steps > sell_most:
                raise ValueError(f"market sale of {series} exceeds its access, limit or spare stock")
            quantity, volume, receipt = order_receipt(band, own, steps)
            assert own.sell_cents is not None
            priced.append({"series": series, "side": side, "steps": steps, "quantity": quantity,
                           "volume": volume, "unit_price": own.sell_cents, "payment": receipt,
                           "duty": 0})
    if spent > credits:
        raise MarketCostError(spent, credits)
    return priced


class MarketCostError(ValueError):
    """All purchases together cost more than the credits held before the step.

    The message stays the recorded text (replay re-runs this check and compares);
    ``repair_hint`` names the amounts in million US dollars (money is stored in
    thousand US dollars). A schema cannot express this joint limit, and Olmo 3 7B
    repeated it through a repair that only restated the message.
    """

    def __init__(self, spent: int, credits: int) -> None:
        super().__init__("market purchases together exceed the credits held before the step")
        self.repair_hint = (
            "Your market purchases together cost "
            f"{Decimal(spent) / 1000:.3f} million US dollars, but you hold "
            f"{Decimal(credits) / 1000:.3f} million US dollars. Buy fewer steps so the "
            "total fits."
        )


def settle_orders(state: dict[str, Any], orders: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Apply validated orders to one country's own state (the market is the counterparty).

    Returns, per sold series, the volume taken from the consumable stock: the
    exact re-export (ADR 0043, S2).
    """
    reexported: dict[str, int] = {}
    for order in orders:
        series = order["series"]
        if order["side"] == "BUY":
            state["credits"] -= int(order["payment"]) + int(order["duty"])
            state["reserves"][series] += int(order["volume"])
        else:
            reexported[series] = withdraw(state, series, int(order["volume"]))
            state["credits"] += int(order["payment"])
        if state["credits"] < 0 or state["reserves"][series] < 0:
            raise ValueError("market settlement would make a balance negative")
    return reexported


def buy_capacity(band: SeriesBand, terms: MarketTerms, buy_steps: int) -> int:
    """Stored volume the market could have supplied at the step (its access, limit, credits)."""
    return band.volume(buy_steps * terms.step_quantity) if buy_steps else 0


def market_flows(
    events: Iterable[Mapping[str, Any]], resources: Iterable[str], country: str | None = None
) -> dict[str, Any]:
    """Market purchases and sales, their payments, and every duty paid, from events.

    The market and the duty sink are explicit sources and sinks (ADR 0042); the
    engine's round outcomes and the trace's conservation check both sum them
    here. ``country`` restricts the sums to one country; ``None`` sums them all.
    """
    flows: dict[str, Any] = {
        "bought": {series: 0 for series in resources},
        "sold": {series: 0 for series in resources},
        "available": {series: 0 for series in resources},
        "paid": 0, "received": 0, "duties": 0,
    }
    for event in events:
        if event.get("type") == "market" and country in (None, event["country"]):
            for series, volume in event.get("capacity", {}).items():
                flows["available"][series] = flows["available"].get(series, 0) + volume
            for order in event["orders"]:
                series = order["series"]
                if order["side"] == "BUY":
                    flows["bought"][series] = flows["bought"].get(series, 0) + order["volume"]
                    flows["paid"] += order["payment"]
                    flows["duties"] += order["duty"]
                else:
                    flows["sold"][series] = flows["sold"].get(series, 0) + order["volume"]
                    flows["received"] += order["payment"]
        elif event.get("type") == "execution" and country in (None, event.get("buyer")):
            flows["duties"] += event.get("duty", 0)
    return flows
