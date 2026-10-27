"""UN General Debate Corpus v14 (Jankin, Baturo, Dasandi; Harvard Dataverse, CC0).

The download sits behind a short Dataverse guestbook form that the owner fills in.
"""

from __future__ import annotations

import re
import tarfile
from collections.abc import Iterator
from datetime import date
from pathlib import Path

from corpus.schema import OFFICIAL_TRANSLATION, ORIGINAL_ENGLISH, PUBLIC_DOMAIN, Document
from corpus.sources import Rejected, Source, guarded
from corpus.text import clean_text

COUNTRY_BY_CODE = {"USA": "united_states", "CHN": "china", "RUS": "russia", "IRN": "iran"}
_MEMBER = re.compile(r"(?:^|/)([A-Z]{3})_(\d+)_(\d{4})\.txt$")

# China's UN seat, and the CHN code, belonged to the Republic of China until Resolution
# 2758 of 25 October 1971. The 26th session's general debate (September-October 1971)
# came before it, so the first PRC general debate speech is in session 27 (1972).
PRC_FIRST_YEAR = 1972


def _archives(raw: Path) -> list[Path]:
    return sorted(raw.glob("*.tar.gz")) + sorted(raw.glob("*.tgz"))


def read(raw: Path) -> Iterator[Document | Rejected]:
    for archive in _archives(raw):
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                match = _MEMBER.search(member.name)
                if not member.isfile() or match is None:
                    continue
                code, session, year_text = match.groups()
                country = COUNTRY_BY_CODE.get(code)
                if country is None:
                    continue
                year = int(year_text)
                source_id = f"{code}_{session}_{year}"
                if code == "CHN" and year < PRC_FIRST_YEAR:
                    yield Rejected(source_id, "republic_of_china_seat")
                    continue
                handle = tar.extractfile(member)
                if handle is None:
                    continue
                text = handle.read().decode("utf-8", errors="replace")
                if country == "united_states":
                    status, note = ORIGINAL_ENGLISH, "Delivered in English"
                else:
                    status, note = (
                        OFFICIAL_TRANSLATION,
                        "English text as published by the UN; the corpus does not record the "
                        "delivery language, so a speech delivered in English is also labeled here",
                    )
                speaker_state = "USSR" if code == "RUS" and year < 1992 else ""
                yield guarded(
                    source_id,
                    country=country,
                    source=SOURCE.name,
                    url=SOURCE.landing_url,
                    date=date(year, 1, 1),
                    date_precision="year",
                    document_type="un_general_debate_speech",
                    translation_status=status,
                    translation_note=note,
                    license=SOURCE.license,
                    license_class=SOURCE.license_class,
                    text=clean_text(text),
                    title=f"UN General Debate, session {session} ({year})"
                    + (f", {speaker_state}" if speaker_state else ""),
                )


SOURCE = Source(
    name="ungdc_v14",
    title="UN General Debate Corpus v14 (1946-2025)",
    countries=("china", "russia", "united_states", "iran"),
    landing_url="https://doi.org/10.7910/DVN/0TJX8Y",
    version="14.0 (Harvard Dataverse)",
    license="CC0 1.0",
    license_class=PUBLIC_DOMAIN,
    license_url="https://creativecommons.org/publicdomain/zero/1.0/",
    citation=(
        "Jankin, S., Baturo, A., Dasandi, N. United Nations General Debate Corpus 1946-2025. "
        "Harvard Dataverse, doi:10.7910/DVN/0TJX8Y."
    ),
    raw_subdir="ungdc_v14",
    read=read,
    owner_steps=(
        "Open https://doi.org/10.7910/DVN/0TJX8Y, click Access Dataset > Download for "
        "UNGDC_1946-2025.tar.gz, fill in the guestbook form, and save the file as "
        "<data root>/raw/ungdc_v14/UNGDC_1946-2025.tar.gz."
    ),
    notes=(
        "One speech per country per year; dates have year precision (stored as January 1).",
        "CHN up to 1971 (session 26) is the Republic of China and is rejected; RUS before "
        "1992 is the USSR.",
        "Reader is tested on a synthetic archive only until the real file is downloaded.",
    ),
)
