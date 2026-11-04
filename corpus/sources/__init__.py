"""Source readers. Each turns one raw download into labeled ``Document`` records."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from corpus.schema import Document


@dataclass(frozen=True)
class Rejected:
    """A raw item the reader could not turn into a document, with the reason."""

    source_doc_id: str
    reason: str


@dataclass(frozen=True)
class Source:
    name: str
    title: str
    countries: tuple[str, ...]
    landing_url: str
    version: str
    license: str
    license_class: str
    license_url: str
    citation: str
    raw_subdir: str
    read: Callable[[Path], Iterator[Document | Rejected]]
    owner_steps: str = ""
    notes: tuple[str, ...] = field(default_factory=tuple)

    def raw_path(self, raw_root: Path) -> Path:
        return raw_root / self.raw_subdir


def guarded(source_doc_id: str, **fields: Any) -> Document | Rejected:
    """Build one document, turning a malformed raw item into a rejection, not a crash."""
    try:
        return Document(source_doc_id=source_doc_id, **fields)
    except (ValueError, KeyError, TypeError) as error:
        return Rejected(source_doc_id or "<no id>", f"invalid_record_{type(error).__name__}")


def all_sources() -> list[Source]:
    from corpus.sources import cmfa, comai, govinfo, miller, newsroom, ungdc, unsc

    return [
        ungdc.SOURCE,
        unsc.SOURCE,
        comai.KREMLIN,
        comai.MID,
        cmfa.SOURCE,
        govinfo.SOURCE,
        miller.SOURCE,
        newsroom.TEHRAN_TIMES,
        newsroom.MEHR,
    ]
