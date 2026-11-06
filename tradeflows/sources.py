"""Official sources for the crude slice: URLs, download checks and readers.

* UN Comtrade public API (no key): monthly HS records through the ``preview`` endpoint
  (at most 500 records and one period per call), each reporter's filed months through
  ``getDA``, and the partner and quantity-unit reference files.
* EIA petroleum history pages (no key): US crude exports to China and imports from
  Russia, thousand barrels a month, used only as a cross-check.
* UN Energy Statistics Yearbook 2023, Table II: the tonnes-to-barrels factor.

Every URL here was checked against the publisher on November 1, 2026.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections.abc import Mapping
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

from tradeflows import HS_CODE, M49_TO_ISO3

COMTRADE = "https://comtradeapi.un.org"
COMTRADE_PAGE = "https://comtradedeveloper.un.org/"
COMTRADE_PREVIEW_LIMIT = 500
COMTRADE_REFERENCE = {
    "partnerAreas.json": COMTRADE + "/files/v1/app/reference/partnerAreas.json",
    "QuantityUnits.json": COMTRADE + "/files/v1/app/reference/QuantityUnits.json",
}
QTY_KG = 8
QTY_BARRELS = 19

EIA_LEAF = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s={series}&f=M"
EIA_SERIES = {
    # series id: (exporter, importer, publisher's title)
    "MCREXCH1": ("USA", "CHN", "U.S. Exports to China of Crude Oil (Thousand Barrels)"),
    "MCRIM_NUS-NRS_1": ("RUS", "USA", "U.S. Imports from Russia of Crude Oil (Thousand Barrels)"),
}

UNSD_FACTORS_URL = "https://unstats.un.org/unsd/energystats/pubs/yearbook/2023/09ii.pdf"
UNSD_FACTORS_PAGE = "https://unstats.un.org/unsd/energystats/pubs/yearbook/"

IMPORT = "import"
EXPORT = "export"
FLOW_CODES = {"M": IMPORT, "X": EXPORT}


class SourceError(ValueError):
    """A downloaded file is not what the reader expects."""


# --- UN Comtrade --------------------------------------------------------------------


def comtrade_preview_url(period: str) -> str:
    """Every record among the three countries for HS 2709 in one month (``YYYY-MM``)."""
    codes = ",".join(str(code) for code in M49_TO_ISO3)
    query = urllib.parse.urlencode(
        {
            "reporterCode": codes,
            "period": period.replace("-", ""),
            "partnerCode": codes,
            "cmdCode": HS_CODE,
            "flowCode": "M,X",
            "includeDesc": "true",
        },
        safe=",",
    )
    return f"{COMTRADE}/public/v1/preview/C/M/HS?{query}"


def comtrade_availability_url(m49: int) -> str:
    return f"{COMTRADE}/public/v1/getDA/C/M/HS?reporterCode={m49}"


def _comtrade_json(data: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(data)
    except ValueError as error:
        raise SourceError(f"Comtrade response is not JSON: {error}") from error
    if not isinstance(payload, dict) or "data" not in payload:
        raise SourceError(f"Comtrade response has no data: {str(payload)[:200]}")
    if payload.get("error"):
        raise SourceError(f"Comtrade error: {payload['error']}")
    return payload


def validate_comtrade_preview(data: bytes) -> None:
    payload = _comtrade_json(data)
    if len(payload["data"]) >= COMTRADE_PREVIEW_LIMIT:
        raise SourceError("Comtrade preview hit its 500-record limit; the month is truncated")


def validate_comtrade_json(data: bytes) -> None:
    _comtrade_json(data)


@dataclass(frozen=True)
class Observation:
    """One country's own record of its trade with one partner in one month."""

    reporter: str
    partner: str
    flow: str
    period: str
    net_kg: float | None
    net_kg_estimated: bool
    barrels: float | None
    barrels_estimated: bool
    value_usd: float | None
    value_basis: str
    source_file: str

    @property
    def has_amounts(self) -> bool:
        """False for a returned record with no usable weight, barrels or value.

        Such a record is unavailable, not a zero: Comtrade stores no zero rows.
        """
        return any(x is not None for x in (self.net_kg, self.barrels, self.value_usd))


def _positive(value: Any) -> float | None:
    # Comtrade writes 0 for an unavailable weight or quantity (grossWgt is 0.0 on
    # every crude record), so only a positive number counts as a recorded amount.
    return float(value) if isinstance(value, int | float) and value > 0 else None


CIF = "CIF"
FOB = "FOB"
PRIMARY = "primary"  # Comtrade's primaryValue: the reporter's own valuation, basis unstated


def _value(row: Mapping[str, Any], flow: str) -> tuple[float | None, str]:
    """The record's value and the basis of the field it came from.

    Importers normally value at CIF and exporters at FOB, so the flow's usual field is
    tried first, then the other one, then ``primaryValue``. A non-positive value is
    unavailable, as for weights.
    """
    order = [("cifvalue", CIF), ("fobvalue", FOB)]
    if flow == EXPORT:
        order.reverse()
    for key, basis in [*order, ("primaryValue", PRIMARY)]:
        value = _positive(row.get(key))
        if value is not None:
            return value, basis
    return None, ""


def is_total_row(row: Mapping[str, Any]) -> bool:
    """A country-total record: total customs procedure (C00), all transport modes (0)
    and no second partner (0)."""
    return (
        row.get("customsCode") == "C00" and row.get("motCode") == 0 and row.get("partner2Code") == 0
    )


