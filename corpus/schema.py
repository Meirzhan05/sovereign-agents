"""Corpus record and label vocabulary."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

# Olmo 3's stated training-data cutoff. Later documents form the test holdout (ADR 0031).
CUTOFF = date(2024, 12, 31)

COUNTRIES = ("china", "united_states", "russia", "iran")

# ADR 0031: every document states how its English text came to exist.
ORIGINAL_ENGLISH = "original_english"
OFFICIAL_TRANSLATION = "official_translation"
# The government published the English text itself but marked it "unofficial translation".
UNOFFICIAL_TRANSLATION = "unofficial_translation"
MACHINE_TRANSLATION = "machine_translation"
# The publisher mixes original English with its own renderings of non-English reports and
# does not say which a text is (for example a news agency's English service).
UNKNOWN_ORIGIN = "unknown_origin"
TRANSLATION_STATUSES = (
    ORIGINAL_ENGLISH, OFFICIAL_TRANSLATION, UNOFFICIAL_TRANSLATION, MACHINE_TRANSLATION,
    UNKNOWN_ORIGIN,
)

# Machine-readable license classes, so a build can exclude restricted sources.
PUBLIC_DOMAIN = "public_domain"  # public domain or a CC0 dedication
OPEN = "open"  # attribution-only licenses (CC BY, ODC-By)
SHARE_ALIKE = "share_alike"  # derivatives must keep the license (CC BY-SA)
NON_COMMERCIAL = "non_commercial"  # research or other non-commercial use only
# No clear license: the publisher's statements conflict or none was found. Collected for
# research under the site's terms; leave it out of anything released. The build leaves it
# out unless asked to include it (``--include-terms-unclear``).
TERMS_UNCLEAR = "terms_unclear"
LICENSE_CLASSES = (PUBLIC_DOMAIN, OPEN, SHARE_ALIKE, NON_COMMERCIAL, TERMS_UNCLEAR)

# Text inside a country document that is not the country's own voice. It is kept in
# ``other_speakers`` rather than ``text``, so a later decision can include or exclude it.
JOURNALIST_QUESTION = "journalist_question"
FOREIGN_SPEAKER = "foreign_speaker"
OTHER_DELEGATION = "other_delegation"
OTHER_SPEAKER_ROLES = (JOURNALIST_QUESTION, FOREIGN_SPEAKER, OTHER_DELEGATION)

DATE_PRECISIONS = ("day", "month", "year")


@dataclass
class Document:
    country: str
    source: str
    source_doc_id: str
    url: str
    date: date
    document_type: str
    translation_status: str
    license: str
    license_class: str
    text: str
    date_precision: str = "day"
    language: str = "en"
    title: str = ""
    speaker: str = ""
    translation_note: str = ""
    topics: list[str] = field(default_factory=list)
    other_speakers: list[dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        validate(self)

    @property
    def doc_id(self) -> str:
        digest = hashlib.sha1(f"{self.source}:{self.source_doc_id}".encode()).hexdigest()[:16]
        return f"{self.source}-{digest}"

    def to_record(self) -> dict[str, Any]:
        record = asdict(self)
        record["date"] = self.date.isoformat()
        record["year"] = self.date.year
        record["id"] = self.doc_id
        record["n_words"] = len(self.text.split())
        record["n_other_words"] = sum(len(o["text"].split()) for o in self.other_speakers)
        return {"id": record.pop("id"), **record}


def validate(doc: Document) -> None:
    """Reject records whose required labels are missing or outside the vocabulary."""
    if doc.country not in COUNTRIES:
        raise ValueError(f"unknown country {doc.country!r}")
    if doc.translation_status not in TRANSLATION_STATUSES:
        raise ValueError(f"unknown translation status {doc.translation_status!r}")
    if doc.license_class not in LICENSE_CLASSES:
        raise ValueError(f"unknown license class {doc.license_class!r}")
    for other in doc.other_speakers:
        if other.get("role") not in OTHER_SPEAKER_ROLES or "text" not in other:
            raise ValueError(f"bad other-speaker segment {other!r}")
    if doc.date_precision not in DATE_PRECISIONS:
        raise ValueError(f"unknown date precision {doc.date_precision!r}")
    if doc.language != "en":
        raise ValueError("the training corpus is English only (ADR 0031)")
    if not isinstance(doc.date, date):
        raise ValueError("date must be a datetime.date")
    for name in ("source", "source_doc_id", "document_type", "license"):
        if not getattr(doc, name):
            raise ValueError(f"{name} is required")
