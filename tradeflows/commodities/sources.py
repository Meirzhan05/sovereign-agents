"""Sources for the four-commodity tables: URLs, the blindness guard, validators, readers.

* UN Comtrade public API (no key): monthly and annual HS records (``preview``), filed
  periods (``getDA``) and the partner and unit reference files.
* GACC, China's customs, monthly bulletin table (14) "Major Import Commodities in
  Quantity and Value": China's total imports per commodity, 2025 onward. Totals only.
* JODI-Oil World Database, annual CSV files of monthly data: crude oil totals, used
  where Comtrade has no record of a country's total.
* USDA PSD Online: local marketing-year imports and exports of wheat and soybeans
  (query endpoint, total attributes only) and each country's marketing-year months.
* Canada Energy Regulator, energy conversion tables: tonnes of LNG per cubic metre of
  natural gas. UN Energy Statistics Yearbook 2023, Table II: barrels per tonne of crude.
* OPEC Annual Statistical Bulletin, editions 2015, 2020 and 2025 (PDF): Russia's and
  Iran's annual crude-oil and natural-gas exports and imports, where no Comtrade or JODI
  total exists (2010-2024). Figures transcribed into ``OPEC_ASB`` with table and page;
  each edition's sha256 is pinned. No edition after 2025 (it would hold 2025 exports by
  destination).
* UN Comtrade partner mirrors: every reporter's annual records with Russia or Iran as
  the partner (2010-2024), summed: the trade that partners recorded with that country.

Every URL was opened and checked on November 5, 2026 (OPEC and the mirrors: November 7).
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.parse
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from tradeflows.commodities import (
    BLIND_FROM,
    BY_HS,
    COMMODITIES,
    GACC_QUANTITY_TONNES,
    GACC_VALUE_USD,
    ISO3_TO_M49,
    M3_PER_CUBIC_FOOT,
    M49_TO_ISO3,
    PSD_TONNES,
    TONNES_LNG_PER_M3_GAS,
    WORLD,
    WORLD_M49,
)

# The crude slice's Comtrade and PDF helpers, shared rather than copied: one reader of
# weights (netWgt, else qty or altQty in kg), values and reference files for both slices.
# Several are used only by download and build through this module (``src.*``).
from tradeflows.sources import (  # noqa: F401
    CIF,
    COMTRADE,
    COMTRADE_PAGE,
    COMTRADE_REFERENCE,
    EXPORT,
    FLOW_CODES,
    FOB,
    IMPORT,
    PRIMARY,
    QTY_BARRELS,
    QTY_KG,
    SourceError,
    _comtrade_json,
    _positive,
    _value,
    check_quantity_units,
    is_total_row,
    net_kg,
    validate_comtrade_json,
    validate_pdf,
)
from tradeflows.sources import validate_comtrade_preview as _validate_preview_size

ALL_REPORTERS = tuple(M49_TO_ISO3)
ALL_PARTNERS = (WORLD_M49, *M49_TO_ISO3)
HS_CODES = tuple(c.hs_code for c in COMMODITIES)

GACC_INDEX = "http://english.customs.gov.cn/statics/report/{name}.html"
GACC_PAGE = "http://english.customs.gov.cn/statics/report/monthly.html"
GACC_TABLE_TITLE = "Major Import Commodities in Quantity and Value"
GACC_TABLE_NUMBER = "（14）"
GACC_MONTHS = {
    "Jan.": 1, "Feb.": 2, "Mar.": 3, "Apr.": 4, "May.": 5, "Jun.": 6,
    "Jul.": 7, "Aug.": 8, "Sep.": 9, "Oct.": 10, "Nov.": 11, "Dec.": 12,
}  # fmt: skip

JODI_PAGE = "https://www.jodidata.org/oil/database/data-downloads.aspx"
JODI_PRIMARY = (
    "https://www.jodidata.org/_resources/files/downloads/oil-data/annual-csv/primary/{year}.csv"
)
JODI_HEADER = "REF_AREA,TIME_PERIOD,ENERGY_PRODUCT,FLOW_BREAKDOWN,UNIT_MEASURE,OBS_VALUE"
JODI_ISO2 = {"CN": "CHN", "US": "USA", "RU": "RUS", "IR": "IRN"}
JODI_FLOWS = {"TOTIMPSB": IMPORT, "TOTEXPSB": EXPORT}

PSD_API = "https://apps.fas.usda.gov/PSDOnlineApi/api"
PSD_PAGE = "https://apps.fas.usda.gov/psdonline/app/index.html#/app/advQuery"
PSD_COUNTRIES = {"CH": "CHN", "US": "USA", "RS": "RUS", "IR": "IRN"}
PSD_NAMES = {"China": "CHN", "United States": "USA", "Russia": "RUS", "Iran": "IRN"}
# Only these PSD attributes may be requested: local marketing-year Imports (57) and
# Exports (88). Attribute 84, "TY Imp. from U.S.", is imports split by origin and is
# never requested (holdout plan TM6).
PSD_ATTRIBUTES = {57: IMPORT, 88: EXPORT}
PSD_BY_ORIGIN_ATTRIBUTES = {84}
PSD_YEARS = list(range(2009, 2027))  # marketing years starting 2009 (covers January 2010)

# EIA natural gas history pages (no key): US totals only, million cubic feet a month.
EIA_NG = "https://www.eia.gov/dnav/ng/hist/{series}m.htm"
EIA_NG_SERIES = {
    # series: (flow, commodity, the page's title)
    "n9133us2": (EXPORT, "lng", "Liquefied U.S. Natural Gas Exports"),
    "n9132us2": (EXPORT, "pipeline_gas", "U.S. Natural Gas Pipeline Exports"),
    "n9103us2": (IMPORT, "lng", "U.S. Liquefied Natural Gas Imports"),
    "n9102us2": (IMPORT, "pipeline_gas", "U.S. Natural Gas Pipeline Imports"),
}

CER_URL = "https://apps.cer-rec.gc.ca/Conversion/conversion-tables.aspx"
UNSD_FACTORS_URL = "https://unstats.un.org/unsd/energystats/pubs/yearbook/2023/09ii.pdf"
UNSD_FACTORS_PAGE = "https://unstats.un.org/unsd/energystats/pubs/yearbook/"


class BlindnessError(ValueError):
    """A request or record would reveal a 2025-2026 trade value split by partner."""


# --- The blindness guard (holdout plan TM6) ----------------------------------------


def _period_key(period: str) -> str:
    """``YYYYMM`` or ``YYYY`` (annual) to a comparable ``YYYY-MM`` (annual: January)."""
    return f"{period[:4]}-{period[4:6] or '01'}"


def check_comtrade_blind(url: str) -> None:
    """Refuse a Comtrade request for a period from 2025 that is split by partner.

    A request whose periods all fall before 2025 may name any partners. One that names
    any period from January 2025 (or the year 2025, annual) must ask for the world
    total only (``partnerCode=0``).
    """
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    periods = [p for value in query.get("period", []) for p in value.split(",") if p]
    if "/preview/" not in url and "/data/" not in url:
        return  # reference files and getDA: no trade values
    if not periods:
        raise BlindnessError(f"Comtrade request without a period: {url}")
    if all(_period_key(p) < BLIND_FROM for p in periods):
        return
    partners = [p for value in query.get("partnerCode", []) for p in value.split(",")]
    if partners != [str(WORLD_M49)] or query.get("partner2Code", ["0"]) != ["0"]:
        raise BlindnessError(f"2025-2026 Comtrade request is split by partner: {url}")


def check_psd_blind(body: dict[str, Any]) -> None:
    attributes = set(body.get("attributes") or [])
    if attributes & PSD_BY_ORIGIN_ATTRIBUTES or not attributes <= set(PSD_ATTRIBUTES):
        raise BlindnessError(f"PSD query asks for attributes other than totals: {attributes}")


def check_record_blind(period: str, partner_m49: Any, source_file: str) -> None:
    if _period_key(period.replace("-", "")) >= BLIND_FROM and partner_m49 != WORLD_M49:
        raise BlindnessError(
            f"{source_file} holds a {period} record with partner {partner_m49}: a "
            "2025-2026 value split by partner (holdout plan TM6)"
        )


# --- UN Comtrade ------------------------------------------------------------------


def comtrade_url(
    frequency: str,
    period: str,
    reporters: tuple[int, ...] = ALL_REPORTERS,
    partners: tuple[int, ...] = ALL_PARTNERS,
    flows: str = "M,X",
) -> str:
    """Records for the five HS codes; ``period`` is ``YYYY-MM`` (M) or ``YYYY`` (A)."""
    query = urllib.parse.urlencode(
        {
            "reporterCode": ",".join(str(c) for c in reporters),
            "period": period.replace("-", ""),
            "partnerCode": ",".join(str(c) for c in partners),
            "cmdCode": ",".join(HS_CODES),
            "flowCode": flows,
            "includeDesc": "true",
        },
        safe=",",
    )
    url = f"{COMTRADE}/public/v1/preview/C/{frequency}/HS?{query}"
    check_comtrade_blind(url)
    return url


def comtrade_availability_url(frequency: str, m49: int) -> str:
    return f"{COMTRADE}/public/v1/getDA/C/{frequency}/HS?reporterCode={m49}"


def validate_comtrade_preview(data: bytes) -> None:
    """The crude slice's check (not truncated at 500 records), then the blindness guard."""
    _validate_preview_size(data)
    for row in _comtrade_json(data)["data"]:
        check_record_blind(str(row.get("period", "")), row.get("partnerCode"), "response")


