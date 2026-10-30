"""Knowledge-cutoff probes for the served models (Milestone 3, holdout plan Section 3.6).

Each probe sends stateless requests to the local model server and writes a JSON record
of every prompt, sampling setting and answer. Downloads and raw records stay outside
git, under ``probes_dir()``; summaries worth citing are copied into
``docs/research/probe-results/``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from corpus import data_root
from sovereign_agents.local_provider import REVISION_SOURCE, local_adapter_from_environment
from sovereign_agents.providers import OpenAIAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]

# Read a field from an SDK object or a plain dict (tests use dicts).
value = OpenAIAdapter._value


@dataclass(frozen=True)
class LocalModel:
    """The served model, as simulation runs configure it, and a client for it."""

    client: Any
    model: str
    revision: str

    def provenance(self) -> dict[str, str]:
        return {
            "model": self.model,
            "model_revision": self.revision,
            "model_revision_source": REVISION_SOURCE,
        }


def probes_dir() -> Path:
    """Raw downloads and probe records (never inside the repository)."""
    return data_root() / "probes"


def load_environment() -> None:
    """Load the repository's ``.env`` without overriding the process environment."""
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env", override=False)


def local_model() -> LocalModel:
    """The model and client from ``LOCAL_MODEL_*``, built as simulation runs build them."""
    load_environment()
    # The probes use only the adapter's settings and client, not its request contract.
    adapter = local_adapter_from_environment(rules_version="v1")
    if adapter._client is None:
        raise RuntimeError("LOCAL_MODEL_API_KEY is not set; see docs/setup/stetson-olmo-serving.md")
    return LocalModel(client=adapter._client, model=adapter.model_id, revision=adapter.model_revision)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def write_record(path: Path, record: dict[str, Any]) -> None:
    """Write a record atomically, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    partial.rename(path)


def failure(exc: BaseException) -> dict[str, str]:
    """A failure note for a record. Provider errors can echo request bodies, so only
    the exception type is kept, as the local adapter does."""
    return {"status": "failed", "error": type(exc).__name__}
