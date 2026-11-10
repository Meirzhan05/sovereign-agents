"""Combined January–February values (holdout plan 7.3, TM2 check 3).

When China's by-origin table for a series gives January and February only as
one combined value, the reference row for each month holds half of it split by
days (:func:`holdout_scoring.inputs.split_combined_jan_feb`) and is flagged
``combined``. TM2 then fixes four uses:

- **Scores.** Both months are unavailable for that series in every score.
  :func:`holdout_scoring.shares.remaining_cells` drops such a commodity-month
  with that reason (it used to refuse unless the rules declared it).
- **The labeled two-month comparison.** The combined value is compared with
  the simulation's two-month total as a labeled secondary value, never a
  score: :func:`two_month_comparison`.
- **Inputs.** The lagged need, baseline inputs and seasonal terms use the split
  values (done before the rows reach this package).
- **Windows** (σ_L, the 1.1e pre- and post-windows, the 1.1g windows):
  :func:`tm2_window` applies the rule to any window, :func:`tm2_band` to the
  1.1(f) band, and :func:`cluster_windows` to the cluster windows this package
  already has. A window holding both months of a pair uses the combined value
  for the two months together (which gives the window mean exactly); a window
  holding one month of a pair drops it, in ``R`` and ``S`` alike; the band
  drops every month of a pair; 1.1(e)'s rule of at least two post-window
  months applies after the drop.

The window functions do not define any window: the cluster windows come from
:mod:`holdout_scoring.clusters`, and σ_L, 1.1(f) and 1.1(g) windows from the
statistics that will use them (not built here).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from holdout_scoring.clusters import Cluster
from holdout_scoring.inputs import (
    COMMODITIES,
    IMPORTER,
    InputError,
    Link,
    ReferenceTable,
    ScoringRules,
    SimulationTable,
)
from holdout_scoring.months import TEST_MONTHS, parse_month
from holdout_scoring.shares import (
    THREE,
    UndefinedShareError,
    link,
    share_error,
    shares,
    simulated_flows,
    sources,
)

TWO_MONTH_LABEL = (
    "secondary: combined January–February value against the simulation's two-month total "
    "(TM2 check 3); not in any score"
)
POST_WINDOW_MINIMUM = 2
"""1.1(e): a cluster with fewer than two post-window months left is unavailable."""


def combined_years(reference: ReferenceTable, the_link: Link) -> frozenset[int]:
    """Years whose January–February value is combined on ``the_link``."""
    return frozenset(
        parse_month(month)[0]
        for flagged, month in reference.combined
        if flagged == the_link and month.endswith("-01")
    )


def series_combined_years(reference: ReferenceTable, commodity: str) -> frozenset[int]:
    """Years in which any source of China's ``commodity`` table is combined.

    Crude uses the three-source split of the confirmatory pool (ADR 0039).
    """
    years: set[int] = set()
    for source in sources(commodity, THREE):
        years |= combined_years(reference, link(source, commodity))
    return frozenset(years)


def _pair_month(month: str) -> bool:
    return month[5:] in ("01", "02")


# ----------------------------------------------------------------------------- windows


@dataclass(frozen=True)
class TM2Window:
    """A window after TM2's rule.

    ``months`` are the separate months kept, ``pairs`` the years whose combined
    January–February value is used for the two months together, and
    ``dropped`` the months left out.
    """

    window: tuple[str, ...]
    months: tuple[str, ...]
    pairs: tuple[int, ...]
    dropped: tuple[str, ...]

    @property
    def month_count(self) -> int:
        """Months the window still covers; a combined pair covers two."""
        return len(self.months) + 2 * len(self.pairs)

    @property
    def changed(self) -> bool:
        return bool(self.pairs or self.dropped)

    def to_dict(self) -> dict[str, object]:
        return {
            "window": list(self.window),
            "months": list(self.months),
            "combined_pairs": [f"{y}-01 – {y}-02" for y in self.pairs],
            "dropped": list(self.dropped),
            "month_count": self.month_count,
        }


def tm2_window(window: Sequence[str], years: Iterable[int]) -> TM2Window:
    """TM2's window rule for σ_L, the 1.1(e) pre- and post-windows and the 1.1(g) windows."""
    combined = set(years)
    inside = set(window)
    months: list[str] = []
    pairs: list[int] = []
    dropped: list[str] = []
    for month in window:
        year = parse_month(month)[0]
        if year not in combined or not _pair_month(month):
            months.append(month)
        elif f"{year}-01" in inside and f"{year}-02" in inside:
            if year not in pairs:
                pairs.append(year)
        else:
            dropped.append(month)
    return TM2Window(tuple(window), tuple(months), tuple(pairs), tuple(dropped))


def tm2_band(window: Sequence[str], years: Iterable[int]) -> TM2Window:
    """The 1.1(f) band needs a standard deviation, so it drops every month of a pair."""
    combined = set(years)
    months = [m for m in window if not (_pair_month(m) and parse_month(m)[0] in combined)]
    dropped = [m for m in window if m not in months]
    return TM2Window(tuple(window), tuple(months), (), tuple(dropped))


def window_mean(values: Mapping[str, float], window: TM2Window) -> float:
    """The window's mean: a combined pair adds its combined value (January plus February).

    With split halves, January plus February is the combined value, so the
    mean is exact. A missing value is refused.
    """
    total = 0.0
    needed = [*window.months, *(f"{y}-{m}" for y in window.pairs for m in ("01", "02"))]
    for month in needed:
        if month not in values:
            raise InputError(f"no value for {month} in a window")
        total += values[month]
    if window.month_count == 0:
        raise InputError("the window has no month left after TM2's rule")
    return total / window.month_count


