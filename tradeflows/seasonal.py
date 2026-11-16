"""Seasonal profiles for Iran's annual trade totals (ADR 0043 Decision 5).

Iran files no monthly trade data with Comtrade, so the four-commodity tables spread its
annual totals evenly over the months (method ``annual_spread``). ADR 0043 Decision 5, as
accepted, spreads them instead by "the cell's mean share by calendar month, computed from
partners' reported monthly imports from that country (Comtrade, 2015-2021)". For Iran's
imports the partners' records are their exports to Iran.

**Download.** One Comtrade public preview request per month, January 2015 - December
2021 (84 requests; the keyless preview takes one period per request): every reporter's
records with partner Iran (M49 364), HS 1001 (wheat), 1201 (soybeans) and 2709 (crude
oil), both flows. Every file is saved with its sidecar (``tradeflows.snapshot``), and the
folder gets a ``manifest.json``. All periods are before 2025 (holdout plan TM6).

**Profile.** Per series and Iran-side flow: each year's monthly partner tonnes over the
year's partner tonnes; the mean of those shares by calendar month over the years whose
partner total is positive; renormalized to sum to one. Records are country totals (customs
C00, all transport modes, no second partner); Iran's own records and group reporters are
refused. A record with a value but no weight adds no tonnes and is counted.

```bash
uv run python -m tradeflows.seasonal --download
```
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from corpus import data_root
from tradeflows.commodities import month_range
from tradeflows.commodities.download import patient
from tradeflows.commodities.sources import GROUP_REPORTERS
from tradeflows.snapshot import fetch_bytes, read_verified, snapshot
from tradeflows.sources import (
    COMTRADE,
    _comtrade_json,
    is_total_row,
    net_kg,
    validate_comtrade_preview,
)

COUNTRY = "IRN"
M49 = 364
YEARS = tuple(range(2015, 2022))  # 2015-2021, before May 2022 (TM1) and 2025 (TM6)
HS = {"1001": "wheat", "1201": "soybeans", "2709": "crude_oil"}
PAGE = "https://comtradeplus.un.org/"
PAUSE_SECONDS = 1.5
FOLDER = Path("raw") / "tradeflows" / "seasonal_profile"


class SeasonalError(ValueError):
    pass


def file_name(month: str) -> str:
    return f"comtrade_partners_{COUNTRY}_{month.replace('-', '')}.json"


def url(month: str) -> str:
    if month[:4] not in {str(y) for y in YEARS}:
        raise SeasonalError(f"{month} is outside the profile years {YEARS[0]}-{YEARS[-1]}")
    query = urllib.parse.urlencode(
        {
            "period": month.replace("-", ""),
            "partnerCode": str(M49),
            "cmdCode": ",".join(HS),
            "flowCode": "M,X",
            "includeDesc": "true",
        },
        safe=",",
    )
    return f"{COMTRADE}/public/v1/preview/C/M/HS?{query}"


def months() -> list[str]:
    return month_range(f"{YEARS[0]}-01", f"{YEARS[-1]}-12")


def download(
    folder: Path,
    fetch: Callable[[str], bytes] = fetch_bytes,
    pause: float = PAUSE_SECONDS,
) -> dict[str, dict[str, Any]]:
    """Save every month's records with partner Iran; returns and writes the manifest."""
    manifest: dict[str, dict[str, Any]] = {}
    patiently = patient(fetch)
    for month in months():
        record, fetched = snapshot(
            url(month), folder / file_name(month), PAGE, fetch=patiently,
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


@dataclass
class _Month:
    tonnes: float = 0.0
    records: int = 0
    without_weight: int = 0


def read_month(data: bytes, source_file: str, month: str) -> dict[tuple[str, str], _Month]:
    """Partner tonnes by (series, Iran-side flow) for one month."""
    out: dict[tuple[str, str], _Month] = {}
    seen: set[tuple[Any, str, str]] = set()
    for row in _comtrade_json(data)["data"]:
        if row.get("partnerCode") != M49 or str(row.get("period")) != month.replace("-", ""):
            raise SeasonalError(f"{source_file} holds a record that is not Iran in {month}")
        if str(row.get("cmdCode")) not in HS or row.get("flowCode") not in ("M", "X"):
            continue
        if not is_total_row(row):
            continue
        if row.get("reporterCode") == M49:
            raise SeasonalError(f"{source_file} has a record reported by Iran itself")
        if row.get("reporterCode") in GROUP_REPORTERS:
            raise SeasonalError(f"{source_file} has a group reporter, which double counts")
        key = (row.get("reporterCode"), str(row["cmdCode"]), str(row["flowCode"]))
        if key in seen:
            raise SeasonalError(f"duplicate record {key} in {source_file}")
        seen.add(key)
        # partners' imports from Iran are Iran's exports, and the reverse
        flow = "export" if row["flowCode"] == "M" else "import"
        tally = out.setdefault((HS[str(row["cmdCode"])], flow), _Month())
        kg, _ = net_kg(row)
        tally.records += 1
        if kg is None:
            tally.without_weight += 1
        else:
            tally.tonnes += kg / 1000
    return out


@dataclass
class Profile:
    series: str
    flow: str
    shares: dict[int, float]  # calendar month (1-12) -> share, summing to 1
    years: list[int]  # years with a positive partner total
    records: int
    without_weight: int
    yearly_tonnes: dict[int, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "series": self.series,
            "flow": self.flow,
            "shares": {f"{m:02d}": round(s, 6) for m, s in sorted(self.shares.items())},
            "years": self.years,
            "records": self.records,
            "records_without_weight": self.without_weight,
            "partner_tonnes_by_year": {str(y): round(t, 3) for y, t in self.yearly_tonnes.items()},
        }


def profiles(
    monthly: Mapping[str, dict[tuple[str, str], _Month]],
) -> dict[tuple[str, str], Profile]:
    """The mean calendar-month share per (series, flow) over years with trade."""
    expected = set(months())
    if set(monthly) != expected:
        missing = sorted(expected - set(monthly))
        raise SeasonalError(f"profile months missing: {missing[:3]}{'...' if missing else ''}")
    result: dict[tuple[str, str], Profile] = {}
    for series in HS.values():
        for flow in ("import", "export"):
            yearly: dict[int, float] = {}
            shares_by_year: list[list[float]] = []
            records = without = 0
            for year in YEARS:
                tonnes = []
                for m in range(1, 13):
                    tally = monthly[f"{year}-{m:02d}"].get((series, flow), _Month())
                    tonnes.append(tally.tonnes)
                    records += tally.records
                    without += tally.without_weight
                total = sum(tonnes)
                yearly[year] = total
                if total > 0:
                    shares_by_year.append([t / total for t in tonnes])
            if not shares_by_year:
                continue
            mean = [sum(col) / len(shares_by_year) for col in zip(*shares_by_year)]
            norm = sum(mean)
            result[(series, flow)] = Profile(
                series, flow, {m + 1: s / norm for m, s in enumerate(mean)},
                [y for y in YEARS if yearly[y] > 0], records, without, yearly,
            )  # fmt: skip
    return result


def load_folder(
    folder: Path, record: Callable[[Path, str], tuple[str, bytes]] | None = None
) -> dict[tuple[str, str], Profile]:
    """Read every month file (checked against its sidecar) and compute the profiles.
    ``record`` lets the world-inputs builder hash each file into its manifest."""

    def plain(path: Path, role: str) -> tuple[str, bytes]:
        found, data = read_verified(path)
        return found.source_url, data

    read = record or plain
    monthly = {}
    for month in months():
        path = folder / file_name(month)
        _, data = read(path, "seasonal profile: partners' records with Iran")
        monthly[month] = read_month(data, path.name, month)
    return profiles(monthly)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else "")
    parser.add_argument("--download", action="store_true", help="save the month files")
    parser.add_argument(
        "--folder", type=Path, help="default: <data>/raw/tradeflows/seasonal_profile/<today>"
    )
    args = parser.parse_args()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    folder = args.folder or data_root() / FOLDER / today
    if args.download:
        download(folder)
    for (series, flow), p in sorted(load_folder(folder).items()):
        shares = " ".join(f"{s:.3f}" for _, s in sorted(p.shares.items()))
        print(f"{series:10s} {flow:6s} years {p.years} records {p.records}: {shares}")


if __name__ == "__main__":
    main()
