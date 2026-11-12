"""Figure-free reading of a source's method prose (TM6, stage 2; A7 and A10).

The holdout plan keeps 2025–2026 trade figures unseen until stage 3 (TM6). The
owner approved, on November 10, 2026, reading the method text of two figure
pages (UANI's tracker page and EIA's SHIP Act report) through a filter that
drops every line holding a digit or a volume word *before anything is saved or
shown* (``docs/research/stage2-owner-decisions.md``, A7 and A10).

This module is that filter. It is deliberately over-inclusive: a dropped line
of method prose is a small loss, a kept figure breaks blindness. A line is
dropped when it holds any of these:

- **any digit**, in any script (``str.isdigit`` and ``unicodedata`` numerics,
  so ``½``, ``²``, Arabic-Indic and full-width digits count);
- **a volume or unit word** (barrel, bpd, b/d, kb/d, tonne, ton, cubic, gallon,
  litre, ...), **a magnitude word** (thousand, million, mn, bn, billion, ...),
  **a share word** (percent, per cent, ``%``, half, third, quarter, ...),
  **a spelled-out number** (zero and two to twenty, the tens, hundred,
  dozen; "one" is kept because it is mostly a pronoun, and "one million" or
  "one-third" are caught by their other word) or
  **a currency sign** (``$``, ``€``, ``£``, ``¥``);
- **a month name** (January ... December, except "May", which is too often a
  verb), so that qualitative month-by-month lines also go.

Only the kept lines, the *count* of dropped lines and a **unit tally** ever
leave this module; the dropped lines are never returned, saved or printed. The
unit tally says, for each unit word (barrel, b/d, tonne, ...), in how many
dropped lines it occurs: it records a source's units, which the filter would
otherwise remove with every line that names them, and holds no figure.

:func:`count_in_dropped` likewise says only *how many* dropped lines contain a
given word (for example a source's name or "licensed"), never which lines.

For HTML, :func:`html_links` lists the page's links (text and target) under the
same rule: a link is kept only when neither its text nor its target is blocked.

Command line (nothing is fetched here; ``-`` reads the bytes from standard
input, so a page piped in from ``curl`` is never saved unfiltered)::

    python -I -m holdout_scoring.method_filter page.html --out kept.txt
    curl -s URL | python -I -m holdout_scoring.method_filter - --out kept.txt

HTML is reduced to text with the standard library; PDF needs ``pypdf``
(``uv run --with pypdf ...``). Only the kept lines are written to ``--out``;
standard output gets the input's sha256, the kept and dropped counts and the
unit tally. ``--links-out`` writes the kept links of an HTML page.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import sys
import unicodedata
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

__all__ = [
    "FilterResult",
    "count_in_dropped",
    "filter_lines",
    "html_links",
    "html_to_lines",
    "line_is_blocked",
    "pdf_to_lines",
]

_WORDS = [
    # volume and unit words
    r"barrels?",
    r"bbls?",
    r"bpd",
    r"b/d",
    r"[kmb]b/?d",
    r"kbd",
    r"mbd",
    r"tonnes?",
    r"tons?",
    r"tonnage",
    r"mt",
    r"mmt",
    r"kt",
    r"cubic",
    r"bcm",
    r"tcf",
    r"bcf",
    r"mmbtu",
    r"btu",
    r"gallons?",
    r"lit(?:re|er)s?",
    r"dwt",
    # magnitude words
    r"hundreds?",
    r"thousands?",
    r"millions?",
    r"billions?",
    r"trillions?",
    r"mn",
    r"mln",
    r"bn",
    r"bln",
    r"dozens?",
    r"lakh",
    r"crore",
    # share words
    r"percent(?:age)?s?",
    r"per\s*cent",
    r"pct",
    r"half",
    r"halves",
    r"halved",
    r"doubled?",
    r"tripled?",
    r"quadrupled?",
    r"thirds?",
    r"quarters?",
    r"fifths?",
    r"tenths?",
    r"[a-z]+fold",
    # spelled-out numbers
    r"zero",
    r"two",
    r"three",
    r"four",
    r"five",
    r"six",
    r"seven",
    r"eight",
    r"nine",
    r"ten",
    r"eleven",
    r"twelve",
    r"thirteen",
    r"fourteen",
    r"fifteen",
    r"sixteen",
    r"seventeen",
    r"eighteen",
    r"nineteen",
    r"twenty",
    r"thirty",
    r"forty",
    r"fifty",
    r"sixty",
    r"seventy",
    r"eighty",
    r"ninety",
    # month names ("May" excluded: too often a verb)
    r"january",
    r"february",
    r"march",
    r"april",
    r"june",
    r"july",
    r"august",
    r"september",
    r"october",
    r"november",
    r"december",
    r"jan",
    r"feb",
    r"mar",
    r"apr",
    r"jun",
    r"jul",
    r"aug",
    r"sept?",
    r"oct",
    r"nov",
    r"dec",
]

_WORD_RE = re.compile(r"(?<![a-z])(?:" + "|".join(_WORDS) + r")(?![a-z])", re.IGNORECASE)
# Unit words for the tally: (name, pattern). Each also sits in _WORDS above.
_UNITS = [
    ("barrel", r"barrels?|bbls?"),
    ("b/d (barrels per day)", r"bpd|b/d"),
    ("kb/d", r"kb/?d|kbd"),
    ("mb/d", r"mb/?d|mbd"),
    ("tonne or ton", r"tonnes?|tons?|tonnage"),
    ("mt or mmt", r"mt|mmt"),
    ("kt", r"kt"),
    ("cubic", r"cubic"),
    ("bcm", r"bcm"),
    ("gallon", r"gallons?"),
    ("litre", r"lit(?:re|er)s?"),
    ("dwt", r"dwt"),
]
_UNIT_RES = [
    (name, re.compile(r"(?<![a-z])(?:" + pattern + r")(?![a-z])", re.IGNORECASE))
    for name, pattern in _UNITS
]
_SYMBOL_RE = re.compile(r"[%‰$€£¥₹₽﷼]")


def _has_numeric_char(line: str) -> bool:
    for char in line:
        if char.isdigit() or char.isnumeric():
            return True
        if unicodedata.numeric(char, None) is not None:
            return True
    return False


def line_is_blocked(line: str) -> bool:
    """True when the line holds a digit, a numeric character or a blocked word."""
    if _has_numeric_char(line):
        return True
    if _SYMBOL_RE.search(line):
        return True
    return _WORD_RE.search(line) is not None


@dataclass(frozen=True)
class FilterResult:
    """Kept lines, the number dropped and the unit tally; no dropped text."""

    kept: tuple[str, ...]
    dropped: int
    unit_tally: tuple[tuple[str, int], ...] = ()


def filter_lines(lines: list[str] | tuple[str, ...]) -> FilterResult:
    """Keep each non-blank line that :func:`line_is_blocked` passes."""
    kept: list[str] = []
    dropped = 0
    tally = dict.fromkeys((name for name, _ in _UNITS), 0)
    for raw in lines:
        line = " ".join(raw.split())
        if not line:
            continue
        if line_is_blocked(line):
            dropped += 1
            for name, pattern in _UNIT_RES:
                if pattern.search(line):
                    tally[name] += 1
        else:
            kept.append(line)
    return FilterResult(
        kept=tuple(kept),
        dropped=dropped,
        unit_tally=tuple((name, count) for name, count in tally.items() if count),
    )


def count_in_dropped(lines: list[str] | tuple[str, ...], words: list[str]) -> dict[str, int]:
    """For each word, how many dropped lines contain it (case-insensitive substring)."""
    counts = dict.fromkeys(words, 0)
    for raw in lines:
        line = " ".join(raw.split())
        if line and line_is_blocked(line):
            lowered = line.casefold()
            for word in words:
                if word.casefold() in lowered:
                    counts[word] += 1
    return counts


_BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "li",
    "ul",
    "ol",
    "tr",
    "td",
    "th",
    "table",
    "section",
    "article",
    "header",
    "footer",
    "nav",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "blockquote",
    "figcaption",
    "caption",
    "dt",
    "dd",
    "hr",
    "main",
    "aside",
    "title",
    "option",
    "label",
    "form",
    "pre",
}
_SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "head"}


class _TextLines(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self._current: list[str] = []
        self._skip = 0

    def _flush(self) -> None:
        text = "".join(self._current)
        self._current = []
        for part in text.splitlines():
            self.lines.append(part)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self._flush()

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._current.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((" ".join("".join(self._text).split()), self._href))
            self._href = None

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)


def html_links(html: str) -> list[tuple[str, str]]:
    """The page's links as (text, target), keeping only those with neither blocked."""
    parser = _Links()
    parser.feed(html)
    parser.close()
    return [
        (text, href)
        for text, href in parser.links
        if not line_is_blocked(text) and not line_is_blocked(href)
    ]