@dataclass(frozen=True)
class Record:
    """One country's own record of its trade with one partner (or the world)."""

    reporter: str
    partner: str  # ISO3 or WLD
    flow: str
    commodity: str
    period: str  # YYYY-MM (monthly) or YYYY (annual)
    net_kg: float | None
    net_kg_estimated: bool
    barrels: float | None
    barrels_estimated: bool
    value_usd: float | None
    value_basis: str
    source_file: str

    @property
    def has_amounts(self) -> bool:
        return any(x is not None for x in (self.net_kg, self.barrels, self.value_usd))


# China's wheat flour (HS 1101) world-total imports, 2010-2024 (owner decision B1 (b),
# November 12, 2026). Only China's total with the world, only imports, only before 2025:
# the request and every record are checked for all three.
FLOUR_HS = "1101"
CHINA_M49 = ISO3_TO_M49["CHN"]


def comtrade_flour_url(frequency: str, period: str) -> str:
    """China's HS 1101 imports from the world; ``period`` ``YYYY-MM`` (M) or ``YYYY`` (A)."""
    if _period_key(period.replace("-", "")) >= BLIND_FROM:
        raise BlindnessError(f"China's wheat flour is taken to 2024 only, not {period}")
    query = urllib.parse.urlencode(
        {
            "reporterCode": str(CHINA_M49),
            "period": period.replace("-", ""),
            "partnerCode": str(WORLD_M49),
            "cmdCode": FLOUR_HS,
            "flowCode": "M",
            "includeDesc": "true",
        },
        safe=",",
    )
    url = f"{COMTRADE}/public/v1/preview/C/{frequency}/HS?{query}"
    check_flour_url(url)
    return url


