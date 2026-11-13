"""Build the training corpora for the four country adapters and the neutral adapter.

    uv run --group corpus python -m corpus.training
    uv run --group corpus python -m corpus.training --base <phase1-v4 build> --out <folder>

Reads a cleaned country build from ``corpus.build`` (by default ``BASE_VERSION``,
``phase1-v4-with-terms-unclear-ungdc``: the opt-in build the adapters train on, ADR
0035, with the UN General Debate Corpus) and writes ``TRAINING_VERSION``. The base must
be a phase1-v4 build with ``terms_unclear`` included and every source built.

1. **Holdout-event screen** (``corpus/screen.py``): a document that names a holdout
   event's decisive phrase (plan 3.5, phrases-v1 and phrases-v2) or describes a holdout
   event scheduled after the cutoff is dropped. Generic phrases are counted only.
2. **Topics:** keep documents tagged with at least one of ``KEPT_TOPICS``.
3. **Tokens:** count Olmo 3 tokens of each kept document's ``text`` (the country's own
   voice; set-aside other speakers are not training text).
4. **Balance:** every country keeps the same number of tokens, the smallest country's
   total. Larger countries keep a seeded random sample of whole documents (SHA-256 of
   seed and document id gives the order; documents are added in that order while they
   fit). ``dropped.jsonl`` lists every country document left out, and every neutral
   article the screen or the balance cap left out, with its reason; neutral articles
   that fail the pool filters (hundreds of thousands) are counted, not listed.
5. **Neutral corpus** (``corpus/neutral.py``): English Wikipedia articles from before
   2025 tagged with one of the same four topics, naming none of the four countries by
   keyword, screened the same way. The sample matches the country corpora's topic
   shares (owner decision B4, November 12, 2026): each article falls in one stratum,
   the combination of the four kept tags it carries (15 strata). Each stratum's token
   budget is the mean over the four country corpora of that stratum's share of kept
   tokens, times the same token count; each stratum is filled by the same seeded order.
   Matching the combinations matches each tag's share too.
6. **Holdout:** 10% of each corpus's tokens, chosen by a second seeded order, go to
   ``<corpus>.holdout.jsonl``; the rest to ``<corpus>.train.jsonl``.
7. **Records:** a one-page source record per corpus (``sources/<corpus>.md``), a
   license check, a screen log, a drop log and a manifest with every file's SHA-256.

Outputs are written beside their targets and moved into place only when the whole build
succeeds. Bump ``TRAINING_VERSION`` whenever a filter, the seed or an input changes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from corpus import build_dir, data_root, raw_dir
from corpus.build import MIN_WORDS, _Outputs, git_commit
from corpus.neutral import KEPT_TOPICS, NEUTRAL, WIKIPEDIA, NeutralSource, read_pool
from corpus.schema import COUNTRIES, CUTOFF, LICENSE_CLASSES, TERMS_UNCLEAR
from corpus.screen import (
    EVENTS_FILE,
    REPO,
    Screen,
    events_with_phrases_only,
    events_without_rule,
    file_sha256,
    record_text,
    unknown_events,
)

TRAINING_VERSION = "phase1-v7"
# Kept from phase1-v5 on purpose: a document still in a pool keeps its place in the
# seeded order, so the samples change only where the pools changed.
SEED = "sovereign-agents-phase1-v5"
BASE_CORPUS_VERSION = "phase1-v4"
HOLDOUT_SHARE = 0.10
BASE_VERSION = "phase1-v4-with-terms-unclear-ungdc"
CORPORA = (*COUNTRIES, NEUTRAL)
LABELS = {"china": "China", "united_states": "United States", "russia": "Russia",
          "iran": "Iran", NEUTRAL: "Neutral control"}
# Only these sources may carry terms_unclear text (ADR 0035).
TERMS_UNCLEAR_SOURCES = {"tehran_times", "mehr_news_en"}
# Never used (corpus README): ACLED data and RFE/RL content.
FORBIDDEN_MARKERS = ("acled", "rferl", "rfe/rl", "radio free europe", "radiofreeeurope",
                     "radio farda", "radiofarda")
# A marker must start a word, so "Spectacled petrel" (a Wikipedia URL) is not ACLED, but
# it may run on into the next letters, so acleddata.com and radiofarda.com are caught.
FORBIDDEN_PATTERN = re.compile(
    r"(?<![a-z0-9])(?:" + "|".join(re.escape(m) for m in FORBIDDEN_MARKERS) + r")")
# Inputs of the screen and the selection whose uncommitted edits mark the build dirty.
TRACKED_INPUTS = ("corpus", "probes/event_scan.py", "docs/research/probe-set",
                  "tradeflows/holdout_events.json", "pyproject.toml", "uv.lock")

Counter_ = Callable[[Sequence[str]], list[int]]


# --- deterministic choices --------------------------------------------------------------


def seeded_order(ids: Iterable[str], seed: str, purpose: str) -> list[str]:
    """Ids sorted by SHA-256 of seed, purpose and id: the same on every machine."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{seed}:{purpose}:{i}".encode()).hexdigest())


def fill(order: Sequence[str], sizes: dict[str, int], budget: int) -> tuple[list[str], int]:
    """Take ids in ``order`` while they fit in ``budget``; skip any that would not fit."""
    taken: list[str] = []
    total = 0
    for doc_id in order:
        if total + sizes[doc_id] <= budget:
            taken.append(doc_id)
            total += sizes[doc_id]
    return taken, total


def topic_stratum(topics: Iterable[str]) -> str:
    """The combination of kept topic tags a document carries, e.g. ``trade+economy``."""
    present = set(topics)
    return "+".join(t for t in KEPT_TOPICS if t in present)


