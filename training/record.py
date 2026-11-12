"""The run record written next to every adapter (ADR 0030).

Recordings must identify the exact model behind each country: base model and
revision, the adapter's weight hashes, the training-corpus version and the settings.
``training_record.json`` holds all of these; ``adapter_sha256`` is the hash a
recording cites.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable
from importlib import metadata
from pathlib import Path
from typing import Any

from training.data import corpus_files

RECORD_NAME = "training_record.json"
RECORD_VERSION = 1
LIBRARIES = (
    "torch", "transformers", "trl", "peft", "accelerate", "datasets", "bitsandbytes",
    "safetensors", "tokenizers",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def library_versions(names: Iterable[str] = LIBRARIES) -> dict[str, str]:
    versions = {}
    for name in names:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = "not installed"
    return versions


def corpus_fingerprint(corpus_dir: Path, countries: Iterable[str],
                       split: str = "hash") -> dict[str, Any]:
    """The build's manifest plus a hash of each corpus file the run reads."""
    manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    files: dict[str, Any] = {}
    for c in countries:
        paths = corpus_files(corpus_dir, c, split)
        files[c] = (sha256_file(paths["all"]) if split == "hash"
                    else {k: sha256_file(v) for k, v in paths.items()})
    return {
        "dir": str(corpus_dir),
        # phase1-v4 names its version corpus_version; phase1-v5 on, training_version.
        "corpus_version": manifest.get("corpus_version") or manifest.get("training_version"),
        "split": split,
        "code_commit": manifest.get("code_commit"),
        "code_dirty": manifest.get("code_dirty"),
        "terms_unclear_included": manifest.get("terms_unclear_included"),
        "excluded_license_classes": manifest.get("excluded_license_classes"),
        "cutoff": manifest.get("cutoff"),
        "manifest_sha256": sha256_file(corpus_dir / "manifest.json"),
        "files": files,
    }


def code_commit(code_dir: Path) -> dict[str, Any]:
    """The training code's commit, from a ``COMMIT`` file written when it was deployed.

    The server copy is exported with ``git archive`` (no ``.git``), so the deploy step
    writes the commit; ``TRAINING_CODE_COMMIT`` overrides it for local runs.
    """
    commit = os.environ.get("TRAINING_CODE_COMMIT", "")
    commit_file = code_dir / "COMMIT"
    if not commit and commit_file.exists():
        commit = commit_file.read_text(encoding="utf-8").strip()
    return {"commit": commit or "unknown", "source": "env" if os.environ.get(
        "TRAINING_CODE_COMMIT") else ("COMMIT file" if commit_file.exists() else "none")}


def adapter_hashes(adapter_dir: Path) -> dict[str, Any]:
    """sha256 of every file PEFT saved, and one hash over the weights and config."""
    files = {
        p.name: sha256_file(p) for p in sorted(adapter_dir.iterdir())
        if p.is_file() and p.name != RECORD_NAME
    }
    core = {k: files[k] for k in ("adapter_model.safetensors", "adapter_config.json") if k in files}
    if len(core) != 2:
        raise FileNotFoundError(f"{adapter_dir} lacks adapter_model.safetensors or adapter_config.json")
    return {"files": files, "adapter_sha256": sha256_json(core)}


def write_record(path: Path, record: dict[str, Any]) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"record_version": RECORD_VERSION, **record}, indent=2,
                              sort_keys=False) + "\n", encoding="utf-8")
    tmp.replace(path)
