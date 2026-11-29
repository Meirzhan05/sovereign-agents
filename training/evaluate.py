"""Cross-corpus held-out loss: every adapter, and the base model, on every corpus's holdout.

    python -m training.evaluate --corpus-dir ~/sovereign-agents-data/corpus/phase1-v7 \\
        --out ~/sovereign-agents-data/training/m7-run1/eval --gpu 1 \\
        --adapter china=~/sovereign-agents-data/training/m7-run1/china-r64-lr4e-4-p2/adapter ...

Two adapter training checks come from one table of losses (nats per token):

- **Country specificity.** For each corpus, the gain of each adapter over the base model
  (base loss minus adapter loss). The corpus's own adapter should have the largest gain.
  Gains are compared within a corpus, because corpora differ in difficulty: raw losses
  across corpora are not comparable.
- **Forgetting (partial).** The change in loss on the neutral corpus's holdout for each
  country adapter. That corpus is English Wikipedia matched to the countries' topic
  tags and, from phase1-v7, to their topic shares (``corpus/phase1_v7/sources/neutral.md``),
  so it is close to the training text:
  a fall here does not show that general ability is intact (the pooled trial adapter
  B-r64-lr4e-4-p2 lowered it by 13%), but a rise is a warning. A test on text
  unrelated to the topics, and the simulation's JSON check, are separate.

No pass mark is set here; the report states the numbers and which adapter gains most.

The windows are built exactly as the training run builds its validation set (each
holdout file in seeded order, documents joined with EOS, cut into fixed windows), so a
country adapter's number on its own corpus matches the training run's final
``eval_loss``. An adapter is refused if its training record names another base revision
or a different holdout file than the one evaluated.

With no ``--adapter`` the base model alone is evaluated (a smoke run).
Runs on the Stetson server's training environment (``training/README.md``).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from training import data as d
from training import gpu
from training.config import BASE_MODEL, BASE_REVISION, CORPORA, COUNTRIES, CUTOFF
from training.record import (
    RECORD_NAME,
    adapter_hashes,
    code_commit,
    library_versions,
    sha256_file,
)

CODE_DIR = Path(__file__).resolve().parent.parent
BASE = "base"
NEUTRAL = "neutral"
# A batch of windows -> (summed negative log-likelihood, number of predicted tokens).
ScoreBatch = Callable[[list[list[int]]], tuple[float, int]]


# --- data --------------------------------------------------------------------------------


def holdout_windows(corpus_dir: Path, corpus: str, *, encode: d.Encode, eos_id: int,
                    window: int, seed: int, max_windows: int = 0) -> d.Windows:
    """The corpus's holdout windows, built as the training run builds its validation set."""
    path = d.corpus_files(corpus_dir, corpus, "files")["holdout"]
    records = list(d.read_corpus(path, CUTOFF))
    selection = d.take(records, seed=seed, cap=0, encode=encode)
    windows = d.to_windows(d.interleave([selection], seed), eos_id, window)
    if max_windows:
        windows = d.Windows(windows.windows[:max_windows], windows.dropped_tokens)
    return windows


def parse_adapters(values: Sequence[str]) -> dict[str, Path]:
    """``name=path`` pairs; a name is a corpus name (the adapter's own corpus)."""
    adapters: dict[str, Path] = {}
    for value in values:
        name, sep, path = value.partition("=")
        if not sep or not path:
            raise ValueError(f"--adapter takes name=path, got {value!r}")
        if name not in CORPORA:
            raise ValueError(f"adapter name {name!r} must be a corpus name: {CORPORA}")
        if name in adapters:
            raise ValueError(f"adapter {name!r} given twice")
        adapters[name] = Path(path).expanduser()
    return adapters


def check_adapter(name: str, adapter_dir: Path, holdout_sha256: Mapping[str, str]) -> dict[str, Any]:
    """The adapter's provenance; refuse one trained on another base or holdout."""
    record_path = adapter_dir / RECORD_NAME
    record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else {}
    base = record.get("base_model", {})
    if base and (base.get("name"), base.get("revision")) != (BASE_MODEL, BASE_REVISION):
        raise ValueError(f"adapter {name} was trained on {base}, not {BASE_MODEL}@{BASE_REVISION}")
    files = record.get("corpus", {}).get("files", {})
    for corpus, hashes in files.items():
        expected = hashes.get("holdout") if isinstance(hashes, dict) else None
        if expected and corpus in holdout_sha256 and expected != holdout_sha256[corpus]:
            raise ValueError(f"adapter {name} was trained against a different {corpus} holdout "
                             f"file ({expected[:12]}... vs {holdout_sha256[corpus][:12]}...)")
    return {"dir": str(adapter_dir), "run": record.get("run"), "has_record": bool(record),
            "trained_on": sorted(files), "weights": adapter_hashes(adapter_dir)}


# --- scoring -----------------------------------------------------------------------------


