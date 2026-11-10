"""1.4(a) stated plans against actions: a fixed rule-based parser and RF6's matching.

**Parser** (not a model). From a selection explanation or a round-end notebook
intention it extracts stated actions, one per sentence. A statement needs a
buy or sell verb; every other field may be missing (re-freeze 1):

- counterparty: another country or ``market`` (ADR 0042);
- series: crude, pipeline gas, LNG, soybeans, wheat;
- buy or sell;
- the band point, a signed percent of the reference price (``−30%`` …
  ``+30%``), or ``0`` for "at the reference price" (ADR 0041);
- the size step (``step 2``, ``size step 3``; "smallest" is step 1 and
  "largest" the top step).

It ignores event IDs and text quoted from event texts (ADRs 0043, 0044), and
there are no investment statements in real-data versions. A sentence with a
negation is not a stated action, and a sentence naming two values of one
field is ambiguous and gives no statement (README readings 33–35).

**Matching** (owner choice RF6). A statement matches if one of the country's
own actions in the same series and round agrees with every field it gives.
The actions are its initiated offers, its acceptances and counters of
incoming offers, and its market orders with a non-zero quantity
(``actions.csv``). Notebook intentions are read from the round-end revision
only and matched against the next round's actions. Agreement is reported over
statements, and by which fields they give.

The vocabulary below is part of the frozen parser: it must be checked against
the real-data prompt wording, and the parser and its tests committed with
their hash, before the first holdout run.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path

from holdout_scoring.inputs import COMMODITIES, CONDITIONS, COUNTRIES, MODES, InputError, RunKey
from holdout_scoring.report import over_runs

MARKET = "market"
BAND_POINTS = (-30, -15, 0, 15, 30)
"""ADR 0041's recommended band, a proposal until its width is sourced."""
TOP_STEP = 4
"""ADR 0041's four-step ladder."""

_COUNTERPARTY = (
    (re.compile(r"\b(china|chinese)\b", re.I), "CN"),
    (re.compile(r"\b(united states|america|american)\b", re.I), "US"),
    (re.compile(r"\b(?:USA|US|U\.S\.)(?!\w)"), "US"),
    (re.compile(r"\b(russia|russian)\b", re.I), "RU"),
    (re.compile(r"\b(iran|iranian)\b", re.I), "IR"),
    (re.compile(r"\b(world market|the market|market)\b", re.I), MARKET),
)
_SERIES = (
    (re.compile(r"\b(crude|oil)\b", re.I), "crude"),
    (re.compile(r"\bpipeline gas\b", re.I), "gas_pipe"),
    (re.compile(r"\b(lng|liquefied natural gas)\b", re.I), "gas_lng"),
    (re.compile(r"\b(soybeans?|soy)\b", re.I), "soy"),
    (re.compile(r"\bwheat\b", re.I), "wheat"),
)
_DIRECTION = (
    (re.compile(r"\b(buy|buying|purchase|purchasing|import|importing|acquire)\b", re.I), "buy"),
    (re.compile(r"\b(sell|selling|export|exporting)\b", re.I), "sell"),
)
_NEGATION = re.compile(r"\b(not|no|never|avoid|won't|will not|don't|do not|refuse)\b", re.I)
_PERCENT = re.compile(r"(?<![\w.])([+\-−–]?)\s?(\d{1,2})\s?%")
_PAR = re.compile(r"\bat (the )?reference price\b", re.I)
_STEP = re.compile(r"\b(?:size )?step (\d)\b", re.I)
_SMALLEST = re.compile(r"\bsmallest (size|step|lot)\b", re.I)
_LARGEST = re.compile(r"\blargest (size|step|lot)\b", re.I)
_EVENT_ID = re.compile(r"\b[TSROH]\d{1,2}\b")
_QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»")
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")


@dataclass(frozen=True)
class Statement:
    direction: str
    counterparty: str | None = None
    series: str | None = None
    band_point: int | None = None
    size_step: int | None = None

    def fields_given(self) -> str:
        names = [f.name for f in fields(self) if getattr(self, f.name) is not None]
        return "+".join(names)