@dataclass(frozen=True)
class ClusterWindows:
    cluster_id: str
    pre: TM2Window
    post: TM2Window

    @property
    def unavailable(self) -> bool:
        """1.1(e)'s two-month minimum, applied after the drop."""
        return self.post.month_count < POST_WINDOW_MINIMUM


def cluster_windows(
    clusters: Sequence[Cluster], reference: ReferenceTable
) -> dict[str, ClusterWindows]:
    """TM2's rule on each cluster's pre- and post-window, for clusters whose link is combined."""
    out: dict[str, ClusterWindows] = {}
    for cluster in clusters:
        years = combined_years(reference, cluster.link)
        if not years:
            continue
        windows = ClusterWindows(
            cluster.cluster_id,
            tm2_window(cluster.pre_window, years),
            tm2_window(cluster.post_window, years),
        )
        if windows.pre.changed or windows.post.changed:
            out[cluster.cluster_id] = windows
    return out


def tm2_unavailable_clusters(
    clusters: Sequence[Cluster], reference: ReferenceTable
) -> list[str]:
    """Clusters with fewer than two post-window months after TM2's drop."""
    return sorted(cid for cid, w in cluster_windows(clusters, reference).items() if w.unavailable)


# ----------------------------------------------------------------------------- comparison


def _two_month_real(
    reference: ReferenceTable, rules: ScoringRules, commodity: str, pair: tuple[str, str],
) -> dict[str, float] | str:
    flows: dict[str, float] = {}
    for source in sources(commodity, THREE):
        total = 0.0
        for month in pair:
            value = reference.value(link(source, commodity), month)
            if value is None:
                if all(rules.series_unavailable(commodity, m) for m in pair):
                    return f"not computed: reference lacks {source}→CN {commodity} {month}"
                raise InputError(
                    f"reference lacks {source}→CN {commodity} {month}; a missing value must be "
                    "declared unavailable by the stage-3 rules, not dropped silently"
                )
            total += value
        flows[source] = total
    if shares(flows) is None:
        return "not computed: real two-month total is zero"
    return flows


def run_summary(per_run: Mapping[int, float | None]) -> dict[str, object]:
    """Per-run values with the mean and range over runs (plan 1.0); ``None`` is an empty run."""
    values = [v for v in per_run.values() if v is not None]
    empty = [r for r, v in per_run.items() if v is None]
    out: dict[str, object] = {"runs": {str(r): v for r, v in sorted(per_run.items())}}
    if empty:
        out |= {"mean": None, "min": None, "max": None,
                "reason": "not computed: empty simulated import in run(s) "
                          + ", ".join(str(r) for r in empty)}
    else:
        out |= {"mean": math.fsum(values) / len(values), "min": min(values),
                "max": max(values), "reason": None}
    return out


def two_month_comparison(
    reference: ReferenceTable,
    simulation: SimulationTable,
    rules: ScoringRules,
    months: Sequence[str] = TEST_MONTHS,
) -> dict[str, Any]:
    """Each combined January–February pair in the test window against the two-month total.

    For China's share series: the real two-month flows per source (the combined
    value, or January plus February for a source given separately) against each
    run's two-month total, as 1.1(b)'s share error in percentage points. Every
    condition and mode in the simulation file is reported per run, with the mean
    and range over runs (plan 1.0). Crude uses the official three-source split.

    A pair is not computed when a source link is an excluded link-month in
    either month (known events reach every value), when the real two-month total
    is zero, or when a value is missing and declared unavailable. A run that
    imports nothing into China in the two months has no value (README reading 1).
    """
    inside = set(months)
    keys = sorted(simulation.runs)
    pairs: list[dict[str, Any]] = []
    for commodity in COMMODITIES:
        for year in sorted(series_combined_years(reference, commodity)):
            pair = (f"{year:04d}-01", f"{year:04d}-02")
            if not set(pair) <= inside:
                continue
            entry: dict[str, Any] = {
                "commodity": commodity, "year": year, "months": list(pair),
                "sources": list(sources(commodity, THREE)), "label": TWO_MONTH_LABEL,
            }
            excluded = sorted(
                f"{s}→{IMPORTER} {m}" for s in sources(commodity, THREE) for m in pair
                if rules.link_excluded(link(s, commodity), m)
            )
            real = (
                "not computed: excluded link-month: " + ", ".join(excluded) if excluded
                else _two_month_real(reference, rules, commodity, pair)
            )
            if isinstance(real, str):
                entry |= {"status": real, "conditions": {}}
                pairs.append(entry)
                continue
            by_condition: dict[str, dict[int, float | None]] = {}
            for condition, mode, run_number in keys:
                run = simulation.runs[(condition, mode, run_number)]
                per_month = [simulated_flows(run, (commodity, m), THREE) for m in pair]
                simulated = {s: math.fsum(f[s] for f in per_month) for s in per_month[0]}
                try:
                    value: float | None = share_error(simulated, real)
                except UndefinedShareError:
                    value = None
                by_condition.setdefault(f"{condition}/{mode}", {})[run_number] = value
            entry |= {
                "status": "computed",
                "conditions": {k: run_summary(v) for k, v in sorted(by_condition.items())},
            }
            pairs.append(entry)
    return {"label": TWO_MONTH_LABEL, "pairs": pairs}

