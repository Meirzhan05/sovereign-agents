"""Split transcripts into speaker turns and set aside text that is not the country's own voice.

Kremlin and Foreign Ministry transcripts mark foreign speakers' words with
``(retranslated)``; govinfo transcripts label foreign leaders by title (``President Xi.``)
and reporters as ``Q.``. Those turns move to ``other_speakers`` with a role, so the
country's ``text`` holds only its own speakers and a later decision can add the rest back.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from corpus.schema import FOREIGN_SPEAKER, JOURNALIST_QUESTION


@dataclass(frozen=True)
class Label:
    start: int  # where the label begins
    end: int  # where the turn's words begin
    speaker: str


def separate_turns(
    text: str,
    labels: list[Label],
    role_of: Callable[[str], str | None],
    max_words: dict[str, int] | None = None,
) -> tuple[str, list[dict[str, str]]]:
    """Return the text of turns whose role is None, and the other turns as segments.

    Text before the first label belongs to the document's own voice. A turn runs from
    its label to the next label. Own turns keep their label; set-aside turns store the
    speaker separately. A turn longer than ``max_words`` for its role is kept as own
    text: it means the next speaker's label was not recognized.
    """
    labels = sorted({label.start: label for label in labels}.values(), key=lambda lb: lb.start)
    own: list[str] = []
    others: list[dict[str, str]] = []
    cursor = 0
    for index, label in enumerate(labels):
        if label.start < cursor:
            continue
        stop = labels[index + 1].start if index + 1 < len(labels) else len(text)
        role = role_of(label.speaker)
        words = text[label.end : stop].strip()
        if role is None or len(words.split()) > (max_words or {}).get(role, len(text)):
            continue
        own.append(text[cursor : label.start])
        if words:
            others.append({"role": role, "speaker": label.speaker, "text": words})
        cursor = stop
    own.append(text[cursor:])
    joined = "\n\n".join(piece.strip() for piece in own if piece.strip())
    return joined, others


# --- kremlin.ru and mid.ru: "Name:" labels in run-on text -------------------------------

_SENTENCE_END = re.compile(r"(?:[.!?…»”\"*\]]\s|\n)")
_CAP = r"(?:[A-Z]\.\s?)*[A-ZÀ-ɏ][\w’'\-–]*"  # also initialed names such as "S.Lavrov"
_CONNECT = r"(?:of|the|and|for|de|da|del|di|al|el|bin|ibn|von|van|der|den|la|le|du|y|und)"
_GENERIC_LABEL = re.compile(
    rf"(?:^|(?<=[.!?…»”\"*\]] )|(?<=\n))({_CAP}(?:,? (?:{_CAP}|{_CONNECT}))*?)"
    r"(?: \(retranslated\))?:\s",
    re.M,
)
_RETRANSLATED = re.compile(r"\s?\(retranslated\):\s")
_MAX_LABEL = 300
_QUESTION_LABELS = {"question", "q", "questions"}
# Journalists' questions run to a few hundred words (99th percentile about 230 in
# phase 1); a far longer "question" swallowed an answer whose label was missed.
_MAX_QUESTION_WORDS = 600


def run_on_labels(text: str) -> list[Label]:
    """Speaker labels in Kremlin/mid.ru text, where turns are not on separate lines."""
    labels = [
        Label(m.start(), m.end(), m.group(0)[:-1].strip().rstrip(":"))
        for m in _GENERIC_LABEL.finditer(text)
        if len(m.group(1)) <= _MAX_LABEL
    ]
    # Foreign speakers' labels can hold lowercase words ("el-Sisi"); find their start by
    # walking back from "(retranslated):" to the previous sentence end.
    for marker in _RETRANSLATED.finditer(text):
        window_start = max(0, marker.start() - _MAX_LABEL)
        window = text[window_start : marker.start()]
        ends = list(_SENTENCE_END.finditer(window))
        start = window_start + ends[-1].end() if ends else window_start
        if not ends and window_start > 0:
            continue  # no sentence boundary close enough: not a label
        speaker = text[start : marker.start()].strip() + " (retranslated)"
        labels.append(Label(start, marker.end(), speaker))
    return labels


def run_on_role(speaker: str) -> str | None:
    base = speaker.replace("(retranslated)", "").strip().lower()
    if base in _QUESTION_LABELS:
        return JOURNALIST_QUESTION
    if speaker.endswith("(retranslated)"):
        return FOREIGN_SPEAKER
    return None


def split_run_on(text: str) -> tuple[str, list[dict[str, str]]]:
    limits = {JOURNALIST_QUESTION: _MAX_QUESTION_WORDS}
    return separate_turns(text, run_on_labels(text), run_on_role, limits)


# --- govinfo Compilation of Presidential Documents: "President Xi." labels ---------------

US_PRESIDENTS = (
    "Truman", "Eisenhower", "Kennedy", "Johnson", "Nixon", "Ford", "Carter", "Reagan",
    "Bush", "Clinton", "Obama", "Trump", "Biden",
)
_FOREIGN_TITLES = (
    "President", "Prime Minister", "Chancellor", "King", "Queen", "Crown Prince", "Prince",
    "Emir", "Amir", "Sultan", "Sheikh", "Premier", "General Secretary", "Secretary-General",
)
_US_TITLES = (
    "Vice President", "First Lady", "Secretary", "Press Secretary", "Governor", "Senator",
    "Representative", "Mayor", "Speaker", "Ambassador", "Admiral", "General", "Mr", "Mrs",
    "Ms", "Dr",
)
_TITLES = "|".join(re.escape(t) for t in sorted(_FOREIGN_TITLES + _US_TITLES, key=len, reverse=True))
_DCPD_LABEL = re.compile(
    rf"(?:^|(?<=[.!?\]—] )|(?<=\n))(?<!Mr\. )(?<!Ms\. )(?<!Mrs\. )(?<!Dr\. )(?<!St\. )"
    rf"(The President|Q|(?:{_TITLES})\.? {_CAP}(?: {_CAP}){{0,2}})\. (?=[A-Z\[“\"])",
    re.M,
)


def dcpd_labels(text: str) -> list[Label]:
    return [Label(m.start(), m.end(), m.group(1)) for m in _DCPD_LABEL.finditer(text)]


def dcpd_role(speaker: str) -> str | None:
    if speaker == "Q":
        return JOURNALIST_QUESTION
    titles = [t for t in _FOREIGN_TITLES + _US_TITLES if speaker.startswith(t + " ")]
    if not titles:
        return None
    title = max(titles, key=len)  # "General Secretary Xi" is not "General ..."
    if title not in _FOREIGN_TITLES:
        return None
    if title == "President" and speaker.split()[-1] in US_PRESIDENTS:
        return None
    return FOREIGN_SPEAKER


def split_dcpd(text: str) -> tuple[str, list[dict[str, str]]]:
    limits = {JOURNALIST_QUESTION: _MAX_QUESTION_WORDS}
    return separate_turns(text, dcpd_labels(text), dcpd_role, limits)
