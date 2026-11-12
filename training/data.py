"""Training data: corpus documents to token windows, and Q&A pairs to chat examples.

Plain Python with injected tokenizer callables, so it is tested without the model.

- **Split.** A document is held out for validation when a hash of its ID falls under
  ``val_fraction``. The split depends only on the ID, not the seed or the caps, so the
  same document is held out in every run on the same corpus. A build that ships its own
  split (``corpus.split = "files"``, phase1-v5 on) is used as it is: the holdout file is
  the validation set, and a Q&A pair is held out when its source is in it. Every corpus document is
  dated no later than December 2024, so validation documents are too (TM1: recipe
  values are chosen by validation loss on held-out documents dated through 2024).
- **Windows.** The first stage (continued pretraining) trains on the document text
  (``text`` only; other speakers stay out), each document followed by EOS, joined into
  one stream and cut into fixed windows. The last partial window is dropped and counted.
- **Q&A pairs.** The second stage trains on question-and-answer pairs. Each pair names
  its source document; a pair is held out exactly when its source document is. The
  answer is checked against holdout plan 3.7: the source exists, is dated no later
  than the cutoff, and every number and capitalized word in the answer appears in it
  (a word that opens a sentence or a quote may instead appear in lower case, so
  "The" passes when the source has "the" but "Kazakhstan" does not).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

Encode = Callable[[str], list[int]]
# Renders chat messages to token IDs; the flag adds the assistant generation prompt.
RenderChat = Callable[[list[dict[str, str]], bool], list[int]]

IGNORE_INDEX = -100
KEEP_FIELDS = ("id", "country", "date", "text", "title", "speaker", "document_type", "source")


def _unit(text: str) -> float:
    """A stable number in [0, 1) from a string."""
    return int(hashlib.sha256(text.encode()).hexdigest()[:15], 16) / 16**15


def is_validation(doc_id: str, val_fraction: float) -> bool:
    return _unit(f"val:{doc_id}") < val_fraction


def order_key(seed: int, doc_id: str) -> str:
    return hashlib.sha256(f"{seed}:{doc_id}".encode()).hexdigest()


def read_corpus(path: Path, cutoff: date) -> Iterator[dict[str, Any]]:
    """Yield a country file's records, refusing any dated after the cutoff."""
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            if date.fromisoformat(record["date"]) > cutoff:
                raise ValueError(
                    f"{path}:{line_no}: document {record['id']} is dated {record['date']}, after "
                    f"the {cutoff} cutoff; this is not a training build"
                )
            yield {k: record.get(k, "") for k in KEEP_FIELDS}


@dataclass
class Selection:
    """Documents chosen for one split, in training order."""

    docs: list[dict[str, Any]] = field(default_factory=list)
    token_ids: list[list[int]] = field(default_factory=list)
    available_docs: int = 0

    @property
    def tokens(self) -> int:
        return sum(len(ids) for ids in self.token_ids)

    @property
    def words(self) -> int:
        return sum(len(d["text"].split()) for d in self.docs)


def take(docs: Iterable[dict[str, Any]], *, seed: int, cap: int, encode: Encode) -> Selection:
    """Documents in seeded order, added whole until the token total reaches ``cap`` (0 = all).

    The total can exceed the cap by part of one document.
    """
    ordered = sorted(docs, key=lambda d: order_key(seed, d["id"]))
    selection = Selection(available_docs=len(ordered))
    for doc in ordered:
        if cap and selection.tokens >= cap:
            break
        selection.docs.append(doc)
        selection.token_ids.append(encode(doc["text"]))
    return selection


def select(
    records: Iterable[dict[str, Any]],
    *,
    val_fraction: float,
    seed: int,
    max_train_tokens: int,
    max_val_tokens: int,
    encode: Encode,
) -> tuple[Selection, Selection]:
    """Split one country's documents by ID hash and take each split up to its cap."""
    train: list[dict[str, Any]] = []
    val: list[dict[str, Any]] = []
    for record in records:
        (val if is_validation(record["id"], val_fraction) else train).append(record)
    return (take(train, seed=seed, cap=max_train_tokens, encode=encode),
            take(val, seed=seed, cap=max_val_tokens, encode=encode))


def corpus_files(corpus_dir: Path, corpus: str, split: str) -> dict[str, Path]:
    """The files one corpus is read from: one file to split, or the build's two."""
    if split == "files":
        return {"train": corpus_dir / f"{corpus}.train.jsonl",
                "holdout": corpus_dir / f"{corpus}.holdout.jsonl"}
    return {"all": corpus_dir / f"{corpus}.jsonl"}


@dataclass(frozen=True)
class Windows:
    windows: list[list[int]]
    dropped_tokens: int

    @property
    def tokens(self) -> int:
        return sum(len(w) for w in self.windows)


def to_windows(token_ids: Sequence[Sequence[int]], eos_id: int, length: int) -> Windows:
    """Join documents (each followed by EOS) into one stream cut into ``length`` windows."""
    stream: list[int] = []
    for ids in token_ids:
        stream.extend(ids)
        stream.append(eos_id)
    full = len(stream) // length
    windows = [stream[i * length : (i + 1) * length] for i in range(full)]
    return Windows(windows=windows, dropped_tokens=len(stream) - full * length)


def interleave(selections: Sequence[Selection], seed: int) -> list[list[int]]:
    """Merge several countries' documents into one seeded order (for a pooled trial)."""
    pairs = [
        (order_key(seed, doc["id"]), ids)
        for selection in selections
        for doc, ids in zip(selection.docs, selection.token_ids, strict=True)
    ]
    pairs.sort(key=lambda p: p[0])
    return [ids for _, ids in pairs]


# --- Q&A pairs ---------------------------------------------------------------------------