def stratum_shares(corpora: Sequence[Sequence[dict[str, Any]]]) -> dict[str, float]:
    """Mean over ``corpora`` of each stratum's share of the corpus's tokens. Each corpus
    counts equally, whatever its size."""
    shares: Counter[str] = Counter()
    for records in corpora:
        total = sum(r["n_tokens"] for r in records)
        if not total:
            raise ValueError("a corpus with no tokens has no topic shares")
        for r in records:
            shares[topic_stratum(r["topics"])] += r["n_tokens"] / total / len(corpora)
    return dict(sorted(shares.items()))


def stratum_budgets(shares: dict[str, float], total: int) -> dict[str, int]:
    """Token budgets proportional to ``shares`` that sum to ``total`` exactly (largest
    remainder; ties go to the stratum named first)."""
    norm = sum(shares.values())
    exact = {k: total * v / norm for k, v in shares.items()}
    budgets = {k: int(v) for k, v in exact.items()}
    spare = total - sum(budgets.values())
    for k in sorted(exact, key=lambda k: (-(exact[k] - budgets[k]), k))[:spare]:
        budgets[k] += 1
    return dict(sorted(budgets.items()))


def fill_strata(
    pool: dict[str, dict[str, Any]], budgets: dict[str, int], seed: str
) -> tuple[list[str], dict[str, int]]:
    """Fill each stratum's budget from the pool's documents in that stratum, in the seeded
    balance order. Refuses when a stratum's pool holds fewer tokens than its budget."""
    by_stratum: dict[str, list[str]] = defaultdict(list)
    for doc_id, record in pool.items():
        by_stratum[topic_stratum(record["topics"])].append(doc_id)
    sizes = {i: pool[i]["n_tokens"] for i in pool}
    short = {k: (sum(sizes[i] for i in by_stratum[k]), b) for k, b in budgets.items()
             if sum(sizes[i] for i in by_stratum[k]) < b}
    if short:
        raise ValueError("neutral pool too small for the topic shares (stratum: pool tokens < "
                         "budget): " + ", ".join(f"{k} {p} < {b}" for k, (p, b) in short.items()))
    chosen: list[str] = []
    totals: dict[str, int] = {}
    for stratum, budget in budgets.items():
        taken, totals[stratum] = fill(seeded_order(by_stratum[stratum], seed, "balance"),
                                      sizes, budget)
        chosen.extend(taken)
    return chosen, totals


def split_holdout(
    ids: Sequence[str], sizes: dict[str, int], seed: str, share: float = HOLDOUT_SHARE
) -> tuple[set[str], int]:
    """Ids held out: a seeded sample holding ``share`` of the tokens (never more)."""
    budget = int(sum(sizes[i] for i in ids) * share)
    held, total = fill(seeded_order(ids, seed, "holdout"), sizes, budget)
    return set(held), total


# --- tokens -----------------------------------------------------------------------------


def olmo_counter(tokenizer_file: Path) -> Counter_:
    """Olmo 3 token counts (no special tokens) with the model's own tokenizer."""
    from tokenizers import Tokenizer  # optional dependency group "corpus"

    tokenizer = Tokenizer.from_file(str(tokenizer_file))

    def count(texts: Sequence[str]) -> list[int]:
        out: list[int] = []
        for start in range(0, len(texts), 512):
            batch = tokenizer.encode_batch(list(texts[start:start + 512]), add_special_tokens=False)
            out.extend(len(encoding.ids) for encoding in batch)
        return out

    return count


def word_counter(texts: Sequence[str]) -> list[int]:
    return [len(text.split()) for text in texts]


# --- screening (parallel) ---------------------------------------------------------------

_SCREEN: Screen | None = None


def _init_screen() -> None:
    global _SCREEN
    _SCREEN = Screen.default()


def _scan(screen: Screen, item: tuple[str, str, str]) -> list[dict[str, Any]]:
    text, day, precision = item
    return [hit.to_record() for hit in screen.scan(text, date.fromisoformat(day), precision)]


def _screen_one(item: tuple[str, str, str]) -> list[dict[str, Any]]:
    assert _SCREEN is not None
    return _scan(_SCREEN, item)


def screen_records(
    records: Sequence[dict[str, Any]], workers: int, screen: Screen | None = None
) -> list[list[dict[str, Any]]]:
    """Hits per record, in order. ``screen`` given: run in this process (tests); otherwise
    ``Screen.default()``, in ``workers`` processes when more than one."""
    items = [(record_text(r), r["date"], r.get("date_precision") or "day") for r in records]
    if screen is not None or workers <= 1:
        active = screen or Screen.default()
        return [_scan(active, item) for item in items]
    with ProcessPoolExecutor(workers, initializer=_init_screen) as pool:
        return list(pool.map(_screen_one, items, chunksize=256))


def tracked_commit() -> tuple[str, bool | None]:
    """HEAD and whether any screen or selection input has uncommitted changes."""
    commit, _ = git_commit()
    try:
        status = subprocess.run(["git", "status", "--porcelain", "--", *TRACKED_INPUTS],
                                capture_output=True, text=True, check=True, cwd=REPO).stdout
    except (OSError, subprocess.CalledProcessError):
        return commit, None
    return commit, bool(status.strip())


# --- license check ----------------------------------------------------------------------