def mean_loss(windows: Sequence[list[int]], score: ScoreBatch, batch_size: int) -> dict[str, Any]:
    """Token-weighted mean negative log-likelihood over all windows."""
    total, tokens = 0.0, 0
    for start in range(0, len(windows), batch_size):
        nll, n = score(list(windows[start:start + batch_size]))
        total += nll
        tokens += n
    loss = total / tokens if tokens else math.nan
    return {"loss": loss, "perplexity": math.exp(loss) if tokens else math.nan,
            "windows": len(windows), "predicted_tokens": tokens}


def summarize(losses: Mapping[str, Mapping[str, float]]) -> dict[str, Any]:
    """Gains over the base model, the best adapter per corpus, and the neutral change.

    ``losses[model][corpus]``; ``model`` is ``"base"`` or an adapter named for its corpus.
    """
    base = losses[BASE]
    corpora = list(base)
    adapters = [m for m in losses if m != BASE]
    gain = {m: {c: base[c] - losses[m][c] for c in corpora} for m in adapters}
    best = {}
    for c in corpora:
        if adapters:
            top = max(adapters, key=lambda m: gain[m][c])
            best[c] = {"adapter": top, "gain": gain[top][c],
                       "own_adapter_best": top == c if c in adapters else None}
    specificity = {}
    for m in adapters:
        if m not in corpora:
            continue
        others = [c for c in corpora if c in COUNTRIES and c != m]
        other_mean = sum(gain[m][c] for c in others) / len(others) if others else math.nan
        specificity[m] = {"own_gain": gain[m][m], "mean_gain_on_other_countries": other_mean,
                          "own_minus_other": gain[m][m] - other_mean}
    forgetting = {}
    if NEUTRAL in corpora:
        for m in adapters:
            if m == NEUTRAL:
                continue
            change = losses[m][NEUTRAL] - base[NEUTRAL]
            forgetting[m] = {"neutral_loss_change": change,
                             "neutral_loss_change_pct": 100 * change / base[NEUTRAL]}
    return {"gain_over_base": gain, "best_adapter_per_corpus": best,
            "specificity": specificity, "forgetting": forgetting}


def report(losses: Mapping[str, Mapping[str, float]], summary: Mapping[str, Any],
           meta: Mapping[str, Any]) -> str:
    corpora = list(losses[BASE])
    models = list(losses)
    head = "| Model | " + " | ".join(corpora) + " |"
    rule = "| --- |" + " ---: |" * len(corpora)
    lines = [
        "# Cross-corpus held-out loss",
        "",
        f"Run {meta['finished_utc']} on {meta['gpu']}; base {BASE_MODEL}@{BASE_REVISION[:7]}; "
        f"corpus {meta['corpus']['version']}; code {meta['code']['commit'][:7]}. "
        "Loss is mean negative log-likelihood per predicted token (nats) on each corpus's "
        "holdout file; lower is better.",
        "",
        "## Loss", "", head, rule,
    ]
    for m in models:
        lines.append(f"| {m} | " + " | ".join(f"{losses[m][c]:.4f}" for c in corpora) + " |")
    gain = summary["gain_over_base"]
    if gain:
        lines += ["", "## Gain over the base model (base loss minus adapter loss)",
                  "", "Compare down a column: the corpus's own adapter should gain most.",
                  "", head, rule]
        for m in gain:
            cells = []
            for c in corpora:
                star = " **best**" if summary["best_adapter_per_corpus"][c]["adapter"] == m else ""
                cells.append(f"{gain[m][c]:+.4f}{star}")
            lines.append(f"| {m} | " + " | ".join(cells) + " |")
    if summary["specificity"]:
        lines += ["", "## Country specificity", "",
                  "| Adapter | Own gain | Mean gain on other countries | Own minus other | "
                  "Own adapter best on own corpus |", "| --- | ---: | ---: | ---: | --- |"]
        for m, s in summary["specificity"].items():
            own_best = summary["best_adapter_per_corpus"][m]["own_adapter_best"]
            lines.append(f"| {m} | {s['own_gain']:+.4f} | {s['mean_gain_on_other_countries']:+.4f} "
                         f"| {s['own_minus_other']:+.4f} | {'yes' if own_best else 'no'} |")
    if summary["forgetting"]:
        lines += ["", "## Change on the neutral holdout (partial forgetting check)", "",
                  "Positive = worse than the base model. The neutral corpus is topic-matched "
                  "Wikipedia, close to the training text, so a fall does not show that general "
                  "ability is intact; a rise is a warning.", "",
                  "| Adapter | Loss change | Change (%) |", "| --- | ---: | ---: |"]
        for m, f in summary["forgetting"].items():
            lines.append(f"| {m} | {f['neutral_loss_change']:+.4f} | "
                         f"{f['neutral_loss_change_pct']:+.2f}% |")
    return "\n".join(lines) + "\n"