def check_flour_url(url: str) -> None:
    """A flour request names China, the world, HS 1101, imports, one period before 2025,
    on Comtrade's monthly (``M``, a ``YYYYMM`` period) or annual (``A``, ``YYYY``) path."""
    check_comtrade_blind(url)
    parts = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parts.query)
    expected = {
        "reporterCode": [str(CHINA_M49)], "partnerCode": [str(WORLD_M49)],
        "cmdCode": [FLOUR_HS], "flowCode": ["M"],
    }  # fmt: skip
    if any(query.get(k) != v for k, v in expected.items()) or "partner2Code" in query:
        raise BlindnessError(f"not a request for China's world-total flour imports: {url}")
    periods = query.get("period", [])
    if len(periods) != 1 or "," in periods[0] or _period_key(periods[0]) >= BLIND_FROM:
        raise BlindnessError(f"a flour request must name one period before 2025: {url}")
    period = periods[0]
    frequency = (
        "M" if re.fullmatch(r"\d{6}", period) else "A" if re.fullmatch(r"\d{4}", period) else ""
    )
    if (
        not frequency
        or f"{parts.scheme}://{parts.netloc}" != COMTRADE
        or parts.path != f"/public/v1/preview/C/{frequency}/HS"
    ):
        raise BlindnessError(
            f"a flour request must use Comtrade's /public/v1/preview/C/M/HS path for a "
            f"YYYYMM period or /C/A/HS for a YYYY period: {url}"
        )


def read_comtrade_flour(data: bytes, source_file: str) -> list[Record]:
    """China's HS 1101 world-total import record(s), as commodity ``wheat_flour``.

    Refuses any record that is not China's, with the world, HS 1101, imports and before
    2025. Totals only (customs C00, all modes, no second partner).
    """
    records: dict[str, Record] = {}
    for row in _comtrade_json(data)["data"]:
        raw_period = str(row.get("period", ""))
        if (
            row.get("reporterCode") != CHINA_M49
            or row.get("partnerCode") != WORLD_M49
            or str(row.get("cmdCode")) != FLOUR_HS
            or row.get("flowCode") != "M"
            or _period_key(raw_period) >= BLIND_FROM
        ):
            raise BlindnessError(
                f"{source_file} holds a record other than China's 1101 world imports to 2024"
            )
        if not is_total_row(row):
            continue
        if re.fullmatch(r"\d{6}", raw_period):
            period = f"{raw_period[:4]}-{raw_period[4:]}"
        elif re.fullmatch(r"\d{4}", raw_period):
            period = raw_period
        else:
            raise SourceError(f"unexpected Comtrade period {raw_period!r} in {source_file}")
        weight, weight_estimated = net_kg(row)
        value, basis = _value(row, IMPORT)
        if period in records:
            raise SourceError(f"duplicate flour record {period} in {source_file}")
        records[period] = Record(
            "CHN", WORLD, IMPORT, "wheat_flour", period, weight, weight_estimated, None, False,
            value, basis, source_file,
        )  # fmt: skip
    return list(records.values())


def validate_comtrade_flour(data: bytes) -> None:
    _validate_preview_size(data)
    read_comtrade_flour(data, "response")


def read_comtrade(data: bytes, source_file: str) -> list[Record]:
    """Country-total records (customs C00, all modes, no second partner) for the slice."""
    records: dict[tuple[str, str, str, str, str], Record] = {}
    for row in _comtrade_json(data)["data"]:
        if (
            str(row.get("cmdCode")) not in BY_HS
            or row.get("flowCode") not in FLOW_CODES
            or not is_total_row(row)
            or row.get("reporterCode") not in M49_TO_ISO3
            or (row.get("partnerCode") not in M49_TO_ISO3 and row.get("partnerCode") != WORLD_M49)
        ):
            continue
        raw_period = str(row.get("period", ""))
        check_record_blind(raw_period, row.get("partnerCode"), source_file)
        if re.fullmatch(r"\d{6}", raw_period):
            period = f"{raw_period[:4]}-{raw_period[4:]}"
        elif re.fullmatch(r"\d{4}", raw_period):
            period = raw_period
        else:
            raise SourceError(f"unexpected Comtrade period {raw_period!r} in {source_file}")
        flow = FLOW_CODES[row["flowCode"]]
        # netWgt, else qty in kg, else altQty in kg (China's December 2018 LNG imports and
        # its pipeline-gas exports in 2022-11, 2024-03 and 2024-04 give weight only there)
        weight, weight_estimated = net_kg(row)
        barrels, barrels_estimated = None, False
        if row.get("altQtyUnitCode") == QTY_BARRELS:
            barrels = _positive(row.get("altQty"))
            barrels_estimated = bool(row.get("isAltQtyEstimated"))
        if barrels is None and row.get("qtyUnitCode") == QTY_BARRELS:
            barrels = _positive(row.get("qty"))
            barrels_estimated = bool(row.get("isQtyEstimated"))
        commodity = BY_HS[str(row["cmdCode"])]
        if commodity.unit != "bbl":
            barrels, barrels_estimated = None, False
        value, basis = _value(row, flow)
        partner = WORLD if row["partnerCode"] == WORLD_M49 else M49_TO_ISO3[row["partnerCode"]]
        record = Record(
            reporter=M49_TO_ISO3[row["reporterCode"]],
            partner=partner,
            flow=flow,
            commodity=commodity.name,
            period=period,
            net_kg=weight,
            net_kg_estimated=weight_estimated,
            barrels=barrels,
            barrels_estimated=barrels_estimated,
            value_usd=value,
            value_basis=basis,
            source_file=source_file,
        )
        key = (record.reporter, record.partner, flow, record.commodity, period)
        if key in records:
            raise SourceError(f"duplicate Comtrade total record {key} in {source_file}")
        records[key] = record
    return list(records.values())


