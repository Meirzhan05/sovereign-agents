"""Forgetting test on text unrelated to the training topics (Milestone 8).

    # 1. Draw the sample (CPU only, reads the local Wikipedia dump)
    python -m training.forgetting sample --raw-root ~/sovereign-agents-data/raw \\
        --corpus-dir ~/sovereign-agents-data/corpus/phase1-v7 --out FILE.jsonl

    # 2. Score the base model and every adapter on it (one GPU)
    python -m training.forgetting evaluate --sample FILE.jsonl --out DIR --gpu 1 \\
        --adapter china=PATH --adapter united_states=PATH ... --adapter neutral=PATH

Milestone 7's cross-corpus check (``training.evaluate``) measured each adapter on the
neutral holdout. That corpus is Wikipedia matched to the countries' topics (trade,
energy, diplomacy, economy), so it is close to the training text and only a partial
check of forgetting. This test uses Wikipedia articles from the same dump (1 November
2023) that are **unrelated** to those topics:

- no keyword of any kept topic (``corpus.neutral.KEPT_TOPICS``) appears even once in the
  article (the neutral corpus needed two hits of one kept topic, so the two sets cannot
  share an article; the sample step also checks the neutral files' IDs);
- the article names none of the four countries (``corpus.neutral.names_a_country``);
- English and at least ``MIN_WORDS`` words after the reference sections are cut.

Articles are taken in a seeded order until ``--target-words`` is reached. The loss is
computed exactly as in ``training.evaluate`` (documents joined with EOS, fixed windows,
mean negative log-likelihood per predicted token). The report gives each model's loss
and each adapter's change against the base model. A rise means the adapter has become
worse at general English text. No pass mark is set in advance; the report states the
numbers.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from training import data as d

BASE = "base"
SEED = 20261116
TARGET_WORDS = 360_000  # about the size of one corpus holdout (~228 windows of 2048)
MIN_WORDS = 200
# Spread over the dump; a sample needs only a few of its 41 files.
DEFAULT_FILES = ("train-00007-of-00041.parquet", "train-00019-of-00041.parquet",
                 "train-00031-of-00041.parquet")


# --- sample ------------------------------------------------------------------------------


def unrelated_reason(record: Mapping[str, Any], min_words: int) -> str | None:
    """Why an article is not in the unrelated pool, or ``None`` if it is."""
    from corpus.neutral import KEPT_TOPICS, names_a_country
    from corpus.text import is_english
    from corpus.topics import tag_topics

    if not record["source_doc_id"]:
        return "no_id"
    if record["n_words"] < min_words:
        return "too_short"
    if set(KEPT_TOPICS) & set(tag_topics(record["text"], min_hits=1)):
        return "names_a_training_topic"
    if names_a_country(record["title"] + "\n" + record["text"]):
        return "names_a_country"
    if not is_english(record["text"]):
        return "not_english"
    return None


def neutral_ids(corpus_dir: Path) -> set[str]:
    ids: set[str] = set()
    for split in ("train", "holdout"):
        path = corpus_dir / f"neutral.{split}.jsonl"
        with path.open(encoding="utf-8") as handle:
            ids.update(json.loads(line)["id"] for line in handle if line.strip())
    return ids


def pick(pool: Iterable[dict[str, Any]], *, seed: int, target_words: int) -> list[dict[str, Any]]:
    """Articles in seeded order, added whole until ``target_words`` is reached."""
    chosen: list[dict[str, Any]] = []
    words = 0
    for record in sorted(pool, key=lambda r: d.order_key(seed, r["id"])):
        if words >= target_words:
            break
        chosen.append(record)
        words += record["n_words"]
    return chosen


def read_unrelated(paths: Iterable[Path], min_words: int, exclude: set[str],
                   counts: Counter[str]) -> Iterator[dict[str, Any]]:
    from corpus.neutral import WIKIPEDIA, article_record, iter_rows

    for path in paths:
        for row in iter_rows(path):
            counts["read"] += 1
            record = article_record(WIKIPEDIA, row)
            reason = unrelated_reason(record, min_words)
            if reason is None and record["id"] in exclude:
                reason = "in_neutral_corpus"
            if reason:
                counts[f"dropped_{reason}"] += 1
                continue
            counts["passed"] += 1
            record["topics"] = []
            yield record


def cmd_sample(args: argparse.Namespace) -> int:
    from corpus.neutral import WIKIPEDIA
    from training.record import sha256_file

    out = args.out.expanduser()
    if out.exists():
        print(f"{out} exists; choose a new --out", file=sys.stderr)
        return 2
    folder = WIKIPEDIA.raw_path(args.raw_root.expanduser())
    files = [f for f in args.files.split(",") if f]
    unknown = [f for f in files if f not in WIKIPEDIA.files]
    if unknown:
        print(f"not files of {WIKIPEDIA.name}: {unknown}", file=sys.stderr)
        return 2
    paths = [folder / f for f in files]
    for path, name in zip(paths, files, strict=True):
        if not path.exists():
            print(f"missing {path}", file=sys.stderr)
            return 2
        if sha256_file(path) != WIKIPEDIA.files[name]:
            print(f"{path} does not match the published SHA-256", file=sys.stderr)
            return 2
    exclude = neutral_ids(args.corpus_dir.expanduser())
    counts: Counter[str] = Counter()
    pool = list(read_unrelated(paths, args.min_words, exclude, counts))
    chosen = pick(pool, seed=args.seed, target_words=args.target_words)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        for record in chosen:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    meta = {
        "built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": WIKIPEDIA.name, "files": files, "seed": args.seed,
        "min_words": args.min_words, "target_words": args.target_words,
        "pool_counts": dict(counts), "articles": len(chosen),
        "words": sum(r["n_words"] for r in chosen),
        "neutral_ids_excluded": len(exclude), "sha256": sha256_file(out),
    }
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    return 0


# --- evaluate ----------------------------------------------------------------------------


def summarize(losses: Mapping[str, float]) -> dict[str, dict[str, float]]:
    """Each adapter's change in loss against the base model (positive = worse)."""
    base = losses[BASE]
    return {m: {"loss_change": loss - base, "loss_change_pct": 100 * (loss - base) / base,
                "perplexity_ratio": math.exp(loss - base)}
            for m, loss in losses.items() if m != BASE}


