"""Pipeline-gas CIF/FOB partner-years for the transport half-spread (ADR 0042 Decision 2).

ADR 0042 Decision 2 sets ``tau_k`` to half the median CIF/FOB margin over 2015-2021:
China's CIF import unit value from "a partner" divided by that partner's FOB export unit
value to China, in partner-years where both report to Comtrade. The four-commodity
by-origin table holds only the four simulated countries, and none of them gives a
pipeline-gas pair (Russia's Power of Siberia exports began in December 2019 and Russia
files no 271121 export record with partner China). The ADR's wording is any partner,
so this module adds China's other pipeline suppliers: Kazakhstan, Uzbekistan,
Turkmenistan and Myanmar, with Russia kept in the query.

**Download.** Comtrade public preview, annual data (the keyless preview takes one period
per request), HS 271121 (natural gas in gaseous state), 2015-2021: per year one request
for China's imports from the five partners and one for the partners' exports to China,
14 requests. Every file is saved with its sidecar (``tradeflows.snapshot``), and the
folder gets a ``manifest.json``. All periods are before 2025 (holdout plan TM6).

**Partner-year.** Both country-total records (customs C00, all transport modes, no second
partner) exist; China's has a CIF value and the partner's a FOB value; and each has a
net weight that Comtrade did not flag as estimated. Comtrade imputes a missing weight
from the value at one standard unit value, so an estimated weight gives the standard
unit value, not the trade's own, and its ratio measures nothing. Every candidate that
fails is kept with its reason.

```bash
uv run python -m tradeflows.pipeline_spread --download
```
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from corpus import data_root
from tradeflows.commodities.download import patient
from tradeflows.snapshot import fetch_bytes, read_verified, snapshot
from tradeflows.sources import (
    CIF,
    COMTRADE,
    EXPORT,
    FOB,
    IMPORT,
    _comtrade_json,
    _value,
    is_total_row,
    net_kg,
    validate_comtrade_preview,
)

CHINA = 156
PARTNERS = {398: "KAZ", 860: "UZB", 795: "TKM", 104: "MMR", 643: "RUS"}
HS = "271121"
YEARS = tuple(range(2015, 2022))  # ADR 0042 Decision 2; before 2025 (TM6)
SIDES = {IMPORT: "M", EXPORT: "X"}  # China's imports; the partners' exports
PAGE = "https://comtradeplus.un.org/"
PAUSE_SECONDS = 1.5
FOLDER = Path("raw") / "tradeflows" / "pipeline_spread"


class PipelineSpreadError(ValueError):
    pass


def file_name(year: int, side: str) -> str:
    who = "CHN_imports" if side == IMPORT else "partners_exports_to_CHN"
    return f"comtrade_{HS}_{who}_{year}.json"


def url(year: int, side: str) -> str:
    if year not in YEARS:
        raise PipelineSpreadError(f"{year} is outside {YEARS[0]}-{YEARS[-1]}")
    partners = ",".join(str(code) for code in PARTNERS)
    reporter, partner = (str(CHINA), partners) if side == IMPORT else (partners, str(CHINA))
    query = urllib.parse.urlencode(
        {
            "period": str(year),
            "reporterCode": reporter,
            "partnerCode": partner,
            "cmdCode": HS,
            "flowCode": SIDES[side],
            "includeDesc": "true",
        },
        safe=",",
    )
    return f"{COMTRADE}/public/v1/preview/C/A/HS?{query}"


def download(
    folder: Path,
    fetch: Callable[[str], bytes] = fetch_bytes,
    pause: float = PAUSE_SECONDS,
) -> dict[str, dict[str, Any]]:
    """Save every year's records on both sides; returns and writes the manifest."""
    manifest: dict[str, dict[str, Any]] = {}
    patiently = patient(fetch)
    for year in YEARS:
        for side in SIDES:
            record, fetched = snapshot(
                url(year, side), folder / file_name(year, side), PAGE, fetch=patiently,
                validate=validate_comtrade_preview,
            )  # fmt: skip
            manifest[record.file] = {"sha256": record.sha256, "source_url": record.source_url}
            if fetched:
                print(f"  {record.file}", flush=True)
                time.sleep(pause)
    written = {
        "description": __doc__.split("\n\n")[0] if __doc__ else "",
        "files": manifest,
    }
    (folder / "manifest.json").write_text(json.dumps(written, indent=2) + "\n", encoding="utf-8")
    return manifest


