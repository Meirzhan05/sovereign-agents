"""Holdout-event screen: find training documents that describe a holdout event.

Every document in the corpus is dated no later than the cutoff, but a pre-cutoff text
can still describe something scheduled for after it (a tariff "to take effect on
February 1, 2025", the EU's 16th package "expected in February"). Two checks, both on
the title, the country's own text and the set-aside other speakers' text:

1. **Phrase scan** (holdout plan 3.5). The phrase lists in ``PHRASE_FILES``
   (``phrases-v1.json`` and ``phrases-v2.json``) name the holdout events' official
   titles, new entities and numeric terms. A match on a decisive phrase marks the
   document; the lists' generic phrases (``snapback``, ``135 oil tankers`` ...) are
   counted but do not decide on their own, as the plan says. Matching ignores case,
   treats any run of whitespace as one space and straight and curly quotes alike, and
   finds an executive order however it is written (``Executive Order No. 14195``,
   ``E.O. 14195``, ``EO 14195``).
2. **Scheduled-event check.** The rule sets of ``probes/event_scan.py`` (``RULE_SETS``:
   the events themselves, their pre-cutoff signals and their January-June 2025 signals)
   describe each one as term groups that must occur within ``WINDOW`` characters. A rule
   marks a document only when a date after the cutoff also falls in that window: a later
   year (``FUTURE_YEAR``: ``2025``, ``FY2025``, ``FY25``, ``2024-25``, ``2024/25``, or the
   Solar Hijri year 1404 or later, which begins on 21 March 2025), or, in a document whose
   date may fall in the cutoff year's second half, a relative reference such as "next
   year", "president-elect", "second term" or "January 20". A year- or month-precision
   date counts at the end of its interval, so a 2024 General Debate speech dated
   2024-01-01 is read as late 2024. A 2019 statement about "maximum pressure" or a 2012
   threat to close Hormuz is history before the cutoff and is kept; "snapback before
   October 2025" is not.

Limits: the scheduled check needs a later date next to the event's terms, so a page
misdated to an earlier year that describes a holdout event without any date is caught
only if it uses one of the listed phrases verbatim (up to case, spacing and quotes).

Each hit records the check, the phrase or rule, the events it bears on (from
``tradeflows/holdout_events.json``) and the text around it, so every drop can be read.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from corpus.schema import CUTOFF
from probes.event_scan import RULE_SETS, RULES, SIGNAL_SETS, WINDOW, compile_rules, match_rule

REPO = Path(__file__).resolve().parent.parent
PROBE_SET = REPO / "docs" / "research" / "probe-set"
PHRASE_FILES = (PROBE_SET / "phrases-v1.json", PROBE_SET / "phrases-v2.json")
EVENTS_FILE = REPO / "tradeflows" / "holdout_events.json"
RULES_FILE = REPO / "probes" / "event_scan.py"
SNIPPET_CHARS = 200


def _future_year_pattern(cutoff: date = CUTOFF) -> str:
    """Years after the cutoff as they are written: 2025, FY2025, FY25, 2024-25, 2024/25,
    and Solar Hijri years that begin after the cutoff (1404 begins on 21 March 2025)."""
    first = cutoff.year + 1
    years = "|".join(str(y) for y in range(first, 2100))
    short = "|".join(f"{y % 100:02d}" for y in range(first, 2100))
    hijri_first = cutoff.year - 620  # Solar Hijri year N begins in March of N + 621
    hijri = "|".join(str(y) for y in range(hijri_first, hijri_first + 16))
    return (
        rf"(?<![\w.])(?:{years})(?!\w)"
        rf"|\bfy\s?'?(?:20)?(?:{short})\b"
        rf"|\b20\d\d\s?[-–/]\s?(?:20)?(?:{short})\b"
        rf"|(?<![\w.,])(?:{hijri})(?![\w,])"
    )


FUTURE_YEAR = _future_year_pattern()
# Relative references to the months after the cutoff, used only in documents whose date
# may fall in the cutoff year's second half (where "next year" means the year after it).
FUTURE_RELATIVE = (
    r"next year|coming year|president[- ]elect|incoming (?:\w+ )?administration|"
    r"new (?:us |u\.s\. |american )?administration|second (?:trump )?term|trump 2\.0|"
    r"returns? to the white house|returning to the white house|inaugurat\w*|takes office|"
    r"january 20(?:th)?\b|\b20 january|first day in office"
)
RELATIVE_FROM = date(CUTOFF.year, 7, 1)

_QUOTES = "'‘’ʼ`"
_DOUBLE_QUOTES = "\"“”"
_EXECUTIVE_ORDER = re.compile(r"^(?:executive order|eo)\s+(\d+)$")


@dataclass(frozen=True)
class Hit:
    check: str  # "phrase" or "scheduled"
    key: str  # the phrase, or "<rule set>:<event or signal>#<rule index>"
    events: tuple[str, ...]
    decisive: bool
    snippet: str

    def to_record(self) -> dict[str, Any]:
        return {"check": self.check, "key": self.key, "events": list(self.events),
                "decisive": self.decisive, "snippet": self.snippet}


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def period_end(day: date, precision: str = "day") -> date:
    """The last day a date of this precision can stand for."""
    if precision == "year":
        return date(day.year, 12, 31)
    if precision == "month":
        return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
    return day


def normal_key(phrase: str) -> str:
    """The phrase as it is reported: lower case, quotes straightened, spaces collapsed."""
    text = phrase.lower()
    for quote in _QUOTES:
        text = text.replace(quote, "'")
    for quote in _DOUBLE_QUOTES:
        text = text.replace(quote, '"')
    return " ".join(text.split())


def phrase_pattern(phrase: str) -> str:
    """A regex for the phrase that tolerates spacing, quote style and EO spellings."""
    key = normal_key(phrase)
    order = _EXECUTIVE_ORDER.match(key)
    if order:
        return (r"(?:executive\s+order|e\.\s?o\.|\beo)\s*(?:no\.?\s*|number\s+)?"
                + order.group(1) + r"\b")
    parts = []
    for char in key:
        if char == " ":
            parts.append(r"\s+")
        elif char == "'":
            parts.append("[" + re.escape(_QUOTES) + "]")
        elif char == '"':
            parts.append("[" + re.escape(_DOUBLE_QUOTES) + "]")
        else:
            parts.append(re.escape(char))
    return "".join(parts)


def _snippet(text: str, start: int, end: int) -> str:
    return " ".join(text[max(0, start - SNIPPET_CHARS): end + SNIPPET_CHARS].split())


class Screen:
    """The two checks, compiled once."""

    def __init__(
        self,
        phrases: Sequence[str],
        generic: Iterable[str],
        rule_sets: dict[str, dict[str, list[list[str]]]],
        rule_events: dict[str, dict[str, list[str]]],
        window: int = WINDOW,
    ) -> None:
        self.generic = {normal_key(p) for p in generic}
        keys = sorted({normal_key(p) for p in phrases}, key=lambda p: (-len(p), p))
        self.phrases = keys
        self._phrases = [(key, re.compile(phrase_pattern(key), re.I)) for key in keys]
        self._any_phrase = (re.compile("|".join(f"(?:{phrase_pattern(k)})" for k in keys), re.I)
                            if keys else None)
        self.window = window
        self._year = re.compile(FUTURE_YEAR, re.I)
        self._relative = re.compile(FUTURE_RELATIVE, re.I)
        self._either = re.compile(f"(?:{FUTURE_YEAR})|(?:{FUTURE_RELATIVE})", re.I)
        self.rules = {
            (name, key, index): rule
            for name, rules in rule_sets.items()
            for key, compiled in compile_rules(rules).items()
            for index, rule in enumerate(compiled)
        }
        self.rule_events = rule_events

    @classmethod
    def default(cls) -> Screen:
        phrases: list[str] = []
        generic: list[str] = []
        for path in PHRASE_FILES:
            data = json.loads(path.read_text(encoding="utf-8"))
            phrases += data["phrases"]
            generic += data.get("generic", [])
        events = {"events": {event: [event] for event in RULES}, **SIGNAL_SETS}
        return cls(phrases, generic, RULE_SETS, events)

    def describe(self) -> dict[str, Any]:
        return {
            "phrase_files": {str(p.relative_to(REPO)): file_sha256(p) for p in PHRASE_FILES},
            "rules_file": str(RULES_FILE.relative_to(REPO)),
            "rules_sha256": file_sha256(RULES_FILE),
            "rule_sets": sorted({name for name, _, _ in self.rules}),
            "decisive_phrases": len([p for p in self.phrases if p not in self.generic]),
            "generic_phrases": sorted(self.generic),
            "rules": len(self.rules),
            "window_chars": self.window,
            "future_year": FUTURE_YEAR,
            "future_relative": FUTURE_RELATIVE,
            "relative_from": RELATIVE_FROM.isoformat(),
        }

    def _phrase_hits(self, text: str) -> list[Hit]:
        if self._any_phrase is None or not self._any_phrase.search(text):
            return []
        hits = []
        for key, pattern in self._phrases:
            match = pattern.search(text)
            if match:
                hits.append(Hit("phrase", key, (), key not in self.generic,
                                _snippet(text, match.start(), match.end())))
        return hits

    def scan(self, text: str, day: date, precision: str = "day") -> list[Hit]:
        hits = self._phrase_hits(text)
        future = self._either if period_end(day, precision) >= RELATIVE_FROM else self._year
        if not future.search(text):
            return hits
        for (name, key, index), rule in self.rules.items():
            if not all(term.search(text) for term in rule):
                continue
            start = match_rule(text, [*rule, future], self.window)
            if start is not None:
                events = tuple(self.rule_events.get(name, {}).get(key, []))
                hits.append(Hit("scheduled", f"{name}:{key}#{index}", events, True,
                                _snippet(text, start, start + 1)))
        return hits


def record_text(record: dict[str, Any]) -> str:
    """Everything in a record a model could read: title, own text and other speakers."""
    parts = [record.get("title") or "", record.get("text") or ""]
    parts += [segment.get("text", "") for segment in record.get("other_speakers") or []]
    return "\n".join(part for part in parts if part)


def event_ids() -> set[str]:
    data = json.loads(EVENTS_FILE.read_text(encoding="utf-8"))
    return {event["id"] for event in data["events"]}


def rule_covered_events() -> set[str]:
    named = set(RULES)
    for signals in SIGNAL_SETS.values():
        named |= {event for events in signals.values() for event in events}
    return named


def phrase_covered_events() -> set[str]:
    """Events a phrase file lists phrases for by name (phrases-v1 has no per-event keys)."""
    named: set[str] = set()
    for path in PHRASE_FILES:
        named |= set(json.loads(path.read_text(encoding="utf-8")).get("events", {}))
    return named


def unknown_events() -> list[str]:
    """Event ids the rules or phrase files name that the holdout event table does not have."""
    return sorted((rule_covered_events() | phrase_covered_events()) - event_ids())


def events_without_rule() -> list[str]:
    """Holdout events no scheduled-event rule bears on."""
    return sorted(event_ids() - rule_covered_events())


def events_with_phrases_only() -> list[str]:
    """Holdout events that phrases-v2 covers by name but no rule bears on."""
    return sorted((event_ids() - rule_covered_events()) & phrase_covered_events())