def read_comtrade_availability(data: bytes) -> set[tuple[str, str]]:
    """(reporter ISO3, ``YYYY-MM`` or ``YYYY``) for every period a reporter filed."""
    filed = set()
    for row in _comtrade_json(data)["data"]:
        code = row.get("reporterCode")
        period = str(row.get("period", ""))
        if code not in M49_TO_ISO3:
            continue
        if re.fullmatch(r"\d{6}", period):
            filed.add((M49_TO_ISO3[code], f"{period[:4]}-{period[4:]}"))
        elif re.fullmatch(r"\d{4}", period):
            filed.add((M49_TO_ISO3[code], period))
    return filed


def check_partner_codes(data: bytes) -> None:
    try:
        rows = {row["id"]: row for row in json.loads(data)["results"]}
    except (ValueError, KeyError, TypeError) as error:
        raise SourceError(f"unreadable partnerAreas reference: {error}") from error
    for m49, iso3 in M49_TO_ISO3.items():
        found = rows.get(m49, {}).get("PartnerCodeIsoAlpha3")
        if found != iso3:
            raise SourceError(f"Comtrade partner {m49} is {found!r}, expected {iso3}")
    if rows.get(WORLD_M49, {}).get("text") != "World":
        raise SourceError("Comtrade partner 0 is no longer World")


# --- GACC monthly bulletin, table (14) -------------------------------------------


