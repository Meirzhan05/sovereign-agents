"""Neutral control corpus: generic English text dated before the cutoff (ADR 0031).

The neutral adapter is trained with the same recipe and token count as the country
adapters on text that is no country's documents, so the difference between a country
adapter and the neutral adapter separates country content from the effect of
fine-tuning itself (holdout plan 1.2c).

Source: English Wikipedia as dumped on 1 November 2023 (``wikimedia/wikipedia``,
config ``20231101.en``, on Hugging Face), three of its 41 parquet files. Every article's
text is as of that date, so nothing in it can describe 2025 or later. An article enters
the pool when it passes the same checks as the country documents (English, at least
``MIN_WORDS`` words, the holdout-event screen) and two more:

- **Same topic tags.** It is tagged with at least one of the kept topics (trade,
  energy, diplomacy, economy) by the same keyword tagger. Only the tags are matched, not
  their shares: in phase1-v6 diplomacy is 88% of China's tokens but 30% of the neutral
  corpus's, and trade 21% of the neutral corpus against 50% of Russia's.
- **No country.** Its title and text name none of China, the United States, Russia or
  Iran by keyword (``COUNTRY_TERMS``): the countries, their people and former names,
  their capitals and main cities and regions, US states, the dynasties and parties of
  China, and their main leaders of the last century. A keyword
  list cannot rule out every passage about the four, but it leaves out the articles that
  name them.

Trailing reference sections (References, External links, See also ...) are cut.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from corpus.schema import ORIGINAL_ENGLISH, SHARE_ALIKE
from corpus.text import clean_text, is_english, word_count
from corpus.topics import tag_topics

NEUTRAL = "neutral"


@dataclass(frozen=True)
class NeutralSource:
    name: str
    title: str
    landing_url: str
    version: str
    snapshot: date
    license: str
    license_class: str
    license_url: str
    citation: str
    files: dict[str, str]  # file name -> SHA-256 published by the host (Git LFS oid)
    url_template: str
    notes: tuple[str, ...] = ()

    def raw_path(self, raw_root: Path) -> Path:
        return raw_root / self.name


WIKIPEDIA = NeutralSource(
    name="wikipedia_en_20231101",
    title="English Wikipedia, dump of 1 November 2023 (wikimedia/wikipedia, 20231101.en)",
    landing_url="https://huggingface.co/datasets/wikimedia/wikipedia",
    version="20231101.en",
    snapshot=date(2023, 11, 1),
    license="CC BY-SA 4.0 (and GFDL) — Wikipedia article text",
    license_class=SHARE_ALIKE,
    license_url="https://en.wikipedia.org/wiki/Wikipedia:Copyrights",
    citation=(
        "Wikimedia Foundation. Wikimedia Downloads, English Wikipedia dump of 2023-11-01, "
        "as packaged in the Hugging Face dataset wikimedia/wikipedia (config 20231101.en)."
    ),
    files={
        "train-00010-of-00041.parquet":
            "cd8b4e9ee2506ba5f47d552c56e2a7569402a6814d9fa171c0e995e56859e51b",
        "train-00020-of-00041.parquet":
            "79ee06627f4ba2fec056fcd23c077a29238bbcbacc3187e8d1a0b47e663e9c7a",
        "train-00030-of-00041.parquet":
            "1de329963a4aaed0c40d820a564487dc98ef113c8ca6b88b11d495d6a4b98774",
    },
    url_template=(
        "https://huggingface.co/datasets/wikimedia/wikipedia/resolve/main/20231101.en/{file}"
    ),
    notes=(
        "Three of the 41 parquet files (10, 20 and 30), chosen to spread across article "
        "ids; the pool is every article in them that passes the filters.",
        "ShareAlike: derived text or adapters released later must respect CC BY-SA.",
        "Wikipedia is in Olmo 3's pretraining mix, so the control adds subject matter the "
        "base model has seen rather than new facts.",
    ),
)

KEPT_TOPICS = ("trade", "energy", "diplomacy", "economy")

# Names, people, capitals and former names of the four countries, matched as words.
_CHINA = (
    r"china|chinese|sino-?\w*|beijing|peking|prc|taiwan\w*|hong kong|macau|macao|tibet\w*|"
    r"shanghai|shenzhen|guangzhou|cantonese|wuhan|chongqing|chengdu|tianjin|nanjing|"
    r"hangzhou|xi'?an|harbin|xinjiang|uyghurs?|uighurs?|guangdong|sichuan|yunnan|fujian|"
    r"manchuria\w*|inner mongolia|kuomintang|qing|ming dynasty|han dynasty|tang dynasty|"
    r"song dynasty|yuan dynasty|mao zedong|mao tse-tung|chairman mao|deng xiaoping|"
    r"jiang zemin|hu jintao|xi jinping|president xi|li keqiang|zhou enlai|chiang kai-shek|"
    r"communist party of china|chinese communist party"
)
_UNITED_STATES = (
    r"united states|america|american|americans|washington|new york|los angeles|chicago|"
    r"houston|philadelphia|san francisco|boston|seattle|detroit|hollywood|wall street|"
    r"pentagon|white house|alabama|alaska|arizona|arkansas|california|colorado|"
    r"connecticut|delaware|florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|"
    r"kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|"
    r"missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|"
    r"north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|"
    r"south carolina|south dakota|tennessee|texas|utah|vermont|virginia|wisconsin|wyoming|"
    r"puerto rico|roosevelt|truman|eisenhower|kennedy|lyndon johnson|nixon|jimmy carter|"
    r"reagan|clinton|obama|biden|trump|george (?:h\. ?w\. )?bush|george w\. bush|"
    r"blinken|pompeo|kissinger"
)
_RUSSIA = (
    r"russia|russian|russians|moscow|muscovite|kremlin|soviet|soviets|ussr|"
    r"st\.? petersburg|saint petersburg|leningrad|petrograd|siberia\w*|vladivostok|"
    r"novosibirsk|yekaterinburg|chechen\w*|chechnya|tsar\w*|czar\w*|romanov|bolshevik\w*|"
    r"lenin|stalin|khrushchev|brezhnev|andropov|chernenko|gorbachev|yeltsin|putin|"
    r"medvedev|mishustin|lavrov|gazprom|rosneft|lukoil"
)
_IRAN = (
    r"iran|iranian|iranians|tehran|persia|persian|persians|isfahan|esfahan|shiraz|mashhad|"
    r"tabriz|khuzestan|qom|khomeini|khamenei|rafsanjani|khatami|ahmadinejad|rouhani|"
    r"raisi|pezeshkian|zarif|araghchi|irgc|revolutionary guards?|pahlavi|shah of iran"
)
COUNTRY_TERMS = re.compile(
    rf"\b(?:{_CHINA}|{_UNITED_STATES}|{_RUSSIA}|{_IRAN})\b", re.IGNORECASE
)
# Abbreviations of the United States, matched case-sensitively ("US", not "us"), with
# the spaced form "U. S." and "Xi" as a name (capitalized, so not the Greek letter).
US_ABBREVIATIONS = re.compile(
    r"(?<![\w.])(?:U\.\s?S\.(?:\s?A\.?)?|USA|US)(?![\w])|\bXi\b(?! \()"
)

_TAIL_HEADINGS = re.compile(
    r"^(?:references|external links|see also|further reading|notes|bibliography|sources|"
    r"citations|footnotes|notes and references|works cited)\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def strip_tail(text: str) -> str:
    """Cut the article at its first trailing reference-style heading."""
    match = _TAIL_HEADINGS.search(text)
    return text[: match.start()] if match else text


def names_a_country(text: str) -> bool:
    return bool(COUNTRY_TERMS.search(text) or US_ABBREVIATIONS.search(text))


def article_record(source: NeutralSource, row: dict[str, Any]) -> dict[str, Any]:
    text = clean_text(strip_tail(str(row.get("text") or "")))
    page = str(row.get("id") or "")
    return {
        "id": f"{source.name}-{page}",
        "country": NEUTRAL,
        "source": source.name,
        "source_doc_id": page,
        "url": str(row.get("url") or ""),
        "date": source.snapshot.isoformat(),
        "date_precision": "day",
        "year": source.snapshot.year,
        "document_type": "encyclopedia_article",
        "language": "en",
        "translation_status": ORIGINAL_ENGLISH,
        "translation_note": "",
        "license": source.license,
        "license_class": source.license_class,
        "title": str(row.get("title") or ""),
        "speaker": "",
        "text": text,
        "topics": tag_topics(text),
        "other_speakers": [],
        "n_words": word_count(text),
        "n_other_words": 0,
    }


def iter_rows(path: Path) -> Iterator[dict[str, Any]]:
    import pyarrow.parquet as pq  # only the neutral build needs it

    handle = pq.ParquetFile(path)
    for group in range(handle.num_row_groups):
        yield from handle.read_row_group(group, columns=["id", "url", "title", "text"]).to_pylist()


def read_pool(
    source: NeutralSource, raw_root: Path, min_words: int, counts: Counter[str]
) -> Iterator[dict[str, Any]]:
    """Articles that pass every filter except the holdout-event screen (done by the
    caller with the country documents' screen), with a drop count per reason."""
    folder = source.raw_path(raw_root)
    for name in sorted(source.files):
        path = folder / name
        if not path.exists():
            raise FileNotFoundError(path)
        for row in iter_rows(path):
            counts["read"] += 1
            record = article_record(source, row)
            if not record["source_doc_id"]:
                counts["dropped_no_id"] += 1
            elif record["n_words"] < min_words:
                counts["dropped_too_short"] += 1
            elif not set(KEPT_TOPICS) & set(record["topics"]):
                counts["dropped_off_topic"] += 1
            elif names_a_country(record["title"] + "\n" + record["text"]):
                counts["dropped_names_a_country"] += 1
            elif not is_english(record["text"]):
                counts["dropped_not_english"] += 1
            else:
                counts["passed_filters"] += 1
                yield record
