"""Neutral control corpus: generic English text dated before the cutoff (ADR 0031).

The neutral adapter is trained with the same recipe and token count as the country
adapters on text that is no country's documents, so the difference between a country
adapter and the neutral adapter separates country content from the effect of
fine-tuning itself (holdout plan 1.2c).

Source: English Wikipedia as dumped on 1 November 2023 (``wikimedia/wikipedia``,
config ``20231101.en``, on Hugging Face), all 41 of its parquet files (phase1-v5 and
phase1-v6 read three). Every article's text is as of that date, so nothing in it can
describe 2025 or later. An article enters the pool when it passes the same checks as
the country documents (English, at least ``MIN_WORDS`` words, the holdout-event screen)
and two more:

- **Same topic tags.** It is tagged with at least one of the kept topics (trade,
  energy, diplomacy, economy) by the same keyword tagger. From phase1-v7 the sample
  also matches the country corpora's topic shares (owner decision B4, November 12,
  2026; ``corpus/training.py``): in phase1-v6, which matched only the tags, diplomacy
  was 88% of China's tokens but 30% of the neutral corpus's.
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
from concurrent.futures import ProcessPoolExecutor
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


WIKIPEDIA_SHA256 = (
    "382e7f6f09e488b24793a7f7cfc659879d5a22da2cf2efec6491665f0c019677",
    "6cd57a5825312ca966313d4a1b614690b5c4fb53cee9b124bc0e999977eb36cf",
    "b18674f163d4f106e43396fd58412a79b80a418c72bb728c20af439e7ca4d5b7",
    "0b8a6f452f5ef59d0986a067f70110feb16d7c1d281ba2db0b3df32933618fcc",
    "1424300f113c13ee022b7929185fa4f7e20c6195ba563d728e8a3dc47c8e9aba",
    "220d31bb222ba2d449c845733622a6a2b7a89db3e28b24bfcb3a9bb3e52c6c8d",
    "b8becbe9989a2c63f129a707a4674a84fb093c163673b1f4ce97afbf5306f04c",
    "adebba8b075444923ba42ed6214fe205efc756c773f440d98cbdd88a33597c2c",
    "905f959921ab8de07e7ce238d7c9ef33bd597585a17a99c3ba00163b25002bef",
    "465bd99719b0f2d1974402b7922a7a66399675dc6218a0a40057e0512592c07b",
    "cd8b4e9ee2506ba5f47d552c56e2a7569402a6814d9fa171c0e995e56859e51b",
    "881e8efe6dbaddd34791fdc2158123ed344c436263b9052a0d659418fff89c3a",
    "d33835c5e69d5f2464cab1ad70b998ec37e084ea0c0ef9f837fac4a9bb030860",
    "9abcab8c808952dc6a4822da1591db51de980a792ed37acd3bd243ebd99d200e",
    "7419912e150b17ce395ea039620c21a7e1cb54731c7c2fd2ccbbed56674eeccd",
    "1d11ff44d5579dbb9e1976330cdf70ec8b04a7a5dfe4113916b71551fb3cf715",
    "e559da89b795e365bc1d1bb87576d1a5478c346cf37eb06159caf9579fe1e54e",
    "216cd1e4921cc884ebdaed94b61d3e15560f502f73752f3694ed05e6347a6562",
    "64fb53939ab6aae24299cdafa2ce88e115d91930be35609b2dcfc1fc3b9f85eb",
    "99c23125b0dd115d68f4a921376880e307bdfcbf3bfd66ae4ed90e853e1dadac",
    "79ee06627f4ba2fec056fcd23c077a29238bbcbacc3187e8d1a0b47e663e9c7a",
    "e9f695672d916793439d8f48893ecde94c61b0eb038a0034c4e1f1f194205979",
    "50ba80435bf2fd0b818533a1ca3118454a3ae275dc2250e0b68dc852dd03f3d2",
    "b722b7e4039c65382286b6aa5a35f9a4c5d3536b758c346a94af7a2a692cc6bb",
    "eb9818bff41110829f39f8100aee5936cf6088c72a5925c2b08bcd3c37ac0170",
    "fed7d34add9b161745dd2677ff3c5f782a471f433bae80c59933e9b68225be93",
    "ffffb7d303ef78b47c4c835211b35f6052ffa2d5998e3f65d69bb7fe512ee69c",
    "1f0c7bcaf2aeb9765a981c8911b95ab3a9e50456bbad64e50e722a53b8608ccc",
    "10589a39188af404fa458da252df7dcf22c6f6395a1501d9243ef56ce4c3c148",
    "8f24c4250d69dbee36962d587cac632098635fa78e8705db140cce68928bb9d3",
    "1de329963a4aaed0c40d820a564487dc98ef113c8ca6b88b11d495d6a4b98774",
    "55e58e33710b9326e1ce3aab1319377afd9ce18df089b08aba2ab9286228666e",
    "354c4d35fa089351ed4ec1622fd8930f309dddd3dccbf411e4dd8a52eff638d4",
    "a5140a1c80805d599b791fbd668d0f49972eecf0cd2d863cede53013f52e0900",
    "298528554e93a3fae9f694087a7376b70be223084b2739ef9488418202a948ab",
    "460ab2f5a2da091e310d0f86c461a73f22b189f22ac7115e4708a5da9baf4d1c",
    "7385c9f0482cd592578c1c22c5eaaad8bc3013bec4e3bfe394b441dc728f78a9",
    "f2f7718efc3165ed599ec0d99fef07b98ec4dd0da902ffc330dd5c75016240cb",
    "16ff05ab829cb9c983db14b7f77a677d279f8120571e67b2793735851b71ae89",
    "63a0be9b1b458b834428c897e37a6e2643e0c33dd4ac08a994f3b3dbeee124e1",
    "fed6addb1da9364fcf42c6953539eecc21bbc2cf3cd33743684e6872ce6c468a",
)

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
    # All 41 parquet files of the dump (phase1-v7); phase1-v5 and -v6 used files 10, 20
    # and 30 only. SHA-256 as published by the host (Git LFS oid).
    files={f"train-{i:05d}-of-00041.parquet": digest
           for i, digest in enumerate(WIKIPEDIA_SHA256)},
    url_template=(
        "https://huggingface.co/datasets/wikimedia/wikipedia/resolve/main/20231101.en/{file}"
    ),
    notes=(
        "All 41 parquet files of the dump (11.6 GB); the pool is every article in them that "
        "passes the filters. phase1-v5 and phase1-v6 read files 10, 20 and 30 only; the "
        "whole dump is needed to match the country corpora's topic shares (owner decision "
        "B4, November 12, 2026), because few articles that name none of the four countries "
        "carry all four topic tags.",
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


def _read_file(job: tuple[NeutralSource, Path, int]) -> tuple[list[dict[str, Any]], Counter[str]]:
    """One parquet file's articles that pass every pool filter, with drop counts."""
    source, path, min_words = job
    counts: Counter[str] = Counter()
    kept: list[dict[str, Any]] = []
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
            kept.append(record)
    return kept, counts


def read_pool(
    source: NeutralSource, raw_root: Path, min_words: int, counts: Counter[str],
    workers: int = 1,
) -> Iterator[dict[str, Any]]:
    """Articles that pass every filter except the holdout-event screen (done by the
    caller with the country documents' screen), with a drop count per reason. Files are
    read in name order (in ``workers`` processes when more than one), so the result does
    not depend on ``workers``."""
    folder = source.raw_path(raw_root)
    paths = [folder / name for name in sorted(source.files)]
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
    jobs = [(source, path, min_words) for path in paths]
    if workers <= 1 or len(jobs) <= 1:
        results: Iterator[tuple[list[dict[str, Any]], Counter[str]]] = map(_read_file, jobs)
        for kept, file_counts in results:
            counts.update(file_counts)
            yield from kept
        return
    with ProcessPoolExecutor(min(workers, len(jobs))) as pool:
        for kept, file_counts in pool.map(_read_file, jobs):
            counts.update(file_counts)
            yield from kept