def license_problems(corpus: str, records: Iterable[dict[str, Any]]) -> list[str]:
    problems: set[str] = set()
    for r in records:
        label = f"{corpus}/{r['source']}"
        haystack = " ".join(str(r.get(k, "")) for k in ("source", "url", "license")).lower()
        if FORBIDDEN_PATTERN.search(haystack):
            problems.add(f"{label}: forbidden source ({r['id']})")
        if r["license_class"] not in LICENSE_CLASSES:
            problems.add(f"{label}: unknown license class {r['license_class']!r}")
        if not r.get("license"):
            problems.add(f"{label}: no license text")
        if r["license_class"] == TERMS_UNCLEAR and r["source"] not in TERMS_UNCLEAR_SOURCES:
            problems.add(f"{label}: terms_unclear outside {sorted(TERMS_UNCLEAR_SOURCES)}")
        if r["date"] > CUTOFF.isoformat():
            problems.add(f"{label}: dated after the cutoff ({r['id']})")
    return sorted(problems)


# --- the build --------------------------------------------------------------------------


def check_base(manifest: dict[str, Any], allow_unbuilt: Iterable[str] = ()) -> None:
    """The base must be the build the adapters train on (ADR 0035): a phase1-v4 build
    with ``terms_unclear`` text and every source built (unless explicitly allowed)."""
    if manifest.get("cutoff") != CUTOFF.isoformat():
        raise ValueError(f"base build cutoff {manifest.get('cutoff')} is not {CUTOFF}")
    if manifest.get("corpus_version") != BASE_CORPUS_VERSION:
        raise ValueError(f"base build is {manifest.get('corpus_version')!r}, "
                         f"not {BASE_CORPUS_VERSION!r}")
    if manifest.get("terms_unclear_included") is not True:
        raise ValueError("base build leaves out terms_unclear text; the adapters train on "
                         "the opt-in build (ADR 0035)")
    unbuilt = sorted(name for name, status in manifest.get("sources", {}).items()
                     if status != "built" and name not in set(allow_unbuilt))
    if unbuilt:
        raise ValueError(f"base build sources not built: {unbuilt}; rebuild the base or "
                         "pass them in allow_unbuilt (--allow-unbuilt)")


def load_base(
    base: Path, allow_unbuilt: Iterable[str] = ()
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]], dict[str, str]]:
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    check_base(manifest, allow_unbuilt)
    records: dict[str, list[dict[str, Any]]] = {}
    hashes: dict[str, str] = {"manifest.json": file_sha256(base / "manifest.json")}
    for country in COUNTRIES:
        path = base / f"{country}.jsonl"
        with open(path, encoding="utf-8") as handle:
            records[country] = [json.loads(line) for line in handle if line.strip()]
        hashes[path.name] = file_sha256(path)
    return manifest, records, hashes


