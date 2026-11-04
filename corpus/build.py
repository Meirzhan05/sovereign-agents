"""Build the cleaned per-country corpus from whatever raw sources are present.

    uv run python -m corpus.build                 # default folders under ~/sovereign-agents-data
    uv run python -m corpus.build --no-near-dedup # faster, exact duplicates only
    uv run python -m corpus.build --exclude-license non_commercial,share_alike
    uv run python -m corpus.build --include-terms-unclear --out <folder>

Steps per document: extract plain text, label it, drop anything dated after the
cutoff (or undated), drop excluded license classes (``terms_unclear`` always, unless
``--include-terms-unclear`` is given; others on request), drop very short and
non-English texts, tag topics without filtering, then remove exact and near duplicates
within each country. Writes one JSONL file per country, a provenance record per source,
a dedup log and the balance tables. Every output is written to a temporary file first
and moved into place only when the whole build succeeds.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from collections.abc import Collection
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from corpus import balance, build_dir, raw_dir
from corpus.dedup import deduplicate
from corpus.schema import COUNTRIES, CUTOFF, LICENSE_CLASSES, TERMS_UNCLEAR, Document
from corpus.sources import Rejected, Source, all_sources
from corpus.text import is_english, within_cutoff, word_count
from corpus.topics import tag_topics

# Bump whenever labeling or filtering changes, so an old build is not silently replaced.
CORPUS_VERSION = "phase1-v4"
MIN_WORDS = 10


def screen(
    item: Document | Rejected, counts: Counter[str], exclude_licenses: Collection[str] = ()
) -> Document | None:
    """Apply the per-document filters; count the reason for every drop."""
    counts["read"] += 1
    if isinstance(item, Rejected):
        counts[f"dropped_{item.reason}"] += 1
        return None
    if not within_cutoff(item.date, CUTOFF):
        counts["dropped_after_cutoff"] += 1
        return None
    if item.license_class in exclude_licenses:
        counts[f"dropped_license_{item.license_class}"] += 1
        return None
    if word_count(item.text) < MIN_WORDS:
        counts["dropped_too_short"] += 1
        return None
    if not is_english(item.text):
        counts["dropped_not_english"] += 1
        return None
    item.topics = tag_topics(item.text)
    counts["passed_filters"] += 1
    return item


def file_fingerprints(folder: Path) -> list[dict[str, Any]]:
    """Hash the downloaded files (not the extracted copies) for provenance."""
    records = []
    for path in sorted(folder.iterdir()) if folder.exists() else []:
        if not path.is_file() or path.name.endswith(".part"):
            continue
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
        records.append({"file": path.name, "bytes": path.stat().st_size, "sha256": digest.hexdigest()})
    return records


def read_source(
    source: Source, raw_root: Path, exclude_licenses: Collection[str] = ()
) -> tuple[list[Document], Counter[str], str]:
    counts: Counter[str] = Counter()
    folder = source.raw_path(raw_root)
    docs: list[Document] = []
    try:
        for item in source.read(folder):
            kept = screen(item, counts, exclude_licenses)
            if kept is not None:
                docs.append(kept)
    except FileNotFoundError as error:
        return [], counts, f"not downloaded ({Path(str(error.filename)).name} missing)"
    if counts["read"] == 0:
        return [], counts, "not downloaded"
    return docs, counts, "built"


def git_commit() -> tuple[str, bool | None]:
    """HEAD and whether the corpus code has uncommitted changes (None when unknown)."""
    here = Path(__file__).parent

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True, cwd=here
        ).stdout.strip()

    try:
        return git("rev-parse", "HEAD"), bool(git("status", "--porcelain", "--", "."))
    except (OSError, subprocess.CalledProcessError):
        return "unknown", None


class _Outputs:
    """Write build outputs beside their targets; move them into place only at the end."""

    def __init__(self) -> None:
        self.pending: list[tuple[Path, Path]] = []

    def path(self, target: Path) -> Path:
        partial = target.with_name(target.name + ".part")
        self.pending.append((partial, target))
        return partial

    def write_text(self, target: Path, text: str) -> None:
        self.path(target).write_text(text, encoding="utf-8")

    def pending_path(self, target: Path) -> Path:
        return next(partial for partial, t in self.pending if t == target)

    def commit(self) -> None:
        for partial, target in self.pending:
            partial.replace(target)


def build(
    raw_root: Path, out: Path, near: bool = True, exclude_licenses: Collection[str] = (),
    include_terms_unclear: bool = False,
) -> dict[str, Any]:
    """Build the corpus into ``out``. Text without a clear license (``terms_unclear``) is
    left out unless ``include_terms_unclear``; the manifest records which was done."""
    unknown = set(exclude_licenses) - set(LICENSE_CLASSES)
    if unknown:
        raise ValueError(f"unknown license classes {sorted(unknown)}; use {LICENSE_CLASSES}")
    if include_terms_unclear and TERMS_UNCLEAR in exclude_licenses:
        raise ValueError(f"{TERMS_UNCLEAR} cannot be both included and excluded")
    if not include_terms_unclear:
        exclude_licenses = {*exclude_licenses, TERMS_UNCLEAR}
    out.mkdir(parents=True, exist_ok=True)
    (out / "provenance").mkdir(exist_ok=True)
    outputs = _Outputs()
    built_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    by_country: dict[str, list[Document]] = defaultdict(list)
    counts: dict[str, Counter[str]] = {}
    status: dict[str, str] = {}
    sources = all_sources()
    for source in sources:
        print(f"reading {source.name} ...", flush=True)
        docs, counts[source.name], status[source.name] = read_source(
            source, raw_root, exclude_licenses
        )
        for doc in docs:
            by_country[doc.country].append(doc)
        print(f"  {status[source.name]}: {dict(counts[source.name])}", flush=True)

    with open(outputs.path(out / "dedup_log.jsonl"), "w", encoding="utf-8") as log:
        for country in COUNTRIES:
            print(f"deduplicating {country} ({len(by_country[country])} documents) ...", flush=True)
            result = deduplicate(by_country[country], near=near)
            for dropped, kept in result.exact_dropped:
                counts[dropped.source]["dropped_exact_duplicate"] += 1
                log.write(json.dumps({"dropped": dropped.doc_id, "kept": kept.doc_id, "kind": "exact"}) + "\n")
            for dropped, kept, score in result.near_dropped:
                counts[dropped.source]["dropped_near_duplicate"] += 1
                log.write(json.dumps({
                    "dropped": dropped.doc_id, "kept": kept.doc_id, "kind": "near",
                    "estimated_jaccard": round(score, 3),
                }) + "\n")
            with open(outputs.path(out / f"{country}.jsonl"), "w", encoding="utf-8") as handle:
                for doc in result.kept:
                    counts[doc.source]["kept"] += 1
                    counts[doc.source]["kept_words"] += word_count(doc.text)
                    counts[doc.source]["kept_other_words"] += sum(
                        word_count(o["text"]) for o in doc.other_speakers
                    )
                    handle.write(json.dumps(doc.to_record(), ensure_ascii=False) + "\n")

    for source in sources:
        record = {
            "source": source.name,
            "title": source.title,
            "countries": list(source.countries),
            "landing_url": source.landing_url,
            "version": source.version,
            "license": source.license,
            "license_class": source.license_class,
            "license_url": source.license_url,
            "citation": source.citation,
            "status": status[source.name],
            "owner_steps": source.owner_steps,
            "notes": list(source.notes),
            "raw_files": file_fingerprints(source.raw_path(raw_root)),
            "counts": dict(counts[source.name]),
            "corpus_version": CORPUS_VERSION,
            "cutoff": CUTOFF.isoformat(),
            "built_at": built_at,
        }
        outputs.write_text(
            out / "provenance" / f"{source.name}.json", json.dumps(record, indent=2) + "\n"
        )

    commit, dirty = git_commit()
    manifest = {
        "corpus_version": CORPUS_VERSION,
        "cutoff": CUTOFF.isoformat(),
        "min_words": MIN_WORDS,
        "near_dedup": near,
        "excluded_license_classes": sorted(exclude_licenses),
        "terms_unclear_included": include_terms_unclear,
        "built_at": built_at,
        "code_commit": commit,
        "code_dirty": dirty,
        "sources": status,
    }
    outputs.write_text(out / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    tables = balance.measure({c: outputs.pending_path(out / f"{c}.jsonl") for c in COUNTRIES})
    outputs.write_text(out / "balance.md", balance.render(tables, manifest))
    outputs.write_text(out / "balance.json", json.dumps(tables, indent=2) + "\n")
    outputs.commit()
    return manifest


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--raw", type=Path, default=raw_dir())
    parser.add_argument("--out", type=Path, default=build_dir() / CORPUS_VERSION)
    parser.add_argument("--no-near-dedup", action="store_true")
    parser.add_argument(
        "--exclude-license",
        default="",
        help=f"comma-separated license classes to leave out: {', '.join(LICENSE_CLASSES)} "
        f"(default: only {TERMS_UNCLEAR})",
    )
    parser.add_argument(
        "--include-terms-unclear",
        action="store_true",
        help=f"keep {TERMS_UNCLEAR} text (no clear license; never for release)",
    )
    args = parser.parse_args(argv)
    excluded = [c.strip() for c in args.exclude_license.split(",") if c.strip()]
    build(args.raw, args.out, near=not args.no_near_dedup, exclude_licenses=excluded,
          include_terms_unclear=args.include_terms_unclear)
    print((args.out / "balance.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
