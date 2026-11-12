"""One TOML file holds every setting of a training run.

Unknown keys are refused, so a misspelled setting cannot silently fall back to a
default. The file's bytes are hashed into the run record (``record.py``).
"""

from __future__ import annotations

import hashlib
import tomllib
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path
from typing import Any

# ADR 0031 and the serving guide: the exact base model and revision already served.
BASE_MODEL = "allenai/Olmo-3-7B-Instruct"
BASE_REVISION = "6e5971d9eba42665f5bd5a0fcf047f299ce1dccc"
# Olmo 3's stated pretraining cutoff; training documents end here (ADR 0031).
CUTOFF = date(2024, 12, 31)
COUNTRIES = ("china", "united_states", "russia", "iran")
# The neutral control corpus (ADR 0031) trains the neutral adapter.
CORPORA = (*COUNTRIES, "neutral")
# "hash": split ``<corpus>.jsonl`` by a hash of the document ID (the trial's phase1-v4).
# "files": the build's own split, ``<corpus>.train.jsonl`` and ``<corpus>.holdout.jsonl``
# (phase1-v5 on); the holdout file is the validation set and ``val_fraction`` is unused.
SPLITS = ("hash", "files")
METHODS = ("lora", "qlora")
SCHEDULERS = ("cosine", "linear", "constant_with_warmup")
ATTENTION = ("sdpa", "eager", "flex_attention", "flash_attention_2")


@dataclass(frozen=True)
class RunSection:
    name: str
    output_dir: str
    seed: int = 1234
    # A label for the adapter: a country, or "neutral" for the control adapter (ADR 0031).
    adapter: str = ""


@dataclass(frozen=True)
class BaseModelSection:
    name: str = BASE_MODEL
    revision: str = BASE_REVISION


@dataclass(frozen=True)
class CorpusSection:
    dir: str
    countries: tuple[str, ...]
    split: str = "hash"
    # Documents are split into train and validation by a hash of their ID, before any
    # sampling, so a document is never in both.
    val_fraction: float = 0.05
    # Per-country caps after the split (0 means no cap). Documents are taken in a
    # seeded hash order until the cap is reached.
    max_train_tokens: int = 0
    max_val_tokens: int = 0
    cutoff: str = CUTOFF.isoformat()
    # Optional Q&A pairs (JSONL, see ``data.QAPair``) for the second stage.
    qa_file: str = ""
    # Trial only: build this many template Q&A pairs per country from the sampled
    # training documents (and a fifth as many from the validation documents) to exercise
    # the second stage. Not a training-data source.
    qa_template_pairs: int = 0
    # The system turn of every Q&A example. Empty means the chat template's own default
    # (for Olmo 3, a generic function-calling assistant prompt), which is not what the
    # simulation sends at serving time; the owner decides which to train with.
    qa_system_prompt: str = ""


@dataclass(frozen=True)
class LoraSection:
    method: str = "lora"
    r: int = 16
    alpha: int = 32
    dropout: float = 0.05
    target_modules: str | tuple[str, ...] = "all-linear"


@dataclass(frozen=True)
class StageSection:
    enabled: bool = True
    max_length: int = 2048
    learning_rate: float = 1e-4
    passes: float = 1.0
    per_device_batch_size: int = 1
    grad_accum: int = 16
    warmup_ratio: float = 0.03
    lr_scheduler: str = "cosine"
    weight_decay: float = 0.0
    # Validation evaluations per pass (0 = only at the end of the stage).
    evals_per_pass: int = 2
    # Stop after this many optimizer steps (-1 = run every pass). For memory and speed probes.
    max_steps: int = -1


@dataclass(frozen=True)
class TrainConfig:
    run: RunSection
    corpus: CorpusSection
    base_model: BaseModelSection = field(default_factory=BaseModelSection)
    lora: LoraSection = field(default_factory=LoraSection)
    cpt: StageSection = field(default_factory=StageSection)
    sft: StageSection = field(default_factory=lambda: StageSection(enabled=False))
    gradient_checkpointing: bool = True
    # transformers attention implementation; "sdpa" unless a probe shows another fits better.
    attention: str = "sdpa"
    # Save the adapter weights at every validation evaluation (``checkpoints/<stage>/``),
    # so the adapter at the lowest validation loss can be recovered. Weights only: a
    # stopped run restarts from the beginning.
    save_checkpoints: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _build(cls: type, table: dict[str, Any], where: str) -> Any:
    names = {f.name for f in fields(cls)}
    unknown = sorted(set(table) - names)
    if unknown:
        raise ValueError(f"[{where}] unknown keys: {', '.join(unknown)}")
    values = {k: tuple(v) if isinstance(v, list) else v for k, v in table.items()}
    return cls(**values)