@dataclass(frozen=True)
class QAPair:
    id: str
    country: str
    question: str
    answer: str
    source_doc_id: str
    source_date: str
    # A template name or a named model with its version (holdout plan 3.7).
    generator: str

    def to_record(self) -> dict[str, str]:
        return asdict(self)


def load_qa(path: Path) -> list[QAPair]:
    pairs: list[QAPair] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                pairs.append(QAPair(**json.loads(line)))
    return pairs


_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# One word tokenizer for answers and sources, so a hyphenated or apostrophe word
# ("COVID-19", "Head-of-State", "Chang'e") splits the same way on both sides.
_WORD = re.compile(r"(?<![A-Za-z'’\-])[A-Za-z](?:[A-Za-z'’\-]*[A-Za-z])?")
_OPENERS = ('.', '!', '?', ':', ';', '"', '“', '(')


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUMBER.findall(text)}


def _capitalized(text: str) -> list[tuple[str, bool]]:
    """Capitalized words, each with whether it opens the text, a sentence or a quote."""
    words = []
    for match in _WORD.finditer(text):
        word = match.group()
        if word[0].isupper():
            before = text[: match.start()].rstrip()
            words.append((word, not before or before.endswith(_OPENERS)))
    return words


def _missing_names(answer: str, source: str) -> set[str]:
    """Capitalized answer words the source does not contain.

    Every capitalized word is checked, including one that opens a sentence or a quote.
    Such an opening word also passes when the source has it in lower case (an ordinary
    word capitalized by its position, like "The"); a name does not.
    """
    source_words = set(_WORD.findall(source))
    lower = {w.lower() for w in source_words if w[0].islower()}
    return {word for word, opens in _capitalized(answer)
            if word not in source_words and not (opens and word.lower() in lower)}


def check_qa(pair: QAPair, source: dict[str, Any] | None, cutoff: date) -> list[str]:
    """Problems that reject a pair under holdout plan 3.7 (empty list = accepted)."""
    if source is None:
        return [f"source document {pair.source_doc_id} is not in the corpus"]
    problems = []
    if not pair.generator:
        problems.append("no generator recorded")
    if pair.source_date != source["date"]:
        problems.append(f"source_date {pair.source_date} != document date {source['date']}")
    if date.fromisoformat(source["date"]) > cutoff:
        problems.append(f"source dated {source['date']}, after {cutoff}")
    if pair.country != source["country"]:
        problems.append(f"country {pair.country} != document country {source['country']}")
    text = source["text"]
    missing_numbers = _numbers(pair.answer) - _numbers(text)
    if missing_numbers:
        problems.append(f"numbers not in source: {sorted(missing_numbers)}")
    missing_names = _missing_names(pair.answer, text)
    if missing_names:
        problems.append(f"names not in source: {sorted(missing_names)}")
    return problems


_COUNTRY_NAMES = {
    "china": "China",
    "united_states": "the United States",
    "russia": "Russia",
    "iran": "Iran",
}


def template_pairs(docs: Sequence[dict[str, Any]], n: int, answer_words: int = 120) -> list[QAPair]:
    """Trial-only pairs: the answer is the opening of the document, verbatim.

    These exercise the second stage's code path, memory and loss masking. They are not
    a Q&A training source: they teach nothing beyond the first stage.
    """
    pairs: list[QAPair] = []
    for doc in docs:
        if len(pairs) >= n:
            break
        words = doc["text"].split()
        if len(words) < 40:
            continue
        who = doc["speaker"] or f"the government of {_COUNTRY_NAMES[doc['country']]}"
        kind = doc["document_type"].replace("_", " ")
        about = f' titled "{doc["title"]}"' if doc["title"] else ""
        question = f"In a {kind}{about} dated {doc['date']}, what did {who} say? Quote the opening."
        pairs.append(
            QAPair(
                id=f"tpl-{doc['id']}",
                country=doc["country"],
                question=question,
                answer=" ".join(words[:answer_words]),
                source_doc_id=doc["id"],
                source_date=doc["date"],
                generator="template:opening-quote-v1 (trial only)",
            )
        )
    return pairs


@dataclass(frozen=True)
class ChatExample:
    input_ids: list[int]
    labels: list[int]

    @property
    def target_tokens(self) -> int:
        return sum(1 for t in self.labels if t != IGNORE_INDEX)

    @property
    def prompt_tokens(self) -> int:
        return len(self.labels) - self.target_tokens


def chat_example(pair: QAPair, render: RenderChat, system_prompt: str = "") -> ChatExample:
    """Tokenize one pair, whole; loss only on the answer.

    The prompt is the chat template with the generation prompt; the full sequence is the
    template with the assistant turn, so the answer ends exactly as the template ends it.
    With no ``system_prompt`` the chat template supplies its own default system turn.
    Nothing is cut here: ``too_long`` decides whether the example fits the window.
    """
    messages = [{"role": "system", "content": system_prompt}] if system_prompt else []
    messages.append({"role": "user", "content": pair.question})
    prompt = render(messages, True)
    full = render(messages + [{"role": "assistant", "content": pair.answer}], False)
    if full[: len(prompt)] != prompt:
        raise ValueError("chat template: the prompt is not a prefix of the full conversation")
    labels = [IGNORE_INDEX] * len(prompt) + full[len(prompt) :]
    return ChatExample(input_ids=full, labels=labels)


def too_long(example: ChatExample, max_length: int) -> str | None:
    """Why an example does not fit the window, or None. Long examples are dropped, never
    cut, so no answer loses its end or its end-of-turn token."""
    if example.prompt_tokens >= max_length:
        return "prompt_too_long"
    if len(example.input_ids) > max_length:
        return "answer_too_long"
    return None
