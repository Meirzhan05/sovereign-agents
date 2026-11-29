"""Build stage 3's ``reference.csv`` and ``scoring_rules.json`` (plan 7.3 TM2, TM6).

    uv run python -m holdout_scoring.build_reference --gacc DIR --comtrade DIR \\
        --freeze docs/research/known-events-freeze-2026-11-16.json --out DIR

Real flows into China, in reference units (plan 1.0: crude kb/d, gas bcm, soybeans
and wheat kt):

- **Test months (2025-01 to 2026-08)** from China's customs interactive tables
  (stats.customs.gov.cn), downloaded by the owner on November 17, 2026: every
  partner's monthly quantity per 8-digit code, summed to the five series. The
  customs total is the sum over all partners.
- **Earlier months (2023-10 to 2024-12)**, for the baselines and seasonal terms, from
  the real-data world four-commodity table (UN Comtrade, China as reporter). This is the
  series break TM2 check 4 measures.

Both sources are converted from tonnes with the same factors (``tradeflows.units``),
so the break is one of source, not of conversion. Rows: RU, US and IR for every
series; ``TOTAL`` for crude (``OTHER`` is derived by the scorer, ADR 0039's
fallback); ``W`` for the other four, the total minus the three. A partner with no row
in a month is zero (the customs tables list only partners with trade); a listed
quantity of "-" is missing.

``scoring_rules.json``: ADR 0039's case is **fallback** by rule, since no
tanker-tracking series was obtained (UANI's data were never requested); the
excluded link-months are the November 16 freeze's; a test month with a missing source value
("-" in the customs table) is unavailable for its series; no January or February
is combined (TM2 check 3).
"""

from __future__ import annotations

import argparse
import calendar
import csv
import json
from collections import defaultdict
from pathlib import Path

from tradeflows.units import BARRELS_PER_TONNE, tonnes_gas_to_bcm

CODES = {
    "27090000": "crude",
    "27111100": "gas_lng",
    "27112100": "gas_pipe",
    "12011000": "soy", "12019011": "soy", "12019019": "soy", "12019020": "soy",
    "12019030": "soy",
    "10011100": "wheat", "10011900": "wheat", "10019100": "wheat", "10019900": "wheat",
}
GACC_PARTNERS = {"Russia": "RU", "United States": "US", "Iran": "IR"}
COMTRADE = {"crude_oil": "crude", "lng": "gas_lng", "pipeline_gas": "gas_pipe",
            "soybeans": "soy", "wheat": "wheat"}
COMTRADE_PARTNERS = {"RUS": "RU", "USA": "US", "IRN": "IR"}
FIRST_HISTORY, LAST_HISTORY = "2023-10", "2024-12"
FIRST_TEST, LAST_TEST = "2025-01", "2026-08"


def to_reference(commodity: str, tonnes: float, month: str) -> float:
    if commodity == "crude":
        days = calendar.monthrange(int(month[:4]), int(month[5:]))[1]
        return tonnes * BARRELS_PER_TONNE / days / 1000.0  # kb/d
    if commodity in ("gas_lng", "gas_pipe"):
        return tonnes_gas_to_bcm(tonnes)
    return tonnes / 1000.0  # kt


def gacc_tonnes(folder: Path) -> tuple[dict, dict, set]:
    """(commodity, partner, month) -> tonnes, (commodity, month) -> total, missing cells."""
    by_partner: dict = defaultdict(float)
    total: dict = defaultdict(float)
    missing: set = set()
    for path in sorted(folder.glob("*.csv")):
        with path.open(newline="", encoding="gb18030") as handle:
            for row in csv.DictReader(handle):
                code = row["Commodity code"]
                if code not in CODES:
                    raise ValueError(f"{path.name}: unexpected code {code}")
                commodity = CODES[code]
                month = f"{row['Date of data'][:4]}-{row['Date of data'][4:6]}"
                if row["Unit"] != "Kilogram" and row["Quantity"] != "-":
                    raise ValueError(f"{path.name}: unit {row['Unit']!r} for {code}")
                partner = GACC_PARTNERS.get(row["Trading partner"])
                if row["Quantity"] in ("-", ""):
                    missing.add((commodity, partner or "TOTAL", month))
                    continue
                tonnes = float(row["Quantity"].replace(",", "")) / 1000.0
                total[(commodity, month)] += tonnes
                if partner:
                    by_partner[(commodity, partner, month)] += tonnes
    return by_partner, total, missing