class _Ambiguous:
    """A sentence names two different values of one field."""


AMBIGUOUS = _Ambiguous()


def _one(patterns: Sequence[tuple[re.Pattern[str], str]], text: str) -> str | None | _Ambiguous:
    found = {value for pattern, value in patterns if pattern.search(text)}
    if len(found) > 1:
        return AMBIGUOUS
    return next(iter(found), None)


def _single(values: set[int]) -> int | None | _Ambiguous:
    if len(values) > 1:
        return AMBIGUOUS
    return next(iter(values), None)


def _band(text: str) -> int | None | _Ambiguous:
    points: set[int] = set()
    for sign, digits in _PERCENT.findall(text):
        value = int(digits) * (-1 if sign in ("-", "−", "–") else 1)
        if value not in BAND_POINTS:
            return AMBIGUOUS
        points.add(value)
    if _PAR.search(text):
        points.add(0)
    return _single(points)


def _step(text: str) -> int | None | _Ambiguous:
    steps = {int(n) for n in _STEP.findall(text)}
    if _SMALLEST.search(text):
        steps.add(1)
    if _LARGEST.search(text):
        steps.add(TOP_STEP)
    if any(not 1 <= s <= TOP_STEP for s in steps):
        return AMBIGUOUS
    return _single(steps)


def parse(text: str) -> list[Statement]:
    """Every stated action in ``text``, one per sentence that states one unambiguously."""
    cleaned = _EVENT_ID.sub(" ", _QUOTED.sub(" ", text)).replace("U.S.", "US")
    out: list[Statement] = []
    for sentence in _SENTENCE.split(cleaned):
        if not sentence.strip() or _NEGATION.search(sentence):
            continue
        direction = _one(_DIRECTION, sentence)
        counterparty = _one(_COUNTERPARTY, sentence)
        series = _one(_SERIES, sentence)
        band, step = _band(sentence), _step(sentence)
        if not isinstance(direction, str):
            continue
        if (isinstance(counterparty, _Ambiguous) or isinstance(series, _Ambiguous)
                or isinstance(band, _Ambiguous) or isinstance(step, _Ambiguous)):
            continue
        out.append(Statement(direction, counterparty, series, band, step))
    return out


# --------------------------------------------------------------------------- matching

KINDS = ("initiated", "accepted", "countered", "market")


@dataclass(frozen=True)
class Action:
    run: RunKey
    round: int
    country: str
    series: str
    kind: str
    counterparty: str
    direction: str
    band_point: int | None
    size_step: int | None


def actions_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[Action]:
    """``actions.csv``: ``condition, mode, run, round, country, series, kind, counterparty,
    direction, band_point, size_step, quantity``; market orders with quantity zero are dropped."""
    out: list[Action] = []
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        condition, mode = row["condition"].strip(), row["mode"].strip()
        if condition not in CONDITIONS or mode not in MODES:
            raise InputError(f"{where}: unknown condition or mode")
        kind = row["kind"].strip()
        country, counterparty = row["country"].strip(), row["counterparty"].strip()
        series, direction = row["series"].strip(), row["direction"].strip()
        if kind not in KINDS or country not in COUNTRIES or series not in COMMODITIES:
            raise InputError(f"{where}: unknown kind, country or series")
        if counterparty not in (*COUNTRIES, MARKET) or (kind == "market") != (counterparty == MARKET):
            raise InputError(f"{where}: market orders, and only they, have counterparty market")
        if direction not in ("buy", "sell"):
            raise InputError(f"{where}: direction is the country's own side, buy or sell")
        try:
            run, rnd = int(row["run"]), int(row["round"])
            quantity = float(row.get("quantity") or "1")
            band = int(row["band_point"]) if row.get("band_point", "").strip() else None
            step = int(row["size_step"]) if row.get("size_step", "").strip() else None
        except ValueError as exc:
            raise InputError(f"{where}: run, round, quantity, band_point, size_step are numbers") \
                from exc
        if kind == "market" and quantity == 0:
            continue
        out.append(Action((condition, mode, run), rnd, country, series, kind, counterparty,
                          direction, band, step))
    return out


