"""Cluster windows and the event-measure pools of ME3, ME4 and ME8.

A cluster row (``clusters.csv``) gives its link, its events, its first and last
event months (``t_e`` of each), whether it is overlapping, whether it was removed
for a known event (stage 2), its anticipation label, the month its first text
reaches the models (``information_month``) and the month a rule first binds on
its link (``rule_month``, blank when no rule binds on that link).

Windows (plan 1.0, 1.1e): the **pre-window** is the three months before the
first event; the **post-window** runs from the first event month to two months
after the last, cut at August 2026. A cluster with fewer than two post-window
months left is unavailable; so is any cluster named unavailable by a stage-3
rule (for example TM2's January–February window rule).

Pools over the **clean** clusters (not overlapping, not removed, available):

- ME3: per cluster, per event group, the single primary pool, and the Hormuz
  pool (any event in H1–H4) against the other pool; inside the other pool the
  anticipated/surprise split, always labeled too small to compare;
- ME4: the clean clusters whose pre-window holds an excluded link-month of
  their own link, and the primary pool without them;
- ME8: "text after window start" (``information_month`` after the first event
  month) and "rule after window start" (``rule_month`` after it), with their
  lags, and the sensitivity pools without them;
- engine labels (ADR 0042; re-freeze 1, owner choice RF5), from the optional
  ``engine_label`` column, next to ME8's labels: "rule-driven" (an
  engine-enforced rule closes or limits trade on the link during the
  post-window), "rule lifted" (H3: the engine removes those rules) and
  "engine-priced" (a tariff the engine applies as a price). One sensitivity
  pool leaves out the rule-driven and rule-lifted clusters; engine-priced
  clusters stay in every pool.
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from holdout_scoring.inputs import COMMODITIES, NODES, OTHER, InputError, Link, ScoringRules
from holdout_scoring.months import TEST_END, add_months, month_index, months_between, parse_month

HORMUZ_EVENTS = frozenset({"H1", "H2", "H3", "H4"})
DIRECTIONS = ("+", "-", "mixed")
SURPRISE = "surprise"
ANTICIPATED = "anticipated"
TOO_SMALL = "too small to compare"
SCOPE_NOTE = "labels measure public signals up to December 2024 only (plan 3.3, step 5)"
RULE_DRIVEN = "rule-driven"
RULE_LIFTED = "rule lifted"
ENGINE_PRICED = "engine-priced"
ENGINE_LABELS = (RULE_DRIVEN, RULE_LIFTED, ENGINE_PRICED)
"""ADR 0042's labels with RF5's "rule lifted" (plan 1.1e, re-freeze 1)."""


@dataclass(frozen=True)
class Cluster:
    cluster_id: str
    link: Link
    events: tuple[str, ...]
    event_group: str
    first_event_month: str
    last_event_month: str
    expected: str
    overlapping: bool
    removed: bool
    anticipation: str
    information_month: str
    rule_month: str | None
    engine_label: str = ""

    @property
    def pre_window(self) -> list[str]:
        return months_between(add_months(self.first_event_month, -3),
                              add_months(self.first_event_month, -1))

    @property
    def post_window(self) -> list[str]:
        last = add_months(self.last_event_month, 2)
        if month_index(last) > month_index(TEST_END):
            last = TEST_END
        return months_between(self.first_event_month, last)

    @property
    def hormuz(self) -> bool:
        return any(e in HORMUZ_EVENTS for e in self.events)

    @property
    def text_lag(self) -> int:
        return max(0, month_index(self.information_month) - month_index(self.first_event_month))

    @property
    def rule_lag(self) -> int:
        if self.rule_month is None:
            return 0
        return max(0, month_index(self.rule_month) - month_index(self.first_event_month))

    def labels(self) -> tuple[str, ...]:
        out: list[str] = []
        if self.text_lag:
            out.append(f"text after window start ({self.text_lag} month lag)")
        if self.rule_lag:
            out.append(f"rule after window start ({self.rule_lag} month lag)")
        if self.engine_label:
            out.append(self.engine_label)
        return tuple(out)


def _yes_no(raw: str, where: str) -> bool:
    text = raw.strip().lower()
    if text not in ("yes", "no"):
        raise InputError(f"{where}: expected yes or no, not {raw!r}")
    return text == "yes"


def clusters_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[Cluster]:
    out: list[Cluster] = []
    ids: set[str] = set()
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        cid = row["cluster_id"].strip()
        if not cid or cid in ids:
            raise InputError(f"{where}: cluster_id must be unique and not blank")
        ids.add(cid)
        exporter, importer = row["exporter"].strip(), row["importer"].strip()
        commodity = row["commodity"].strip()
        if exporter not in (*NODES, OTHER) or importer not in NODES or commodity not in COMMODITIES:
            raise InputError(f"{where}: unknown link {exporter}→{importer} {commodity}")
        months = {}
        for col in ("first_event_month", "last_event_month", "information_month"):
            try:
                parse_month(row[col].strip())
            except ValueError as exc:
                raise InputError(f"{where}: {col}: {exc}") from exc
            months[col] = row[col].strip()
        if month_index(months["last_event_month"]) < month_index(months["first_event_month"]):
            raise InputError(f"{where}: last event month before first")
        rule_raw = (row.get("rule_month") or "").strip()
        if rule_raw:
            try:
                parse_month(rule_raw)
            except ValueError as exc:
                raise InputError(f"{where}: rule_month: {exc}") from exc
        expected = row["expected"].strip()
        if expected not in DIRECTIONS:
            raise InputError(f"{where}: expected must be one of {DIRECTIONS}")
        engine_label = (row.get("engine_label") or "").strip()
        if engine_label not in ("", *ENGINE_LABELS):
            raise InputError(f"{where}: engine_label must be blank or one of {ENGINE_LABELS}")
        events = tuple(e.strip() for e in row["events"].split(";") if e.strip())
        if not events:
            raise InputError(f"{where}: a cluster needs at least one event")
        out.append(
            Cluster(
                cluster_id=cid,
                link=(exporter, importer, commodity),
                events=events,
                event_group=row["event_group"].strip(),
                first_event_month=months["first_event_month"],
                last_event_month=months["last_event_month"],
                expected=expected,
                overlapping=_yes_no(row["overlapping"], where),
                removed=_yes_no(row["removed"], where),
                anticipation=row["anticipation"].strip(),
                information_month=months["information_month"],
                rule_month=rule_raw or None,
                engine_label=engine_label,
            )
        )
    return out


def load_clusters(path: Path) -> list[Cluster]:
    with path.open(newline="", encoding="utf-8") as handle:
        return clusters_from_rows(csv.DictReader(handle), source=path.name)


def available(cluster: Cluster, unavailable_ids: Iterable[str] = ()) -> bool:
    return cluster.cluster_id not in set(unavailable_ids) and len(cluster.post_window) >= 2


def clean(clusters: Sequence[Cluster], unavailable_ids: Iterable[str] = ()) -> list[Cluster]:
    """The primary 1.1(e) pool: not overlapping, not removed, available."""
    skip = set(unavailable_ids)
    return [c for c in clusters if not c.overlapping and not c.removed and available(c, skip)]


def overlapping_pool(
    clusters: Sequence[Cluster], unavailable_ids: Iterable[str] = ()
) -> list[Cluster]:
    """The secondary 1.1(e) pool."""
    skip = set(unavailable_ids)
    return [c for c in clusters if c.overlapping and not c.removed and available(c, skip)]


def me4_set(primary: Sequence[Cluster], rules: ScoringRules) -> list[Cluster]:
    """Clean clusters whose pre-window holds an excluded link-month of their own link."""
    return [c for c in primary if any(rules.link_excluded(c.link, m) for m in c.pre_window)]


def _ids(clusters: Iterable[Cluster]) -> list[str]:
    return [c.cluster_id for c in clusters]


@dataclass(frozen=True)
class Pools:
    primary: list[str]
    overlapping: list[str]
    by_event_group: dict[str, list[str]]
    hormuz: list[str]
    other: list[str]
    anticipation_in_other: dict[str, list[str]]
    anticipation_label: str
    me4: list[str]
    without_me4: list[str]
    text_after: list[str]
    rule_after: list[str]
    without_text_after: list[str]
    without_text_after_and_me4: list[str]
    without_text_or_rule_after: list[str]
    without_text_or_rule_after_and_me4: list[str]
    rule_driven_or_lifted: list[str]
    without_rule_driven_or_lifted: list[str]
    labels: dict[str, tuple[str, ...]]


def _anticipation_group(label: str) -> str:
    text = label.lower()
    if text.startswith(ANTICIPATED):
        return ANTICIPATED
    if text.startswith(SURPRISE):
        return SURPRISE
    return text or "unlabeled"


def pools(
    clusters: Sequence[Cluster], rules: ScoringRules, unavailable_ids: Iterable[str] = ()
) -> Pools:
    skip = set(unavailable_ids)
    primary = clean(clusters, skip)
    me4 = set(_ids(me4_set(primary, rules)))
    text_after = {c.cluster_id for c in primary if c.text_lag}
    rule_after = {c.cluster_id for c in primary if c.rule_lag and not c.text_lag}
    by_rule = {c.cluster_id for c in primary if c.engine_label in (RULE_DRIVEN, RULE_LIFTED)}
    by_group: dict[str, list[str]] = {}
    for c in primary:
        by_group.setdefault(c.event_group, []).append(c.cluster_id)
    other = [c for c in primary if not c.hormuz]
    anticipation: dict[str, list[str]] = {}
    for c in other:
        anticipation.setdefault(_anticipation_group(c.anticipation), []).append(c.cluster_id)

    def keep(drop: set[str]) -> list[str]:
        return [c.cluster_id for c in primary if c.cluster_id not in drop]

    return Pools(
        primary=_ids(primary),
        overlapping=_ids(overlapping_pool(clusters, skip)),
        by_event_group=by_group,
        hormuz=[c.cluster_id for c in primary if c.hormuz],
        other=_ids(other),
        anticipation_in_other=anticipation,
        anticipation_label=f"{TOO_SMALL}; {SCOPE_NOTE}",
        me4=[i for i in _ids(primary) if i in me4],
        without_me4=keep(me4),
        text_after=[i for i in _ids(primary) if i in text_after],
        rule_after=[i for i in _ids(primary) if i in rule_after],
        without_text_after=keep(text_after),
        without_text_after_and_me4=keep(text_after | me4),
        without_text_or_rule_after=keep(text_after | rule_after),
        without_text_or_rule_after_and_me4=keep(text_after | rule_after | me4),
        rule_driven_or_lifted=[i for i in _ids(primary) if i in by_rule],
        without_rule_driven_or_lifted=keep(by_rule),
        labels={c.cluster_id: c.labels() for c in primary if c.labels()},
    )


@dataclass(frozen=True)
class PoolValue:
    clusters: int
    with_value: int
    mean: float | None


def pool_mean(
    ids: Sequence[str],
    values: Mapping[str, float | bool | None],
    transform: Callable[[float | bool], float] = float,
) -> PoolValue:
    """Mean of per-cluster values (for example direction agreement as 0/1) over a pool.

    A cluster whose value is ``None`` (unavailable) is counted but not averaged.
    """
    present = [transform(v) for i in ids if (v := values.get(i)) is not None]
    return PoolValue(
        clusters=len(ids),
        with_value=len(present),
        mean=sum(present) / len(present) if present else None,
    )


def load_cluster_values(
    path: Path, clusters: Sequence[Cluster]
) -> dict[str, dict[str, float | None]]:
    """``cluster_values.csv``: ``cluster_id, measure, value`` (blank value: unavailable).

    Returns measure -> cluster_id -> value. Every cluster id must be in ``clusters``.
    """
    known = {c.cluster_id for c in clusters}
    out: dict[str, dict[str, float | None]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in ("cluster_id", "measure", "value") if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"{path.name}: missing columns {missing}")
        for n, row in enumerate(reader, start=2):
            where = f"{path.name} line {n}"
            cid, measure = row["cluster_id"].strip(), row["measure"].strip()
            if cid not in known:
                raise InputError(f"{where}: unknown cluster {cid!r}")
            if not measure:
                raise InputError(f"{where}: measure is blank")
            raw = row["value"].strip()
            try:
                value = float(raw) if raw else None
            except ValueError as exc:
                raise InputError(f"{where}: value {raw!r} is not a number") from exc
            if value is not None and value != value:
                raise InputError(f"{where}: value is NaN; leave it blank for unavailable")
            bucket = out.setdefault(measure, {})
            if cid in bucket:
                raise InputError(f"{where}: duplicate {measure} for {cid}")
            bucket[cid] = value
    return out


def pool_report(
    clusters: Sequence[Cluster],
    rules: ScoringRules,
    values: Mapping[str, Mapping[str, float | None]] | None = None,
    tm2_unavailable: Iterable[str] = (),
) -> dict[str, object]:
    """ME3, ME4 and ME8 pools as plain data, with each measure's mean over each pool.

    ``tm2_unavailable`` adds the clusters that TM2's January–February window rule
    leaves with fewer than two post-window months
    (:func:`holdout_scoring.jan_feb.tm2_unavailable_clusters`).
    """
    tm2 = sorted(set(tm2_unavailable))
    result = pools(clusters, rules, set(rules.unavailable_clusters) | set(tm2))
    named: dict[str, list[str]] = {
        name: getattr(result, name)
        for name in ("primary", "overlapping", "hormuz", "other", "me4", "without_me4",
                     "text_after", "rule_after", "without_text_after",
                     "without_text_after_and_me4", "without_text_or_rule_after",
                     "without_text_or_rule_after_and_me4", "rule_driven_or_lifted",
                     "without_rule_driven_or_lifted")
    }
    hormuz = set(result.hormuz)
    named["without_rule_driven_or_lifted, hormuz"] = [
        i for i in result.without_rule_driven_or_lifted if i in hormuz]
    named["without_rule_driven_or_lifted, other"] = [
        i for i in result.without_rule_driven_or_lifted if i not in hormuz]
    named |= {f"event_group {g}": ids for g, ids in result.by_event_group.items()}
    named |= {f"other pool, {a}": ids for a, ids in result.anticipation_in_other.items()}
    report: dict[str, object] = {
        "pools": named,
        "anticipation_label": result.anticipation_label,
        "labels": {cid: list(labels) for cid, labels in result.labels.items()},
        "unavailable_clusters": sorted(rules.unavailable_clusters),
        "tm2_unavailable_clusters": tm2,
    }
    if values:
        report["means"] = {
            measure: {name: vars(pool_mean(ids, by_cluster)) for name, ids in named.items()}
            for measure, by_cluster in values.items()
        }
    return report