def months(first: str, last: str) -> list[str]:
    out, (y, m) = [], (int(first[:4]), int(first[5:]))
    while f"{y}-{m:02d}" <= last:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def comtrade_tonnes(folder: Path) -> tuple[dict, dict]:
    by_partner: dict = {}
    total: dict = {}
    with (folder / "by_origin_monthly.csv").open(newline="") as handle:
        for row in csv.DictReader(handle):
            if (row["reporter"], row["flow"]) != ("CHN", "import") or row["commodity"] not in COMTRADE:
                continue
            if not FIRST_HISTORY <= row["period"] <= LAST_HISTORY:
                continue
            partner = COMTRADE_PARTNERS.get(row["partner"])
            value = None if row["status"] == "missing" or row["volume_t"] == "" else float(row["volume_t"])
            if partner:
                by_partner[(COMTRADE[row["commodity"]], partner, row["period"])] = value
    with (folder / "totals_monthly.csv").open(newline="") as handle:
        for row in csv.DictReader(handle):
            if (row["country"], row["flow"]) != ("CHN", "import") or row["commodity"] not in COMTRADE:
                continue
            if FIRST_HISTORY <= row["period"] <= LAST_HISTORY:
                total[(COMTRADE[row["commodity"]], row["period"])] = (
                    None if row["volume_t"] == "" else float(row["volume_t"]))
    return by_partner, total


def reference_rows(gacc: Path, comtrade: Path) -> list[dict[str, str]]:
    g_partner, g_total, g_missing = gacc_tonnes(gacc)
    c_partner, c_total = comtrade_tonnes(comtrade)
    rows = []
    for commodity in ("crude", "gas_pipe", "gas_lng", "soy", "wheat"):
        for month in months(FIRST_HISTORY, LAST_TEST):
            test = month >= FIRST_TEST
            parts: dict[str, float | None] = {}
            for p in ("RU", "US", "IR"):
                if test:
                    parts[p] = None if (commodity, p, month) in g_missing else g_partner.get((commodity, p, month), 0.0)
                else:
                    parts[p] = c_partner.get((commodity, p, month))
            tot = (None if (commodity, "TOTAL", month) in g_missing else g_total.get((commodity, month), 0.0)) \
                if test else c_total.get((commodity, month))
            out = dict(parts)
            if commodity == "crude":
                out["TOTAL"] = tot
            else:
                known = [v for v in parts.values() if v is not None]
                out["W"] = None if tot is None or len(known) < 3 else max(0.0, tot - sum(known))
            for exporter, tonnes in out.items():
                value = "" if tonnes is None else f"{to_reference(commodity, tonnes, month):.6f}"
                rows.append({"exporter": exporter, "importer": "CN", "commodity": commodity,
                             "month": month, "value": value,
                             "source": "GACC interactive tables" if test else "UN Comtrade (M6 table)"})
    return rows


def scoring_rules(freeze: Path, rows: list[dict[str, str]]) -> dict[str, object]:
    """A test month with any missing source value is unavailable for that series (TM2)."""
    frozen = json.loads(freeze.read_text())
    unavailable: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        if row["value"] == "" and row["month"] >= FIRST_TEST \
                and row["month"] not in unavailable[row["commodity"]]:
            unavailable[row["commodity"]].append(row["month"])
    return {"adr0039_case": "fallback",
            "excluded_link_months": frozen["excluded_link_months"],
            "unavailable_series_months": {k: sorted(v) for k, v in unavailable.items() if v}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gacc", type=Path, required=True)
    parser.add_argument("--comtrade", type=Path, required=True)
    parser.add_argument("--freeze", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    rows = reference_rows(args.gacc, args.comtrade)
    with (args.out / "reference.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.out / "scoring_rules.json").write_text(
        json.dumps(scoring_rules(args.freeze, rows), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
