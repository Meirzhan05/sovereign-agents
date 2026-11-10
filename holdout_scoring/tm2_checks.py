"""TM2's stage-3 data checks, including check 5 (plan 7.3 TM2; re-freeze 1, RF10).

``python -m holdout_scoring.tm2_checks --help``. Runs at stage 3, after the
scoring vintage is downloaded. It records **structure only**: which cells hold
a number, a code or nothing, and which months appear. It prints no value for a
test month; check 4 alone prints values, and only for months before the test
window. Each result feeds a rule fixed at stage 1. Its output is committed
with it.

1. **EIA's China row**: the code in the US→China cell for each test month
   (number, zero included; blank; or a code such as ``W`` for withheld). If
   every month has a number, US→W crude follows 1.7 unchanged; otherwise it is
   unscored and its H1 cluster unavailable.
2. **Tanker-tracking coverage**: the months with a value in each listed series.
3. **January and February**: whether each by-origin table gives them
   separately or only combined (a period written ``YYYY-01-02``).
4. **The series break**: Comtrade against the bulletin for 2024 (or the latest
   year both cover), per series and month, with the differences. Months from
   January 2025 on are refused.
5. **Input vintage and estimated cells** (ADR 0043, Decision 4): the input
   file's version and sha256, the download date of its official totals, the
   STEO and WASDE editions each round read; which input cells were estimates
   and which official; and for each official total also in the scoring
   vintage, whether the two are equal, differ, or one is missing: a flag, never
   a value (RF10). No rule takes check 5 as input; it changes nothing in C1 or
   C2.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from holdout_scoring.inputs import COMMODITIES, COUNTRIES, InputError, sha256_file
from holdout_scoring.months import TEST_MONTHS, TEST_START, month_index, parse_month

NUMBER, BLANK = "number", "blank"
US_W_CLUSTER = "H1-USW-crude"
EQUAL, DIFFER = "equal", "differ"
MISSING_SCORING, MISSING_INPUT = "missing in the scoring vintage", "missing in the input vintage"


def classify(cell: str) -> str:
    """``number`` (zero included), ``blank``, or the code itself (for example ``W``)."""
    text = cell.strip()
    if not text:
        return BLANK
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        return f"code {text}"
    return NUMBER if math.isfinite(value) else f"code {text}"


def _read(path: Path, required: Sequence[str]) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"{path.name}: missing columns {missing}")
        return list(reader)


def check_1(rows: Iterable[Mapping[str, str]], cluster_id: str = US_W_CLUSTER) -> dict[str, object]:
    cells = {r["month"].strip(): classify(r["cell"]) for r in rows}
    codes = {m: cells.get(m, "month absent") for m in TEST_MONTHS}
    scored = all(c == NUMBER for c in codes.values())
    return {
        "codes": codes,
        "us_w_crude": "scored: plan 1.7 unchanged" if scored else
        "unscored: no series gives US→W crude for the whole window (plan 1.7)",
        "unavailable_clusters": [] if scored else [cluster_id],
    }


def check_2(rows: Iterable[Mapping[str, str]]) -> dict[str, object]:
    months: dict[str, dict[str, str]] = {}
    for r in rows:
        months.setdefault(r["series"].strip(), {})[r["month"].strip()] = classify(r["cell"])
    return {series: {"months_with_value": [m for m in TEST_MONTHS if v.get(m) == NUMBER],
                     "months_without": [m for m in TEST_MONTHS if v.get(m) != NUMBER]}
            for series, v in sorted(months.items())}


def check_3(rows: Iterable[Mapping[str, str]]) -> dict[str, object]:
    """Per commodity, origin and test year: ``separate``, ``combined`` or what is missing."""
    seen: dict[tuple[str, str], dict[str, str]] = {}
    for r in rows:
        commodity = r["commodity"].strip()
        if commodity not in COMMODITIES:
            raise InputError(f"check 3: unknown commodity {commodity!r}")
        seen.setdefault((commodity, r["origin"].strip()), {})[r["period"].strip()] = classify(
            r["cell"])
    out: dict[str, object] = {}
    years = sorted({parse_month(m)[0] for m in TEST_MONTHS})
    for (commodity, origin), periods in sorted(seen.items()):
        entry: dict[str, str] = {}
        for year in years:
            jan, feb, both = f"{year}-01", f"{year}-02", f"{year}-01-02"
            if periods.get(both) == NUMBER:
                entry[str(year)] = "combined"
            elif periods.get(jan) == NUMBER and periods.get(feb) == NUMBER:
                entry[str(year)] = "separate"
            else:
                entry[str(year)] = "missing: " + ", ".join(
                    f"{p} {periods.get(p, 'absent')}" for p in (jan, feb))
        out[f"{commodity} {origin}"] = entry
    return out


def _values(rows: Iterable[Mapping[str, str]], source: str) -> dict[tuple[str, str, str], float]:
    out: dict[tuple[str, str, str], float] = {}
    for r in rows:
        month = r["month"].strip()
        if month_index(month) >= month_index(TEST_START):
            raise InputError(f"check 4 ({source}): {month} is a test month; check 4 prints values "
                             "and takes months before January 2025 only")
        out[(r["commodity"].strip(), r["origin"].strip(), month)] = float(r["value"])
    return out


def check_4(comtrade: Iterable[Mapping[str, str]],
            bulletin: Iterable[Mapping[str, str]]) -> dict[str, object]:
    a, b = _values(comtrade, "Comtrade"), _values(bulletin, "bulletin")
    rows = []
    for key in sorted(set(a) & set(b)):
        rows.append({"commodity": key[0], "origin": key[1], "month": key[2],
                     "comtrade": a[key], "bulletin": b[key], "difference": b[key] - a[key]})
    return {"compared": rows,
            "only_comtrade": [" ".join(k) for k in sorted(set(a) - set(b))],
            "only_bulletin": [" ".join(k) for k in sorted(set(b) - set(a))]}


def _cell_key(r: Mapping[str, str], where: str) -> tuple[str, str, str, str]:
    country, series, kind = r["country"].strip(), r["series"].strip(), r["kind"].strip()
    if country not in COUNTRIES or series not in COMMODITIES or kind not in ("need", "sell"):
        raise InputError(f"{where}: unknown country, series or kind (need or sell)")
    return (country, series, r["month"].strip(), kind)


def check_5(manifest: Mapping[str, Any], cells: Iterable[Mapping[str, str]],
            scoring: Iterable[Mapping[str, str]], cells_sha256: str = "") -> dict[str, object]:
    for name in ("version", "sha256", "official_download_date", "editions"):
        if name not in manifest:
            raise InputError(f"check 5: the input manifest lacks {name!r}")
    basis: dict[tuple[str, str, str, str], str] = {}
    official: dict[tuple[str, str, str, str], float] = {}
    for n, r in enumerate(cells, start=2):
        key = _cell_key(r, f"input cells line {n}")
        b = r["basis"].strip()
        if b not in ("official", "estimate"):
            raise InputError(f"input cells line {n}: basis must be official or estimate")
        basis[key] = b
        if b == "official":
            official[key] = float(r["value"])
    later: dict[tuple[str, str, str, str], float] = {}
    for n, r in enumerate(scoring, start=2):
        raw = r["value"].strip()
        if raw:
            later[_cell_key(r, f"scoring totals line {n}")] = float(raw)
    flags: dict[str, str] = {}
    for key in sorted(set(official) | (set(later) - {k for k, v in basis.items()
                                                       if v == "estimate"})):
        if key not in later:
            flag = MISSING_SCORING
        elif key not in official:
            flag = MISSING_INPUT
        elif math.isclose(official[key], later[key], rel_tol=1e-9, abs_tol=0.0):
            flag = EQUAL
        else:
            flag = DIFFER
        flags[" ".join(key)] = flag
    return {
        "input_vintage": {k: manifest[k] for k in ("version", "sha256",
                                                   "official_download_date", "editions")},
        "input_cells_sha256": cells_sha256,
        "basis": {" ".join(k): v for k, v in sorted(basis.items())},
        "vintage_flags": flags,
        "note": "flags only, never a value (RF10); no rule takes check 5 as input",
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m holdout_scoring.tm2_checks",
                                     description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--eia-china-row", type=Path, help="check 1: month, cell")
    parser.add_argument("--us-w-cluster", default=US_W_CLUSTER)
    parser.add_argument("--tanker", type=Path, help="check 2: series, month, cell")
    parser.add_argument("--bulletin-cells", type=Path,
                        help="check 3: commodity, origin, period, cell")
    parser.add_argument("--comtrade-2024", type=Path, help="check 4: commodity, origin, month, value")
    parser.add_argument("--bulletin-2024", type=Path, help="check 4: commodity, origin, month, value")
    parser.add_argument("--input-manifest", type=Path, help="check 5: the input vintage (JSON)")
    parser.add_argument("--input-cells", type=Path,
                        help="check 5: country, series, month, kind, basis, value")
    parser.add_argument("--scoring-totals", type=Path,
                        help="check 5: country, series, month, kind, value")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    out: dict[str, object] = {"what": "TM2 stage-3 checks: structure only (plan 7.3)"}
    inputs: dict[str, str] = {}
    if args.eia_china_row:
        out["check_1"] = check_1(_read(args.eia_china_row, ("month", "cell")), args.us_w_cluster)
    if args.tanker:
        out["check_2"] = check_2(_read(args.tanker, ("series", "month", "cell")))
    if args.bulletin_cells:
        out["check_3"] = check_3(_read(args.bulletin_cells,
                                       ("commodity", "origin", "period", "cell")))
    if args.comtrade_2024 or args.bulletin_2024:
        if not (args.comtrade_2024 and args.bulletin_2024):
            parser.error("check 4 needs --comtrade-2024 and --bulletin-2024")
        cols = ("commodity", "origin", "month", "value")
        out["check_4"] = check_4(_read(args.comtrade_2024, cols), _read(args.bulletin_2024, cols))
    five = (args.input_manifest, args.input_cells, args.scoring_totals)
    if any(five):
        if not all(five):
            parser.error("check 5 needs --input-manifest, --input-cells and --scoring-totals")
        out["check_5"] = check_5(
            json.loads(args.input_manifest.read_text(encoding="utf-8")),
            _read(args.input_cells, ("country", "series", "month", "kind", "basis", "value")),
            _read(args.scoring_totals, ("country", "series", "month", "kind", "value")),
            sha256_file(args.input_cells))
    for path in (args.eia_china_row, args.tanker, args.bulletin_cells, args.comtrade_2024,
                 args.bulletin_2024, *five):
        if path:
            inputs[path.name] = sha256_file(path)
    out["input_sha256"] = inputs
    args.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