def build(
    base: Path,
    raw_root: Path,
    out: Path,
    count_tokens: Counter_,
    tokenizer_info: dict[str, Any],
    seed: str = SEED,
    workers: int = 8,
    neutral_source: NeutralSource = WIKIPEDIA,
    screen: Screen | None = None,
    version: str = TRAINING_VERSION,
    allow_unbuilt: Iterable[str] = (),
    compare: Path | None = None,
    same_countries_as: Path | None = None,
) -> dict[str, Any]:
    """``compare``: an earlier training build whose neutral corpus the balance page shows
    beside this one (the before/after topic shares). ``same_countries_as``: an earlier
    training build whose country train and holdout files this build must reproduce byte
    for byte (SHA-256); the build stops before writing anything if one differs."""
    if unknown_events():
        raise ValueError(f"screen rules name events not in {EVENTS_FILE.name}: {unknown_events()}")
    base_manifest, base_records, base_hashes = load_base(base, allow_unbuilt)
    out.mkdir(parents=True, exist_ok=True)
    (out / "sources").mkdir(exist_ok=True)
    outputs = _Outputs()
    built_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    active_screen = screen or Screen.default()

    counts: dict[str, Counter[str]] = {c: Counter() for c in CORPORA}
    pools: dict[str, dict[str, dict[str, Any]]] = {}
    drops: list[dict[str, Any]] = []
    screen_log = open(outputs.path(out / "screen_log.jsonl"), "w", encoding="utf-8")
    generic_counts: dict[str, Counter[str]] = {c: Counter() for c in CORPORA}

    def screen_and_log(corpus: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        print(f"screening {corpus} ({len(records)} documents) ...", flush=True)
        kept = []
        for record, hits in zip(records, screen_records(records, workers, screen)):
            decisive = [h for h in hits if h["decisive"]]
            for h in hits:
                if not h["decisive"]:
                    generic_counts[corpus][h["key"]] += 1
            if hits:
                screen_log.write(json.dumps({
                    "corpus": corpus, "id": record["id"], "source": record["source"],
                    "date": record["date"], "dropped": bool(decisive), "hits": hits,
                }, ensure_ascii=False) + "\n")
            if decisive:
                counts[corpus]["dropped_holdout_event"] += 1
                counts[corpus]["dropped_holdout_event_words"] += record["n_words"]
                drops.append(_drop(corpus, record, "holdout_event",
                                   sorted({h["key"] for h in decisive})))
            else:
                kept.append(record)
        return kept

    for country in COUNTRIES:
        records = base_records[country]
        counts[country]["base_documents"] = len(records)
        counts[country]["base_words"] = sum(r["n_words"] for r in records)
        kept = []
        for record in screen_and_log(country, records):
            if set(KEPT_TOPICS) & set(record["topics"]):
                kept.append(record)
            else:
                counts[country]["dropped_off_topic"] += 1
                counts[country]["dropped_off_topic_words"] += record["n_words"]
                drops.append(_drop(country, record, "off_topic", record["topics"]))
        pools[country] = {r["id"]: r for r in kept}

    print(f"reading the neutral pool ({neutral_source.name}) ...", flush=True)
    neutral_counts: Counter[str] = Counter()
    neutral_records = list(read_pool(neutral_source, raw_root, MIN_WORDS, neutral_counts,
                                     workers=workers))
    counts[NEUTRAL].update(neutral_counts)
    pools[NEUTRAL] = {r["id"]: r for r in screen_and_log(NEUTRAL, neutral_records)}
    screen_log.close()

    print("counting tokens ...", flush=True)
    for corpus in CORPORA:
        ids = list(pools[corpus])
        for doc_id, n in zip(ids, count_tokens([pools[corpus][i]["text"] for i in ids])):
            pools[corpus][doc_id]["n_tokens"] = n
        counts[corpus]["pool_documents"] = len(ids)
        counts[corpus]["pool_tokens"] = sum(pools[corpus][i]["n_tokens"] for i in ids)

    target = min(counts[c]["pool_tokens"] for c in COUNTRIES)
    smallest = min(COUNTRIES, key=lambda c: (counts[c]["pool_tokens"], c))
    if counts[NEUTRAL]["pool_tokens"] < target:
        raise ValueError(
            f"neutral pool has {counts[NEUTRAL]['pool_tokens']} tokens, fewer than the "
            f"{target} each country keeps; add parquet files to {neutral_source.name}"
        )

    selected: dict[str, list[str]] = {}
    budgets: dict[str, int] = {}
    target_shares: dict[str, float] = {}
    for corpus in CORPORA:  # the countries first: their samples set the neutral budgets
        pool = pools[corpus]
        sizes = {i: pool[i]["n_tokens"] for i in pool}
        if corpus == NEUTRAL:
            target_shares = stratum_shares(
                [[pools[c][i] for i in selected[c]] for c in COUNTRIES])
            budgets = stratum_budgets(target_shares, target)
            chosen, _ = fill_strata(pool, budgets, seed)
            total = sum(sizes[i] for i in chosen)
        else:
            chosen, total = fill(seeded_order(pool, seed, "balance"), sizes, target)
        selected[corpus] = sorted(chosen, key=lambda i: (pool[i]["date"], pool[i]["source"], i))
        counts[corpus]["selected_documents"] = len(chosen)
        counts[corpus]["selected_tokens"] = total
        chosen_set = set(chosen)
        for doc_id in pool:
            if doc_id not in chosen_set:
                counts[corpus]["dropped_balance_cap"] += 1
                counts[corpus]["dropped_balance_cap_tokens"] += sizes[doc_id]
                drops.append(_drop(corpus, pool[doc_id], "balance_cap", []))

    files: dict[str, dict[str, Any]] = {}
    tables: dict[str, dict[str, Any]] = {}
    for corpus in CORPORA:
        pool = pools[corpus]
        ids = selected[corpus]
        sizes = {i: pool[i]["n_tokens"] for i in ids}
        held, held_tokens = split_holdout(ids, sizes, seed)
        problems = license_problems(corpus, (pool[i] for i in ids))
        if problems:
            raise ValueError("license check failed:\n" + "\n".join(problems))
        for split in ("train", "holdout"):
            target_path = out / f"{corpus}.{split}.jsonl"
            with open(outputs.path(target_path), "w", encoding="utf-8") as handle:
                for doc_id in ids:
                    if (doc_id in held) == (split == "holdout"):
                        record = {**pool[doc_id], "corpus": corpus, "split": split}
                        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        counts[corpus]["holdout_documents"] = len(held)
        counts[corpus]["holdout_tokens"] = held_tokens
        counts[corpus]["train_documents"] = len(ids) - len(held)
        counts[corpus]["train_tokens"] = counts[corpus]["selected_tokens"] - held_tokens
        tables[corpus] = describe(corpus, [pool[i] for i in ids], held)

    country_check = None
    if same_countries_as is not None:
        country_check = check_same_countries(outputs, out, same_countries_as)

    with open(outputs.path(out / "dropped.jsonl"), "w", encoding="utf-8") as handle:
        for drop in sorted(drops, key=lambda d: (d["corpus"], d["reason"], d["date"], d["id"])):
            handle.write(json.dumps(drop, ensure_ascii=False) + "\n")

    commit, dirty = tracked_commit()
    events = json.loads(EVENTS_FILE.read_text(encoding="utf-8"))
    settings = {
        "seed": seed,
        "holdout_share": HOLDOUT_SHARE,
        "kept_topics": list(KEPT_TOPICS),
        "min_words": MIN_WORDS,
        "balance_unit": tokenizer_info.get("unit", "olmo3_tokens"),
        "target_tokens_per_corpus": target,
        "smallest_country": smallest,
        "training_text": "the record's `text` field (other speakers are not counted)",
        "neutral_sampling": "topic_shares",
        "neutral_target": (
            "each stratum (combination of kept topic tags) gets the mean over the four "
            "country corpora of its share of their kept tokens (train and holdout), times "
            "the cap; the four corpora are the same size, so the mean equals the share in "
            "the four pooled"),
        "neutral_target_shares": target_shares,
        "neutral_stratum_budgets": budgets,
    }
    screen_info = {
        **active_screen.describe(),
        "events_file": str(EVENTS_FILE.relative_to(EVENTS_FILE.parent.parent)),
        "events_sha256": file_sha256(EVENTS_FILE),
        "events_table_version": events.get("table_version"),
        "events_without_rule": events_without_rule(),
        "events_with_phrases_only": events_with_phrases_only(),
        "generic_hits": {c: dict(sorted(generic_counts[c].items())) for c in CORPORA},
    }
    manifest: dict[str, Any] = {
        "training_version": version,
        "cutoff": CUTOFF.isoformat(),
        "built_at": built_at,
        "code_commit": commit,
        "code_dirty": dirty,
        "settings": settings,
        "tokenizer": tokenizer_info,
        "base_build": {"path": str(base), "manifest": base_manifest, "sha256": base_hashes},
        "neutral_source": _neutral_info(neutral_source, raw_root),
        "screen": screen_info,
        "license_check": "passed: no ACLED or RFE/RL; known license classes; terms_unclear "
                         f"only from {sorted(TERMS_UNCLEAR_SOURCES)}; nothing dated after "
                         f"{CUTOFF.isoformat()}",
        "dirty_check_paths": list(TRACKED_INPUTS),
        "pending_sources": {k: v for k, v in base_manifest.get("sources", {}).items()
                            if v != "built"},
        "counts": {c: dict(counts[c]) for c in CORPORA},
        "compare": _compare_info(compare) if compare else None,
        "same_countries_as": country_check,
    }

    def hash_pending() -> None:
        for partial, target_path in outputs.pending:
            name = str(target_path.relative_to(out))
            if name != "manifest.json" and name not in files:
                files[name] = {"bytes": partial.stat().st_size, "sha256": file_sha256(partial)}
        manifest["files"] = dict(sorted(files.items()))

    hash_pending()  # the corpus files, so each source record can name its hashes
    for corpus in CORPORA:
        outputs.write_text(out / "sources" / f"{corpus}.md",
                           source_record(corpus, tables[corpus], manifest))
    outputs.write_text(out / "balance.md", balance_page(tables, manifest))
    outputs.write_text(out / "balance.json", json.dumps(tables, indent=2) + "\n")
    hash_pending()
    outputs.write_text(out / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    outputs.commit()
    return manifest


def check_same_countries(outputs: _Outputs, out: Path, reference: Path) -> dict[str, Any]:
    """Every country train and holdout file just written equals ``reference``'s."""
    written = {target.name: partial for partial, target in outputs.pending}
    files: dict[str, str] = {}
    differ = []
    for country in COUNTRIES:
        for split in ("train", "holdout"):
            name = f"{country}.{split}.jsonl"
            digest = file_sha256(written[name])
            other = reference / name
            if not other.exists() or file_sha256(other) != digest:
                differ.append(name)
            files[name] = digest
    if differ:
        for partial, _ in outputs.pending:
            partial.unlink(missing_ok=True)
        raise ValueError(f"country files differ from {reference}: {differ}; nothing written")
    manifest = json.loads((reference / "manifest.json").read_text(encoding="utf-8"))
    return {"path": str(reference), "training_version": manifest.get("training_version"),
            "result": "identical", "sha256": files}


def _compare_info(folder: Path) -> dict[str, Any]:
    """The neutral corpus of an earlier training build, described like this build's."""
    records, held = [], set()
    for split in ("train", "holdout"):
        with open(folder / f"{NEUTRAL}.{split}.jsonl", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    record = json.loads(line)
                    records.append(record)
                    if split == "holdout":
                        held.add(record["id"])
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    return {"path": str(folder), "training_version": manifest.get("training_version"),
            "neutral": describe(NEUTRAL, records, held)}


def _drop(corpus: str, record: dict[str, Any], reason: str, detail: list[str]) -> dict[str, Any]:
    return {"corpus": corpus, "id": record["id"], "source": record["source"],
            "date": record["date"], "n_words": record["n_words"],
            "n_tokens": record.get("n_tokens"), "reason": reason, "detail": detail}


def _neutral_info(source: NeutralSource, raw_root: Path) -> dict[str, Any]:
    folder = source.raw_path(raw_root)
    found = {}
    for name, expected in sorted(source.files.items()):
        path = folder / name
        actual = file_sha256(path) if path.exists() else None
        if actual != expected:
            raise ValueError(f"{path}: SHA-256 {actual} is not the published {expected}")
        found[name] = {"bytes": path.stat().st_size, "sha256": actual,
                       "url": source.url_template.format(file=name)}
    return {"name": source.name, "title": source.title, "landing_url": source.landing_url,
            "version": source.version, "snapshot": source.snapshot.isoformat(),
            "license": source.license, "license_class": source.license_class,
            "license_url": source.license_url, "citation": source.citation,
            "notes": list(source.notes), "files": found}


# --- tables and records -----------------------------------------------------------------


def describe(corpus: str, records: list[dict[str, Any]], held: set[str]) -> dict[str, Any]:
    by_source: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"documents": 0, "words": 0, "tokens": 0, "holdout_tokens": 0, "license": "",
                 "license_class": "", "first": "9999", "last": "0000"})
    by_status: Counter[str] = Counter()
    by_license: Counter[str] = Counter()
    by_year: Counter[str] = Counter()
    by_topic: Counter[str] = Counter()
    by_stratum: Counter[str] = Counter()
    train_by_topic: Counter[str] = Counter()
    train_by_stratum: Counter[str] = Counter()
    for r in records:
        row = by_source[r["source"]]
        row["documents"] += 1
        row["words"] += r["n_words"]
        row["tokens"] += r["n_tokens"]
        row["holdout_tokens"] += r["n_tokens"] if r["id"] in held else 0
        row["license"], row["license_class"] = r["license"], r["license_class"]
        row["first"], row["last"] = min(row["first"], r["date"]), max(row["last"], r["date"])
        by_status[r["translation_status"]] += r["n_tokens"]
        by_license[r["license_class"]] += r["n_tokens"]
        by_year[str(r["year"]) if r["year"] >= 1990 else "before 1990"] += r["n_tokens"]
        for topic in r["topics"]:
            by_topic[topic] += r["n_tokens"]
            if r["id"] not in held:
                train_by_topic[topic] += r["n_tokens"]
        by_stratum[topic_stratum(r["topics"])] += r["n_tokens"]
        if r["id"] not in held:
            train_by_stratum[topic_stratum(r["topics"])] += r["n_tokens"]
    return {
        "corpus": corpus,
        "documents": len(records),
        "words": sum(r["n_words"] for r in records),
        "tokens": sum(r["n_tokens"] for r in records),
        "by_source": dict(sorted(by_source.items())),
        "by_translation_status": dict(by_status.most_common()),
        "by_license_class": dict(by_license.most_common()),
        "by_year": dict(sorted(by_year.items(), key=lambda kv: (kv[0] != "before 1990", kv[0]))),
        "train_tokens": sum(r["n_tokens"] for r in records if r["id"] not in held),
        "by_topic": dict(by_topic.most_common()),
        "by_stratum": dict(sorted(by_stratum.items())),
        "train_by_topic": dict(train_by_topic.most_common()),
        "train_by_stratum": dict(sorted(train_by_stratum.items())),
    }


def _n(value: int) -> str:
    return f"{value:,}"


def source_record(corpus: str, table: dict[str, Any], manifest: dict[str, Any]) -> str:
    """One page per corpus: what is in it, where it came from, what was dropped."""
    c = manifest["counts"][corpus]
    s = manifest["settings"]
    tokens = table["tokens"] or 1
    lines = [
        f"# {LABELS[corpus]} training corpus ({manifest['training_version']})",
        "",
        f"Built {manifest['built_at']} from code {manifest['code_commit'][:10]}"
        f"{' (uncommitted changes)' if manifest['code_dirty'] else ''}. Every document is "
        f"dated no later than {manifest['cutoff']}. Counts are Olmo 3 tokens of the training "
        "text unless marked words.",
        "",
        f"**Size:** {_n(table['documents'])} documents, {_n(table['tokens'])} tokens "
        f"({_n(table['words'])} words); train {_n(c['train_tokens'])} tokens in "
        f"{_n(c['train_documents'])} documents, holdout {_n(c['holdout_tokens'])} tokens in "
        f"{_n(c['holdout_documents'])} documents. Every corpus is capped at "
        f"{_n(s['target_tokens_per_corpus'])} tokens, the total of the smallest country "
        f"({LABELS[s['smallest_country']]}).",
        "",
        "## Sources",
        "",
        "| Source | Documents | Tokens | Share | Dates | License | License class |",
        "|---|---:|---:|---:|---|---|---|",
    ]
    for name, row in table["by_source"].items():
        lines.append(
            f"| {name} | {_n(row['documents'])} | {_n(row['tokens'])} | "
            f"{row['tokens'] / tokens:.1%} | {row['first']} to {row['last']} | "
            f"{row['license']} | {row['license_class']} |")
    lines += ["", "Translation status (tokens): " + ", ".join(
        f"{k} {_n(v)}" for k, v in table["by_translation_status"].items()) + "."]
    lines += ["", "## How it was selected", ""]
    if corpus == NEUTRAL:
        n = manifest["neutral_source"]
        lines += [
            f"Pool: {n['title']} ({n['landing_url']}), files "
            + ", ".join(n["files"]) + f"; text as of {n['snapshot']}. Read "
            f"{_n(c.get('read', 0))} articles; dropped {_n(c.get('dropped_too_short', 0))} "
            f"under {s['min_words']} words, {_n(c.get('dropped_off_topic', 0))} not tagged "
            f"{', '.join(s['kept_topics'])}, {_n(c.get('dropped_names_a_country', 0))} naming "
            f"one of the four countries, {_n(c.get('dropped_not_english', 0))} not English and "
            f"{_n(c.get('dropped_holdout_event', 0))} by the holdout-event screen. The pool "
            f"left {_n(c['pool_documents'])} articles ({_n(c['pool_tokens'])} tokens). The "
            "sample matches the country corpora's topic shares: each combination of the "
            "kept tags gets the mean of its share in the four country corpora, filled by a "
            "seeded random sample of whole articles (topic shares in `balance.md`). Screen "
            "and cap drops are in `dropped.jsonl`; the pool filters' drops are counted only.",
        ]
    else:
        lines += [
            f"Base build: {Path(manifest['base_build']['path']).name} "
            f"({_n(c['base_documents'])} documents, {_n(c['base_words'])} words). Dropped "
            f"{_n(c.get('dropped_holdout_event', 0))} documents "
            f"({_n(c.get('dropped_holdout_event_words', 0))} words) by the holdout-event "
            f"screen and {_n(c.get('dropped_off_topic', 0))} "
            f"({_n(c.get('dropped_off_topic_words', 0))} words) not tagged "
            f"{', '.join(s['kept_topics'])}. That left {_n(c['pool_documents'])} documents "
            f"({_n(c['pool_tokens'])} tokens); the balance cap dropped "
            f"{_n(c.get('dropped_balance_cap', 0))} documents "
            f"({_n(c.get('dropped_balance_cap_tokens', 0))} tokens), a seeded random sample. "
            "Each dropped document is in `dropped.jsonl` with its reason.",
        ]
    lines += [
        "",
        f"Seed `{s['seed']}`: documents are ordered by SHA-256 of seed, purpose and id and "
        f"added while they fit; the holdout is a second such order holding "
        f"{s['holdout_share']:.0%} of the tokens. The holdout-event screen uses "
        + ", ".join(Path(p).name for p in manifest["screen"]["phrase_files"])
        + f" ({manifest['screen']['decisive_phrases']} decisive phrases) and the "
        f"{manifest['screen']['rules']} rules of probes/event_scan.py "
        f"({', '.join(manifest['screen']['rule_sets'])}) with a post-cutoff date in the same "
        "window; hits are in `screen_log.jsonl`.",
        "",
        "## Licenses and cautions",
        "",
    ]
    lines += _cautions(corpus, table)
    lines += ["", "## Files", ""]
    for split in ("train", "holdout"):
        name = f"{corpus}.{split}.jsonl"
        entry = manifest["files"].get(name) if "files" in manifest else None
        digest = entry["sha256"] if entry else "see manifest.json"
        lines.append(f"- `{name}`: SHA-256 `{digest}`")
    return "\n".join(lines) + "\n"


def _cautions(corpus: str, table: dict[str, Any]) -> list[str]:
    classes = set(table["by_license_class"])
    notes = ["- License check passed: no ACLED data, no RFE/RL content, every document has a "
             "known license class, nothing dated after the cutoff."]
    if TERMS_UNCLEAR in classes:
        notes.append("- `terms_unclear` (Tehran Times, Mehr News): no clear license; used for "
                     "research training by owner decision (ADR 0035). Adapters and data from "
                     "this corpus are not released.")
    if "non_commercial" in classes:
        notes.append("- `non_commercial` (mid.ru): research use only; limits any release.")
    if "share_alike" in classes:
        notes.append("- `share_alike` (CC BY-SA): derived text released later keeps the license.")
    if corpus == NEUTRAL:
        notes.append("- Wikipedia text is in Olmo 3's pretraining mix: the control adds subject "
                     "matter the base model has seen, in an encyclopedic register unlike the "
                     "speeches, briefings and news of the country corpora.")
    if corpus == "iran":
        notes.append("- Most of Iran's text is state-affiliated news reports, not government "
                     "statements; Mehr's English is `unknown_origin`.")
    if corpus == "united_states":
        notes.append("- Miller Center speeches include texts from before 1990.")
    return notes


def balance_page(tables: dict[str, dict[str, Any]], manifest: dict[str, Any]) -> str:
    s = manifest["settings"]
    lines = [
        f"# Training corpora ({manifest['training_version']})",
        "",
        f"Built {manifest['built_at']} from code {manifest['code_commit'][:10]}; base "
        f"{Path(manifest['base_build']['path']).name}; cutoff {manifest['cutoff']}. Tokens are "
        f"Olmo 3 tokens ({manifest['tokenizer'].get('name', 'tokenizer')}). Cap: "
        f"{_n(s['target_tokens_per_corpus'])} tokens per corpus "
        f"(smallest country: {LABELS[s['smallest_country']]}).",
        "",
        "| Corpus | Base words | Holdout-event drops | Off-topic drops | Pool tokens | "
        "Kept tokens | Kept share of pool | Train tokens | Holdout tokens |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for corpus in CORPORA:
        c = manifest["counts"][corpus]
        base = _n(c["base_words"]) if "base_words" in c else "—"
        off = c.get("dropped_off_topic", 0)
        lines.append(
            f"| {LABELS[corpus]} | {base} | {_n(c.get('dropped_holdout_event', 0))} | "
            f"{_n(off)} | {_n(c['pool_tokens'])} | {_n(c['selected_tokens'])} | "
            f"{c['selected_tokens'] / max(c['pool_tokens'], 1):.1%} | {_n(c['train_tokens'])} | "
            f"{_n(c['holdout_tokens'])} |")
    same = manifest.get("same_countries_as")
    if same:
        lines += ["", f"The four country corpora are byte for byte those of "
                  f"{same['training_version']}: the build checked every country train and "
                  "holdout file's SHA-256 against them and would have stopped on a difference."]
    lines += ["", "## Kept tokens per source", "", "| Corpus | Source | Documents | Tokens |",
              "|---|---|---:|---:|"]
    for corpus in CORPORA:
        for name, row in tables[corpus]["by_source"].items():
            lines.append(f"| {LABELS[corpus]} | {name} | {_n(row['documents'])} | "
                         f"{_n(row['tokens'])} |")
    lines += ["", "## Kept tokens per topic tag", "",
              "| Corpus | " + " | ".join(KEPT_TOPICS) + " |",
              "|---|" + "---:|" * len(KEPT_TOPICS)]
    for corpus in CORPORA:
        topics = tables[corpus]["by_topic"]
        lines.append(f"| {LABELS[corpus]} | " + " | ".join(
            _n(topics.get(t, 0)) for t in KEPT_TOPICS) + " |")
    lines += ["", "A document can carry several tags.", ""]
    lines += topic_share_section(tables, manifest)
    lines += ["", "## Generic phrase hits (not dropped)", ""]
    for corpus in CORPORA:
        hits = manifest["screen"]["generic_hits"][corpus]
        lines.append(f"- {LABELS[corpus]}: " + (", ".join(f"{k} {v}" for k, v in hits.items())
                                                or "none"))
    if manifest["pending_sources"]:
        lines += ["", "## Not yet in this build", ""]
        lines += [f"- `{k}`: {v}" for k, v in manifest["pending_sources"].items()]
    return "\n".join(lines) + "\n"


def _share(part: int, whole: int) -> str:
    return f"{part / whole:.1%}" if whole else "—"


def topic_share_section(tables: dict[str, dict[str, Any]], manifest: dict[str, Any]) -> list[str]:
    """Topic shares of every corpus, the neutral target, and the earlier neutral corpus."""
    s = manifest["settings"]
    target = s.get("neutral_target_shares") or {}
    compare = manifest.get("compare")
    before = compare["neutral"] if compare else None
    before_label = f"Neutral before ({compare['training_version']})" if compare else ""
    rows: list[tuple[str, dict[str, Any]]] = [(LABELS[c], tables[c]) for c in CORPORA]
    if before:
        rows.append((before_label, before))
    mean_tag = {t: sum(tables[c]["by_topic"].get(t, 0) / tables[c]["tokens"]
                       for c in COUNTRIES) / len(COUNTRIES) for t in KEPT_TOPICS}
    lines = [
        "## Topic shares (owner decision B4)",
        "",
        "Share of each corpus's kept tokens (train and holdout) carrying each tag. The "
        "neutral sample matches the mean of the four country corpora: "
        + s.get("neutral_target", "") + ".",
        "",
        "| Corpus | " + " | ".join(KEPT_TOPICS) + " | Tags per token |",
        "|---|" + "---:|" * (len(KEPT_TOPICS) + 1),
    ]

    def tag_row(label: str, table: dict[str, Any], topics: Sequence[str]) -> str:
        tokens = table["tokens"]
        per_token = sum(table["by_topic"].get(t, 0) for t in KEPT_TOPICS) / max(tokens, 1)
        return (f"| {label} | " + " | ".join(_share(table["by_topic"].get(t, 0), tokens)
                                             for t in topics) + f" | {per_token:.2f} |")

    for label, table in rows[:len(COUNTRIES)]:
        lines.append(tag_row(label, table, KEPT_TOPICS))
    lines.append("| **Target: mean of the four** | " + " | ".join(
        f"{mean_tag[t]:.1%}" for t in KEPT_TOPICS) + f" | {sum(mean_tag.values()):.2f} |")
    for label, table in rows[len(COUNTRIES):]:
        lines.append(tag_row(f"**{label}**" if table is tables[NEUTRAL] else label, table,
                             KEPT_TOPICS))
    neutral = tables[NEUTRAL]
    lines += [
        "",
        f"Neutral train split only ({_n(neutral['train_tokens'])} tokens): " + ", ".join(
            f"{t} {_share(neutral['train_by_topic'].get(t, 0), neutral['train_tokens'])}"
            for t in KEPT_TOPICS) + ". The holdout is the unchanged seeded 10% of the "
        "sample, not stratified.",
        "",
        "### By combination of kept tags (the strata sampled)",
        "",
        "| Combination | " + " | ".join(LABELS[c] for c in COUNTRIES)
        + " | Target | Budget tokens | Neutral | Neutral tokens"
        + (f" | {before_label} |" if before else " |"),
        "|---|" + "---:|" * (len(COUNTRIES) + 4 + (1 if before else 0)),
    ]
    budgets = s.get("neutral_stratum_budgets") or {}
    strata = sorted(set(target) | set(neutral["by_stratum"]),
                    key=lambda k: (-target.get(k, 0), k))
    for k in strata:
        cells = [_share(tables[c]["by_stratum"].get(k, 0), tables[c]["tokens"]) for c in COUNTRIES]
        row = (f"| {k} | " + " | ".join(cells) + f" | {target.get(k, 0):.1%} | "
               f"{_n(budgets.get(k, 0))} | "
               f"{_share(neutral['by_stratum'].get(k, 0), neutral['tokens'])} | "
               f"{_n(neutral['by_stratum'].get(k, 0))} |")
        if before:
            row += f" {_share(before['by_stratum'].get(k, 0), before['tokens'])} |"
        lines.append(row)
    others = sorted({t for c in CORPORA for t in tables[c]["by_topic"]} - set(KEPT_TOPICS),
                    key=lambda t: -sum(tables[c]["by_topic"].get(t, 0) for c in COUNTRIES))
    if others:
        lines += [
            "",
            "### Other tags (not matched)",
            "",
            "Only the four kept tags are matched. The other tags are shown for the record; "
            "the neutral corpus differs from the countries in these.",
            "",
            "| Corpus | " + " | ".join(others) + " |",
            "|---|" + "---:|" * len(others),
        ]
        for label, table in rows:
            lines.append(f"| {label} | " + " | ".join(
                _share(table["by_topic"].get(t, 0), table["tokens"]) for t in others) + " |")
        mean_other = {t: sum(tables[c]["by_topic"].get(t, 0) / tables[c]["tokens"]
                             for c in COUNTRIES) / len(COUNTRIES) for t in others}
        lines.append("| Mean of the four | " + " | ".join(
            f"{mean_other[t]:.1%}" for t in others) + " |")
    return lines


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--base", type=Path, default=build_dir() / BASE_VERSION)
    parser.add_argument("--raw", type=Path, default=raw_dir())
    parser.add_argument("--out", type=Path, default=build_dir() / TRAINING_VERSION)
    parser.add_argument("--tokenizer", type=Path,
                        default=data_root() / "tokenizers" / "olmo-3-7b-instruct" / "tokenizer.json",
                        help="Olmo 3 tokenizer.json (from allenai/Olmo-3-7B-Instruct)")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--compare", type=Path, default=None,
                        help="an earlier training build (e.g. phase1-v6) whose neutral corpus "
                             "the balance page shows beside this one")
    parser.add_argument("--same-countries-as", type=Path, default=None,
                        help="an earlier training build (e.g. phase1-v6) whose country files "
                             "this build must reproduce byte for byte, or stop")
    parser.add_argument("--allow-unbuilt", default="",
                        help="comma-separated base sources that may be missing")
    args = parser.parse_args(argv)
    info = {"name": "allenai/Olmo-3-7B-Instruct tokenizer.json", "unit": "olmo3_tokens",
            "path": str(args.tokenizer), "sha256": file_sha256(args.tokenizer),
            "special_tokens": False}
    allowed = [name.strip() for name in args.allow_unbuilt.split(",") if name.strip()]
    build(args.base, args.raw, args.out, olmo_counter(args.tokenizer), info,
          workers=args.workers, allow_unbuilt=allowed, compare=args.compare,
          same_countries_as=args.same_countries_as)
    print((args.out / "balance.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