def parse_config(data: dict[str, Any]) -> TrainConfig:
    sections = {"run", "corpus", "base_model", "lora", "cpt", "sft", "options"}
    unknown = sorted(set(data) - sections)
    if unknown:
        raise ValueError(f"unknown sections: {', '.join(unknown)}")
    for required in ("run", "corpus"):
        if required not in data:
            raise ValueError(f"missing section [{required}]")
    options = data.get("options", {})
    unknown_options = sorted(set(options) - {"gradient_checkpointing", "attention",
                                             "save_checkpoints"})
    if unknown_options:
        raise ValueError(f"[options] unknown keys: {', '.join(unknown_options)}")
    config = TrainConfig(
        run=_build(RunSection, data["run"], "run"),
        corpus=_build(CorpusSection, data["corpus"], "corpus"),
        base_model=_build(BaseModelSection, data.get("base_model", {}), "base_model"),
        lora=_build(LoraSection, data.get("lora", {}), "lora"),
        cpt=_build(StageSection, data.get("cpt", {}), "cpt"),
        sft=_build(StageSection, {"enabled": False, **data.get("sft", {})}, "sft"),
        gradient_checkpointing=bool(options.get("gradient_checkpointing", True)),
        attention=str(options.get("attention", "sdpa")),
        save_checkpoints=bool(options.get("save_checkpoints", True)),
    )
    validate(config)
    return config


def validate(config: TrainConfig) -> None:
    corpus = config.corpus
    if not corpus.countries or set(corpus.countries) - set(CORPORA):
        raise ValueError(f"corpus.countries must be drawn from {CORPORA}")
    if corpus.split not in SPLITS:
        raise ValueError(f"corpus.split must be one of {SPLITS}")
    if len(set(corpus.countries)) != len(corpus.countries):
        raise ValueError("corpus.countries has duplicates")
    if not 0 < corpus.val_fraction < 1:
        raise ValueError("corpus.val_fraction must be in (0, 1)")
    if date.fromisoformat(corpus.cutoff) > CUTOFF:
        raise ValueError(f"corpus.cutoff may not be later than {CUTOFF} (ADR 0031)")
    if corpus.max_train_tokens < 0 or corpus.max_val_tokens < 0 or corpus.qa_template_pairs < 0:
        raise ValueError("token caps and qa_template_pairs must be >= 0")
    if config.base_model.name != BASE_MODEL or config.base_model.revision != BASE_REVISION:
        raise ValueError(f"the adapters train on {BASE_MODEL} at revision {BASE_REVISION}")
    lora = config.lora
    if config.attention not in ATTENTION:
        raise ValueError(f"options.attention must be one of {ATTENTION}")
    if lora.method not in METHODS:
        raise ValueError(f"lora.method must be one of {METHODS}")
    if lora.r <= 0 or lora.alpha <= 0 or not 0 <= lora.dropout < 1:
        raise ValueError("lora.r and lora.alpha must be positive, lora.dropout in [0, 1)")
    if not config.cpt.enabled and not config.sft.enabled:
        raise ValueError("at least one stage (cpt or sft) must be enabled")
    for name, stage in (("cpt", config.cpt), ("sft", config.sft)):
        if stage.lr_scheduler not in SCHEDULERS:
            raise ValueError(f"{name}.lr_scheduler must be one of {SCHEDULERS}")
        if stage.max_length < 16 or stage.learning_rate <= 0 or stage.passes <= 0:
            raise ValueError(f"{name}: max_length >= 16, learning_rate > 0 and passes > 0")
        if stage.per_device_batch_size < 1 or stage.grad_accum < 1 or stage.evals_per_pass < 0:
            raise ValueError(f"{name}: batch size and grad_accum >= 1, evals_per_pass >= 0")
        # transformers reads warmup_steps below 1 as a fraction of the steps and 1 or
        # more as a step count, so a ratio of 1 or more would silently change meaning.
        if not 0 <= stage.warmup_ratio < 1:
            raise ValueError(f"{name}.warmup_ratio must be in [0, 1)")
    if config.sft.enabled and not (corpus.qa_file or corpus.qa_template_pairs):
        raise ValueError("sft is enabled but neither corpus.qa_file nor qa_template_pairs is set")


def load_config(path: Path) -> tuple[TrainConfig, str]:
    """Return the parsed config and the sha256 of the file's bytes."""
    raw = path.read_bytes()
    return parse_config(tomllib.loads(raw.decode("utf-8"))), hashlib.sha256(raw).hexdigest()