class _Rows(HTMLParser):
    """Table rows as lists of cell texts, and the anchors in each row."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[tuple[list[str], list[tuple[str, str]]]] = []
        self._cells: list[str] | None = None
        self._links: list[tuple[str, str]] = []
        self._cell: list[str] | None = None
        self._href: str | None = None
        self._anchor: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._cells, self._links = [], []
        elif tag in ("td", "th") and self._cells is not None:
            self._cell = []
        elif tag == "a" and self._cells is not None:
            self._href = dict(attrs).get("href")
            self._anchor = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cells is not None and self._cell is not None:
            text = "".join(self._cell).replace("\xa0", " ")
            self._cells.append(re.sub(r"\s+", " ", text).strip())
            self._cell = None
        elif tag == "a" and self._href is not None and self._cells is not None:
            self._links.append((self._href, "".join(self._anchor).strip()))
            self._href = None
        elif tag == "tr" and self._cells is not None:
            self.rows.append((self._cells, self._links))
            self._cells = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        if self._href is not None:
            self._anchor.append(data)


def _html_rows(data: bytes) -> list[tuple[list[str], list[tuple[str, str]]]]:
    parser = _Rows()
    parser.feed(data.decode("utf-8", errors="replace"))
    return parser.rows


def gacc_index_url(year: int, current_year: int) -> str:
    return GACC_INDEX.format(name="monthly" if year == current_year else f"monthly{year}")


def validate_gacc_index(data: bytes) -> None:
    gacc_table_links(data)


def gacc_table_links(data: bytes) -> dict[int, str]:
    """Month number to the URL of table (14) for that month, from a bulletin index page.

    Only the row titled "(14) Major Import Commodities in Quantity and Value" is read.
    Its pages hold China's total imports per commodity, nothing split by origin.
    """
    found = [
        links
        for cells, links in _html_rows(data)
        if cells and cells[0].startswith(GACC_TABLE_NUMBER) and GACC_TABLE_TITLE in cells[0]
    ]
    if len(found) != 1:
        raise SourceError(f"GACC index has {len(found)} rows for table (14), expected 1")
    months: dict[int, str] = {}
    for href, text in found[0]:
        if text not in GACC_MONTHS or not href.startswith("http://english.customs.gov.cn/"):
            raise SourceError(f"unexpected link in GACC table (14) row: {text!r} {href!r}")
        months[GACC_MONTHS[text]] = href
    return months


@dataclass(frozen=True)
class GaccLine:
    period: str
    row: str
    tonnes: float | None
    value_usd: float | None
    source_file: str


def _gacc_number(cell: str) -> float | None:
    text = cell.replace(",", "").strip()
    if text in ("", "-"):
        return None
    if not re.fullmatch(r"-?\d+(\.\d+)?", text):
        raise SourceError(f"unexpected GACC number {cell!r}")
    return float(text)


def read_gacc_table(data: bytes, source_file: str) -> tuple[str, dict[str, GaccLine]]:
    """The month (``YYYY-MM``) and the month's quantity and value per commodity row.

    The page's first row names the table and the month ("...,1.2025"); its unit row says
    "Unit:US$1,000". Each commodity row reads: name, quantity unit, the month's quantity
    and value, the year-to-date quantity and value (not in every January table), and two
    percentage changes; the header row is checked to start with the month. Only the
    month's own columns are kept, and only for the rows the slice uses.
    """
    rows = _html_rows(data)
    text = " ".join(" ".join(cells) for cells, _ in rows[:3])
    match = re.search(GACC_TABLE_TITLE + r",\s*(\d{1,2})\.(\d{4})", text)
    if GACC_TABLE_NUMBER + GACC_TABLE_TITLE not in text:
        raise SourceError(f"{source_file} is not GACC table (14)")
    if match is None:
        raise SourceError(f"{source_file} does not name its month")
    if "Unit:US$1,000" not in text.replace(" ", ""):
        raise SourceError(f"{source_file} does not state values in US$1,000")
    period = f"{int(match.group(2)):04d}-{int(match.group(1)):02d}"
    # The header row names the column groups: the month itself, the year to date (absent
    # in January) and the percentage change, each a quantity and value pair.
    headers = [cells for cells, _ in rows if cells[:2] == ["Commodity", "Quantity Unit"]]
    if len(headers) != 1 or headers[0][2] != str(int(match.group(1))):
        raise SourceError(f"{source_file} does not start its columns with the month")
    width = 2 + 2 * (len(headers[0]) - 2)
    wanted = {c.gacc_row for c in COMMODITIES}
    lines: dict[str, GaccLine] = {}
    for cells, _ in rows:
        if not cells or cells[0] not in wanted:
            continue
        if cells[0] in lines:
            raise SourceError(f"{source_file} lists {cells[0]!r} twice")
        if len(cells) != width or cells[1] != "10000T":
            raise SourceError(f"unexpected GACC row in {source_file}: {cells}")
        quantity, value = _gacc_number(cells[2]), _gacc_number(cells[3])
        lines[cells[0]] = GaccLine(
            period=period,
            row=cells[0],
            tonnes=None if quantity is None else quantity * GACC_QUANTITY_TONNES,
            value_usd=None if value is None else value * GACC_VALUE_USD,
            source_file=source_file,
        )
    missing = wanted - set(lines)
    if missing:
        raise SourceError(f"{source_file} has no row for {sorted(missing)}")
    return period, lines


def validate_gacc_table(data: bytes) -> None:
    read_gacc_table(data, "response")


# --- JODI-Oil -----------------------------------------------------------------------


def jodi_url(year: int) -> str:
    return JODI_PRIMARY.format(year=year)


def validate_jodi(data: bytes) -> None:
    if not data.lstrip(b"\xef\xbb\xbf").startswith(JODI_HEADER.encode()):
        raise SourceError("not a JODI primary CSV")


@dataclass(frozen=True)
class JodiValue:
    country: str
    flow: str
    period: str
    kilotonnes: float | None
    kilobarrels: float | None
    assessment: str
    source_file: str


def _jodi_number(text: str) -> float | None:
    text = text.strip()
    return float(text) if re.fullmatch(r"-?\d+(\.\d+)?", text) else None


def read_jodi(data: bytes, source_file: str) -> list[JodiValue]:
    """Crude oil total imports and exports (TOTIMPSB, TOTEXPSB) of the four countries."""
    found: dict[tuple[str, str, str], dict[str, Any]] = {}
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    for row in reader:
        country = JODI_ISO2.get(row["REF_AREA"])
        flow = JODI_FLOWS.get(row["FLOW_BREAKDOWN"])
        if country is None or flow is None or row["ENERGY_PRODUCT"] != "CRUDEOIL":
            continue
        if row["UNIT_MEASURE"] not in ("KTONS", "KBBL"):
            continue
        key = (country, flow, row["TIME_PERIOD"])
        entry = found.setdefault(key, {"assessment": row.get("ASSESSMENT_CODE", "")})
        entry[row["UNIT_MEASURE"]] = _jodi_number(row["OBS_VALUE"])
    return [
        JodiValue(
            country=country,
            flow=flow,
            period=period,
            kilotonnes=entry.get("KTONS"),
            kilobarrels=entry.get("KBBL"),
            assessment=str(entry["assessment"]),
            source_file=source_file,
        )
        for (country, flow, period), entry in sorted(found.items())
    ]


# --- USDA PSD -----------------------------------------------------------------------


PSD_QUERY_URL = PSD_API + "/query/RunQuery"


def psd_query_body(commodity_code: str) -> dict[str, Any]:
    body = {
        "queryId": 0,
        "commodityGroupCode": None,
        "commodities": [commodity_code],
        "attributes": sorted(PSD_ATTRIBUTES),
        "countries": sorted(PSD_COUNTRIES),
        "marketYears": PSD_YEARS,
        "chkCommoditySummary": False,
        "chkAttribSummary": False,
        "chkCountrySummary": False,
        "commoditySummaryText": "",
        "attribSummaryText": "",
        "countrySummaryText": "",
        "optionColumn": "year",
        "chkTopCountry": False,
        "topCountryCount": "",
        "chkfileFormat": False,
        "chkPrevMonth": False,
        "chkMonthChange": False,
        "chkCodes": False,
        "chkYearChange": False,
        "queryName": "",
        "sortOrder": "Commodity/Attribute/Country",
    }
    check_psd_blind(body)
    return body


def psd_availability_url(commodity_code: str) -> str:
    return f"{PSD_API}/downloadableData/GetAvailabilityByCommodity?commodityCode={commodity_code}"


@dataclass(frozen=True)
class PsdValue:
    country: str
    flow: str
    market_year: int  # the calendar year the local marketing year starts in
    tonnes: float
    source_file: str


ATTRIBUTE_NAMES = {"Imports": IMPORT, "Exports": EXPORT}


def read_psd_query(data: bytes, source_file: str) -> list[PsdValue]:
    """Rows of a RunQuery result; blank commodity and attribute cells repeat the last one."""
    try:
        payload = json.loads(data)
        headers = payload["tableHeaders"]
        rows = payload["queryResult"]
    except (ValueError, KeyError, TypeError) as error:
        raise SourceError(f"unreadable PSD query result {source_file}: {error}") from error
    year_columns = [h for h in headers if re.fullmatch(r"\d{4}/\d{4}", h)]
    attribute = None
    values = []
    for row in rows:
        attribute = (row.get("attribute") or attribute or "").strip()
        if attribute not in ATTRIBUTE_NAMES:
            raise BlindnessError(f"{source_file} holds PSD attribute {attribute!r}")
        country = PSD_NAMES.get((row.get("country") or "").strip())
        if country is None:
            raise SourceError(f"unexpected PSD country {row.get('country')!r} in {source_file}")
        unit = (row.get("unit Description") or "").strip()
        if unit != "(1000 MT)":
            raise SourceError(f"unexpected PSD unit {unit!r} in {source_file}")
        for column in year_columns:
            number = row.get(column)
            if number is None:
                continue
            values.append(
                PsdValue(
                    country=country,
                    flow=ATTRIBUTE_NAMES[attribute],
                    market_year=int(column[:4]),
                    tonnes=float(number) * PSD_TONNES,
                    source_file=source_file,
                )
            )
    return values


def validate_psd_query(data: bytes) -> None:
    read_psd_query(data, "response")


def read_psd_availability(data: bytes) -> dict[str, list[tuple[int, int, int]]]:
    """Per country, (first year, last year, first month) of its local marketing year."""
    try:
        rows = json.loads(data)
    except ValueError as error:
        raise SourceError(f"unreadable PSD availability: {error}") from error
    if not isinstance(rows, list):
        raise SourceError("PSD availability is not a list")
    found: dict[str, list[tuple[int, int, int]]] = {}
    for row in rows:
        country = PSD_NAMES.get(str(row.get("country", "")).strip())
        if country is None:
            continue
        found.setdefault(country, []).append(
            (int(row["minYear"]), int(row["maxYear"]), int(row["beginMonth"]))
        )
    if set(found) != set(PSD_NAMES.values()):
        raise SourceError(f"PSD availability lacks {set(PSD_NAMES.values()) - set(found)}")
    return found


def validate_psd_availability(data: bytes) -> None:
    read_psd_availability(data)


def psd_begin_month(spans: list[tuple[int, int, int]], market_year: int) -> int:
    months = [month for first, last, month in spans if first <= market_year <= last]
    if len(months) != 1:
        raise SourceError(f"no single marketing-year start for {market_year}: {spans}")
    return months[0]


# --- Conversion factors -------------------------------------------------------------


def read_cer_factor(data: bytes) -> float:
    """Tonnes of LNG per cubic metre of natural gas, as the CER page states it."""
    text = re.sub(r"<[^>]+>", "|", data.decode("utf-8", errors="replace"))
    text = re.sub(r"(&nbsp;|\s)+", " ", text)
    text = re.sub(r"\s*\|[\s|]*", "|", text)
    match = re.search(
        r"\|1\.0\|Cubic metres \(m³\) natural gas\|(\d+\.\d+) x 10\|-(\d+)\|Tonnes \(t\) LNG\|",
        text,
    )
    if match is None:
        raise SourceError("CER page no longer states tonnes of LNG per cubic metre of gas")
    factor = float(match.group(1)) * 10 ** -int(match.group(2))
    if abs(factor - TONNES_LNG_PER_M3_GAS) > 1e-12:
        raise SourceError(f"CER factor is now {factor}, the code says {TONNES_LNG_PER_M3_GAS}")
    return factor


def read_cer_cubic_foot(data: bytes) -> float:
    """Cubic metres per cubic foot of natural gas, as the CER page states it."""
    text = re.sub(r"<[^>]+>", "|", data.decode("utf-8", errors="replace"))
    text = re.sub(r"(&nbsp;|\s)+", " ", text)
    text = re.sub(r"\s*\|[\s|]*", "|", text)
    match = re.search(
        r"\|1\.0\|Cubic feet \(cf\) natural gas\|\(@ 14\.73 psia and 60° F\)\|(\d+\.\d+)\|"
        r"Cubic metres \(m³\)\|\(@ 101\.325 kPaa and 15° C\)\|",
        text,
    )
    if match is None:
        raise SourceError("CER page no longer states cubic metres per cubic foot of gas")
    factor = float(match.group(1))
    if factor != M3_PER_CUBIC_FOOT:
        raise SourceError(
            f"CER cubic-foot factor is now {factor}, the code says {M3_PER_CUBIC_FOOT}"
        )
    return factor


def validate_cer(data: bytes) -> None:
    read_cer_factor(data)
    read_cer_cubic_foot(data)


# --- EIA natural gas totals -----------------------------------------------------------


def eia_ng_url(series: str) -> str:
    return EIA_NG.format(series=series)


def read_eia_ng(data: bytes, series: str) -> dict[str, float | None]:
    """Monthly million cubic feet by ``YYYY-MM``; a blank cell is None (not published)."""
    title = EIA_NG_SERIES[series][2]
    text = data.decode("utf-8", errors="replace")
    if title not in re.sub(r"\s+", " ", text) or "Million Cubic Feet" not in text:
        raise SourceError(f"EIA page for {series} is not {title!r} in million cubic feet")
    values: dict[str, float | None] = {}
    for cells, _ in _html_rows(data):
        if len(cells) == 13 and re.fullmatch(r"\d{4}", cells[0]):
            for month, cell in enumerate(cells[1:], start=1):
                number = cell.replace(",", "")
                values[f"{cells[0]}-{month:02d}"] = (
                    float(number) if re.fullmatch(r"\d+(\.\d+)?", number) else None
                )
    if not values:
        raise SourceError(f"no monthly rows in EIA page {series}")
    return values


# --- OPEC Annual Statistical Bulletin ------------------------------------------------

OPEC_ASB_URL = "https://www.opec.org/assets/assetdb/asb-{edition}.pdf"
OPEC_ASB_PAGE = "https://asb.opec.org/"
# An edition covers the five years to the year before it is published (the 2025 edition:
# 2020-2024). The 2026 edition would hold 2025 crude-oil exports by destination (Table
# 5.1), a by-origin value for the holdout window, so no later edition is ever requested.
LAST_OPEC_EDITION = 2025
OPEC_ASB_EDITIONS = (2015, 2020, 2025)
# The files the figures below were transcribed from (downloaded November 7, 2026). The
# build refuses a snapshot whose PDF differs: the transcription would no longer be checked.
OPEC_ASB_SHA256 = {
    2015: "d3face6af40120d2db51e69d12005798d619d2215a5da2b636c9d6553f1c4a9c",
    2020: "5ebd30af487564d53a20468c62c1a55c81638a50b97d2a1d522e6ac7ecb11893",
    2025: "6cd5cbb4789a0ae5c7e1b623b93852ebefadc436be9251ab1f32efcab6efd104",
}
KB_PER_DAY = "1,000 b/d"
MILLION_SCM = "million standard cu m"
NATURAL_GAS = "natural_gas"  # OPEC's gas tables: pipeline gas and LNG together


def opec_asb_name(edition: int) -> str:
    return f"opec/asb-{edition}.pdf"


def opec_asb_url(edition: int) -> str:
    check_opec_blind(edition)
    return OPEC_ASB_URL.format(edition=edition)


def check_opec_blind(edition: int) -> None:
    if edition > LAST_OPEC_EDITION:
        raise BlindnessError(
            f"OPEC Annual Statistical Bulletin {edition} covers {edition - 1}, including crude "
            "exports by destination (holdout plan TM6)"
        )


@dataclass(frozen=True)
class OpecFigure:
    country: str
    flow: str
    product: str  # "crude_oil" or NATURAL_GAS
    year: int
    amount: float
    unit: str
    edition: int
    table: str
    page: int  # the bulletin's printed page number

    @property
    def source_file(self) -> str:
        return opec_asb_name(self.edition)

    @property
    def citation(self) -> str:
        return (
            f"OPEC Annual Statistical Bulletin {self.edition}, Table {self.table}, p. {self.page}"
        )


def _asb(
    country: str, flow: str, product: str, edition: int, table: str, page: int,
    by_year: dict[int, float],
) -> list[OpecFigure]:  # fmt: skip
    unit = KB_PER_DAY if product == "crude_oil" else MILLION_SCM
    return [
        OpecFigure(country, flow, product, year, amount, unit, edition, table, page)
        for year, amount in by_year.items()
    ]


# Transcribed by hand from the tables, rows "Russia" and "IR Iran" (November 7, 2026),
# only for the years the tables lack, or hold a dollar value but no volume for (Iran's
# crude exports 2019-2021, Russia's pipeline gas 2012). Crude: Table "World crude oil exports by country"
# (imports: "World imports of crude oil by country"), 1,000 b/d. Gas: "World natural gas
# exports by country" and "... imports by country", million standard cubic metres; the
# bulletin does not state the reference conditions. Iran has no row in the 2025 crude-
# imports table (it is inside "Others"), so no figure is given for it.
# Added November 12, 2026 for the owner's decision B1 (``resolve.PREFER_OPEC``), from the
# same files: Russia's natural-gas exports and imports 2010-2011 and 2013-2015, Iran's
# natural-gas imports 2010-2011 and 2013-2023 (its 2018 exports were already here).
OPEC_ASB: tuple[OpecFigure, ...] = tuple(
    [
        *_asb("RUS", EXPORT, "crude_oil", 2025, "5.2", 48,
              {2022: 4_780, 2023: 4_586, 2024: 4_524}),
        *_asb("RUS", IMPORT, "crude_oil", 2025, "5.6", 54, {2022: 0, 2023: 0, 2024: 0}),
        *_asb("IRN", EXPORT, "crude_oil", 2020, "5.2", 48, {2019: 651.1}),
        *_asb("IRN", EXPORT, "crude_oil", 2025, "5.2", 48,
              {2020: 404, 2021: 763, 2024: 1_566}),
        *_asb("RUS", EXPORT, NATURAL_GAS, 2015, "8.4", 100, {2012: 207_000}),
        *_asb("RUS", EXPORT, NATURAL_GAS, 2020, "9.4", 80,
              {2016: 208_040, 2017: 229_420, 2018: 248_570, 2019: 260_883}),
        *_asb("RUS", EXPORT, NATURAL_GAS, 2025, "9.3", 78,
              {2020: 236_880, 2021: 244_310, 2022: 168_660, 2023: 137_130, 2024: 158_970}),
        *_asb("RUS", IMPORT, NATURAL_GAS, 2020, "9.5", 81,
              {2016: 15_910, 2017: 18_150, 2018: 15_100, 2019: 14_659}),
        *_asb("RUS", IMPORT, NATURAL_GAS, 2025, "9.4", 79,
              {2020: 8_590, 2021: 13_110, 2022: 8_350, 2023: 9_200, 2024: 11_000}),
        *_asb("IRN", EXPORT, NATURAL_GAS, 2015, "8.4", 100,
              {2010: 8_429, 2011: 9_114, 2012: 9_152, 2013: 9_307, 2014: 8_360}),
        *_asb("IRN", EXPORT, NATURAL_GAS, 2020, "9.4", 80,
              {2015: 8_541, 2016: 8_567, 2017: 12_927, 2018: 12_327, 2019: 8_800}),
        *_asb("IRN", EXPORT, NATURAL_GAS, 2025, "9.3", 78,
              {2020: 11_520, 2021: 18_425, 2022: 18_794, 2023: 12_927, 2024: 8_967}),
        *_asb("RUS", IMPORT, NATURAL_GAS, 2015, "8.5", 101, {2012: 33_770}),
        *_asb("IRN", IMPORT, NATURAL_GAS, 2015, "8.5", 101, {2012: 6_720}),
        *_asb("IRN", IMPORT, NATURAL_GAS, 2025, "9.4", 79, {2024: 0}),
        # B1, November 12, 2026
        *_asb("RUS", EXPORT, NATURAL_GAS, 2015, "8.4", 100,
              {2010: 228_650, 2011: 227_100, 2013: 222_800, 2014: 195_175}),
        *_asb("RUS", EXPORT, NATURAL_GAS, 2020, "9.4", 80, {2015: 197_740}),
        *_asb("RUS", IMPORT, NATURAL_GAS, 2015, "8.5", 101,
              {2010: 34_389, 2011: 33_110, 2013: 28_010, 2014: 29_130.4}),
        *_asb("RUS", IMPORT, NATURAL_GAS, 2020, "9.5", 81, {2015: 18_000}),
        *_asb("IRN", IMPORT, NATURAL_GAS, 2015, "8.5", 101,
              {2010: 7_243, 2011: 11_659, 2013: 5_329, 2014: 4_422}),
        *_asb("IRN", IMPORT, NATURAL_GAS, 2020, "9.5", 81,
              {2015: 9_015, 2016: 9_246, 2017: 4_731, 2018: 6_000, 2019: 1_000}),
        *_asb("IRN", IMPORT, NATURAL_GAS, 2025, "9.4", 79,
              {2020: 20, 2021: 0, 2022: 0, 2023: 0}),
    ]
)  # fmt: skip


def check_opec_pdf(edition: int, sha256: str) -> None:
    """The saved edition must be the file the figures were transcribed from."""
    if OPEC_ASB_SHA256.get(edition) != sha256:
        raise SourceError(
            f"OPEC Annual Statistical Bulletin {edition}: sha256 {sha256} is not the file "
            "OPEC_ASB was transcribed from"
        )


# --- UN Comtrade partner mirrors -----------------------------------------------------

MIRROR_HS = ("2709", "271111", "271121")
# (partner, years): Russia's LNG for the years it filed nothing (2022-2024), and 2019-2021
# to compare the mirror with Russia's own records; Iran's every year, the LNG subtracted
# from its gas totals (``resolve.LNG_FROM_MIRROR``). Russia's 2013 and 2014 (added November
# 12, 2026, owner decision B1): its LNG import rows hold months with a value of about $60
# and no weight, so the LNG subtracted from the bulletin's gas imports is its partners'.
MIRROR_YEARS = {"RUS": (2013, 2014, *range(2019, 2025)), "IRN": tuple(range(2010, 2025))}
# Comtrade reporters that are groups of countries, whose records repeat their members'
# (0 World, 97 European Union). None appears in the November 7, 2026 mirrors, whose
# reporters are single economies (490 "Other Asia, nes" is Taiwan); a mirror holding one
# is refused rather than double counted. Re-exports through a hub that files the trade
# under the origin country cannot be told apart and stay in the sum.
GROUP_REPORTERS = {0: "World", 97: "European Union"}


def comtrade_mirror_name(partner: str, year: int) -> str:
    return f"comtrade/mirror_{partner}_{year}.json"


def comtrade_mirror_url(partner: str, year: int) -> str:
    """Every reporter's annual records with ``partner``, energy codes, both flows."""
    if f"{year:04d}-01" >= BLIND_FROM:
        raise BlindnessError(f"a partner mirror for {year} is split by partner (TM6)")
    query = urllib.parse.urlencode(
        {
            "period": str(year),
            "partnerCode": str(ISO3_TO_M49[partner]),
            "cmdCode": ",".join(MIRROR_HS),
            "flowCode": "M,X",
            "includeDesc": "true",
        },
        safe=",",
    )
    url = f"{COMTRADE}/public/v1/preview/C/A/HS?{query}"
    check_comtrade_blind(url)
    return url