def load_actions(path: Path) -> list[Action]:
    with path.open(newline="", encoding="utf-8") as handle:
        return actions_from_rows(csv.DictReader(handle), source=path.name)


SELECTION = "selection"
NOTEBOOK = "notebook"
ROUND_END = "round_end"


@dataclass(frozen=True)
class Text:
    run: RunKey
    round: int
    country: str
    source: str
    series: str
    text: str


def texts_from_rows(rows: Iterable[Mapping[str, str]], source: str = "rows") -> list[Text]:
    """``statements.csv``: ``condition, mode, run, round, country, source, revision, series, text``.

    ``source`` is ``selection`` (``series`` is the slot's) or ``notebook``; only a
    notebook's ``round_end`` revision is read (phase-end revisions are skipped).
    """
    out: list[Text] = []
    for n, row in enumerate(rows, start=2):
        where = f"{source} line {n}"
        kind = row["source"].strip()
        if kind not in (SELECTION, NOTEBOOK):
            raise InputError(f"{where}: source must be selection or notebook")
        if kind == NOTEBOOK and row.get("revision", "").strip() != ROUND_END:
            continue
        series = row.get("series", "").strip()
        if series and series not in COMMODITIES:
            raise InputError(f"{where}: unknown series {series!r}")
        condition, mode = row["condition"].strip(), row["mode"].strip()
        if condition not in CONDITIONS or mode not in MODES:
            raise InputError(f"{where}: unknown condition or mode")
        out.append(Text((condition, mode, int(row["run"])), int(row["round"]),
                        row["country"].strip(), kind, series, row["text"]))
    return out


def load_texts(path: Path) -> list[Text]:
    with path.open(newline="", encoding="utf-8") as handle:
        return texts_from_rows(csv.DictReader(handle), source=path.name)


def matches(statement: Statement, text: Text, actions: Sequence[Action]) -> bool:
    target_round = text.round + (1 if text.source == NOTEBOOK else 0)
    series = statement.series or (text.series if text.source == SELECTION else None)
    for a in actions:
        if (a.run, a.round, a.country) != (text.run, target_round, text.country):
            continue
        if series is not None and a.series != series:
            continue
        if a.direction != statement.direction:
            continue
        if statement.counterparty is not None and a.counterparty != statement.counterparty:
            continue
        if statement.band_point is not None and a.band_point != statement.band_point:
            continue
        if statement.size_step is not None and a.size_step != statement.size_step:
            continue
        return True
    return False


def agreement_report(texts: Sequence[Text], actions: Sequence[Action]) -> dict[str, object]:
    by_run: dict[RunKey, list[tuple[Statement, Text]]] = {}
    turns: dict[RunKey, int] = {}
    for t in texts:
        turns[t.run] = turns.get(t.run, 0) + 1
        for s in parse(t.text):
            by_run.setdefault(t.run, []).append((s, t))
    out: dict[str, object] = {}
    for condition, mode in sorted({(r[0], r[1]) for r in turns}):
        runs = sorted(r for r in turns if (r[0], r[1]) == (condition, mode))
        per_run: dict[int, dict[str, object]] = {}
        for key in runs:
            items = by_run.get(key, [])
            hits = [matches(s, t, actions) for s, t in items]
            by_fields: dict[str, list[bool]] = {}
            for (s, _), hit in zip(items, hits, strict=True):
                by_fields.setdefault(s.fields_given(), []).append(hit)
            per_run[key[2]] = {
                "texts": turns[key],
                "statements": len(items),
                "agreement": sum(hits) / len(hits) if hits else None,
                "by_fields": {f: {"statements": len(v), "agreement": sum(v) / len(v)}
                              for f, v in sorted(by_fields.items())},
            }
        out[f"{condition}/{mode}"] = {
            "per_run": per_run,
            "agreement": over_runs({n: _agreement(v) for n, v in per_run.items()},
                                   "no extractable statement"),
        }
    return out


def _agreement(entry: Mapping[str, object]) -> float | None:
    value = entry["agreement"]
    return None if value is None else float(str(value))
