"""Input tables for the holdout scoring, their schema and their loaders.

Every table is a small CSV or JSON file whose columns are documented in
``holdout_scoring/README.md``. The loaders validate and refuse, never repair:

- a blank reference value is **missing**, never zero (plan 1.0);
- a simulated link-month with no row is a zero only when the run has a row for
  that month (the month was simulated); a month with no row at all is an
  incomplete run and is refused;
- the stage-2 and stage-3 rules (excluded link-months, unavailable series
  months, the ADR 0039 case) are explicit inputs, never inferred from the data;
- the comparator is read from a frozen file and validated against ADR 0038's
  candidate lists; this package never chooses it.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from holdout_scoring.months import add_months, parse_month

COUNTRIES = ("CN", "US", "RU", "IR")
WORLD = "W"
OTHER = "OTHER"
"""Crude from every origin but Russia and the US: "W including Iran" (ADR 0039)."""
TOTAL = "TOTAL"
"""A reference row with China's customs total for a commodity (any origin)."""

NODES = (*COUNTRIES, WORLD)
COMMODITIES = ("crude", "gas_pipe", "gas_lng", "soy", "wheat")
PIPELINE_GAS = "gas_pipe"

IMPORTER = "CN"
"""The confirmatory comparisons score China's import shares only (ADR 0038)."""

CONDITIONS = ("untuned", "neutral", "country")
"""Untuned Olmo, the neutral adapter, the country adapters (owner decision, November 5, 2026:
``gpt-6-luna`` is no longer a condition)."""
RUNS_PER_CONDITION = 5
"""N = 5 runs per condition and mode, with the same seeds (plan 1.0, ME5)."""
MODES = ("free_running", "re_anchored")

NO_CHANGE = "no_change"
TREND = "trend"
SEASONAL = "seasonal"
COMPARATOR_CANDIDATES: dict[str, tuple[str, ...]] = {
    "crude": (NO_CHANGE, TREND),
    "gas_lng": (NO_CHANGE, TREND),
    "gas_pipe": (NO_CHANGE, TREND),
    "soy": (NO_CHANGE, TREND, SEASONAL),
    "wheat": (NO_CHANGE, TREND, SEASONAL),
}
"""ADR 0038 item 3: seasonal is a candidate for soybeans and wheat only."""

FALLBACK = "fallback"
ESTIMATE = "estimate"

Link = tuple[str, str, str]
"""(exporter, importer, commodity)."""
Series = dict[str, float]
"""month -> value."""


