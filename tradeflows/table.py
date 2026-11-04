"""Resolve countries' own records into one tidy monthly table.

One row per reporter, partner, flow and month. Both rows that describe the same
shipment (A's exports to B and B's imports from A) carry the same numbers:

1. **The importer's record wins.** If the importer filed data for the month, its
   record is used; otherwise the exporter's. Each value is labeled ``reported`` when it
   comes from the row's own reporter and ``mirror`` when it comes from the partner. The
   record that lost is kept in the ``other_*`` columns.
2. **Zero versus missing.** Comtrade stores no zero-trade rows. A country that filed
   the month but has no record with the partner counts as a zero (status ``zero``,
   numbers 0). A record with no usable amount is unavailable, never a zero: the other
   country's record is used instead. If neither country has a usable answer, the row
   is ``missing`` (numbers blank, labels blank). A recorded amount is never filled
   with 0. An importer's zero that overrides an exporter's recorded shipment is noted
   on the row.
3. **Conversion.** A volume the record lacks is converted from the other unit at
   ``BARRELS_PER_TONNE`` and labeled ``estimated``; so is any amount the reporter
   itself flagged as estimated. Values in US dollars are never converted or filled.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, fields

from tradeflows import BARRELS_PER_TONNE, COMMODITY, HS_CODE
from tradeflows.sources import EXPORT, IMPORT, Observation

REPORTED = "reported"
MIRROR = "mirror"
ESTIMATED = "estimated"

VALUE = "value"
ZERO = "zero"
MISSING = "missing"
NOT_FILED = "not_filed"
CONFLICT_NOTE = "zero overrides a recorded shipment"


def tonnes_to_barrels(tonnes: float, factor: float = BARRELS_PER_TONNE) -> float:
    return tonnes * factor


def barrels_to_tonnes(barrels: float, factor: float = BARRELS_PER_TONNE) -> float:
    return barrels / factor


@dataclass(frozen=True)
class Row:
    period: str
    reporter: str
    partner: str
    flow: str
    hs_code: str
    commodity: str
    status: str
    volume_t: float | None
    volume_t_label: str
    volume_bbl: float | None
    volume_bbl_label: str
    value_usd: float | None
    value_usd_label: str
    value_basis: str
    record_of: str
    source: str
    source_file: str
    implied_bbl_per_t: float | None
    other_record_of: str
    other_status: str
    other_volume_t: float | None
    other_volume_bbl: float | None
    other_value_usd: float | None
    note: str

    @staticmethod
    def columns() -> list[str]:
        return [f.name for f in fields(Row)]


@dataclass(frozen=True)
class _Amounts:
    status: str
    tonnes: float | None
    tonnes_estimated: bool
    barrels: float | None
    barrels_estimated: bool
    value_usd: float | None
    value_basis: str


def _amounts(record: Observation | None, factor: float) -> _Amounts:
    if record is None:
        return _Amounts(ZERO, 0.0, False, 0.0, False, 0.0, "")
    if not record.has_amounts:
        return _Amounts(MISSING, None, False, None, False, None, "")
    tonnes = record.net_kg / 1000 if record.net_kg is not None else None
    barrels = record.barrels
    tonnes_estimated = record.net_kg_estimated
    barrels_estimated = record.barrels_estimated
    if tonnes is None and barrels is not None:
        tonnes, tonnes_estimated = barrels_to_tonnes(barrels, factor), True
    if barrels is None and tonnes is not None:
        barrels, barrels_estimated = tonnes_to_barrels(tonnes, factor), True
    return _Amounts(
        VALUE,
        tonnes,
        tonnes_estimated,
        barrels,
        barrels_estimated,
        record.value_usd,
        record.value_basis if record.value_usd is not None else "",
    )


def _label(amount: float | None, estimated: bool, base: str) -> str:
    if amount is None:
        return ""
    return ESTIMATED if estimated else base


def _describe(owner: str, flow: str, partner: str) -> str:
    code = "M" if flow == IMPORT else "X"
    return f"UN Comtrade monthly HS, reporter {owner}, flow {code}, partner {partner}"


def resolve_row(
    reporter: str,
    partner: str,
    flow: str,
    period: str,
    observations: dict[tuple[str, str, str, str], Observation],
    filed: set[tuple[str, str]],
    factor: float = BARRELS_PER_TONNE,
    month_files: dict[str, str] | None = None,
) -> Row:
    """``month_files`` names the raw file for each month, cited for a zero row."""
    importer, exporter = (reporter, partner) if flow == IMPORT else (partner, reporter)
    sides = [(importer, IMPORT, exporter), (exporter, EXPORT, importer)]  # importer first
    # A side answers if it filed the month and its record (if any) has usable amounts.
    answers = []
    unusable = []
    for owner, owner_flow, owner_partner in sides:
        if (owner, period) not in filed:
            continue
        record = observations.get((owner, owner_partner, owner_flow, period))
        if record is not None and not record.has_amounts:
            unusable.append(owner)
            continue
        answers.append((owner, owner_flow, owner_partner, record))
    unusable_note = [f"{owner}'s record has no usable amounts" for owner in unusable]
    common = dict(
        period=period,
        reporter=reporter,
        partner=partner,
        flow=flow,
        hs_code=HS_CODE,
        commodity=COMMODITY,
    )
    if not answers:
        filed_note = (
            unusable_note if unusable else [f"neither {importer} nor {exporter} filed {period}"]
        )
        return Row(
            **common,
            status=MISSING,
            volume_t=None,
            volume_t_label="",
            volume_bbl=None,
            volume_bbl_label="",
            value_usd=None,
            value_usd_label="",
            value_basis="",
            record_of="",
            source="",
            source_file="",
            implied_bbl_per_t=None,
            other_record_of="",
            other_status=NOT_FILED,
            other_volume_t=None,
            other_volume_bbl=None,
            other_value_usd=None,
            note="; ".join(filed_note),
        )

    owner, owner_flow, owner_partner, record = answers[0]
    chosen = _amounts(record, factor)
    base = REPORTED if owner == reporter else MIRROR
    notes = list(unusable_note)
    if owner == exporter and importer not in unusable:
        notes.append(f"importer {importer} did not file {period}; exporter's record used")
    if record is None:
        notes.append(f"{owner} filed {period} with no record for this partner: zero")

    other_side = sides[1] if owner == importer else sides[0]
    other_owner, other_flow, other_partner = other_side
    if (other_owner, period) in filed:
        other = _amounts(observations.get((other_owner, other_partner, other_flow, period)), factor)
        other_values = (other.status, other.tonnes, other.barrels, other.value_usd)
        if chosen.status == ZERO and other.status == VALUE:
            notes.append(
                f"{other_owner} recorded a shipment; {owner}'s zero kept ({CONFLICT_NOTE})"
            )
    else:
        other_values = (NOT_FILED, None, None, None)

    implied = None
    if chosen.status == VALUE and not (chosen.tonnes_estimated or chosen.barrels_estimated):
        if chosen.tonnes and chosen.barrels:
            implied = chosen.barrels / chosen.tonnes
    return Row(
        **common,
        status=chosen.status,
        volume_t=chosen.tonnes,
        volume_t_label=_label(chosen.tonnes, chosen.tonnes_estimated, base),
        volume_bbl=chosen.barrels,
        volume_bbl_label=_label(chosen.barrels, chosen.barrels_estimated, base),
        value_usd=chosen.value_usd,
        value_usd_label=_label(chosen.value_usd, False, base),
        value_basis=chosen.value_basis,
        record_of=owner,
        source=_describe(owner, owner_flow, owner_partner),
        source_file=record.source_file if record else (month_files or {}).get(period, ""),
        implied_bbl_per_t=implied,
        other_record_of=other_owner,
        other_status=other_values[0],
        other_volume_t=other_values[1],
        other_volume_bbl=other_values[2],
        other_value_usd=other_values[3],
        note="; ".join(notes),
    )


def build_table(
    observations: Iterable[Observation],
    filed: set[tuple[str, str]],
    countries: Iterable[str],
    periods: Iterable[str],
    factor: float = BARRELS_PER_TONNE,
    month_files: dict[str, str] | None = None,
) -> list[Row]:
    by_key = {(o.reporter, o.partner, o.flow, o.period): o for o in observations}
    countries = list(countries)
    return [
        resolve_row(reporter, partner, flow, period, by_key, filed, factor, month_files)
        for period in periods
        for reporter in countries
        for partner in countries
        if partner != reporter
        for flow in (IMPORT, EXPORT)
    ]
