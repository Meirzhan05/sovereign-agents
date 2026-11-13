"""Resolve the sources into the two monthly tables. Rules (also in ``tradeflows/README.md``):

**Between two of the four countries** (partner ``CHN``, ``USA``, ``RUS`` or ``IRN``):

1. **Monthly records, importer first.** If the importer filed the month with Comtrade,
   its record is used; otherwise the exporter's. Both rows of one shipment carry the same
   numbers: ``reported`` from the row's own reporter, ``mirror`` from the partner. A
   filed month without a record is a zero; a record without a usable amount is
   unavailable, never a zero. The losing record is kept in ``other_*``. A record with a
   value but no quantity gets tonnes at the same reporter's annual unit value for that
   year (``estimated``, method ``monthly_unit_value``).
2. **Annual records spread over the months.** Where neither country filed the month,
   the year's annual record is used, the importer's first: the annual amount minus the
   months already resolved in step 1, spread evenly over the months left (never below
   zero). Labeled ``estimated``, method ``annual_spread``. An annual filing without a
   record for the partner makes those months zero.
3. Otherwise the month is ``missing``: blank numbers, never 0.

**A country's world total** (partner ``WLD``; also ``totals_monthly.csv``):

1. Its own monthly Comtrade record (a filed month without one is a zero, except for the
   products in ``OMITTED``; a filed month counts only where that reporter's records
   were downloaded, so from 2025 only the US's), ``reported``. For US gas, EIA's
   monthly volume replaces Comtrade's weights, which understate it; the dollar value is
   Comtrade's, and blank where Comtrade has no record (method ``eia``).
2. From 2025, China's imports from GACC's monthly bulletin table (14), ``reported``.
   Its wheat row is wheat and wheat flour (HS 1001 and 1101); to 2024 China's wheat
   world total adds its HS 1101 imports (step 9), so both periods include flour.
3. Crude oil: its JODI-Oil total, ``reported`` (method ``jodi``).
4. Its annual Comtrade record spread as above (years to 2024), ``estimated``.
5. Russia and Iran, crude oil and pipeline gas, a year with no month resolved above (or
   whose months all hold a value but no volume; the value is kept): the OPEC Annual
   Statistical Bulletin's annual figure spread evenly over the twelve months,
   ``estimated`` (method ``opec_asb``). Crude in 1,000 b/d times the days of the year.
   OPEC's gas figure is pipeline gas and LNG together, so the year's LNG is subtracted
   (method ``opec_asb_less_lng``): Russia's LNG world-total row of the same flow when it
   has a volume in every month of the year, otherwise the LNG its partners recorded;
   for Iran, whose own LNG records its partners contradict, always the latter
   (``LNG_FROM_MIRROR``). A negative difference is 0, with a note. Where the LNG is the
   partners' record (a lower bound), the pipeline gas is noted as an upper bound.
6. LNG, Russia and Iran, a year with no month resolved above: the partner mirror, every
   other reporter's annual record with the country summed, spread evenly, ``estimated``
   (method ``partner_mirror``). A lower bound: reporters that filed nothing are absent.
   The value is the partners' own valuation (CIF for their imports), noted as a basis
   break against the country's FOB records in other years.
5-6b. **Owner decision B1, November 12, 2026.** In the years of ``PREFER_OPEC`` and
   ``PREFER_MIRROR`` the country's own records (steps 1-4) are set aside and steps 5-6
   fill the year: Iran's LNG exports from the partner mirror (2010-2011, 2013-2023; 2012
   and 2024 were already), Iran's pipeline-gas imports from the bulletin (2010-2011,
   2013-2023), Iran's 2018 pipeline-gas exports from the bulletin, Russia's pipeline-gas
   exports and imports from the bulletin (2010-2011, 2013-2015). Each such row names the
   decision and the record it replaces (kept in ``other_*`` in the by-origin table).
7. Wheat and soybeans: USDA PSD's local marketing-year total, minus the months of that
   marketing year already resolved, spread evenly over the rest, ``estimated``. A month
   to December 2024 in a marketing year that ends in 2025 (owner decision B1 (c)) takes
   instead the last complete marketing year's total (the one ending by December 2024)
   divided by 12, so no 2025 trade enters a 2024 row; the 2025 months of that marketing
   year keep its own total divided by 12.
8. Otherwise ``missing``.
9. China's wheat imports to December 2024 (owner decision B1 (b)): its HS 1101 (wheat
   flour) world-total imports, resolved by steps 1, 1a and 4, are added to the month,
   so the series includes flour before 2025 as GACC's row does from 2025. The rows by
   origin stay HS 1001; China's wheat ``ROW`` row therefore includes flour from every
   origin.

**The rest of the world** (partner ``ROW``): the world total minus the three bilateral
rows, from the same reporter's rows. Missing if any part is missing; a negative
difference is set to 0 and labeled ``estimated`` with the raw difference in the note.

**Repeated amounts.** A Comtrade monthly record whose exact amount repeats in three or
more months of its year is labeled ``estimated`` with a note (an annual figure spread by
Comtrade, as for China's pipeline gas in 2018-2020).

**Conversions.** Tonnes and barrels of crude at 7.32 barrels per tonne; tonnes of gas
(LNG or pipeline) to cubic metres, and EIA's cubic feet to cubic metres, at the Canada
Energy Regulator's factors. A converted
volume is ``estimated``; so is any amount the reporter flagged as estimated. Dollar
values are never converted, only spread (steps 2, 4, 5) when the spread total has one.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, fields, replace

from tradeflows.commodities import (
    BARRELS_PER_TONNE,
    BLIND_FROM,
    BY_NAME,
    COMMODITIES,
    COUNTRIES,
    LAST_BY_ORIGIN,
    M3_GAS_PER_TONNE,
    M3_PER_CUBIC_FOOT,
    OWNER_B1,
    REST,
    TONNES_LNG_PER_M3_GAS,
    WHEAT_FLOUR,
    WHEAT_WITH_FLOUR,
    WORLD,
    month_range,
)
from tradeflows.commodities.sources import (
    CIF,
    EXPORT,
    IMPORT,
    NATURAL_GAS,
    PRIMARY,
    GaccLine,
    JodiValue,
    MirrorSum,
    OpecFigure,
    PsdValue,
    Record,
    psd_begin_month,
)

REPORTED = "reported"
MIRROR = "mirror"
ESTIMATED = "estimated"

VALUE = "value"
ZERO = "zero"
MISSING = "missing"
NOT_FILED = "not_filed"

MONTHLY = "monthly"
MONTHLY_UNIT_VALUE = "monthly_unit_value"
EIA = "eia"
GACC = "gacc"
JODI = "jodi"
ANNUAL_SPREAD = "annual_spread"
PSD_SPREAD = "psd_spread"
OPEC_ASB = "opec_asb"
OPEC_ASB_LESS_LNG = "opec_asb_less_lng"
PARTNER_MIRROR = "partner_mirror"
DERIVED = "derived"

CONFLICT_NOTE = "zero overrides a recorded shipment"

Key = tuple[str, str, str, str, str]  # reporter, partner, flow, commodity, period

# World totals that a country's filing omits rather than reports as nil. For these, a
# filed period without a world-total record is not a zero: the later steps may fill it,
# otherwise it is missing. Evidence, from the November 6, 2026 snapshot:
# - Russia's monthly filings (2013-2021) hold no pipeline-gas world total in any month,
#   though Russia is the largest pipeline-gas exporter; its annual filings for 2010-2012 do.
# - Iran's annual filings hold a pipeline-gas export total in 1 of 13 years, though Iran
#   exports gas to Turkey and Iraq; its three monthly filings (2010-01 to 2010-03) hold no
#   crude-oil export total.
# - China imports pipeline gas every month, but its 2010-01 and 2012-05 filings hold no
#   world total for it.
OMITTED = {
    ("RUS", "pipeline_gas", EXPORT): "Russia's filings omit pipeline gas",
    ("RUS", "pipeline_gas", IMPORT): "Russia's filings omit pipeline gas",
    ("IRN", "pipeline_gas", EXPORT): "Iran's filings omit pipeline-gas exports",
    ("IRN", "crude_oil", EXPORT): "Iran's monthly filings omit crude-oil exports",
    ("CHN", "pipeline_gas", IMPORT): "China's filings omit pipeline gas in some months",
}


# Countries whose LNG, for the pipeline-gas derivation (world step 5), is the LNG their
# partners recorded rather than their own LNG row. Evidence, from the November 7, 2026
# snapshot: Iran's own annual records of HS 271111 exports are 7.9 to 25.4 Mt a year in
# 2016-2018 and 2021-2023, while every partner together recorded at most 54 kt of LNG
# from Iran in a year (2019; under 1 kt in every other year 2010-2024,
# comtrade/mirror_IRN_*.json). Its own 271111 records are kept in its LNG rows and
# flagged in the sources document.
LNG_FROM_MIRROR = {"IRN": "Iran's own LNG export records are contradicted by its partners"}
# The products the partner mirror fills (world step 6): seaborne LNG reaches importers
# that file with Comtrade. Pipeline gas and crude are not filled from mirrors: Turkey,
# Iraq and Belarus file no partner for them, and China records Iranian crude under other
# origins, so the mirror is far below the trade (sources document).
MIRROR_FILLS = {"lng"}

# Owner decision B1, November 12, 2026 (docs/research/stage2-owner-decisions.md): world
# totals whose own records (steps 1-4) are set aside in the years given, so that the OPEC
# bulletin (step 5) or the partner mirror (step 6) fills them. The evidence is in the
# sources document's flags (docs/research/m6-four-commodity-sources.md). The years are
# those the country's own records filled; the others already came from these sources.
PREFER_OPEC: dict[tuple[str, str, str], tuple[tuple[int, ...], str]] = {
    ("IRN", "pipeline_gas", IMPORT): (
        (2010, 2011, *range(2013, 2024)),
        "Iran's own pipeline-gas import records, under 50 t a year, against the bulletin's "
        "up to 11.7 bcm",
    ),
    ("IRN", "pipeline_gas", EXPORT): (
        (2018,),
        "Iran's own 2018 pipeline-gas export record, 40 t, against the bulletin's 12.3 bcm",
    ),
    ("RUS", "pipeline_gas", EXPORT): (
        (2010, 2011, 2013, 2014, 2015),
        "Russia's own annual records, which break the series at 2012 and 2016 where the "
        "bulletin already applied",
    ),
    ("RUS", "pipeline_gas", IMPORT): (
        (2010, 2011, 2013, 2014, 2015),
        "Russia's own annual records, which break the series at 2012 and 2016 where the "
        "bulletin already applied",
    ),
}
PREFER_MIRROR: dict[tuple[str, str, str], tuple[tuple[int, ...], str]] = {
    ("IRN", "lng", EXPORT): (
        (2010, 2011, *range(2013, 2024)),
        "Iran's own HS 271111 export records (up to 25.4 Mt a year), which its partners "
        "contradict (at most 54 kt of LNG from Iran in a year)",
    ),
}


@dataclass(frozen=True)
class Amount:
    """Volumes and value of one cell; ``*_est`` marks converted or flagged amounts."""

    tonnes: float | None
    tonnes_est: bool
    barrels: float | None
    barrels_est: bool
    value: float | None
    basis: str
    m3: float | None = None  # cubic metres of gas, when a source gives volume directly
    value_est: bool = False

    @staticmethod
    def zero() -> Amount:
        return Amount(0.0, False, 0.0, False, 0.0, "")


def amount_of(record: Record) -> Amount:
    tonnes = record.net_kg / 1000 if record.net_kg is not None else None
    return Amount(
        tonnes,
        record.net_kg_estimated,
        record.barrels,
        record.barrels_estimated,
        record.value_usd,
        record.value_basis if record.value_usd is not None else "",
    )


@dataclass(frozen=True)
class Cell:
    """One resolved month of one row, before conversion to output columns."""

    status: str
    method: str
    amount: Amount | None
    base: str  # REPORTED or MIRROR for a record; ESTIMATED for a spread
    record_of: str
    source: str
    source_file: str
    note: str
    other: tuple[str, str, Amount | None] = ("", "", None)  # owner, status, amount


@dataclass(frozen=True)
class Row:
    period: str
    reporter: str
    partner: str
    flow: str
    commodity: str
    hs_code: str
    status: str
    method: str
    volume_t: float | None
    volume_t_label: str
    volume_bbl: float | None
    volume_bbl_label: str
    volume_m3: float | None
    volume_m3_label: str
    value_usd: float | None
    value_usd_label: str
    value_basis: str
    record_of: str
    source: str
    source_file: str
    other_record_of: str
    other_status: str
    other_volume_t: float | None
    other_value_usd: float | None
    note: str

    @staticmethod
    def columns() -> list[str]:
        return [f.name for f in fields(Row)]


TOTALS_COLUMNS = [
    "period", "country", "flow", "commodity", "hs_code", "status", "method",
    "volume_t", "volume_t_label", "volume_bbl", "volume_bbl_label", "volume_m3",
    "volume_m3_label", "value_usd", "value_usd_label", "value_basis", "source",
    "source_file", "note",
]  # fmt: skip


@dataclass
class Inputs:
    monthly: dict[Key, Record] = field(default_factory=dict)
    annual: dict[Key, Record] = field(default_factory=dict)
    filed_monthly: set[tuple[str, str]] = field(default_factory=set)
    filed_annual: set[tuple[str, str]] = field(default_factory=set)
    # (owner, flow, period) -> the raw file holding the owner's records for that period,
    # cited on a zero row
    files: dict[tuple[str, str, str], str] = field(default_factory=dict)
    gacc: dict[str, dict[str, GaccLine]] = field(default_factory=dict)  # period -> rows
    jodi: dict[tuple[str, str, str], JodiValue] = field(default_factory=dict)
    psd: dict[tuple[str, str, str, int], PsdValue] = field(default_factory=dict)
    psd_years: dict[tuple[str, str], list[tuple[int, int, int]]] = field(default_factory=dict)
    # (country, flow, commodity, period) -> (million cubic feet, raw file); US gas totals
    eia: dict[tuple[str, str, str, str], tuple[float | None, str]] = field(default_factory=dict)
    # (country, flow, "crude_oil" or "natural_gas", year) -> OPEC bulletin figure
    opec: dict[tuple[str, str, str, int], OpecFigure] = field(default_factory=dict)
    # (country, flow, commodity, year) -> what its partners recorded with it, summed
    mirror: dict[tuple[str, str, str, int], MirrorSum] = field(default_factory=dict)
    # ``YYYY-MM`` or ``YYYY`` -> the raw file of China's wheat-flour imports for the period
    flour_files: dict[str, str] = field(default_factory=dict)
    # (country, flow, commodity, month) -> why ``resolve_world`` leaves the month missing,
    # where a rule chose to (owner decision B1 (c)); added to the missing row's note
    gaps: dict[tuple[str, str, str, str], str] = field(default_factory=dict)
    _repeats: dict[Key, int] | None = None

    def repeats(self, key: Key) -> int:
        """How many months of the year repeat this monthly record's amount (0 if fewer than 3).

        Comtrade holds some monthly records that repeat one amount in every month of a
        year (China's pipeline gas in 2018-2020), apparently an annual figure divided
        evenly; such records are labeled estimated.
        """
        if self._repeats is None:
            groups: dict[tuple[str, str, str, str, str], dict[tuple[object, object], list[Key]]]
            groups = {}
            for k, r in self.monthly.items():
                if r.value_usd is None:
                    continue
                group = groups.setdefault((*k[:4], k[4][:4]), {})
                group.setdefault((r.net_kg, r.value_usd), []).append(k)
            self._repeats = {
                k: len(keys) for g in groups.values() for keys in g.values() if len(keys) >= 3
                for k in keys
            }  # fmt: skip
        return self._repeats.get(key, 0)

    def add_records(self, records: Iterable[Record], frequency: str) -> None:
        self._repeats = None
        target = self.monthly if frequency == "M" else self.annual
        for r in records:
            key = (r.reporter, r.partner, r.flow, r.commodity, r.period)
            if key in target and target[key] != r:
                raise ValueError(f"two different records for {key}")
            target[key] = r


def _monthly_amount(inputs: Inputs, record: Record) -> tuple[Amount, str]:
    """The record's amount, labeled estimated when Comtrade repeats it across the year."""
    amount = amount_of(record)
    key = (record.reporter, record.partner, record.flow, record.commodity, record.period)
    n = inputs.repeats(key)
    if not n:
        return amount, ""
    flagged = replace(amount, tonnes_est=True, barrels_est=True, value_est=True)
    return flagged, (
        f"Comtrade gives this same amount in {n} months of {record.period[:4]}, apparently an "
        "annual figure divided evenly: labeled estimated"
    )


def _describe(owner: str, flow: str, partner: str, frequency: str = "monthly") -> str:
    code = "M" if flow == IMPORT else "X"
    return f"UN Comtrade {frequency} HS, reporter {owner}, flow {code}, partner {partner}"


def _monthly_cell(
    inputs: Inputs,
    reporter: str,
    partner: str,
    flow: str,
    commodity: str,
    period: str,
) -> Cell | None:
    """Step 1 for a bilateral row; None when neither side has a usable answer."""
    importer, exporter = (reporter, partner) if flow == IMPORT else (partner, reporter)
    sides = [(importer, IMPORT, exporter), (exporter, EXPORT, importer)]
    answers = []
    unusable = []
    for owner, owner_flow, owner_partner in sides:
        if (owner, period) not in inputs.filed_monthly:
            continue
        record = inputs.monthly.get((owner, owner_partner, owner_flow, commodity, period))
        if record is not None and not record.has_amounts:
            unusable.append(owner)
            continue
        answers.append((owner, owner_flow, owner_partner, record))
    if not answers:
        return None
    owner, owner_flow, owner_partner, record = answers[0]
    chosen, repeat_note = (
        _monthly_amount(inputs, record) if record is not None else (Amount.zero(), "")
    )
    notes = [f"{o}'s record has no usable amounts" for o in unusable]
    if repeat_note:
        notes.append(repeat_note)
    if owner == exporter and importer not in unusable:
        notes.append(f"importer {importer} did not file {period}; exporter's record used")
    if record is None:
        notes.append(f"{owner} filed {period} with no record for this partner: zero")
    other_owner, other_flow, other_partner = sides[1] if owner == importer else sides[0]
    other: tuple[str, str, Amount | None]
    if (other_owner, period) in inputs.filed_monthly:
        other_record = inputs.monthly.get(
            (other_owner, other_partner, other_flow, commodity, period)
        )
        if other_record is None:
            other = (other_owner, ZERO, Amount.zero())
        elif not other_record.has_amounts:
            other = (other_owner, MISSING, None)
        else:
            other = (other_owner, VALUE, amount_of(other_record))
        if record is None and other[1] == VALUE:
            notes.append(
                f"{other_owner} recorded a shipment; {owner}'s zero kept ({CONFLICT_NOTE})"
            )
    else:
        other = (other_owner, NOT_FILED, None)
    return Cell(
        status=ZERO if record is None else VALUE,
        method=MONTHLY,
        amount=chosen,
        base=REPORTED if owner == reporter else MIRROR,
        record_of=owner,
        source=_describe(owner, owner_flow, owner_partner),
        source_file=record.source_file
        if record
        else inputs.files.get((owner, owner_flow, period), ""),
        note="; ".join(notes),
        other=other,
    )


def _spread(
    total: Amount,
    window: Sequence[str],
    cells: dict[str, Cell],
    describe: str,
) -> tuple[dict[str, Amount], str]:
    """Spread ``total`` evenly over the months of ``window`` that ``cells`` lacks.

    The months already resolved are subtracted first; a part that would fall below zero
    is 0. A quantity is spread only when every resolved month has it; a value only when
    every resolved month's value has the total's basis.
    """
    open_months = [m for m in window if m not in cells]
    if not open_months:
        return {}, ""
    resolved = [cells[m].amount for m in window if m in cells]
    n = len(open_months)

    def part(total_x: float | None, xs: list[float | None]) -> float | None:
        if total_x is None or any(x is None for x in xs):
            return None
        rest = total_x - sum(x for x in xs if x is not None)
        return max(rest, 0.0) / n

    tonnes = part(total.tonnes, [a.tonnes if a else None for a in resolved])
    barrels = part(total.barrels, [a.barrels if a else None for a in resolved])
    same_basis = all(a is not None and a.basis in (total.basis, "") for a in resolved)
    value = part(total.value, [a.value if a else None for a in resolved]) if same_basis else None
    each = Amount(tonnes, True, barrels, True, value, total.basis if value is not None else "")
    first, last = window[0], window[-1]
    note = (
        f"{describe} {first} to {last}, minus the {len(resolved)} months already resolved, "
        f"spread evenly over {n} months"
    )
    if total.value is not None and value is None:
        note += "; value not spread (resolved months lack a value or use another basis)"
    return {m: each for m in open_months}, note


def _annual_step(
    inputs: Inputs,
    cells: dict[str, Cell],
    months: Sequence[str],
    sides: Sequence[tuple[str, str, str]],
    reporter: str,
    commodity: str,
) -> None:
    """Step 2 (bilateral) or 4 (world): spread each year's annual record."""
    for year in sorted({m[:4] for m in months if m <= LAST_BY_ORIGIN}):
        window = [m for m in months if m[:4] == year]
        if all(m in cells for m in window):
            continue
        for owner, owner_flow, owner_partner in sides:
            if (owner, year) not in inputs.filed_annual:
                continue
            record = inputs.annual.get((owner, owner_partner, owner_flow, commodity, year))
            if record is not None and not record.has_amounts:
                continue
            if (
                record is None
                and owner_partner == WORLD
                and (owner, commodity, owner_flow) in OMITTED
            ):
                continue
            base = REPORTED if owner == reporter else MIRROR
            source = _describe(owner, owner_flow, owner_partner, "annual")
            if record is None:
                for m in window:
                    if m not in cells:
                        cells[m] = Cell(
                            ZERO, ANNUAL_SPREAD, Amount.zero(), base, owner, source,
                            inputs.files.get((owner, owner_flow, year), ""),
                            f"{owner} filed {year} annually with no record for this "
                            "partner: zero",
                        )  # fmt: skip
                break
            spread, note = _spread(
                amount_of(record), window, cells, f"{owner}'s annual {owner_flow}s for"
            )
            for m, amount in spread.items():
                cells[m] = Cell(
                    VALUE, ANNUAL_SPREAD, amount, ESTIMATED, owner, source,
                    record.source_file, note,
                )  # fmt: skip
            break


def resolve_bilateral(
    inputs: Inputs,
    reporter: str,
    partner: str,
    flow: str,
    commodity: str,
    months: Sequence[str],
) -> dict[str, Cell]:
    cells: dict[str, Cell] = {}
    for m in months:
        cell = _monthly_cell(inputs, reporter, partner, flow, commodity, m)
        if cell is not None:
            cells[m] = cell
    importer, exporter = (reporter, partner) if flow == IMPORT else (partner, reporter)
    sides = [(importer, IMPORT, exporter), (exporter, EXPORT, importer)]
    _unit_value_step(inputs, cells, sides, commodity)
    _annual_step(inputs, cells, months, sides, reporter, commodity)
    return cells


def _unit_value_step(
    inputs: Inputs,
    cells: dict[str, Cell],
    sides: Sequence[tuple[str, str, str]],
    commodity: str,
) -> None:
    """A monthly record with a value but no quantity gets tonnes from the annual unit value.

    The same reporter's annual record for the same partner, flow and year gives tonnes
    (or barrels) per dollar; the month's tonnes are its value times that ratio, labeled
    ``estimated`` (method ``monthly_unit_value``). Comtrade's US monthly records for
    2010-2015 carry values only, so this is how their volumes are filled.
    """
    owners = {owner: (owner_flow, owner_partner) for owner, owner_flow, owner_partner in sides}
    for m, cell in list(cells.items()):
        amount = cell.amount
        if (
            cell.method != MONTHLY
            or cell.status != VALUE
            or amount is None
            or amount.value is None
            or amount.tonnes is not None
            or amount.barrels is not None
            or cell.record_of not in owners
        ):
            continue
        owner_flow, owner_partner = owners[cell.record_of]
        year = m[:4]
        annual = inputs.annual.get((cell.record_of, owner_partner, owner_flow, commodity, year))
        if annual is None or annual.value_usd is None or annual.value_basis != amount.basis:
            continue
        yearly = amount_of(annual)
        assert annual.value_usd is not None
        per_dollar_t = None if yearly.tonnes is None else yearly.tonnes / annual.value_usd
        per_dollar_b = None if yearly.barrels is None else yearly.barrels / annual.value_usd
        if per_dollar_t is None and per_dollar_b is None:
            continue
        cells[m] = replace(
            cell,
            method=MONTHLY_UNIT_VALUE,
            amount=replace(
                amount,
                tonnes=None if per_dollar_t is None else amount.value * per_dollar_t,
                tonnes_est=True,
                barrels=None if per_dollar_b is None else amount.value * per_dollar_b,
                barrels_est=True,
            ),
            note="; ".join(
                x
                for x in (
                    cell.note,
                    f"the monthly record has no quantity; volume = its value at "
                    f"{cell.record_of}'s {year} annual unit value ({annual.source_file})",
                )
                if x
            ),
        )


def _gacc_amount(line: GaccLine) -> Amount:
    # The bulletin does not state the valuation basis on the table, so it is "primary".
    return Amount(line.tonnes, False, None, False, line.value_usd, PRIMARY)


def resolve_world(
    inputs: Inputs, country: str, flow: str, commodity: str, months: Sequence[str]
) -> dict[str, Cell]:
    spec = BY_NAME[commodity]
    cells: dict[str, Cell] = {}
    # 1. own monthly record
    for m in months:
        if (country, m) not in inputs.filed_monthly:
            continue
        record = inputs.monthly.get((country, WORLD, flow, commodity, m))
        source = _describe(country, flow, WORLD)
        if record is None and (country, commodity, flow) in OMITTED:
            continue  # not read as a zero; later steps may fill it
        if record is None:
            cells[m] = Cell(
                ZERO, MONTHLY, Amount.zero(), REPORTED, country, source,
                inputs.files.get((country, flow, m), ""),
                f"{country} filed {m} with no world-total record: zero",
            )  # fmt: skip
        elif record.has_amounts:
            amount, note = _monthly_amount(inputs, record)
            cells[m] = Cell(
                VALUE, MONTHLY, amount, REPORTED, country, source, record.source_file, note,
            )  # fmt: skip
    _unit_value_step(inputs, cells, [(country, flow, WORLD)], commodity)
    # 1b. EIA's US gas totals replace Comtrade's US gas weights (the value is kept)
    for m in months:
        mmcf, eia_file = inputs.eia.get((country, flow, commodity, m), (None, ""))
        if mmcf is None:
            continue
        m3 = mmcf * 1e6 * M3_PER_CUBIC_FOOT
        record_cell = cells.get(m)
        value, basis = None, ""
        note = "volume: EIA million cubic feet, converted to cubic metres and tons"
        if record_cell is not None and record_cell.amount is not None:
            if record_cell.status == ZERO and mmcf != 0:
                # Comtrade has no record for a month EIA has gas in: its zero is no value
                note += "; no value in US dollars (Comtrade has no record for the month)"
            else:
                value, basis = record_cell.amount.value, record_cell.amount.basis
                if value is not None:
                    note += f"; value: {record_cell.source_file}"
        cells[m] = Cell(
            ZERO if mmcf == 0 else VALUE, EIA,
            Amount(m3 * TONNES_LNG_PER_M3_GAS, True, None, False, value, basis, m3=m3),
            REPORTED, country, f"EIA natural gas monthly totals, {country} {flow}s",
            eia_file, note,
        )  # fmt: skip
    # 2. GACC, China's imports from 2025
    if country == "CHN" and flow == IMPORT:
        for m in months:
            line = inputs.gacc.get(m, {}).get(spec.gacc_row)
            if m in cells or m < BLIND_FROM or line is None:
                continue
            if line.tonnes is None and line.value_usd is None:
                continue
            note = "GACC monthly bulletin, table (14); values in US dollars as published"
            if commodity == "wheat":
                note += f"; {WHEAT_WITH_FLOUR}"
            cells[m] = Cell(
                VALUE, GACC, _gacc_amount(line), REPORTED, country,
                f"GACC monthly bulletin table (14), row {spec.gacc_row!r}",
                line.source_file, note,
            )  # fmt: skip
    # 3. JODI-Oil, crude
    if spec.jodi_product:
        for m in months:
            jodi = inputs.jodi.get((country, flow, m))
            if m in cells or jodi is None:
                continue
            if jodi.kilotonnes is None and jodi.kilobarrels is None:
                continue
            amount = Amount(
                None if jodi.kilotonnes is None else jodi.kilotonnes * 1000, False,
                None if jodi.kilobarrels is None else jodi.kilobarrels * 1000, False,
                None, "",
            )  # fmt: skip
            code = "TOTIMPSB" if flow == IMPORT else "TOTEXPSB"
            cells[m] = Cell(
                VALUE, JODI, amount, REPORTED, country,
                f"JODI-Oil World Database, {country} CRUDEOIL {code}", jodi.source_file,
                f"JODI total, assessment code {jodi.assessment or 'blank'}; no value in "
                "US dollars",
            )  # fmt: skip
    # 4. annual Comtrade record
    _annual_step(inputs, cells, months, [(country, flow, WORLD)], country, commodity)
    # 5-6b. owner decision B1: own records set aside where the bulletin or mirror is preferred
    set_aside, reason, covered = _set_aside(cells, country, flow, commodity, months)
    # 5. OPEC bulletin, whole years
    _opec_step(inputs, cells, country, flow, commodity, months)
    # 6. partner mirror, whole years
    if commodity in MIRROR_FILLS:
        _mirror_step(inputs, cells, country, flow, commodity, months)
    _mark_replaced(cells, set_aside, reason, covered)
    # 7. PSD marketing year
    if spec.psd_code:
        spans = inputs.psd_years.get((commodity, country), [])
        month_set = set(months)
        for year in sorted({int(m[:4]) for m in months} | {int(months[0][:4]) - 1}):
            psd = inputs.psd.get((country, flow, commodity, year))
            if psd is None or not spans:
                continue
            begin = psd_begin_month(spans, year)
            first = f"{year:04d}-{begin:02d}"
            window = month_range(first, _add_months(first, 11))
            in_table = [m for m in window if m in month_set]
            if not in_table or all(m in cells for m in in_table):
                continue
            # Months of the marketing year outside the table count as unresolved, so a
            # partial year gets the same monthly share as a full one.
            total = Amount(psd.tonnes, True, None, False, None, "")
            spread, note = _spread(total, window, cells, f"USDA PSD {flow}s for the marketing year")
            source = f"USDA PSD Online, {country} {commodity} {flow}s, marketing year {year}"
            note += "; PSD gives no value in US dollars"
            for m, amount in spread.items():
                if m not in month_set:
                    continue
                if m <= LAST_BY_ORIGIN < window[-1]:
                    # owner decision B1 (c): no 2025 trade in a 2024 month
                    earlier = _psd_last_complete(inputs, spans, country, flow, commodity, year)
                    why = (
                        f"{OWNER_B1} (c): the marketing year {year} runs from {window[0]} to "
                        f"{window[-1]} and includes trade after {LAST_BY_ORIGIN}, so it is not "
                        "used for this month"
                    )  # fmt: skip
                    if earlier is not None:
                        cells[m] = replace(earlier, note=f"{earlier.note}; {why}")
                    else:
                        inputs.gaps[(country, flow, commodity, m)] = (
                            f"{why}, and the marketing year before it has no PSD figure"
                        )
                    continue
                cells[m] = Cell(
                    VALUE, PSD_SPREAD, amount, ESTIMATED, country, source, psd.source_file, note,
                )  # fmt: skip
    # 9. owner decision B1 (b): China's wheat to 2024 includes its wheat-flour imports
    if (country, flow, commodity) == ("CHN", IMPORT, "wheat"):
        _add_wheat_flour(inputs, cells, months)
    return cells


def _psd_last_complete(
    inputs: Inputs,
    spans: list[tuple[int, int, int]],
    country: str,
    flow: str,
    commodity: str,
    year: int,
) -> Cell | None:
    """A month's share of the marketing year before ``year``, its total divided by 12
    (owner decision B1 (c)). ``year`` is the marketing year that runs past December 2024,
    so the one before it ends by then; None where PSD has no figure for it."""
    earlier = year - 1
    first = f"{earlier:04d}-{psd_begin_month(spans, earlier):02d}"
    last = _add_months(first, 11)
    psd = inputs.psd.get((country, flow, commodity, earlier))
    if psd is None or last > LAST_BY_ORIGIN:  # the second: only if the start month moved
        return None
    return Cell(
        VALUE, PSD_SPREAD, Amount(psd.tonnes / 12, True, None, False, None, ""), ESTIMATED,
        country, f"USDA PSD Online, {country} {commodity} {flow}s, marketing year {earlier}",
        psd.source_file,
        f"USDA PSD {flow}s for the marketing year {first} to {last}, the last complete "
        f"one by {LAST_BY_ORIGIN} ({psd.tonnes:,.0f} t), divided evenly over 12 months; "
        "PSD gives no value in US dollars",
    )  # fmt: skip


def _join(*notes: str) -> str:
    return "; ".join(n for n in notes if n)


def _set_aside(
    cells: dict[str, Cell], country: str, flow: str, commodity: str, months: Sequence[str]
) -> tuple[dict[str, Cell], str, list[str]]:
    """Remove the cells of the years where owner decision B1 prefers the bulletin or the
    partner mirror to the country's own records; returns them, the reason and the months
    of those years."""
    rule = PREFER_OPEC.get((country, commodity, flow)) or PREFER_MIRROR.get(
        (country, commodity, flow)
    )
    if rule is None:
        return {}, "", []
    years, reason = rule
    covered = [m for m in months if m <= LAST_BY_ORIGIN and int(m[:4]) in years]
    removed = {m: cells.pop(m) for m in covered if m in cells}
    return removed, reason, covered


def _describe_cell(cell: Cell) -> str:
    amount = cell.amount
    tonnes = "no volume" if amount is None or amount.tonnes is None else f"{amount.tonnes:,.1f} t"
    return f"{cell.record_of}'s {cell.method} figure, {tonnes} this month ({cell.source_file})"


def _mark_replaced(
    cells: dict[str, Cell], set_aside: dict[str, Cell], reason: str, covered: Sequence[str]
) -> None:
    """Name the decision on each month of the preferred years the bulletin or the mirror
    now fills; restore the own record, with a note, where neither could (a figure absent
    from the inputs)."""
    for m in covered:
        old, new = set_aside.get(m), cells.get(m)
        filled = new is not None and new.method in (OPEC_ASB, OPEC_ASB_LESS_LNG, PARTNER_MIRROR)
        if old is not None and not filled:
            cells[m] = replace(old, note=_join(
                old.note, f"{OWNER_B1}: the preferred source has no figure for {m[:4]}, so "
                "the own record is kept",
            ))  # fmt: skip
            continue
        if new is None or not filled:
            continue
        source = "the partner mirror" if new.method == PARTNER_MIRROR else "the OPEC bulletin"
        if old is None:
            cells[m] = replace(new, note=_join(
                new.note, f"{OWNER_B1}: {source} is preferred to {reason}; there was no own "
                "record for this month",
            ))  # fmt: skip
            continue
        cells[m] = replace(
            new,
            note=_join(
                new.note,
                f"{OWNER_B1}: {source} replaces {reason}; replaced {_describe_cell(old)}",
            ),
            other=(old.record_of, old.status, old.amount),
        )


def _plus(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a + b


def _add_wheat_flour(inputs: Inputs, cells: dict[str, Cell], months: Sequence[str]) -> None:
    """Step 9: add China's HS 1101 world-total imports to its wheat, months to 2024."""
    early = [m for m in months if m <= LAST_BY_ORIGIN]
    if not early:
        return
    flour = resolve_world(inputs, "CHN", IMPORT, WHEAT_FLOUR.name, early)
    for m in early:
        cell = cells.get(m)
        if cell is None or cell.amount is None:
            continue
        f = flour.get(m)
        if f is None or f.amount is None:
            cells[m] = replace(cell, note=_join(
                cell.note, f"{OWNER_B1} (b): China's HS 1101 (wheat flour) imports have no "
                f"source for {m}, so this month is wheat (HS 1001) only",
            ))  # fmt: skip
            continue
        a, b = cell.amount, f.amount
        notes = []
        tonnes = _plus(a.tonnes, b.tonnes)
        if a.tonnes is None:
            notes.append("the wheat record has no weight, so the month has no tonnes")
        elif b.tonnes is None:
            tonnes = a.tonnes
            notes.append("the flour has no weight, so only its value is added")
        bases = {x.basis for x in (a, b) if x.value}
        value = _plus(a.value, b.value) if len(bases) <= 1 else None
        value_added = value is not None
        if value is None and a.value is not None:
            value = a.value
            notes.append("the flour's value is not added (no value or another basis)")
        elif value is None and b.value is not None:
            notes.append("the wheat record has no value, so the month has no value")
        # A flour figure spread from a total (base ESTIMATED) makes the sum partly an
        # estimate, even where the wheat is a reported monthly record.
        flour_spread = f.base == ESTIMATED
        tonnes_est = a.tonnes_est or (bool(b.tonnes) and (b.tonnes_est or flour_spread))
        value_est = a.value_est or (value_added and bool(b.value) and (b.value_est or flour_spread))
        if flour_spread and cell.base != ESTIMATED:
            notes.append(
                "the flour is spread from a total, so the added part is an estimate and "
                "the month's sum is labelled estimated"
            )
        flour_file = (
            inputs.flour_files.get(m if f.method.startswith(MONTHLY) else m[:4]) or f.source_file
        )
        flour_t = "no weight" if b.tonnes is None else f"{b.tonnes:,.0f} t"
        combined = Amount(
            tonnes,
            tonnes_est,
            None, False,
            value,
            next(iter(bases)) if bases and value else a.basis,
            value_est=value_est,
        )  # fmt: skip
        status = VALUE if cell.status == VALUE or f.status == VALUE else cell.status
        cells[m] = replace(
            cell,
            status=status,
            amount=combined,
            note=_join(
                cell.note,
                f"plus China's HS 1101 (wheat flour) imports from the world, {flour_t} "
                f"({f.method}, {flour_file})",
                *notes,
                f"{OWNER_B1} (b): both periods include flour",
            ),
        )


def _open_years(
    cells: dict[str, Cell], months: Sequence[str], volumeless: bool = False
) -> list[tuple[int, list[str]]]:
    """Years (to 2024) whose twelve months are all in ``months`` and none is resolved.

    With ``volumeless``, also the years whose twelve months are all resolved with a value
    but no volume (a value-only annual record spread over the year).
    """
    years = []
    present = set(months)
    for year in sorted({int(m[:4]) for m in months if m <= LAST_BY_ORIGIN}):
        window = month_range(f"{year:04d}-01", f"{year:04d}-12")
        if not present.issuperset(window):
            continue
        if not any(m in cells for m in window) or (
            volumeless and all(m in cells and _lacks_volume(cells[m]) for m in window)
        ):
            years.append((year, window))
    return years


def _lacks_volume(cell: Cell) -> bool:
    a = cell.amount
    return a is not None and a.value is not None and a.tonnes is a.barrels is a.m3 is None


def _per_month(amount: Amount, n: int) -> Amount:
    def part(x: float | None) -> float | None:
        return None if x is None else x / n

    return replace(
        amount, tonnes=part(amount.tonnes), barrels=part(amount.barrels),
        value=part(amount.value), m3=part(amount.m3),
    )  # fmt: skip


def _lng_m3(inputs: Inputs, country: str, flow: str, year: int) -> tuple[float | None, str, bool]:
    """The year's LNG in cubic metres, subtracted from OPEC's gas figure, its source, and
    whether it is the partner mirror (a lower bound)."""
    if country in LNG_FROM_MIRROR:
        mirror = inputs.mirror.get((country, flow, "lng", year))
        if mirror is None:
            return None, "", True
        return (
            mirror.tonnes * M3_GAS_PER_TONNE,
            (
                f"the LNG its partners recorded, {mirror.tonnes / 1000:,.1f} kt "
                f"({mirror.source_file}; {LNG_FROM_MIRROR[country]})"
            ),
            True,
        )
    window = month_range(f"{year:04d}-01", f"{year:04d}-12")
    lng = resolve_world(inputs, country, flow, "lng", window)
    total = 0.0
    for m in window:
        amount = lng[m].amount if m in lng else None
        if amount is None or (amount.m3 is None and amount.tonnes is None):
            break
        tonnes = amount.tonnes or 0.0
        total += amount.m3 if amount.m3 is not None else tonnes * M3_GAS_PER_TONNE
    else:
        methods = sorted({lng[m].method for m in window})
        source = f"its LNG {flow} row, {total / 1e9:,.2f} bcm ({'/'.join(methods)})"
        return total, source, methods == [PARTNER_MIRROR]
    # its LNG row lacks a volume in some month: the LNG its partners recorded instead
    mirror = inputs.mirror.get((country, flow, "lng", year))
    if mirror is None:
        return None, "", True
    return (
        mirror.tonnes * M3_GAS_PER_TONNE,
        (
            f"the LNG its partners recorded, {mirror.tonnes / 1000:,.1f} kt ({mirror.source_file}; "
            f"its own LNG {flow} row lacks a volume in some month of {year})"
        ),
        True,
    )


def _opec_step(
    inputs: Inputs,
    cells: dict[str, Cell],
    country: str,
    flow: str,
    commodity: str,
    months: Sequence[str],
) -> None:
    """Step 5: OPEC's annual crude or gas figure over a year with no month resolved, or
    whose months all have a value but no volume (the value is kept)."""
    product = {"crude_oil": "crude_oil", "pipeline_gas": NATURAL_GAS}.get(commodity)
    if product is None:
        return
    for year, window in _open_years(cells, months, volumeless=True):
        figure = inputs.opec.get((country, flow, product, year))
        if figure is None:
            continue
        kept = {m: cells[m] for m in window if m in cells}  # value-only cells
        note = f"{figure.citation}: {figure.amount:,} ({figure.unit}) for {year}"
        if product == "crude_oil":
            days = 366 if year % 4 == 0 else 365
            barrels = figure.amount * 1000 * days
            total = Amount(None, True, barrels, True, None, "")
            method = OPEC_ASB
            note += f", times {days} days, spread evenly over 12 months; no value in US dollars"
        else:
            lng_m3, lng_source, lower_bound = _lng_m3(inputs, country, flow, year)
            if lng_m3 is None:
                continue  # the LNG to subtract is not known for every month
            m3 = figure.amount * 1e6 - lng_m3
            note += (
                f", pipeline gas and LNG together, minus {lng_source}, spread evenly over 12 "
                "months; no value in US dollars"
            )
            if lower_bound:
                note += (
                    "; an upper bound: the partners' LNG is a lower bound (reporters that "
                    "filed nothing are absent), so pipeline gas may be overstated"
                )
            if m3 < 0:
                note += f"; difference {m3 / 1e9:,.2f} bcm set to 0"
                m3 = 0.0
            total = Amount(m3 / M3_GAS_PER_TONNE, True, None, False, None, "", m3=m3)
            method = OPEC_ASB_LESS_LNG
        each = _per_month(total, 12)
        status = ZERO if figure.amount == 0 and (total.m3 or 0) == 0 else VALUE
        for m in window:
            amount, cell_note = each, note
            old = kept.get(m)
            if old is not None and old.amount is not None:
                amount = replace(each, value=old.amount.value, basis=old.amount.basis)
                status = VALUE
                cell_note = note.replace("; no value in US dollars", "") + (
                    f"; the month had a value but no volume: value kept from {old.source} "
                    f"({old.source_file}, {old.method})"
                )
            cells[m] = Cell(
                status, method, amount, ESTIMATED, country, figure.citation,
                figure.source_file, cell_note,
            )  # fmt: skip


def _mirror_step(
    inputs: Inputs,
    cells: dict[str, Cell],
    country: str,
    flow: str,
    commodity: str,
    months: Sequence[str],
) -> None:
    """Step 6: the partners' annual records with the country, summed, over an open year."""
    for year, window in _open_years(cells, months):
        mirror = inputs.mirror.get((country, flow, commodity, year))
        if mirror is None:
            continue
        side = "imports from" if flow == EXPORT else "exports to"
        note = (
            f"the {mirror.reporters} reporters' annual {side} {country} in {year}, summed "
            f"({mirror.tonnes / 1000:,.1f} kt), spread evenly over 12 months; a lower bound: "
            "countries that filed nothing for the year are absent"
        )
        if mirror.without_weight:
            note += f"; {mirror.without_weight} records with a value but no weight"
        if mirror.value_usd is None:
            note += "; value not summed (the records' valuation bases differ)"
        elif mirror.basis == CIF and flow == EXPORT:
            note += (
                f"; value: the partners' CIF import values, not {country}'s FOB export value "
                "(a basis break against years from its own records)"
            )
        value = mirror.value_usd if mirror.reporters else 0.0
        total = Amount(mirror.tonnes, True, None, False, value, mirror.basis)
        each = _per_month(total, 12)
        status = ZERO if mirror.reporters == 0 else VALUE
        for m in window:
            cells[m] = Cell(
                status, PARTNER_MIRROR, each, ESTIMATED, country,
                f"UN Comtrade annual HS, every reporter, partner {country} (partner mirror)",
                mirror.source_file, note,
            )  # fmt: skip


def _add_months(period: str, n: int) -> str:
    total = int(period[:4]) * 12 + int(period[5:7]) - 1 + n
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


# --- Output rows ----------------------------------------------------------------------


def _label(amount: float | None, estimated: bool, base: str) -> str:
    if amount is None:
        return ""
    return ESTIMATED if estimated else base


def _volumes(commodity: str, amount: Amount, base: str) -> dict[str, object]:
    """Output volume columns, converting to the commodity's native unit."""
    unit = BY_NAME[commodity].unit
    tonnes, tonnes_est = amount.tonnes, amount.tonnes_est
    barrels, barrels_est = amount.barrels, amount.barrels_est
    m3, m3_est = None, False
    if unit == "bbl":
        if tonnes is None and barrels is not None:
            tonnes, tonnes_est = barrels / BARRELS_PER_TONNE, True
        if barrels is None and tonnes is not None:
            barrels, barrels_est = tonnes * BARRELS_PER_TONNE, True
    else:
        barrels = None
    if unit == "m3" and amount.m3 is not None:
        m3, m3_est = amount.m3, False
    elif unit == "m3" and tonnes is not None:
        m3, m3_est = tonnes * M3_GAS_PER_TONNE, tonnes_est or tonnes != 0
    return {
        "volume_t": tonnes,
        "volume_t_label": _label(tonnes, tonnes_est, base),
        "volume_bbl": barrels,
        "volume_bbl_label": _label(barrels, barrels_est, base),
        "volume_m3": m3,
        "volume_m3_label": _label(m3, m3_est, base),
        "value_usd": amount.value,
        "value_usd_label": _label(amount.value, amount.value_est or base == ESTIMATED, base),
        "value_basis": amount.basis if amount.value is not None else "",
    }


_BLANK_VOLUMES: dict[str, object] = {
    "volume_t": None, "volume_t_label": "", "volume_bbl": None, "volume_bbl_label": "",
    "volume_m3": None, "volume_m3_label": "", "value_usd": None, "value_usd_label": "",
    "value_basis": "",
}  # fmt: skip


def to_row(
    period: str,
    reporter: str,
    partner: str,
    flow: str,
    commodity: str,
    cell: Cell | None,
    missing_note: str,
) -> Row:
    common = dict(
        period=period, reporter=reporter, partner=partner, flow=flow, commodity=commodity,
        hs_code=BY_NAME[commodity].hs_code,
    )  # fmt: skip
    if cell is None or cell.amount is None:
        return Row(
            **common, status=MISSING, method="", **_BLANK_VOLUMES,  # type: ignore[arg-type]
            record_of="", source="", source_file="", other_record_of="",
            other_status="", other_volume_t=None, other_value_usd=None, note=missing_note,
        )  # fmt: skip
    other_owner, other_status, other_amount = cell.other
    return Row(
        **common,  # type: ignore[arg-type]
        status=cell.status,
        method=cell.method,
        **_volumes(commodity, cell.amount, cell.base),  # type: ignore[arg-type]
        record_of=cell.record_of,
        source=cell.source,
        source_file=cell.source_file,
        other_record_of=other_owner,
        other_status=other_status,
        other_volume_t=other_amount.tonnes if other_amount else None,
        other_value_usd=other_amount.value if other_amount else None,
        note=cell.note,
    )


def derive_rest(world: Row, bilateral: Sequence[Row]) -> Row:
    """The rest of the world: the world total minus the three bilateral rows."""
    base = replace(world, partner=REST, method=DERIVED, record_of="", other_record_of="",
                   other_status="", other_volume_t=None, other_value_usd=None)  # fmt: skip
    parts = [world, *bilateral]
    if any(p.status == MISSING for p in parts):
        absent = ", ".join(f"{p.partner}" for p in parts if p.status == MISSING)
        return replace(
            base, status=MISSING, **_BLANK_VOLUMES,  # type: ignore[arg-type]
            source="", source_file="", note=f"not derived: missing {absent}",
        )  # fmt: skip
    labels = {
        label
        for p in parts
        for label in (p.volume_t_label, p.volume_bbl_label, p.volume_m3_label)
        if label
    }
    notes = []

    def diff(column: str) -> tuple[float | None, bool]:
        values = [getattr(p, column) for p in parts]
        if any(v is None for v in values):
            return None, False
        raw = values[0] - sum(values[1:])
        if raw < -1e-6 * max(abs(values[0]), 1.0):
            notes.append(f"{column} difference {raw:.1f} set to 0")
            return 0.0, True
        return max(raw, 0.0), False

    tonnes, clipped_t = diff("volume_t")
    barrels, clipped_b = diff("volume_bbl")
    m3, clipped_m = diff("volume_m3")
    bases = {p.value_basis for p in parts if p.value_usd}
    value, clipped_v = diff("value_usd") if len(bases) <= 1 else (None, False)
    if len(bases) > 1:
        notes.append("value not derived: the parts use different bases " + "/".join(sorted(bases)))

    def label(amount: float | None, clipped: bool) -> str:
        if amount is None:
            return ""
        if clipped or ESTIMATED in labels:
            return ESTIMATED
        return MIRROR if MIRROR in labels else REPORTED

    all_zero = all(p.status == ZERO for p in parts)
    return replace(
        base,
        status=ZERO if all_zero else VALUE,
        volume_t=tonnes, volume_t_label=label(tonnes, clipped_t),
        volume_bbl=barrels, volume_bbl_label=label(barrels, clipped_b),
        volume_m3=m3, volume_m3_label=label(m3, clipped_m),
        value_usd=value, value_usd_label=label(value, clipped_v),
        value_basis=next(iter(bases)) if value and bases else "",
        source=f"derived: {world.reporter}'s WLD row minus its rows with "
        + ", ".join(p.partner for p in bilateral),
        source_file="",
        note="; ".join(notes),
    )  # fmt: skip


def build_tables(
    inputs: Inputs,
    by_origin_months: Sequence[str],
    totals_months: Sequence[str],
) -> tuple[list[Row], list[dict[str, object]]]:
    by_origin: list[Row] = []
    totals: list[dict[str, object]] = []
    for commodity in (c.name for c in COMMODITIES):
        for reporter in COUNTRIES:
            for flow in (IMPORT, EXPORT):
                world_cells = resolve_world(inputs, reporter, flow, commodity, totals_months)
                world_rows = {
                    m: to_row(m, reporter, WORLD, flow, commodity, world_cells.get(m),
                              _join(_missing_world(reporter, flow, commodity, m),
                                    inputs.gaps.get((reporter, flow, commodity, m), "")))
                    for m in totals_months
                }  # fmt: skip
                for m in totals_months:
                    totals.append(_total(world_rows[m]))
                bilateral: dict[str, dict[str, Row]] = {}
                for partner in COUNTRIES:
                    if partner == reporter:
                        continue
                    cells = resolve_bilateral(
                        inputs, reporter, partner, flow, commodity, by_origin_months
                    )
                    bilateral[partner] = {
                        m: to_row(m, reporter, partner, flow, commodity, cells.get(m),
                                  _missing_bilateral(reporter, partner, flow, m))
                        for m in by_origin_months
                    }  # fmt: skip
                flour = (reporter, flow, commodity) == ("CHN", IMPORT, "wheat")
                for m in by_origin_months:
                    parts = [bilateral[p][m] for p in bilateral]
                    by_origin.extend(parts)
                    by_origin.append(world_rows[m])
                    rest = derive_rest(world_rows[m], parts)
                    if flour and rest.status != MISSING:
                        rest = replace(rest, note=_join(rest.note, (
                            "includes wheat flour (HS 1101) from every origin: the world total "
                            f"does and the rows by country are HS 1001 only ({OWNER_B1} (b))"
                        )))  # fmt: skip
                    by_origin.append(rest)
    order = {name: i for i, name in enumerate(c.name for c in COMMODITIES)}
    partner_order = {p: i for i, p in enumerate((*COUNTRIES, WORLD, REST))}
    by_origin.sort(
        key=lambda r: (
            order[r.commodity],
            r.period,
            COUNTRIES.index(r.reporter),
            partner_order[r.partner],
            r.flow != IMPORT,
        )  # fmt: skip
    )
    totals.sort(
        key=lambda t: (
            order[str(t["commodity"])],
            str(t["period"]),
            COUNTRIES.index(str(t["country"])),
            t["flow"] != IMPORT,
        )  # fmt: skip
    )
    return by_origin, totals


def _missing_bilateral(reporter: str, partner: str, flow: str, period: str) -> str:
    importer, exporter = (reporter, partner) if flow == IMPORT else (partner, reporter)
    return (
        f"neither {importer} nor {exporter} filed {period} monthly or {period[:4]} annually "
        "with a usable record"
    )


def _missing_world(country: str, flow: str, commodity: str, period: str) -> str:
    sources = ["a Comtrade monthly or annual total"]
    if country == "CHN" and flow == IMPORT and period >= BLIND_FROM:
        sources.append("a GACC table (14) row")
    if BY_NAME[commodity].jodi_product:
        sources.append("a JODI-Oil total")
    if BY_NAME[commodity].psd_code:
        sources.append("a complete USDA PSD marketing year")
    if commodity in ("crude_oil", "pipeline_gas") and country in ("RUS", "IRN"):
        sources.append("an OPEC bulletin figure for a year with no month otherwise resolved")
    if commodity in MIRROR_FILLS and country in ("RUS", "IRN"):
        sources.append("a partner mirror for a year with no month otherwise resolved")
    note = f"no source gives {country}'s {flow}s for {period}: " + ", ".join(sources) + " lacking"
    omitted = OMITTED.get((country, commodity, flow))
    return (
        f"{note}; {omitted}, so a filing without the record is not read as zero"
        if omitted
        else note
    )


def _total(row: Row) -> dict[str, object]:
    return {
        "period": row.period, "country": row.reporter, "flow": row.flow,
        "commodity": row.commodity, "hs_code": row.hs_code, "status": row.status,
        "method": row.method, "volume_t": row.volume_t, "volume_t_label": row.volume_t_label,
        "volume_bbl": row.volume_bbl, "volume_bbl_label": row.volume_bbl_label,
        "volume_m3": row.volume_m3, "volume_m3_label": row.volume_m3_label,
        "value_usd": row.value_usd, "value_usd_label": row.value_usd_label,
        "value_basis": row.value_basis, "source": row.source,
        "source_file": row.source_file, "note": row.note,
    }  # fmt: skip
