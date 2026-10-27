"""Chinese Foreign Ministry press conferences, CMFA PressCon v6 (Mochtak and Turcsanyi, CC BY-SA 4.0)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

from corpus.schema import JOURNALIST_QUESTION, OFFICIAL_TRANSLATION, SHARE_ALIKE, Document
from corpus.sources import Rejected, Source, guarded
from corpus.text import clean_text, parse_date
from corpus.xlsx import iter_rows

_MONTHS = {
    name: number
    for number, name in enumerate(
        (
            "January", "February", "March", "April", "May", "June", "July", "August",
            "September", "October", "November", "December",
        ),
        start=1,
    )
}


def row_date(row: dict[str, str]) -> tuple[date | None, str]:
    """The press conference date and its precision; a few 2004 rows give only the year."""
    try:
        return date(int(row["year"]), _MONTHS[row["month"].strip()], int(row["day"])), "day"
    except (KeyError, ValueError):
        pass
    day = parse_date(row.get("date"))
    if day is not None:
        return day, "day"
    try:
        return date(int(row["year"]), 1, 1), "year"
    except (KeyError, ValueError):
        return None, "day"


def read(raw: Path) -> Iterator[Document | Rejected]:
    for row in iter_rows(raw / "CMFA_PressCon_v6.xlsx"):
        doc_id = row.get("id") or row.get("id_split") or ""
        day, precision = row_date(row)
        if day is None:
            yield Rejected(doc_id, "no_date")
            continue
        question = clean_text(row.get("question", ""))
        answer = clean_text(row.get("answer", ""))
        if not answer:
            yield Rejected(doc_id, "empty_answer")
            continue
        # The journalist's question is not China's voice: it is kept beside the answer.
        asked_by = row.get("who_asked", "").strip()
        others = (
            [{
                "role": JOURNALIST_QUESTION,
                "speaker": "" if asked_by in {"", "-"} else asked_by,
                "text": question,
            }]
            if question
            else []
        )
        yield guarded(
            doc_id,
            country="china",
            source=SOURCE.name,
            url=row.get("link", ""),
            date=day,
            date_precision=precision,
            document_type="press_conference_qa",
            translation_status=OFFICIAL_TRANSLATION,
            translation_note=(
                "English transcript published by the Chinese Foreign Ministry; the "
                "spokesperson's answer, with the journalist's question in other_speakers"
            ),
            license=SOURCE.license,
            license_class=SOURCE.license_class,
            text=answer,
            other_speakers=others,
            speaker=row.get("spokesperson", ""),
        )


SOURCE = Source(
    name="cmfa_presscon_v6",
    title="Chinese Ministry of Foreign Affairs Press Conferences Corpus (CMFA PressCon) v6",
    countries=("china",),
    landing_url="https://doi.org/10.7910/DVN/BAKGET",
    version="6 (10 January 2026; press conferences 2002-10-15 to 2025-12-31)",
    license="CC BY-SA 4.0",
    license_class=SHARE_ALIKE,
    license_url="https://creativecommons.org/licenses/by-sa/4.0/",
    citation=(
        "Mochtak, M., Turcsanyi, R. Q. Chinese Ministry of Foreign Affairs Press Conferences "
        "Corpus (CMFA PressCon). Harvard Dataverse, doi:10.7910/DVN/BAKGET."
    ),
    raw_subdir="cmfa_presscon_v6",
    read=read,
    notes=(
        "One document per question/answer pair; text is the answer, the journalist's "
        "question is kept in other_speakers (role journalist_question).",
        "ShareAlike: a redistributed derivative dataset must keep CC BY-SA.",
    ),
)
