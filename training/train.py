"""Train one LoRA adapter on Olmo 3 7B Instruct from one config file (ADR 0031).

    python -m training.train --config training/configs/<run>.toml [--dry-run]

Two stages share one adapter: continued pretraining on corpus text windows (``[cpt]``),
then supervised fine-tuning on Q&A pairs with loss on the answer only (``[sft]``).
Each stage records its validation loss before and after training on held-out
documents (or pairs from held-out documents), its peak GPU memory and its tokens per
second. The data is prepared and checked before the model is loaded, so an empty
stage fails in seconds, not after hours of an earlier stage. The adapter weights are
saved at every validation evaluation (``options.save_checkpoints``) and after each
stage; the final adapter is saved with ``training_record.json``: the config and its
hash, the base model and revision, the corpus version and file hashes, the library
versions, the code commit and the adapter's weight hashes.

``--dry-run`` prepares and counts the data with the tokenizer only (no GPU).

Runs on the Stetson server's training environment only (``training/README.md``).
Choose the GPU with ``CUDA_VISIBLE_DEVICES``; the script uses device 0 of what it sees.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import socket
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from training import data as d
from training.config import StageSection, TrainConfig, load_config
from training.record import (
    RECORD_NAME,
    adapter_hashes,
    code_commit,
    corpus_fingerprint,
    library_versions,
    sha256_json,
    write_record,
)

CODE_DIR = Path(__file__).resolve().parent.parent


def prepare_data(config: TrainConfig, tokenizer: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Token windows and chat examples for both stages, plus a summary for the record."""
    corpus_dir = Path(config.corpus.dir).expanduser()
    cutoff = date.fromisoformat(config.corpus.cutoff)

    def encode(text: str) -> list[int]:
        return list(tokenizer(text, add_special_tokens=False)["input_ids"])

    def render(messages: list[dict[str, str]], add_generation_prompt: bool) -> list[int]:
        ids = tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=add_generation_prompt,
            return_dict=False,
        )
        return list(ids)

    trains: list[d.Selection] = []
    vals: list[d.Selection] = []
    sources: dict[str, dict[str, Any]] = {}
    countries: dict[str, Any] = {}
    summary: dict[str, Any] = {"countries": countries}
    held_out_ids: set[str] = set()
    for country in config.corpus.countries:
        paths = d.corpus_files(corpus_dir, country, config.corpus.split)
        if config.corpus.split == "files":
            train_records = list(d.read_corpus(paths["train"], cutoff))
            val_records = list(d.read_corpus(paths["holdout"], cutoff))
            overlap = {r["id"] for r in train_records} & {r["id"] for r in val_records}
            if overlap:
                raise ValueError(f"{country}: {len(overlap)} documents are in both the train "
                                 f"and holdout files, e.g. {sorted(overlap)[0]}")
            records = train_records + val_records
            held_out_ids.update(r["id"] for r in val_records)
            train = d.take(train_records, seed=config.run.seed,
                           cap=config.corpus.max_train_tokens, encode=encode)
            val = d.take(val_records, seed=config.run.seed,
                         cap=config.corpus.max_val_tokens, encode=encode)
        else:
            records = list(d.read_corpus(paths["all"], cutoff))
            held_out_ids.update(r["id"] for r in records
                                if d.is_validation(r["id"], config.corpus.val_fraction))
            train, val = d.select(
                records, val_fraction=config.corpus.val_fraction, seed=config.run.seed,
                max_train_tokens=config.corpus.max_train_tokens,
                max_val_tokens=config.corpus.max_val_tokens, encode=encode,
            )
        sources.update({r["id"]: r for r in records})
        trains.append(train)
        vals.append(val)
        countries[country] = {
            "documents_in_build": len(records),
            "train": {"available_docs": train.available_docs, "docs": len(train.docs),
                      "words": train.words, "tokens": train.tokens},
            "val": {"available_docs": val.available_docs, "docs": len(val.docs),
                    "words": val.words, "tokens": val.tokens,
                    "date_range": [min((x["date"] for x in val.docs), default=None),
                                   max((x["date"] for x in val.docs), default=None)]},
            "val_doc_ids_sha256": sha256_json(sorted(x["id"] for x in val.docs)),
            "train_doc_ids_sha256": sha256_json(sorted(x["id"] for x in train.docs)),
        }
    words = sum(s.words for s in trains + vals)
    tokens = sum(s.tokens for s in trains + vals)
    summary["tokens_per_word"] = round(tokens / words, 4) if words else None

    out: dict[str, Any] = {}
    if config.cpt.enabled:
        eos = tokenizer.eos_token_id
        tw = d.to_windows(d.interleave(trains, config.run.seed), eos, config.cpt.max_length)
        vw = d.to_windows(d.interleave(vals, config.run.seed), eos, config.cpt.max_length)
        out["cpt"] = (tw.windows, vw.windows)
        summary["cpt"] = {"window": config.cpt.max_length, "train_windows": len(tw.windows),
                          "train_tokens": tw.tokens, "train_dropped_tokens": tw.dropped_tokens,
                          "val_windows": len(vw.windows), "val_tokens": vw.tokens,
                          "val_dropped_tokens": vw.dropped_tokens}
    if config.sft.enabled:
        system_prompt = config.corpus.qa_system_prompt
        pairs: list[d.QAPair] = []
        if config.corpus.qa_file:
            pairs += [p for p in d.load_qa(Path(config.corpus.qa_file).expanduser())
                      if p.country in config.corpus.countries]
        if config.corpus.qa_template_pairs:
            n = config.corpus.qa_template_pairs
            for train, val in zip(trains, vals, strict=True):
                pairs += d.template_pairs(train.docs, n) + d.template_pairs(val.docs, max(1, n // 5))
        rejected: dict[str, list[str]] = {}
        train_ex: list[d.ChatExample] = []
        val_ex: list[d.ChatExample] = []
        too_long = {"prompt_too_long": 0, "answer_too_long": 0}
        for pair in pairs:
            problems = d.check_qa(pair, sources.get(pair.source_doc_id), cutoff)
            if problems:
                rejected[pair.id] = problems
                continue
            example = d.chat_example(pair, render, system_prompt)
            reason = d.too_long(example, config.sft.max_length)
            if reason:
                too_long[reason] += 1
                continue
            held_out = pair.source_doc_id in held_out_ids
            (val_ex if held_out else train_ex).append(example)
        out["sft"] = ([(e.input_ids, e.labels) for e in train_ex],
                      [(e.input_ids, e.labels) for e in val_ex])
        summary["sft"] = {
            "pairs": len(pairs), "rejected": len(rejected),
            "rejected_examples": dict(list(rejected.items())[:20]),
            # Dropped whole, never cut (data.too_long).
            **too_long,
            "system_prompt": system_prompt or "(chat template default)",
            "train_examples": len(train_ex), "val_examples": len(val_ex),
            "train_tokens": sum(len(e.input_ids) for e in train_ex),
            "train_target_tokens": sum(e.target_tokens for e in train_ex),
            "val_target_tokens": sum(e.target_tokens for e in val_ex),
            "generators": sorted({p.generator for p in pairs}),
        }
    return out, summary


def check_rows(config: TrainConfig, rows: dict[str, Any]) -> None:
    """Refuse an enabled stage with no training or validation rows, before the model loads."""
    for name, stage in (("cpt", config.cpt), ("sft", config.sft)):
        if stage.enabled:
            train_rows, val_rows = rows[name]
            if not train_rows or not val_rows:
                raise ValueError(f"{name}: {len(train_rows)} training and {len(val_rows)} "
                                 "validation rows; both must be non-empty")


def columns(rows: list[Any], stage: str) -> dict[str, list[list[int]]]:
    """The pre-tokenized dataset TRL trains on as given: ``input_ids`` and ``labels``.

    TRL (1.17) uses a ``labels`` column unchanged, so -100 on the prompt keeps its loss
    off. Stage 1 windows are their own labels (every token is a target).
    """
    if stage == "cpt":
        return {"input_ids": rows, "labels": rows}
    return {"input_ids": [r[0] for r in rows], "labels": [r[1] for r in rows]}


def stage_schedule(n_rows: int, stage: StageSection) -> dict[str, int]:
    """Optimizer steps per pass, steps in all and steps between validation evaluations."""
    batch = stage.per_device_batch_size * stage.grad_accum
    steps_per_pass = max(1, math.ceil(n_rows / batch))
    total = stage.max_steps if stage.max_steps > 0 else math.ceil(steps_per_pass * stage.passes)
    every = max(1, steps_per_pass // stage.evals_per_pass) if stage.evals_per_pass else total
    return {"steps_per_pass": steps_per_pass, "planned_steps": total, "eval_steps": every}


def final_eval(log_history: list[dict[str, Any]], step: int) -> float | None:
    """The Trainer's own evaluation at the last step, if it made one."""
    for entry in reversed(log_history):
        if "eval_loss" in entry:
            return float(entry["eval_loss"]) if entry.get("step") == step else None
    return None


def run_stage(model: Any, tokenizer: Any, config: TrainConfig, name: str, stage: StageSection,
              train_rows: list[Any], val_rows: list[Any], out_dir: Path) -> dict[str, Any]:
    import torch
    from datasets import Dataset
    from transformers import TrainerCallback
    from trl import SFTConfig, SFTTrainer

    schedule = stage_schedule(len(train_rows), stage)
    eval_steps = schedule["eval_steps"]
    peaks = {"allocated": 0, "reserved": 0}

    class Peak(TrainerCallback):
        def on_step_end(self, args: Any, state: Any, control: Any, **kwargs: Any) -> None:
            peaks["allocated"] = max(peaks["allocated"], torch.cuda.max_memory_allocated())
            peaks["reserved"] = max(peaks["reserved"], torch.cuda.max_memory_reserved())

    args = SFTConfig(
        output_dir=str(out_dir / "checkpoints" / name),
        num_train_epochs=stage.passes,
        max_steps=stage.max_steps,
        learning_rate=stage.learning_rate,
        lr_scheduler_type=stage.lr_scheduler,
        warmup_steps=stage.warmup_ratio,  # a value below 1 is a fraction of the steps
        weight_decay=stage.weight_decay,
        per_device_train_batch_size=stage.per_device_batch_size,
        per_device_eval_batch_size=stage.per_device_batch_size,
        gradient_accumulation_steps=stage.grad_accum,
        gradient_checkpointing=config.gradient_checkpointing,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        bf16=True,
        optim="adamw_torch_fused",
        max_length=stage.max_length,
        packing=False,
        eval_strategy="steps",
        eval_steps=eval_steps,
        save_strategy="steps" if config.save_checkpoints else "no",
        save_steps=eval_steps,
        save_only_model=True,
        logging_steps=5,
        report_to="none",
        seed=config.run.seed,
        data_seed=config.run.seed,
        include_num_input_tokens_seen="non_padding",
        dataloader_num_workers=0,
    )
    trainer = SFTTrainer(model=model, args=args,
                         train_dataset=Dataset.from_dict(columns(train_rows, name)),
                         eval_dataset=Dataset.from_dict(columns(val_rows, name)),
                         processing_class=tokenizer, callbacks=[Peak()])
    before = trainer.evaluate()
    torch.cuda.reset_peak_memory_stats()
    started = time.time()
    result = trainer.train()
    seconds = time.time() - started
    # The Trainer evaluates at the last step itself; evaluate again only if it did not.
    after = final_eval(trainer.state.log_history, trainer.state.global_step)
    if after is None:
        after = trainer.evaluate().get("eval_loss")
    tokens_seen = int(trainer.state.num_input_tokens_seen)
    train_runtime = float(result.metrics.get("train_runtime", seconds))
    return {
        "examples": {"train": len(train_rows), "val": len(val_rows)},
        "optimizer_steps": int(trainer.state.global_step),
        **schedule,
        "val_loss_before": before.get("eval_loss"),
        "val_loss_after": after,
        "train_loss": result.metrics.get("train_loss"),
        "train_runtime_s": round(train_runtime, 1),
        "tokens_seen": tokens_seen,
        "tokens_per_second": round(tokens_seen / train_runtime, 1) if train_runtime else None,
        "peak_memory_gib": {k: round(v / 2**30, 2) for k, v in peaks.items()},
        "log_history": trainer.state.log_history,
    }


def load_tokenizer(config: TrainConfig) -> Any:
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(config.base_model.name,
                                         revision=config.base_model.revision)


def load_model(config: TrainConfig) -> Any:
    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig

    quant = None
    if config.lora.method == "qlora":
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                   bnb_4bit_use_double_quant=True,
                                   bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(
        config.base_model.name, revision=config.base_model.revision, dtype=torch.bfloat16,
        device_map={"": 0}, attn_implementation=config.attention, quantization_config=quant,
    )
    model.config.use_cache = False
    if quant is not None:
        model = prepare_model_for_kbit_training(
            model, use_gradient_checkpointing=config.gradient_checkpointing)
    target = config.lora.target_modules
    lora = LoraConfig(r=config.lora.r, lora_alpha=config.lora.alpha,
                      lora_dropout=config.lora.dropout, bias="none", task_type="CAUSAL_LM",
                      target_modules=target if isinstance(target, str) else list(target))
    return get_peft_model(model, lora)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", help="prepare and count data only")
    args = parser.parse_args(argv)
    config, config_sha = load_config(args.config)
    out_dir = Path(config.run.output_dir).expanduser() / config.run.name
    if (out_dir / "adapter" / RECORD_NAME).exists():
        print(f"{out_dir} already holds a finished run; choose a new run.name", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    random.seed(config.run.seed)

    tokenizer = load_tokenizer(config)
    rows, summary = prepare_data(config, tokenizer)
    (out_dir / "data_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if args.dry_run:
        print(json.dumps(summary, indent=2))
        return 0
    check_rows(config, rows)

    import torch
    from transformers import set_seed

    set_seed(config.run.seed)
    model = load_model(config)
    load_peak = torch.cuda.max_memory_reserved()
    enabled = [(n, s) for n, s in (("cpt", config.cpt), ("sft", config.sft)) if s.enabled]
    stages: dict[str, Any] = {}
    for i, (name, stage) in enumerate(enabled):
        train_rows, val_rows = rows[name]
        stages[name] = run_stage(model, tokenizer, config, name, stage, train_rows, val_rows,
                                 out_dir)
        if i < len(enabled) - 1:
            # Keep each finished stage, so a failure in a later one loses nothing.
            stage_dir = out_dir / f"adapter-after-{name}"
            model.save_pretrained(str(stage_dir))
            stages[name]["adapter_after_stage"] = adapter_hashes(stage_dir)
        print(json.dumps({name: {k: v for k, v in stages[name].items()
                                 if k != "log_history"}}, indent=2), flush=True)
    adapter_dir = out_dir / "adapter"
    model.save_pretrained(str(adapter_dir))
    (adapter_dir / "config.toml").write_bytes(args.config.read_bytes())
    template = tokenizer.chat_template or ""
    record = {
        "run": config.run.name,
        "adapter": config.run.adapter,
        "started_utc": started,
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": socket.gethostname(),
        "gpu": torch.cuda.get_device_name(0),
        "config_sha256": config_sha,
        "config": config.to_dict(),
        "base_model": {"name": config.base_model.name, "revision": config.base_model.revision,
                       "chat_template_sha256": sha256_json(template)},
        "corpus": corpus_fingerprint(Path(config.corpus.dir).expanduser(),
                                     config.corpus.countries, config.corpus.split),
        "data": summary,
        "code": code_commit(CODE_DIR),
        "libraries": library_versions(),
        "model_load_peak_reserved_gib": round(load_peak / 2**30, 2),
        "trainable_parameters": sum(p.numel() for p in model.parameters() if p.requires_grad),
        "stages": stages,
        "weights": adapter_hashes(adapter_dir),
    }
    write_record(adapter_dir / RECORD_NAME, record)
    print(f"adapter {record['weights']['adapter_sha256']} saved to {adapter_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
