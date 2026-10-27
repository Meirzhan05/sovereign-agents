"""Exact and near-duplicate removal.

Documents are visited in a fixed order (earliest date first, then source and id), so
the earliest copy of a repeated text is the one kept. Exact duplicates share a hash of
their normalized text. Near duplicates are found with MinHash over word 5-gram
shingles, banded locality-sensitive hashing for candidates, and a Jaccard estimate
threshold to confirm them.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np

from corpus.schema import Document

_WORD = re.compile(r"\w+")

SHINGLE_SIZE = 5
NUM_PERM = 128
BANDS = 16  # 16 bands of 8 rows: candidates appear from a Jaccard of about 0.7
NEAR_THRESHOLD = 0.8
MAX_BUCKET_CHECKS = 50

_rng = np.random.default_rng(20241231)
_MASKS = _rng.integers(0, np.iinfo(np.uint64).max, size=NUM_PERM, dtype=np.uint64)


def normalize_for_hash(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def exact_key(text: str) -> str:
    return hashlib.sha256(normalize_for_hash(text).encode()).hexdigest()


def shingles(text: str, size: int = SHINGLE_SIZE) -> set[str]:
    words = _WORD.findall(text.lower())
    if len(words) <= size:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + size]) for i in range(len(words) - size + 1)}


def minhash(text: str) -> np.ndarray:
    """A 128-value MinHash signature; XOR masks over one 64-bit hash stand in for permutations."""
    grams = shingles(text)
    if not grams:
        return np.full(NUM_PERM, np.iinfo(np.uint64).max, dtype=np.uint64)
    hashes = np.fromiter(
        (int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "little") for g in grams),
        dtype=np.uint64,
        count=len(grams),
    )
    # Mix after XOR so that the minimum differs between masks.
    mixed = _mix(hashes[:, None] ^ _MASKS[None, :])
    return mixed.min(axis=0)


def _mix(x: np.ndarray) -> np.ndarray:
    # splitmix64 finalizer, vectorized; overflow wraps as intended.
    with np.errstate(over="ignore"):
        x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        return x ^ (x >> np.uint64(31))


def estimated_jaccard(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean(a == b))


def sort_key(doc: Document) -> tuple[str, str, str]:
    return (doc.date.isoformat(), doc.source, doc.source_doc_id)


@dataclass
class DedupResult:
    kept: list[Document]
    exact_dropped: list[tuple[Document, Document]] = field(default_factory=list)
    near_dropped: list[tuple[Document, Document, float]] = field(default_factory=list)


def deduplicate(
    docs: Iterable[Document],
    near: bool = True,
    threshold: float = NEAR_THRESHOLD,
) -> DedupResult:
    """Drop exact and near duplicates, keeping the earliest copy of each text."""
    ordered: Sequence[Document] = sorted(docs, key=sort_key)
    result = DedupResult(kept=[])
    seen_exact: dict[str, Document] = {}
    rows = NUM_PERM // BANDS
    buckets: dict[tuple[int, bytes], list[int]] = defaultdict(list)
    signatures: list[np.ndarray] = []

    for doc in ordered:
        key = exact_key(doc.text)
        if key in seen_exact:
            result.exact_dropped.append((doc, seen_exact[key]))
            continue
        if near:
            sig = minhash(doc.text)
            match = _near_match(sig, signatures, buckets, rows, threshold)
            if match is not None:
                index, score = match
                result.near_dropped.append((doc, result.kept[index], score))
                continue
            position = len(result.kept)
            signatures.append(sig)
            for band in range(BANDS):
                buckets[(band, sig[band * rows : (band + 1) * rows].tobytes())].append(position)
        seen_exact[key] = doc
        result.kept.append(doc)
    return result


def _near_match(
    sig: np.ndarray,
    signatures: list[np.ndarray],
    buckets: dict[tuple[int, bytes], list[int]],
    rows: int,
    threshold: float,
) -> tuple[int, float] | None:
    checked: set[int] = set()
    for band in range(BANDS):
        for index in buckets.get((band, sig[band * rows : (band + 1) * rows].tobytes()), ())[
            :MAX_BUCKET_CHECKS
        ]:
            if index in checked:
                continue
            checked.add(index)
            score = estimated_jaccard(sig, signatures[index])
            if score >= threshold:
                return index, score
    return None
