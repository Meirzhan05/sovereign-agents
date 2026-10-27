"""Country-document corpus for the per-country LoRA adapters (Milestone 4, phase 1).

Raw downloads and built corpora live outside git, under ``data_root()``.
"""

from __future__ import annotations

import os
from pathlib import Path


def data_root() -> Path:
    """Root folder for raw and built corpus data (never inside the repository)."""
    return Path(os.environ.get("SOVEREIGN_DATA_DIR", "~/sovereign-agents-data")).expanduser()


def raw_dir() -> Path:
    return data_root() / "raw"


def build_dir() -> Path:
    return data_root() / "corpus"
