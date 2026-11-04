"""Balance tables: words per country, per source, per year and per translation status.

Counts are whitespace-separated words. Olmo 3 tokenizer counts come later, on the
server; as a rough guide English prose runs about 1.3 tokens per word.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from corpus.schema import (
    COUNTRIES,
    LICENSE_CLASSES,
    OTHER_SPEAKER_ROLES,
    TERMS_UNCLEAR,
    TRANSLATION_STATUSES,
)

LABELS = {"china": "China", "united_states": "United States", "russia": "Russia", "iran": "Iran"}
FIRST_YEAR_ROW = 1990


def measure(paths: dict[str, Path]) -> dict[str, Any]:
    """Tables from the per-country JSONL files (``paths`` maps country to file)."""
    words: dict[str, int] = {c: 0 for c in COUNTRIES}
    docs: dict[str, int] = {c: 0 for c in COUNTRIES}
    by_source: dict[str, dict[str, list[int]]] = {c: defaultdict(lambda: [0, 0]) for c in COUNTRIES}
    by_year: dict[str, dict[int, int]] = {c: defaultdict(int) for c in COUNTRIES}
    by_status: dict[str, dict[str, int]] = {c: defaultdict(int) for c in COUNTRIES}
    by_topic: dict[str, dict[str, int]] = {c: defaultdict(int) for c in COUNTRIES}
    by_license: dict[str, dict[str, int]] = {c: defaultdict(int) for c in COUNTRIES}
    other: dict[str, dict[str, int]] = {c: defaultdict(int) for c in COUNTRIES}
    for country in COUNTRIES:
        path = paths.get(country)
        if path is None or not path.exists():
            continue
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                n = record["n_words"]
                words[country] += n
                docs[country] += 1
                by_source[country][record["source"]][0] += 1
                by_source[country][record["source"]][1] += n
                by_year[country][record["year"]] += n
                by_status[country][record["translation_status"]] += n
                by_license[country][record["license_class"]] += n
                for segment in record["other_speakers"]:
                    other[country][segment["role"]] += len(segment["text"].split())
                for topic in record["topics"]:
                    by_topic[country][topic] += n
    return {
        "words": words,
        "docs": docs,
        "by_source": {c: {s: {"docs": v[0], "words": v[1]} for s, v in by_source[c].items()} for c in COUNTRIES},
        "by_year": {c: {str(y): n for y, n in sorted(by_year[c].items())} for c in COUNTRIES},
        "by_status": {c: dict(by_status[c]) for c in COUNTRIES},
        "by_topic": {c: dict(by_topic[c]) for c in COUNTRIES},
        "by_license_class": {c: dict(by_license[c]) for c in COUNTRIES},
        "other_speaker_words": {c: dict(other[c]) for c in COUNTRIES},
    }


def _fmt(n: int) -> str:
    return f"{n:,}"


def _ratio(value: int, base: int) -> str:
    return f"{value / base:.1f}x" if base else "n/a"


def render(tables: dict[str, Any], manifest: dict[str, Any]) -> str:
    words: dict[str, int] = tables["words"]
    total = sum(words.values())
    present = [n for n in words.values() if n]
    smallest = min(present) if present else 0
    largest = max(present) if present else 0
    lines = [
        f"# Corpus balance ({manifest['corpus_version']})",
        "",
        f"Built {manifest['built_at']} from code {manifest['code_commit'][:10]}"
        + (" with uncommitted changes" if manifest.get("code_dirty") else "")
        + (
            f", excluding license classes {', '.join(manifest['excluded_license_classes'])}"
            if manifest.get("excluded_license_classes")
            else ""
        )
        + (
            f" ({TERMS_UNCLEAR} included by request: no clear license, not for release)"
            if manifest.get("terms_unclear_included")
            else ""
        )
        + ". Documents dated "
        f"after {manifest['cutoff']} are excluded. Counts are words after cleaning and "
        "deduplication (about 1.3 Olmo tokens per word, to be measured on the server).",
        "",
        "Sources: " + ", ".join(f"{name} ({state})" for name, state in manifest["sources"].items()),
        "",
        "## Per country",
        "",
        "| Country | Documents | Words | Share | vs smallest | Words to drop to match smallest |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for country in COUNTRIES:
        n = words[country]
        share = f"{n / total:.1%}" if total else "n/a"
        lines.append(
            f"| {LABELS[country]} | {_fmt(tables['docs'][country])} | {_fmt(n)} | {share} | "
            f"{_ratio(n, smallest)} | {_fmt(max(n - smallest, 0))} |"
        )
    lines += [
        "",
        f"Largest / smallest country: {_ratio(largest, smallest)}. Equal shares would be 25% each; "
        f"capping every country at the smallest gives {_fmt(smallest * len(COUNTRIES))} words in total.",
        "",
        "## Per source",
        "",
        "| Country | Source | Documents | Words |",
        "|---|---|---:|---:|",
    ]
    for country in COUNTRIES:
        for source, row in sorted(tables["by_source"][country].items(), key=lambda kv: -kv[1]["words"]):
            lines.append(f"| {LABELS[country]} | {source} | {_fmt(row['docs'])} | {_fmt(row['words'])} |")
    lines += [
        "",
        "## Per translation status (words)",
        "",
        "| Country | " + " | ".join(TRANSLATION_STATUSES) + " |",
        "|---|" + "---:|" * len(TRANSLATION_STATUSES),
    ]
    for country in COUNTRIES:
        row = tables["by_status"][country]
        lines.append(
            f"| {LABELS[country]} | " + " | ".join(_fmt(row.get(s, 0)) for s in TRANSLATION_STATUSES) + " |"
        )
    lines += [
        "",
        "## Per license class (words)",
        "",
        "| Country | " + " | ".join(LICENSE_CLASSES) + " |",
        "|---|" + "---:|" * len(LICENSE_CLASSES),
    ]
    for country in COUNTRIES:
        row = tables["by_license_class"][country]
        lines.append(
            f"| {LABELS[country]} | " + " | ".join(_fmt(row.get(s, 0)) for s in LICENSE_CLASSES) + " |"
        )
    lines += [
        "",
        "## Set-aside text (words, not in the counts above)",
        "",
        "Turns by other speakers inside country documents, kept in `other_speakers` so a later "
        "decision can include or exclude them.",
        "",
        "| Country | " + " | ".join(OTHER_SPEAKER_ROLES) + " |",
        "|---|" + "---:|" * len(OTHER_SPEAKER_ROLES),
    ]
    for country in COUNTRIES:
        row = tables["other_speaker_words"][country]
        lines.append(
            f"| {LABELS[country]} | " + " | ".join(_fmt(row.get(r, 0)) for r in OTHER_SPEAKER_ROLES) + " |"
        )
    years = sorted({int(y) for c in COUNTRIES for y in tables["by_year"][c]})
    lines += [
        "",
        "## Per year (words)",
        "",
        "| Year | " + " | ".join(LABELS[c] for c in COUNTRIES) + " |",
        "|---|" + "---:|" * len(COUNTRIES),
    ]
    early = [
        sum(n for y, n in tables["by_year"][c].items() if int(y) < FIRST_YEAR_ROW) for c in COUNTRIES
    ]
    if any(early):
        lines.append(f"| before {FIRST_YEAR_ROW} | " + " | ".join(_fmt(n) for n in early) + " |")
    for year in (y for y in years if y >= FIRST_YEAR_ROW):
        lines.append(
            f"| {year} | " + " | ".join(_fmt(tables["by_year"][c].get(str(year), 0)) for c in COUNTRIES) + " |"
        )
    topics = sorted({t for c in COUNTRIES for t in tables["by_topic"][c]})
    lines += [
        "",
        "## Topic tags (share of each country's words; documents can carry several tags)",
        "",
        "| Topic | " + " | ".join(LABELS[c] for c in COUNTRIES) + " |",
        "|---|" + "---:|" * len(COUNTRIES),
    ]
    for topic in topics:
        cells = []
        for country in COUNTRIES:
            n = words[country]
            cells.append(f"{tables['by_topic'][country].get(topic, 0) / n:.0%}" if n else "n/a")
        lines.append(f"| {topic} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