@dataclass(frozen=True)
class Record:
    """One country-total record: US dollars, its basis, kg and whether kg is estimated."""

    value: float | None
    basis: str
    kg: float | None
    kg_estimated: bool


def read_year(data: bytes, source_file: str, year: int, side: str) -> dict[str, Record]:
    """The partner's ISO code -> the record on this side, for one year."""
    out: dict[str, Record] = {}
    for row in _comtrade_json(data)["data"]:
        reporter, partner = row.get("reporterCode"), row.get("partnerCode")
        china, other = (reporter, partner) if side == IMPORT else (partner, reporter)
        if (
            china != CHINA
            or other not in PARTNERS
            or str(row.get("period")) != str(year)
            or str(row.get("cmdCode")) != HS
            or row.get("flowCode") != SIDES[side]
        ):
            raise PipelineSpreadError(f"{source_file} holds a record outside its query")
        if not is_total_row(row):
            continue
        iso = PARTNERS[other]
        if iso in out:
            raise PipelineSpreadError(f"duplicate {iso} record in {source_file}")
        value, basis = _value(row, side)
        kg, estimated = net_kg(row)
        out[iso] = Record(value, basis, kg, estimated)
    return out


@dataclass
class Result:
    """Qualifying partner-years (with the CIF/FOB ratio) and the refused candidates."""

    partner_years: list[dict[str, Any]]
    excluded: list[dict[str, Any]]


def _refusal(china: Record | None, partner: Record | None) -> str:
    if china is None and partner is None:
        return "neither side has a record"
    if china is None:
        return "China has no import record"
    if partner is None:
        return "the partner has no export record to China"
    for who, record, basis in (("China", china, CIF), ("the partner", partner, FOB)):
        if record.value is None or record.basis != basis:
            return f"{who}'s record has no {basis} value"
        if record.kg is None:
            return f"{who}'s record has no net weight"
    estimated = [w for w, r in (("China", china), ("the partner", partner)) if r.kg_estimated]
    if estimated:
        return f"Comtrade estimated the net weight of {' and '.join(estimated)}"
    return ""


def partner_years(
    imports: dict[int, dict[str, Record]], exports: dict[int, dict[str, Record]]
) -> Result:
    result = Result([], [])
    for year in YEARS:
        for iso in PARTNERS.values():
            china, partner = imports[year].get(iso), exports[year].get(iso)
            reason = _refusal(china, partner)
            if reason:
                if china is not None or partner is not None:
                    result.excluded.append({"partner": iso, "year": year, "reason": reason})
                continue
            assert china is not None and partner is not None
            assert china.value and china.kg and partner.value and partner.kg
            cif, fob = china.value / china.kg * 1000, partner.value / partner.kg * 1000
            result.partner_years.append(
                {"partner": iso, "year": year, "ratio": round(cif / fob, 6),
                 "cif_usd_per_t": round(cif, 3), "fob_usd_per_t": round(fob, 3)}
            )  # fmt: skip
    return result


def load_folder(
    folder: Path, record: Callable[[Path, str], tuple[str, bytes]] | None = None
) -> Result:
    """Read every year file (checked against its sidecar) and pair the records.
    ``record`` lets the world-inputs builder hash each file into its manifest."""

    def plain(path: Path, role: str) -> tuple[str, bytes]:
        found, data = read_verified(path)
        return found.source_url, data

    read = record or plain
    sides: dict[str, dict[int, dict[str, Record]]] = {IMPORT: {}, EXPORT: {}}
    for year in YEARS:
        for side in SIDES:
            path = folder / file_name(year, side)
            _, data = read(path, "pipeline-gas transport spread: Comtrade annual records")
            sides[side][year] = read_year(data, path.name, year, side)
    return partner_years(sides[IMPORT], sides[EXPORT])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else "")
    parser.add_argument("--download", action="store_true", help="save the year files")
    parser.add_argument(
        "--folder", type=Path, help="default: <data>/raw/tradeflows/pipeline_spread/<today>"
    )
    args = parser.parse_args()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    folder = args.folder or data_root() / FOLDER / today
    if args.download:
        download(folder)
    result = load_folder(folder)
    for p in result.partner_years:
        print(f"used     {p['partner']} {p['year']}: CIF/FOB {p['ratio']:.4f}")
    for e in result.excluded:
        print(f"excluded {e['partner']} {e['year']}: {e['reason']}")


if __name__ == "__main__":
    main()