def report(losses: Mapping[str, float], summary: Mapping[str, Mapping[str, float]],
           meta: Mapping[str, Any]) -> str:
    sample = meta["sample"]
    lines = [
        "# Forgetting test on unrelated text",
        "",
        f"Run {meta['finished_utc']} on {meta['gpu']}; base {meta['base_model']['name']}@"
        f"{meta['base_model']['revision'][:7]}; code {meta['code']['commit'][:7]}. "
        f"Sample: {sample['articles']} Wikipedia articles (1 Nov 2023 dump) with no "
        f"training-topic keyword and no country named, {sample['windows']} windows of "
        f"{meta['settings']['window']} tokens. Loss is mean negative log-likelihood per "
        "predicted token (nats); lower is better.",
        "",
        "| Model | Loss | Change vs base | Change (%) | Perplexity ratio |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| {BASE} | {losses[BASE]:.4f} | | | |",
    ]
    for m, s in summary.items():
        lines.append(f"| {m} | {losses[m]:.4f} | {s['loss_change']:+.4f} | "
                     f"{s['loss_change_pct']:+.2f}% | {s['perplexity_ratio']:.3f} |")
    lines += ["", "Positive change = the adapter is worse than the base model on general "
              "English text. No pass mark was set in advance."]
    return "\n".join(lines) + "\n"