def html_to_lines(html: str) -> list[str]:
    """Visible text of an HTML page, one block element per line."""
    parser = _TextLines()
    parser.feed(html)
    parser.close()
    return parser.lines


def pdf_to_lines(data: bytes) -> list[str]:
    """Text lines of a PDF's bytes, page by page (needs ``pypdf``)."""
    from pypdf import PdfReader  # imported here: an optional dependency

    lines: list[str] = []
    for page in PdfReader(io.BytesIO(data)).pages:
        lines.extend((page.extract_text() or "").splitlines())
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "source", help="local HTML or PDF file, or - to read the bytes from standard input"
    )
    parser.add_argument("--out", type=Path, required=True, help="file for the kept lines")
    parser.add_argument("--links-out", type=Path, help="file for an HTML page's kept links")
    parser.add_argument(
        "--count",
        action="append",
        default=[],
        metavar="WORD",
        help="print how many dropped lines contain WORD (repeatable); never the lines",
    )
    args = parser.parse_args(argv)

    data = sys.stdin.buffer.read() if args.source == "-" else Path(args.source).read_bytes()
    if data[:5] == b"%PDF-":
        lines = pdf_to_lines(data)
    else:
        html = data.decode("utf-8", errors="replace")
        lines = html_to_lines(html)
        if args.links_out is not None:
            links = html_links(html)
            args.links_out.write_text(
                "".join(f"{text}\t{href}\n" for text, href in links), encoding="utf-8"
            )
    result = filter_lines(lines)
    args.out.write_text("\n".join(result.kept) + "\n", encoding="utf-8")
    print(f"sha256 {hashlib.sha256(data).hexdigest()}")
    print(f"kept {len(result.kept)} lines, dropped {result.dropped}")
    tally = ", ".join(f"{name}: {count}" for name, count in result.unit_tally) or "none"
    print(f"unit words in dropped lines: {tally}")
    for word, count in count_in_dropped(lines, args.count).items():
        print(f"dropped lines containing {word!r}: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