class InputError(ValueError):
    """An input table breaks its documented schema."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _value(raw: str, where: str) -> float | None:
    text = raw.strip()
    if text == "":
        return None
    try:
        number = float(text)
    except ValueError as exc:
        raise InputError(f"{where}: value {raw!r} is not a number") from exc
    if not math.isfinite(number) or number < 0:
        raise InputError(f"{where}: value {raw!r} must be finite and not negative")
    return number


def _month(raw: str, where: str) -> str:
    text = raw.strip()
    try:
        parse_month(text)
    except ValueError as exc:
        raise InputError(f"{where}: {exc}") from exc
    return text


def _commodity(raw: str, where: str) -> str:
    text = raw.strip()
    if text not in COMMODITIES:
        raise InputError(f"{where}: unknown commodity {raw!r}; expected one of {COMMODITIES}")
    return text


def _read_csv(path: Path, required: Iterable[str]) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"{path.name}: missing columns {missing}")
        return list(reader)


# --------------------------------------------------------------------------- reference


@dataclass(frozen=True)
class ReferenceTable:
    """Real flows ``R(i→j, k, t)`` in reference units, one series per link.

    A month absent from a series is missing. ``OTHER→CN crude`` is the merged
    official link of ADR 0039; it may be given directly or derived from a
    ``TOTAL→CN crude`` row by :func:`derive_other_origins`. ``combined`` holds
    the link-months whose value is half of a combined January–February value
    split by days (TM2 check 3): usable as baseline inputs, never as a score.
    """

    series: Mapping[Link, Series]
    source_sha256: str = ""
    combined: frozenset[tuple[Link, str]] = frozenset()

    def value(self, link: Link, month: str) -> float | None:
        return self.series.get(link, {}).get(month)


COMBINED_JAN_FEB = "jan_feb"


def reference_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> ReferenceTable:
    series: dict[Link, Series] = {}
    seen: set[tuple[Link, str]] = set()
    combined: set[tuple[Link, str]] = set()
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        exporter = row["exporter"].strip()
        importer = row["importer"].strip()
        if exporter not in (*NODES, OTHER, TOTAL) or importer not in NODES:
            raise InputError(f"{where}: unknown node in {exporter!r}→{importer!r}")
        if exporter == importer:
            raise InputError(f"{where}: a link needs two different nodes")
        commodity = _commodity(row["commodity"], where)
        if exporter == OTHER and commodity != "crude":
            raise InputError(f"{where}: OTHER is defined for crude only (ADR 0039)")
        month = _month(row["month"], where)
        value = _value(row["value"], where)
        link = (exporter, importer, commodity)
        bucket = series.setdefault(link, {})
        if (link, month) in seen:
            raise InputError(f"{where}: duplicate row for {link} {month}")
        seen.add((link, month))
        if value is not None:
            bucket[month] = value
        flag = (row.get("combined") or "").strip()
        if flag not in ("", COMBINED_JAN_FEB):
            raise InputError(f"{where}: combined must be blank or {COMBINED_JAN_FEB!r}")
        if flag:
            if month[5:] not in ("01", "02"):
                raise InputError(f"{where}: only January and February can be combined")
            combined.add((link, month))
    for flagged, month in sorted(combined):
        partner = month[:5] + ("02" if month.endswith("-01") else "01")
        if (flagged, partner) not in combined:
            raise InputError(
                f"{source}: {flagged} {month} is flagged combined but {partner} is not; a "
                "combined January–February value is split into both months (TM2 check 3)"
            )
    return ReferenceTable(series=series, combined=frozenset(combined))


def load_reference(path: Path) -> ReferenceTable:
    rows = _read_csv(path, ("exporter", "importer", "commodity", "month", "value"))
    table = reference_from_rows(rows, source=path.name)
    return ReferenceTable(
        series=table.series, source_sha256=sha256_file(path), combined=table.combined
    )


def derive_other_origins(table: ReferenceTable, tolerance: float = 1e-9) -> ReferenceTable:
    """Add ``OTHER→CN crude = TOTAL − RU→CN − US→CN`` for every month that has all three.

    Months already given directly as OTHER are kept, and a month given both
    ways must agree. A negative remainder beyond ``tolerance`` is refused: the
    customs total cannot be below its parts.
    """
    total = table.series.get((TOTAL, IMPORTER, "crude"), {})
    russia = table.series.get(("RU", IMPORTER, "crude"), {})
    usa = table.series.get(("US", IMPORTER, "crude"), {})
    other = dict(table.series.get((OTHER, IMPORTER, "crude"), {}))
    combined = set(table.combined)
    for month, value in total.items():
        if month not in russia or month not in usa:
            continue
        remainder = value - russia[month] - usa[month]
        if remainder < -tolerance:
            raise InputError(f"China's crude total {month} is below RU+US by {-remainder}")
        remainder = max(0.0, remainder)
        if month in other and abs(other[month] - remainder) > max(tolerance, 1e-9 * value):
            raise InputError(f"OTHER crude {month} disagrees with TOTAL−RU−US")
        other[month] = remainder
        if any(((s, IMPORTER, "crude"), month) in table.combined for s in (TOTAL, "RU", "US")):
            combined.add(((OTHER, IMPORTER, "crude"), month))
    series = dict(table.series)
    if other:
        series[(OTHER, IMPORTER, "crude")] = other
    return ReferenceTable(
        series=series, source_sha256=table.source_sha256, combined=frozenset(combined)
    )


def split_combined_jan_feb(combined: float, year: int) -> tuple[float, float]:
    """TM2 check 3, inputs only: split a combined January–February value by days."""
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    feb_days = 29 if leap else 28
    total_days = 31 + feb_days
    return combined * 31 / total_days, combined * feb_days / total_days


# --------------------------------------------------------------------------- simulation

RunKey = tuple[str, str, int]
"""(condition, mode, run)."""


@dataclass(frozen=True)
class SimulatedRun:
    """Simulated flows ``S(i→j, k, t)`` of one recorded run, in reference units."""

    condition: str
    mode: str
    run: int
    series: Mapping[Link, Series]
    months: frozenset[str]

    def value(self, link: Link, month: str) -> float:
        if month not in self.months:
            raise InputError(
                f"run {self.condition}/{self.mode}/{self.run} has no record for {month}"
            )
        return self.series.get(link, {}).get(month, 0.0)


@dataclass(frozen=True)
class SimulationTable:
    runs: Mapping[RunKey, SimulatedRun]
    source_sha256: str = ""

    def condition_runs(self, condition: str, mode: str) -> list[SimulatedRun]:
        selected = [r for (c, m, _), r in sorted(self.runs.items()) if c == condition and m == mode]
        if not selected:
            raise InputError(f"no runs for condition {condition!r} in mode {mode!r}")
        return selected

    def has_mode(self, mode: str) -> bool:
        return any(m == mode for (_, m, _) in self.runs)

    def check_runs(self, conditions: Iterable[str], mode: str) -> None:
        """N = 5 runs for every compared condition, with the same run numbers (plan 1.0)."""
        numbers: dict[str, tuple[int, ...]] = {}
        for condition in conditions:
            runs = tuple(r.run for r in self.condition_runs(condition, mode))
            if len(runs) != RUNS_PER_CONDITION:
                raise InputError(
                    f"{condition}/{mode} has {len(runs)} runs; plan 1.0 fixes "
                    f"{RUNS_PER_CONDITION}"
                )
            numbers[condition] = runs
        if len(set(numbers.values())) > 1:
            raise InputError(f"conditions in {mode} mode have different run numbers: {numbers}")


def simulation_from_rows(
    rows: Iterable[Mapping[str, str]], source: str = "rows"
) -> SimulationTable:
    series: dict[RunKey, dict[Link, Series]] = {}
    months: dict[RunKey, set[str]] = {}
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        condition = row["condition"].strip()
        if condition not in CONDITIONS:
            raise InputError(f"{where}: unknown condition {condition!r}")
        mode = row["mode"].strip()
        if mode not in MODES:
            raise InputError(f"{where}: unknown mode {mode!r}")
        try:
            run = int(row["run"])
        except ValueError as exc:
            raise InputError(f"{where}: run must be an integer") from exc
        exporter = row["exporter"].strip()
        importer = row["importer"].strip()
        if exporter not in NODES or importer not in NODES or exporter == importer:
            raise InputError(f"{where}: bad simulated link {exporter!r}→{importer!r}")
        commodity = _commodity(row["commodity"], where)
        month = _month(row["month"], where)
        value = _value(row["value"], where)
        if value is None:
            raise InputError(f"{where}: a simulated flow cannot be blank")
        key = (condition, mode, run)
        months.setdefault(key, set()).add(month)
        bucket = series.setdefault(key, {}).setdefault((exporter, importer, commodity), {})
        if month in bucket:
            raise InputError(f"{where}: duplicate row")
        bucket[month] = value
    runs = {
        key: SimulatedRun(key[0], key[1], key[2], series[key], frozenset(months[key]))
        for key in series
    }
    return SimulationTable(runs=runs)


def load_simulation(path: Path) -> SimulationTable:
    rows = _read_csv(
        path, ("condition", "mode", "run", "exporter", "importer", "commodity", "month", "value")
    )
    table = simulation_from_rows(rows, source=path.name)
    return SimulationTable(runs=table.runs, source_sha256=sha256_file(path))


# --------------------------------------------------------------------------- rules


@dataclass(frozen=True)
class ScoringRules:
    """Rules fixed before scoring and applied mechanically at stage 3 (TM6).

    - ``excluded_link_months``: the known-event exclusions fixed at stage 2
      (plan 6a step 5, ME9's category reading), as (link, month) pairs.
    - ``unavailable_series_months``: series-months unavailable in every score,
      from the stage-3 check script (for example a combined January–February
      value, TM2 check 3).
    - ``unavailable_clusters``: cluster ids a stage-3 rule makes unavailable
      (for example TM2's January–February window rule).
    - ``adr0039_case``: ``"fallback"`` or ``"estimate"``, from the stage-3
      coverage check (ADR 0039 item 3).
    """

    adr0039_case: str
    excluded_link_months: frozenset[tuple[Link, str]] = field(default_factory=frozenset)
    unavailable_series_months: frozenset[tuple[str, str]] = field(default_factory=frozenset)
    unavailable_clusters: frozenset[str] = field(default_factory=frozenset)
    source_sha256: str = ""

    def __post_init__(self) -> None:
        if self.adr0039_case not in (FALLBACK, ESTIMATE):
            raise InputError(f"adr0039_case must be 'fallback' or 'estimate', not {self.adr0039_case!r}")

    def link_excluded(self, link: Link, month: str) -> bool:
        exporter, importer, commodity = link
        if (link, month) in self.excluded_link_months:
            return True
        if exporter == OTHER:
            # The merged link inherits IR→CN and W→CN crude's exclusions (ADR 0039 item 7).
            return any(
                ((source, importer, commodity), month) in self.excluded_link_months
                for source in ("IR", WORLD)
            )
        return False

    def series_unavailable(self, commodity: str, month: str) -> bool:
        return (commodity, month) in self.unavailable_series_months


def rules_from_dict(data: Mapping[str, Any], source: str = "rules") -> ScoringRules:
    excluded: set[tuple[Link, str]] = set()
    for n, entry in enumerate(data.get("excluded_link_months", [])):
        where = f"{source} excluded_link_months[{n}]"
        exporter, importer = str(entry["exporter"]), str(entry["importer"])
        if exporter not in (*NODES, OTHER) or importer not in NODES:
            raise InputError(f"{where}: unknown node")
        commodity = _commodity(str(entry["commodity"]), where)
        for month in entry["months"]:
            excluded.add(((exporter, importer, commodity), _month(str(month), where)))
    unavailable: set[tuple[str, str]] = set()
    for commodity, months in dict(data.get("unavailable_series_months", {})).items():
        where = f"{source} unavailable_series_months[{commodity}]"
        commodity = _commodity(str(commodity), where)
        for month in months:
            unavailable.add((commodity, _month(str(month), where)))
    if "adr0039_case" not in data:
        raise InputError(f"{source}: adr0039_case is required (ADR 0039 item 3)")
    clusters = data.get("unavailable_clusters", [])
    if not isinstance(clusters, list) or not all(isinstance(c, str) and c for c in clusters):
        raise InputError(f"{source}: unavailable_clusters must be a list of cluster ids")
    return ScoringRules(
        adr0039_case=str(data["adr0039_case"]),
        excluded_link_months=frozenset(excluded),
        unavailable_series_months=frozenset(unavailable),
        unavailable_clusters=frozenset(clusters),
    )


def load_rules(path: Path) -> ScoringRules:
    rules = rules_from_dict(json.loads(path.read_text(encoding="utf-8")), source=path.name)
    return ScoringRules(
        adr0039_case=rules.adr0039_case,
        excluded_link_months=rules.excluded_link_months,
        unavailable_series_months=rules.unavailable_series_months,
        unavailable_clusters=rules.unavailable_clusters,
        source_sha256=sha256_file(path),
    )


def exclusion_range(link: Link, first: str, last: str) -> set[tuple[Link, str]]:
    """Convenience: every (link, month) from ``first`` to ``last`` inclusive."""
    out: set[tuple[Link, str]] = set()
    month = first
    while month <= last:
        out.add((link, month))
        month = add_months(month, 1)
    return out


# --------------------------------------------------------------------------- comparator


@dataclass(frozen=True)
class Comparator:
    """The primary comparator per series, frozen at stage 1 (ADR 0038 item 3, BA1)."""

    choice: Mapping[str, str]
    source_sha256: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)


def comparator_from_dict(data: Mapping[str, Any], source: str = "comparator") -> Comparator:
    choice = data.get("comparator")
    if not isinstance(choice, Mapping):
        raise InputError(f"{source}: needs a 'comparator' object mapping commodity to baseline")
    unknown = sorted(set(choice) - set(COMMODITIES))
    missing = sorted(set(COMMODITIES) - set(choice))
    if unknown or missing:
        raise InputError(f"{source}: commodities unknown {unknown}, missing {missing}")
    for commodity, baseline in choice.items():
        if baseline not in COMPARATOR_CANDIDATES[commodity]:
            raise InputError(
                f"{source}: {baseline!r} is not a candidate for {commodity} "
                f"(ADR 0038 item 3: {COMPARATOR_CANDIDATES[commodity]})"
            )
    metadata = {k: v for k, v in data.items() if k != "comparator"}
    return Comparator(choice=dict(choice), metadata=metadata)


COMPARATOR_RECORD_WHAT = "Primary comparator for C1, chosen on the development window (BA1)"
"""The ``what`` field of the frozen stage-1 record written by ``tradeflows.comparator``."""

_RECORD_METADATA = ("what", "rules", "computed", "window")


def comparator_from_record(data: Mapping[str, Any], source: str = "comparator") -> Comparator:
    """Read the frozen BA1 record: choices under ``series.<commodity>.choice``.

    A file whose ``what`` field is not the BA1 comparator record is refused, so a
    different JSON file cannot be scored as the comparator by mistake.
    """
    if data.get("what") != COMPARATOR_RECORD_WHAT:
        raise InputError(
            f"{source}: 'what' is {data.get('what')!r}, not the BA1 comparator record "
            f"({COMPARATOR_RECORD_WHAT!r})"
        )
    series = data.get("series")
    if not isinstance(series, Mapping):
        raise InputError(f"{source}: the record needs a 'series' object")
    choice: dict[str, Any] = {}
    for commodity, entry in series.items():
        if not isinstance(entry, Mapping) or "choice" not in entry:
            raise InputError(f"{source}: series.{commodity} has no 'choice'")
        choice[str(commodity)] = entry["choice"]
    comparator = comparator_from_dict({"comparator": choice}, source=source)
    metadata: dict[str, Any] = {k: data[k] for k in _RECORD_METADATA if k in data}
    snapshot = data.get("source")
    if isinstance(snapshot, Mapping):
        metadata["source_snapshot"] = snapshot.get("snapshot")
        metadata["source_manifest_sha256"] = snapshot.get("manifest_sha256")
    return Comparator(choice=comparator.choice, metadata=metadata)


def load_comparator(path: Path) -> Comparator:
    """Load the frozen BA1 record (``docs/research/probe-results/*-primary-comparator.json``)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    comparator = comparator_from_record(data, source=path.name)
    return Comparator(
        choice=comparator.choice, source_sha256=sha256_file(path), metadata=comparator.metadata
    )