def net_kg(row: Mapping[str, Any]) -> tuple[float | None, bool]:
    """The record's net weight in kg and whether Comtrade estimated it.

    ``netWgt``, else ``qty`` when its unit is kg, else ``altQty`` when its unit is kg
    (China's December 2018 LNG total gives its weight only there). (None, False) when
    none is positive: a record with a value only has no weight, which is not a zero.
    """
    for amount, unit, flag in (
        ("netWgt", None, "isNetWgtEstimated"),
        ("qty", "qtyUnitCode", "isQtyEstimated"),
        ("altQty", "altQtyUnitCode", "isAltQtyEstimated"),
    ):
        if unit is not None and row.get(unit) != QTY_KG:
            continue
        kg = _positive(row.get(amount))
        if kg is not None:
            return kg, bool(row.get(flag))
    return None, False


def read_comtrade_preview(data: bytes, source_file: str) -> list[Observation]:
    """Country-total records for HS 2709 among the slice's countries.

    Keeps total customs procedure (C00), all transport modes (0) and no second partner
    (0). Comtrade stores no zero-trade rows, so an absent row is not read here; the
    table builder decides between zero and missing from the reporter's filed months.
    """
    observations: dict[tuple[str, str, str, str], Observation] = {}
    for row in _comtrade_json(data)["data"]:
        if (
            str(row.get("cmdCode")) != HS_CODE
            or row.get("flowCode") not in FLOW_CODES
            or not is_total_row(row)
            or row.get("reporterCode") not in M49_TO_ISO3
            or row.get("partnerCode") not in M49_TO_ISO3
        ):
            continue
        flow = FLOW_CODES[row["flowCode"]]
        period = f"{row['refYear']:04d}-{row['refMonth']:02d}"
        weight, weight_estimated = net_kg(row)
        barrels, barrels_estimated = None, False
        if row.get("altQtyUnitCode") == QTY_BARRELS:
            barrels = _positive(row.get("altQty"))
            barrels_estimated = bool(row.get("isAltQtyEstimated"))
        if barrels is None and row.get("qtyUnitCode") == QTY_BARRELS:
            barrels = _positive(row.get("qty"))
            barrels_estimated = bool(row.get("isQtyEstimated"))
        value, value_basis = _value(row, flow)
        observation = Observation(
            reporter=M49_TO_ISO3[row["reporterCode"]],
            partner=M49_TO_ISO3[row["partnerCode"]],
            flow=flow,
            period=period,
            net_kg=weight,
            net_kg_estimated=weight_estimated,
            barrels=barrels,
            barrels_estimated=barrels_estimated,
            value_usd=value,
            value_basis=value_basis,
            source_file=source_file,
        )
        key = (observation.reporter, observation.partner, flow, period)
        if key in observations:
            raise SourceError(f"duplicate Comtrade total record {key} in {source_file}")
        observations[key] = observation
    return list(observations.values())


def read_comtrade_availability(data: bytes) -> set[tuple[str, str]]:
    """(reporter ISO3, ``YYYY-MM``) for every month a reporter filed monthly HS data."""
    filed = set()
    for row in _comtrade_json(data)["data"]:
        code = row.get("reporterCode")
        period = str(row.get("period", ""))
        if code in M49_TO_ISO3 and re.fullmatch(r"\d{6}", period):
            filed.add((M49_TO_ISO3[code], f"{period[:4]}-{period[4:]}"))
    return filed


def check_partner_codes(data: bytes) -> None:
    """Confirm the M49-to-ISO3 mapping against Comtrade's own reference file."""
    try:
        rows = {row["id"]: row for row in json.loads(data)["results"]}
    except (ValueError, KeyError, TypeError) as error:
        raise SourceError(f"unreadable partnerAreas reference: {error}") from error
    for m49, iso3 in M49_TO_ISO3.items():
        found = rows.get(m49, {}).get("PartnerCodeIsoAlpha3")
        if found != iso3:
            raise SourceError(f"Comtrade partner {m49} is {found!r}, expected {iso3}")


def check_quantity_units(data: bytes) -> None:
    try:
        rows = {row["qtyCode"]: row for row in json.loads(data)["results"]}
    except (ValueError, KeyError, TypeError) as error:
        raise SourceError(f"unreadable QuantityUnits reference: {error}") from error
    if (
        rows.get(QTY_KG, {}).get("qtyAbbr") != "kg"
        or rows.get(QTY_BARRELS, {}).get("qtyAbbr") != "BBL"
    ):
        raise SourceError("Comtrade quantity codes 8 and 19 are no longer kg and BBL")


# --- EIA history pages --------------------------------------------------------------


class _Cells(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
        elif tag == "td" and self._row is not None:
            self._cell = []
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "td" and self._row is not None and self._cell is not None:
            self._row.append("".join(self._cell).replace("\xa0", " ").strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None
        elif tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        if self._in_title:
            self.title += data


def validate_eia_leaf(data: bytes) -> None:
    if b"Thousand Barrels" not in data:
        raise SourceError("EIA page is not a thousand-barrel history table")


def read_eia_leaf(data: bytes) -> tuple[str, dict[str, float | None]]:
    """Title and monthly values; a blank cell (EIA shows no data reported) is None."""
    parser = _Cells()
    parser.feed(data.decode("utf-8", errors="replace"))
    values: dict[str, float | None] = {}
    for row in parser.rows:
        if len(row) == 13 and re.fullmatch(r"\d{4}", row[0]):
            for month, cell in enumerate(row[1:], start=1):
                number = cell.replace(",", "")
                values[f"{row[0]}-{month:02d}"] = (
                    float(number) if re.fullmatch(r"-?\d+(\.\d+)?", number) else None
                )
    if not values:
        raise SourceError("no monthly rows in EIA page")
    return parser.title.strip(), values


# --- UN Energy Statistics Yearbook --------------------------------------------------


def validate_pdf(data: bytes) -> None:
    if not data.startswith(b"%PDF"):
        raise SourceError("expected a PDF")
