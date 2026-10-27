"""Miller Center presidential speeches (University of Virginia; public domain)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

from corpus.schema import ORIGINAL_ENGLISH, PUBLIC_DOMAIN, Document
from corpus.sources import Rejected, Source, guarded
from corpus.text import html_to_text, parse_date


def read(raw: Path) -> Iterator[Document | Rejected]:
    for path in sorted((raw / "extracted" / "speeches").glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            yield Rejected(path.stem, "invalid_record_json")
            continue
        doc_id = record.get("doc_name") or path.stem
        day = parse_date(record.get("date"))
        if day is None:
            yield Rejected(doc_id, "no_date")
            continue
        yield guarded(
            doc_id,
            country="united_states",
            source=SOURCE.name,
            url=record.get("url", ""),
            date=day,
            document_type="presidential_speech",
            translation_status=ORIGINAL_ENGLISH,
            license=SOURCE.license,
            license_class=SOURCE.license_class,
            text=html_to_text(record.get("transcript_html") or record.get("transcript") or ""),
            title=record.get("title", ""),
            speaker=record.get("president", ""),
        )


SOURCE = Source(
    name="miller_center_speeches",
    title="Miller Center Presidential Speeches",
    countries=("united_states",),
    landing_url="https://data.millercenter.org/",
    version="miller_center_speeches.tgz (downloaded snapshot)",
    license="Public domain (speeches); cite the Miller Center",
    license_class=PUBLIC_DOMAIN,
    license_url="https://data.millercenter.org/",
    citation=(
        'Miller Center of Public Affairs, University of Virginia. "Presidential Speeches: '
        'Downloadable Data." data.millercenter.org.'
    ),
    raw_subdir="miller_center_speeches",
    read=read,
    notes=("Covers every president since Washington; nothing is filtered by era.",),
)