@dataclass(frozen=True)
class MirrorSum:
    """What every other reporter recorded with ``country`` in one year, summed.

    ``flow`` is ``country``'s side: partners' imports from it are its exports. The value
    is None when the records' valuation bases differ.
    """

    country: str
    flow: str
    commodity: str
    year: int
    tonnes: float
    value_usd: float | None
    basis: str
    reporters: int
    without_weight: int  # records with a value but no weight (their tonnes are absent)
    source_file: str


@dataclass
class _MirrorTally:
    tonnes: float = 0.0
    value: float = 0.0
    bases: set[str] = field(default_factory=set)
    reporters: int = 0
    without_weight: int = 0


def read_comtrade_mirror(data: bytes, source_file: str, partner: str, year: int) -> list[MirrorSum]:
    """Sum the partners' records (customs C00, all modes, no second partner).

    One sum per energy code and flow, a zero when no partner recorded any trade.
    """
    m49 = ISO3_TO_M49[partner]
    tallies: dict[tuple[str, str], _MirrorTally] = {}
    seen: set[tuple[object, str, str]] = set()
    for row in _comtrade_json(data)["data"]:
        if row.get("partnerCode") != m49 or str(row.get("period")) != str(year):
            raise SourceError(f"{source_file} holds a record that is not {partner} {year}")
        if (
            str(row.get("cmdCode")) not in MIRROR_HS
            or row.get("flowCode") not in FLOW_CODES
            or not is_total_row(row)
            or row.get("reporterCode") == m49
        ):
            continue
        if row.get("reporterCode") in GROUP_REPORTERS:
            raise SourceError(
                f"{source_file} has a record from the group reporter "
                f"{GROUP_REPORTERS[row['reporterCode']]}, which would double count its members"
            )
        key = (row.get("reporterCode"), str(row["cmdCode"]), str(row["flowCode"]))
        if key in seen:
            raise SourceError(f"duplicate mirror record {key} in {source_file}")
        seen.add(key)
        # partners' imports from the country are its exports, and the reverse
        flow = EXPORT if row["flowCode"] == "M" else IMPORT
        weight, _ = net_kg(row)
        # the reporter's own valuation: an importer's CIF, an exporter's FOB (partners
        # almost never give FOB for their LNG imports from Russia: 0-2 of 18-24 records)
        value, basis = _value(row, FLOW_CODES[row["flowCode"]])
        tally = tallies.setdefault((BY_HS[str(row["cmdCode"])].name, flow), _MirrorTally())
        tally.tonnes += (weight or 0.0) / 1000
        if value is not None:
            tally.value += value
            tally.bases.add(basis)
        tally.reporters += 1
        tally.without_weight += int(weight is None and value is not None)
    result = []
    for hs in MIRROR_HS:
        commodity = BY_HS[hs].name
        for flow in (IMPORT, EXPORT):
            tally = tallies.get((commodity, flow), _MirrorTally())
            single = len(tally.bases) <= 1
            result.append(
                MirrorSum(
                    partner, flow, commodity, year, tally.tonnes,
                    tally.value if single else None,
                    next(iter(tally.bases)) if single and tally.bases else "",
                    tally.reporters, tally.without_weight, source_file,
                )
            )  # fmt: skip
    return result