# --- model -------------------------------------------------------------------------------


def load(adapters: Mapping[str, Path], attention: str) -> tuple[Any, Any]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, revision=BASE_REVISION)
    model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL, revision=BASE_REVISION, dtype=torch.bfloat16, device_map={"": 0},
        attn_implementation=attention,
    )
    model.config.use_cache = False
    if adapters:
        from peft import PeftModel

        items = list(adapters.items())
        model = PeftModel.from_pretrained(model, str(items[0][1]), adapter_name=items[0][0])
        for name, path in items[1:]:
            model.load_adapter(str(path), adapter_name=name)
    model.eval()
    return model, tokenizer


def scorer(model: Any) -> ScoreBatch:
    import torch

    def score(batch: list[list[int]]) -> tuple[float, int]:
        ids = torch.tensor(batch, device=model.device)
        with torch.inference_mode():
            logits = model(input_ids=ids).logits[:, :-1, :].float()
            targets = ids[:, 1:]
            nll = torch.nn.functional.cross_entropy(
                logits.reshape(-1, logits.size(-1)), targets.reshape(-1), reduction="sum")
        return float(nll), int(targets.numel())

    return score


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--corpus-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="a new directory")
    parser.add_argument("--gpu", type=int, required=True, help="nvidia-smi GPU index")
    parser.add_argument("--adapter", action="append", default=[], help="name=path, repeatable")
    parser.add_argument("--corpora", default=",".join(CORPORA))
    parser.add_argument("--window", type=int, default=2048)
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--max-windows", type=int, default=0, help="per corpus; 0 = all")
    parser.add_argument("--attention", default="sdpa")
    args = parser.parse_args(argv)

    corpora = [c for c in args.corpora.split(",") if c]
    if set(corpora) - set(CORPORA) or len(set(corpora)) != len(corpora):
        print(f"--corpora must be distinct names from {CORPORA}", file=sys.stderr)
        return 2
    corpus_dir = args.corpus_dir.expanduser()
    out = args.out.expanduser()
    if out.exists():
        print(f"{out} exists; choose a new --out", file=sys.stderr)
        return 2
    adapters = parse_adapters(args.adapter)
    holdout_sha = {c: sha256_file(d.corpus_files(corpus_dir, c, "files")["holdout"])
                   for c in corpora}
    adapter_meta = {n: check_adapter(n, p, holdout_sha) for n, p in adapters.items()}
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

    windows = {c: holdout_windows(corpus_dir, c, encode=encode, eos_id=tokenizer.eos_token_id,
                                  window=args.window, seed=args.seed,
                                  max_windows=args.max_windows) for c in corpora}
    score = scorer(model)
    results: dict[str, dict[str, Any]] = {}
    timings: dict[str, float] = {}
    for name in [BASE, *adapters]:
        t0 = time.time()
        results[name] = {}
        for c in corpora:
            if name == BASE and adapters:
                with model.disable_adapter():
                    results[name][c] = mean_loss(windows[c].windows, score, args.batch_size)
            else:
                if adapters:
                    model.set_adapter(name)
                results[name][c] = mean_loss(windows[c].windows, score, args.batch_size)
            print(f"{name} on {c}: {results[name][c]['loss']:.4f}", flush=True)
        timings[name] = round(time.time() - t0, 1)

    losses = {m: {c: r["loss"] for c, r in rows.items()} for m, rows in results.items()}
    summary = summarize(losses)
    manifest = corpus_dir / "manifest.json"
    manifest_data = json.loads(manifest.read_text(encoding="utf-8"))
    meta = {
        "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "gpu": torch.cuda.get_device_name(0),
        "base_model": {"name": BASE_MODEL, "revision": BASE_REVISION},
        "corpus": {"dir": str(corpus_dir),
                   "version": manifest_data.get("training_version")
                   or manifest_data.get("corpus_version"),
                   "manifest_sha256": sha256_file(manifest),
                   "holdout_sha256": holdout_sha,
                   "windows": {c: len(w.windows) for c, w in windows.items()},
                   "dropped_tokens": {c: w.dropped_tokens for c, w in windows.items()}},
        "settings": {"window": args.window, "seed": args.seed, "batch_size": args.batch_size,
                     "max_windows": args.max_windows, "attention": args.attention,
                     "cutoff": CUTOFF.isoformat(), "evaluated_on": date.today().isoformat()},
        "adapters": adapter_meta,
        "code": code_commit(CODE_DIR),
        "libraries": library_versions(),
        "seconds_per_model": timings,
    }
    out.mkdir(parents=True)
    (out / "eval.json").write_text(json.dumps(
        {"meta": meta, "results": results, "summary": summary}, indent=2) + "\n")
    (out / "eval.md").write_text(report(losses, summary, meta))
    print(f"saved {out / 'eval.json'} and {out / 'eval.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
