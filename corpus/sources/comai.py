"""Russian state institutions full-text datasets, English parts (Comai 2024, ODC-By 1.0)."""

from __future__ import annotations

import csv
import gzip
import re
import sys
from collections.abc import Iterator
from pathlib import Path

from corpus.schema import (
    NON_COMMERCIAL,
    OFFICIAL_TRANSLATION,
    OPEN,
    UNOFFICIAL_TRANSLATION,
    Document,
)
from corpus.sources import Rejected, Source, guarded
from corpus.speakers import split_run_on
from corpus.text import clean_text, parse_date

_TYPE_BY_TITLE = (
    ("press_briefing", re.compile(r"\bbriefing\b", re.I)),
    ("interview", re.compile(r"\binterview\b", re.I)),
    ("speech", re.compile(r"\b(speech|remarks|address)\b", re.I)),
    ("statement", re.compile(r"\b(statement|comment|declaration)\b", re.I)),
    ("answers_to_questions", re.compile(r"\banswers? to (media )?questions\b", re.I)),
    ("joint_document", re.compile(r"\bjoint\b", re.I)),
    ("message", re.compile(r"\b(message|greetings|condolences|telegram)\b", re.I)),
)


def document_type(prefix: str, url: str, title: str) -> str:
    if "/transcripts/" in url:
        return f"{prefix}_transcript"
    for name, pattern in _TYPE_BY_TITLE:
        if pattern.search(title):
            return f"{prefix}_{name}"
    return f"{prefix}_news"


# The publisher's own marker, at the top of the text or just after a short heading.
_UNOFFICIAL = re.compile(r"^\W{0,3}unofficial translation\W{0,3}\s*", re.I)
_UNOFFICIAL_ANYWHERE = re.compile(r"\bunofficial translation\b", re.I)


def translation_label(text: str, note: str) -> tuple[str, str, str]:
    """Translation status, note and text without a leading "Unofficial translation" marker."""
    if _UNOFFICIAL_ANYWHERE.search(text[:300]):
        return (
            UNOFFICIAL_TRANSLATION,
            note + "; marked 'unofficial translation' by the publisher",
            _UNOFFICIAL.sub("", text, count=1),
        )
    return OFFICIAL_TRANSLATION, note, text


def read_items(
    raw: Path, source: Source, filename: str, prefix: str, note: str
) -> Iterator[Document | Rejected]:
    csv.field_size_limit(sys.maxsize)
    with gzip.open(raw / filename, "rt", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            doc_id = row.get("doc_id", "")
            day = parse_date(row.get("date") or row.get("datetime"))
            if day is None:
                yield Rejected(doc_id, "no_date")
                continue
            status, translation_note, text = translation_label(
                clean_text(row.get("text", "")), note
            )
            # Foreign speakers ("(retranslated)") and reporters' questions are set aside.
            own, others = split_run_on(text)

            yield guarded(
                doc_id,
                country="russia",
                source=source.name,
                url=row.get("url", ""),
                date=day,
                document_type=document_type(prefix, row.get("url", ""), row.get("title", "")),
                translation_status=status,
                translation_note=translation_note,
                license=source.license,
                license_class=source.license_class,
                text=own,
                other_speakers=others,
                title=row.get("title", ""),
                speaker=row.get("persons_name", ""),
            )


KREMLIN: Source = Source(
    name="kremlin_en_comai2024",
    title="Kremlin.ru English (Comai, Russian state institutions datasets 2024)",
    countries=("russia",),
    landing_url="https://doi.org/10.20375/0000-0013-BE18-B",
    version="kremlin.ru_en_2024 (items 1999-12-31 to 2023-12-31)",
    license="CC BY 4.0 (kremlin.ru content); dataset ODC-By 1.0",
    license_class=OPEN,
    license_url="https://opendatacommons.org/licenses/by/1-0/",
    citation=(
        "Comai, G. (2024). Russian state institutions full-text datasets: kremlin.ru_en_2024. "
        "DARIAH-DE Repository, doi:10.20375/0000-0013-BE18-B."
    ),
    raw_subdir="comai_russian_institutions_2024",
    read=lambda raw: read_items(
        raw, KREMLIN, "kremlin.ru_en_2024.csv.gz", "kremlin", "English version published by the Kremlin"
    ),
    notes=("Ends 2023-12-31; 2024 Kremlin texts are still to be collected.",),
)

MID: Source = Source(
    name="mid_en_comai2024",
    title="Russian Foreign Ministry mid.ru English (Comai, Russian state institutions datasets 2024)",
    countries=("russia",),
    landing_url="https://doi.org/10.20375/0000-0013-BE18-B",
    version="mid.ru_en_2024 (items 2003-01-04 to 2023-12-31)",
    license=(
        "mid.ru terms: non-commercial use (including research) with attribution to mid.ru; "
        "dataset ODC-By 1.0"
    ),
    license_class=NON_COMMERCIAL,
    license_url="https://mid.ru/en/using_website_content/",
    citation=(
        "Comai, G. (2024). Russian state institutions full-text datasets: mid.ru_en_2024. "
        "DARIAH-DE Repository, doi:10.20375/0000-0013-BE18-B."
    ),
    raw_subdir="comai_russian_institutions_2024",
    read=lambda raw: read_items(
        raw,
        MID,
        "mid.ru_en_2024.csv.gz",
        "mfa",
        "English version published by the Russian Foreign Ministry",
    ),
    notes=(
        "Non-commercial terms: fine for this research, but limit any public release of "
        "adapters or data.",
        "Ends 2023-12-31; 2024 mid.ru texts are still to be collected.",
    ),
)
