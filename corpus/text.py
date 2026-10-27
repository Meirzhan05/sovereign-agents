"""Plain-text extraction, date parsing and the cutoff filter."""

from __future__ import annotations

import html
import re
import unicodedata
from datetime import date, datetime

from corpus.schema import CUTOFF

_BLOCK_TAG = re.compile(r"<\s*(br|/p|/div|/li|/h[1-6]|/tr|p|div|li|tr|h[1-6])\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1\s*>", re.I | re.S)
_SPACES = re.compile(r"[ \t  -​　]+")
_BLANK_LINES = re.compile(r"\n\s*\n+")


def html_to_text(markup: str) -> str:
    """Strip markup, keeping paragraph breaks."""
    text = _SCRIPT.sub(" ", markup)
    text = _BLOCK_TAG.sub("\n", text)
    text = _TAG.sub(" ", text)
    return clean_text(html.unescape(text))


def clean_text(text: str) -> str:
    """Normalize Unicode and whitespace; keep single blank lines between paragraphs."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = _SPACES.sub(" ", text)
    lines = [line.strip() for line in text.split("\n")]
    text = "\n".join(lines)
    return _BLANK_LINES.sub("\n\n", text).strip()


def word_count(text: str) -> int:
    return len(text.split())


def latin_share(text: str) -> float:
    """Share of alphabetic characters that are basic Latin; a cheap English check."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if c.isascii()) / len(letters)


# Frequent function words. Latin script alone lets French or Spanish through, so English
# function words must also outnumber those of the common Latin-script languages.
_ENGLISH_WORDS = frozenset(
    "the of and to in a is that for on with as by it be are this was we our will have has "
    "not at from which".split()
)
_OTHER_WORDS = frozenset(
    "de la le les et des du une est que qui dans pour pas el los las y del por con una es "
    "lo der und das ist nicht ein eine mit von zu il di che della sono em não uma com".split()
)
_LETTER_WORD = re.compile(r"[^\W\d_]+")


def english_word_share(text: str) -> float | None:
    """English share of the function words found; None when too few to judge."""
    words = [w.lower() for w in _LETTER_WORD.findall(text)]
    english = sum(w in _ENGLISH_WORDS for w in words)
    other = sum(w in _OTHER_WORDS for w in words)
    if english + other < 5:
        return None
    return english / (english + other)


def is_english(text: str, threshold: float = 0.9) -> bool:
    """Mostly Latin script, and English function words outnumber French/Spanish/German ones."""
    if latin_share(text) < threshold:
        return False
    share = english_word_share(text)
    return share is None or share >= 0.5


_DAY_FIRST = re.compile(r"^(\d{1,2})[./](\d{1,2})[./](\d{4})$")


def parse_date(value: object) -> date | None:
    """Parse the date forms the sources use; return None when no date can be read.

    Accepts ``date``/``datetime`` objects, ISO dates or datetimes (the date part is
    taken as written, without timezone conversion), ``DD.MM.YYYY`` and Excel serial
    day numbers.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)):
        return _excel_serial(float(value))
    text = str(value).strip()
    if not text or text.upper() in {"NA", "NAN", "NONE", "NULL"}:
        return None
    iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
    if iso:
        try:
            return date(int(iso[1]), int(iso[2]), int(iso[3]))
        except ValueError:
            return None
    day_first = _DAY_FIRST.match(text)
    if day_first:
        try:
            return date(int(day_first[3]), int(day_first[2]), int(day_first[1]))
        except ValueError:
            return None
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return _excel_serial(float(text))
    return None


def _excel_serial(serial: float) -> date | None:
    # Excel's 1900 date system; serials in this range cover 1955-2064.
    if not 20000 <= serial <= 60000:
        return None
    return date.fromordinal(date(1899, 12, 30).toordinal() + int(serial))


def within_cutoff(day: date | None, cutoff: date = CUTOFF) -> bool:
    """True when the document is dated on or before the training cutoff."""
    return day is not None and day <= cutoff