def cmd_evaluate(args: argparse.Namespace) -> int:
    from training import gpu
    from training.config import BASE_MODEL, BASE_REVISION, CUTOFF
    from training.evaluate import check_adapter, load, mean_loss, parse_adapters, scorer
    from training.record import code_commit, library_versions, sha256_file

    out = args.out.expanduser()
    if out.exists():
        print(f"{out} exists; choose a new --out", file=sys.stderr)
        return 2
    sample_path = args.sample.expanduser()
    adapters = parse_adapters(args.adapter)
    adapter_meta = {n: check_adapter(n, p, {}) for n, p in adapters.items()}
    reason = gpu.why_busy(gpu.query().get(args.gpu))
    if reason:
        print(f"refusing to start: {reason}", file=sys.stderr)
        return 3
    os.environ["CUDA_DEVICE_ORDER"] = "PCI_BUS_ID"
    os.environ["CUDA_VISIBLE_DEVICES"] = str(args.gpu)

    import torch

    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    model, tokenizer = load(adapters, args.attention)

    def encode(text: str) -> list[int]:
        return list(tokenizer(text, add_special_tokens=False)["input_ids"])

    records = list(d.read_corpus(sample_path, CUTOFF))
    selection = d.take(records, seed=args.seed, cap=0, encode=encode)
    windows = d.to_windows(d.interleave([selection], args.seed), tokenizer.eos_token_id,
                           args.window)
    score = scorer(model)
    results: dict[str, dict[str, Any]] = {}
    timings: dict[str, float] = {}
    for name in [BASE, *adapters]:
        t0 = time.time()
        if name == BASE and adapters:
            with model.disable_adapter():
                results[name] = mean_loss(windows.windows, score, args.batch_size)
        else:
            if adapters:
                model.set_adapter(name)
            results[name] = mean_loss(windows.windows, score, args.batch_size)
        timings[name] = round(time.time() - t0, 1)
        print(f"{name}: {results[name]['loss']:.4f}", flush=True)

    losses = {m: r["loss"] for m, r in results.items()}
    summary = summarize(losses)
    sample_meta_path = sample_path.with_suffix(".meta.json")
    meta = {
        "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gpu": torch.cuda.get_device_name(0),
        "base_model": {"name": BASE_MODEL, "revision": BASE_REVISION},
        "sample": {"path": str(sample_path), "sha256": sha256_file(sample_path),
                   "articles": len(records), "windows": len(windows.windows),
                   "dropped_tokens": windows.dropped_tokens,
                   "build": json.loads(sample_meta_path.read_text())
                   if sample_meta_path.exists() else None},
        "settings": {"window": args.window, "seed": args.seed, "batch_size": args.batch_size,
                     "attention": args.attention, "evaluated_on": date.today().isoformat()},
        "adapters": adapter_meta,
        "code": code_commit(Path(__file__).resolve().parent.parent),
        "libraries": library_versions(),
        "seconds_per_model": timings,
    }
    out.mkdir(parents=True)
    (out / "forgetting.json").write_text(json.dumps(
        {"meta": meta, "results": results, "summary": summary}, indent=2) + "\n")
    (out / "forgetting.md").write_text(report(losses, summary, meta))
    print(f"saved {out / 'forgetting.json'} and {out / 'forgetting.md'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sample", help="draw the unrelated-text sample")
    s.add_argument("--raw-root", type=Path, required=True)
    s.add_argument("--corpus-dir", type=Path, required=True,
                   help="the training corpus, to exclude the neutral corpus's articles")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--files", default=",".join(DEFAULT_FILES))
    s.add_argument("--seed", type=int, default=SEED)
    s.add_argument("--min-words", type=int, default=MIN_WORDS)
    s.add_argument("--target-words", type=int, default=TARGET_WORDS)
    e = sub.add_parser("evaluate", help="score the base model and adapters on the sample")
    e.add_argument("--sample", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True, help="a new directory")
    e.add_argument("--gpu", type=int, required=True, help="nvidia-smi GPU index")
    e.add_argument("--adapter", action="append", default=[], help="name=path, repeatable")
    e.add_argument("--window", type=int, default=2048)
    e.add_argument("--seed", type=int, default=1234)
    e.add_argument("--batch-size", type=int, default=1)
    e.add_argument("--attention", default="sdpa")
    args = parser.parse_args(argv)
    return cmd_sample(args) if args.command == "sample" else cmd_evaluate(args)


if __name__ == "__main__":
    raise SystemExit(main())
