"""UN Security Council Debates v6 (Schoenfeld et al., Harvard Dataverse, CC0)."""

from __future__ import annotations

import csv
import re
import sys
from collections.abc import Iterator
from pathlib import Path

from corpus.schema import (
    OFFICIAL_TRANSLATION,
    ORIGINAL_ENGLISH,
    OTHER_DELEGATION,
    PUBLIC_DOMAIN,
    Document,
)
from corpus.sources import Rejected, Source, guarded
from corpus.speakers import Label, separate_turns
from corpus.text import clean_text, parse_date

COUNTRY_BY_NAME = {
    "China": "china",
    "Russian Federation": "russia",
    "United States Of America": "united_states",
    "Iran (Islamic Republic of)": "iran",
}
# How each country appears inside a UN speaker label, for example "Mr. Li (China)".
OWN_LABEL_NAMES = {
    "china": ("china",),
    "russia": ("russian federation", "russia"),
    "united_states": ("united states",),
    "iran": ("iran",),
}

# UN verbatim records mark speeches delivered in another language, for example
# "(interpretation from Chinese)" or "(spoke in Russian)".
_INTERPRETATION = re.compile(r"\((?:interpretation from|spoke in) ([A-Za-z]+)[^)]*\)", re.I)
_SPEAKER_LABEL = re.compile(
    r"^(?:The President(?: \([^)]*\))?|[^:\n]{0,250}?\))\s*(?:\((?:interpretation from|spoke in) "
    r"[^)]*\))?\s*:\s*",
    re.I,
)
# A second speaker's label inside a speech file: the upstream split missed a speaker.
_EMBEDDED_LABEL = re.compile(
    r"^((?:Mr|Mrs|Ms|Miss|Sir|Dame|Lord|Lady|Baroness|Prince|Princess|Sheikh|Sheikha|"
    r"Archbishop|Monsignor|Cardinal|Dr|General|Judge)\.?\s[^\n():]{1,80}?"
    r"\(([^()\n]{2,60}(?:\([^()\n]*\))?)\)"
    r"|The President(?: \([^()\n]*\))?)"
    r"\s*(?:\((?:interpretation from|spoke in)[^)]*\))?\s*:\s*",
    re.M,
)


def translation_label(country: str, label: str, own_text: str) -> tuple[str, str]:
    """Status and note from the interpretation markers in the speaker's label and own words.

    Markers anywhere in the speech count, so a speech that switches language part way
    through is labeled a translation. Markers in other speakers' text are not passed in.
    """
    in_label = [m for m in _INTERPRETATION.finditer(label)]
    in_text = [m for m in _INTERPRETATION.finditer(own_text)]
    markers = in_label + in_text
    languages = sorted(
        {m.group(1).capitalize() for m in markers if m.group(1).lower() != "english"}
    )
    if languages:
        spoken = ", ".join(languages)
        if any("provided by the delegation" in m.group(0).lower() for m in markers):
            return OFFICIAL_TRANSLATION, f"Spoke in {spoken}; English text provided by the delegation"
        partly = not any(m.group(1).lower() != "english" for m in in_label)
        how = "partly interpreted" if partly else "interpreted"
        return OFFICIAL_TRANSLATION, f"UN English verbatim record; {how} from {spoken}"
    if country == "united_states":
        return ORIGINAL_ENGLISH, "Delivered in English"
    return ORIGINAL_ENGLISH, "No interpretation marker in the UN record; delivered in English"


def strip_speaker_label(text: str) -> str:
    return _SPEAKER_LABEL.sub("", text, count=1)


def split_embedded(country: str, presidency: bool, body: str) -> tuple[str, list[dict[str, str]]]:
    """Set aside other delegations' speeches that the upstream split left in this file."""
    labels = [Label(m.start(), m.end(), m.group(1).strip()) for m in _EMBEDDED_LABEL.finditer(body)]

    def role_of(speaker: str) -> str | None:
        if speaker.startswith("The President"):
            return None if presidency else OTHER_DELEGATION
        match = re.search(r"\(([^()]*(?:\([^()]*\))?)\)\s*$", speaker)
        named = (match.group(1) if match else speaker).lower()
        if any(name in named for name in OWN_LABEL_NAMES[country]):
            return None
        return OTHER_DELEGATION

    return separate_turns(body, labels, role_of)


def label_speech(
    country: str, presidency: bool, original: str
) -> tuple[str, list[dict[str, str]], str, str]:
    """Own words (label removed), set-aside speeches, translation status and note."""
    label = _SPEAKER_LABEL.match(original)
    body = original[label.end() :] if label else original
    own, others = split_embedded(country, presidency, body)
    status, note = translation_label(country, label.group(0) if label else "", own)
    return own, others, status, note


def read(raw: Path) -> Iterator[Document | Rejected]:
    csv.field_size_limit(sys.maxsize)
    speeches = raw / "extracted" / "speeches"
    with open(raw / "speaker.tsv", newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            country = COUNTRY_BY_NAME.get(row.get("country_org") or "")
            if country is None:
                continue
            filename = row["filename"]
            path = speeches / filename
            if not path.exists():
                yield Rejected(filename, "missing_text_file")
                continue
            day = parse_date(row.get("date"))
            if day is None:
                yield Rejected(filename, "no_date")
                continue
            original = path.read_text(encoding="utf-8", errors="replace")
            presidency = row.get("participanttype", "") == "The President"
            own, others, status, note = label_speech(country, presidency, original)
            symbol = row.get("meeting_symbol") or row.get("document_symbol") or ""
            yield guarded(
                filename,
                country=country,
                source=SOURCE.name,
                url=f"https://undocs.org/{symbol}" if symbol and symbol != "NA" else SOURCE.landing_url,
                date=day,
                document_type="security_council_presidency"
                if presidency
                else "security_council_speech",
                translation_status=status,
                translation_note=note,
                license=SOURCE.license,
                license_class=SOURCE.license_class,
                text=clean_text(own),
                other_speakers=[{**o, "text": clean_text(o["text"])} for o in others],
                title=row.get("topic", ""),
                speaker=row.get("speaker", ""),
            )


SOURCE = Source(
    name="unsc_debates_v6",
    title="UN Security Council Debates v6",
    countries=("china", "russia", "united_states", "iran"),
    landing_url="https://doi.org/10.7910/DVN/KGVSYH",
    version="6.1 (Harvard Dataverse)",
    license="CC0 1.0",
    license_class=PUBLIC_DOMAIN,
    license_url="https://creativecommons.org/publicdomain/zero/1.0/",
    citation=(
        "Schoenfeld, M., Eckhard, S., Patz, R., van Meegdenburg, H., Pires, A. The UN Security "
        "Council Debates. Harvard Dataverse, doi:10.7910/DVN/KGVSYH."
    ),
    raw_subdir="unsc_debates_v6",
    read=read,
    notes=(
        "Speeches by China, Russia, the US and Iran (Iran speaks only as a non-member).",
        "Translation status comes from the UN record's interpretation markers anywhere in "
        "the speaker's own words.",
        "Other delegations' speeches left inside a file by the upstream split are kept in "
        "other_speakers (role other_delegation).",
        "Speeches given as Council President are labeled security_council_presidency.",
    ),
)
