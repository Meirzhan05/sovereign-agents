"""Public event texts in version 11 observations (ADR 0044).

A version 11 configuration may carry ``event_texts``: the model-visible fields of
one event-text file (``tradeflows.event_texts.run_entry``) with the file's version
and sha256, recorded in every run (ADR 0044 "Versioning"). This module validates
that entry and builds each round's "Public events" block:

- **Audience (Decision 1, V1):** all four countries see every text.
- **Duration (Decision 2):** an event's current version is its newest whose
  ``shown_from`` month is not after the round's month. Its full text is shown in
  that month and the next, then its one-line entry for six more months, then
  nothing. Each new version starts its own two full months.
- **Where:** one block after the public rules, in every request of the round
  (forecast, selection, responses, market and notebook revisions), because each
  request is built fresh.

Only ``event_id``, ``text`` and ``one_line`` reach a model. The rule mirrors
``tradeflows.event_texts.observation_events``; a test checks that the two agree
on the holdout file in every month.

**Guard (plan 3.7, TM6):** an entry whose file the owner has not frozen may not
cover a run month from 2025 on (no second reader: stage-2 decision A6).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from copy import deepcopy
from typing import Any

from .real_units import check_month, month_range

FULL_ROUNDS = 2  # ADR 0044, Decision 2
RECENT_ROUNDS = 6
FIRST_UNFROZEN_MONTH = "2025-01"
ENTRY_FIELDS = frozenset({"file_version", "sha256", "frozen", "texts"})
TEXT_FIELDS = frozenset({"event_id", "version", "shown_from", "text", "one_line"})
EVENTS_RULE = (
    "Public events lists announcements published by this month: each full text for two months, "
    "then a one-line entry for six more. An event ID beside a closed route, tariff or limit "
    "names the announcement it comes from."
)
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _add_months(month: str, count: int) -> str:
    """``count`` (zero or more) months after ``month``."""
    return month_range(month, count + 1)[-1]


def validate_event_texts(value: Any, run_months: Iterable[str]) -> dict[str, Any]:
    """A plain copy of a valid ``event_texts`` entry; raises ``ValueError``."""
    if not isinstance(value, Mapping) or set(value) != ENTRY_FIELDS:
        raise ValueError(f"event_texts has exactly the fields {sorted(ENTRY_FIELDS)}")
    if not isinstance(value["file_version"], str) or not value["file_version"].strip():
        raise ValueError("event_texts.file_version must name the file's version")
    if not isinstance(value["sha256"], str) or not _SHA256.fullmatch(value["sha256"]):
        raise ValueError("event_texts.sha256 must be a lowercase sha256")
    if not isinstance(value["frozen"], bool):
        raise ValueError("event_texts.frozen must be true or false")
    texts = value["texts"]
    if not isinstance(texts, (list, tuple)):
        raise ValueError("event_texts.texts must be a list")
    versions: dict[str, list[tuple[int, str]]] = {}
    for text in texts:
        if not isinstance(text, Mapping) or set(text) != TEXT_FIELDS:
            raise ValueError(f"an event text has exactly the fields {sorted(TEXT_FIELDS)}")
        event_id, version = text["event_id"], text["version"]
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("an event text needs an event_id")
        if type(version) is not int or version < 1:
            raise ValueError(f"{event_id}: version must be a positive integer")
        check_month(text["shown_from"])
        for name in ("text", "one_line"):
            if not isinstance(text[name], str) or not text[name].strip():
                raise ValueError(f"{event_id} v{version}: {name} must be non-empty text")
        versions.setdefault(event_id, []).append((version, text["shown_from"]))
    for event_id, found in versions.items():
        if [number for number, _ in found] != list(range(1, len(found) + 1)):
            raise ValueError(f"{event_id}: versions must be numbered 1..n in order")
        months = [month for _, month in found]
        if months != sorted(set(months)):
            raise ValueError(f"{event_id}: versions must be shown from increasing months")
    months = list(run_months)
    if not value["frozen"] and any(month >= FIRST_UNFROZEN_MONTH for month in months):
        raise ValueError(
            "event texts whose file the owner has not frozen may not be "
            f"shown in a month from {FIRST_UNFROZEN_MONTH} on (holdout plan 3.7)"
        )
    return {
        "file_version": value["file_version"],
        "sha256": value["sha256"],
        "frozen": value["frozen"],
        "texts": [{key: text[key] for key in sorted(TEXT_FIELDS)} for text in texts],
    }


def public_events(event_texts: Mapping[str, Any] | None, month: str) -> dict[str, Any] | None:
    """The round's "Public events" block, or ``None`` without configured texts."""
    if event_texts is None:
        return None
    check_month(month)
    current: dict[str, Mapping[str, Any]] = {}
    for text in event_texts["texts"]:
        if text["shown_from"] <= month:
            best = current.get(text["event_id"])
            if best is None or text["shown_from"] > best["shown_from"]:
                current[text["event_id"]] = text
    full, recent = [], []
    for event_id in sorted(current):
        text = current[event_id]
        if month <= _add_months(text["shown_from"], FULL_ROUNDS - 1):
            full.append({"event_id": event_id, "text": text["text"]})
        elif month <= _add_months(text["shown_from"], FULL_ROUNDS + RECENT_ROUNDS - 1):
            recent.append({"event_id": event_id, "one_line": text["one_line"]})
    return {"full_texts": deepcopy(full), "recent_events": deepcopy(recent)}
