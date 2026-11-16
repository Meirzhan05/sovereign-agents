"""The event-text file: the fixed text per holdout event that the country models see.

    uv run python -m tradeflows.event_texts                     # validate, phrase scan, summary
    uv run python -m tradeflows.event_texts --pages DIR         # also check excerpts on pages
    uv run python -m tradeflows.event_texts --scan PATH [PATH]  # TM1 scan of other 2026 texts
    uv run python -m tradeflows.event_texts --window            # the development window's file

Holdout plan 3.7, ADR 0036 and ADR 0044 (accepted November 7, 2026)
fix the rules:

- **Content.** One text per event (one per dated version, ADR 0036), written before any
  holdout run from the event's cited pages. It states only what pages published by its
  ``information_month`` said: no later effects, outcomes, prices or other events.
- **Form (ADR 0044, Decision 3).** A fixed template, filled from the pages, plus one
  sentence quoted from a page, at most 60 words. The template's fields are the page's
  date and publisher, the actor, the measure type, the commodities named, the rates,
  volumes or caps stated, and the effective date if stated. ``render_text`` and
  ``render_one_line`` build the strings from the fields, so the wording outside the fields
  is written once, here.
- **Language.** A Chinese page fills the fields in English and has no quote unless an
  official English version exists for that date.
- **Who reads what.** Only ``text`` and ``one_line`` reach a model, through
  ``observation_events``: the full text for two rounds from its version's month, then
  the one-line entry for six more (ADR 0044, Decision 2). Everything else is
  researcher-only.

``validate`` checks what a machine can check:

- coverage, versions and the ``not_shown`` list;
- page dates, against the event table's ``source_published``;
- the template;
- the quote, which must be a whole sentence found in an excerpt;
- numbers by value and spelled-out numbers, from the excerpts' page text only;
- researcher vocabulary and hindsight words;
- plan 3.5's phrase scan.

It cannot check that each text says only what its pages said and that nothing in its
wording carries hindsight. The owner decided on November 12, 2026 that no second reader
checks this (stage-2 decision A6); the owner freezes the file.
"""

from __future__ import annotations

import argparse
import calendar
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from tradeflows.events import EVENTS_FILE, Event, load_events, table_identity
from tradeflows.snapshot import sha256_hex

EVENT_TEXTS_FILE = Path(__file__).with_name("holdout_event_texts.json")
FILE_VERSION = "holdout-event-texts-5"
# ADR 0043 Decision 6 and ADR 0044 Decision 6: the development window's dated rows get
# texts with the same template and checks, in their own file. Its events are listed in
# the file itself (the holdout event table covers 2025-2026 only).
DEVELOPMENT_TEXTS_FILE = Path(__file__).with_name("development_event_texts.json")
DEVELOPMENT_FILE_VERSION = "development-event-texts-1"
# A window text states only facts from before the training cutoff (TM1's text rule is
# met by construction), so its months end before this one.
WINDOW_TEXTS_END = "2025-01"
# The only fields a run's configuration carries (``run_entry``); all others are
# researcher-only (``researcher_only_fields`` in the holdout file).
MODEL_FIELDS = ("event_id", "version", "shown_from", "text", "one_line")
MAX_WORDS = 60  # ADR 0044, Decision 3
FULL_ROUNDS = 2  # ADR 0044, Decision 2: the full text in its month and the next
RECENT_ROUNDS = 6  # then the one-line entry for six more rounds

REPO_ROOT = Path(__file__).resolve().parents[1]
PHRASES_V1 = REPO_ROOT / "docs" / "research" / "probe-set" / "phrases-v1.json"
PHRASES_V2 = REPO_ROOT / "docs" / "research" / "probe-set" / "phrases-v2.json"

# The template's measure types. ADR 0044 names seven (tariff, sanction designation,
# import ban, price cap, production decision, military action, agreement); the other
# seven are needed by events those do not describe (a tariff cut, an EU package, a
# purchase commitment, a reimposition of UN sanctions, a blockade, a shipping disruption,
# leaving OPEC). They are part of the template and get its checks.
MEASURES: dict[str, str] = {
    "tariff": "a tariff",
    "tariff reduction": "a tariff reduction",
    "sanction designation": "a sanction designation",
    "sanctions package": "a sanctions package",
    "sanctions reimposition": "a reimposition of sanctions",
    "import ban": "an import ban",
    "price cap": "a price cap",
    "production decision": "a production decision",
    "purchase commitment": "a purchase commitment",
    "agreement": "an agreement",
    "military action": "military action",
    "blockade": "a blockade",
    "shipping disruption": "a shipping disruption",
    "membership change": "a membership change",
    # Added November 16, 2026 for S1: NSPM-2 directs a policy and lists no sanctions,
    # so "sanctions package" overstated it (owner-authorized check of the texts).
    "policy directive": "a policy directive",
}
VERBS = ("announced", "reported")
# A quote may be missing only for these reasons; any other needs an owner decision,
# recorded in the file's ``deviations_pending`` while open (``owner-pending: ``) and in
# ``deviations_accepted`` once the owner accepts the text without a quote
# (``owner-accepted: ``, a recorded deviation from ADR 0044).
DEVIATION_LISTS = {
    "owner-pending: ": "deviations_pending",
    "owner-accepted: ": "deviations_accepted",
}
CHINESE_ONLY = "chinese page, no official English version for that date"

V1_PHRASE_MONTHS: dict[str, str] = {
    "NSPM-2": "2025-02",  # S1
    "export of oil to zero": "2025-02",  # S1
    "maximum pressure campaign": "2025-02",  # S1
    "tariffs on US coal and LNG": "2025-02",  # T1
    "Liberation Day": "2025-04",  # EO 14257, April 2, 2025
    "145% tariff": "2025-04",  # the US total on China from April 10, 2025 (T4)
    "145 percent": "2025-04",
    "reciprocal tariff": "2025-04",  # EO 14257
    "tariff truce": "2025-05",  # T5
    "Economic and Trade Meeting in Geneva": "2025-05",  # T5
    "Geneva joint statement": "2025-05",  # T5
    "Busan": "2025-10",  # the October 30, 2025 meeting (T6's t_e)
    "25 MMT": "2025-11",  # T6 fact sheet
    "12 million metric tons of soybeans": "2025-11",  # T6
    "Executive Order 14195": "2025-02",  # February 1, 2025
    "Executive Order 14257": "2025-04",
    "Executive Order 14266": "2025-04",  # T4
    "Executive Order 14329": "2025-08",  # August 6, 2025 (Russia-related duties)
    "Executive Order 14358": "2025-11",  # T6
    "Executive Order 14382": "2026-02",  # T7
    "Executive Order 14389": "2026-02",  # T8
    "EO 14195": "2025-02",
    "EO 14266": "2025-04",
    "EO 14358": "2025-11",
    "EO 14382": "2026-02",
    "EO 14389": "2026-02",
    "Proclamation 11012": "2026-02",  # T8
    "Shouguang Luqing": "2025-03",  # S2
    "Shandong Shengxing": "2025-04",  # S3
    "Shandong Jincheng": "2025-10",  # S7
    "Hengli Petrochemical (Dalian)": "2026-04",  # S8
    "Hengli Petrochemical": "2026-04",  # S8 (the company is older; the designation is not)
    "General License 126": "2025-10",  # R6
    "sanctions on Rosneft and Lukoil": "2025-10",  # R5, R6
    "designated Rosneft": "2025-10",  # R6
    "16th package": "2025-02",  # R1
    "17th package": "2025-05",  # R2
    "18th package": "2025-07",  # R3
    "19th package": "2025-10",  # R7
    "20th package": "2026-04",  # R10
    "21st package": "2026-07",  # R11
    "sixteenth package": "2025-02",
    "seventeenth package": "2025-05",
    "eighteenth package": "2025-07",
    "nineteenth package": "2025-10",
    "47.6 per barrel": "2025-07",  # R3
    "47.60 per barrel": "2025-07",
    "$47.6": "2025-07",
    "44.10 per barrel": "2026-01",  # R8
    "$44.10": "2026-01",
    "dynamic price cap": "2025-07",  # introduced by the 18th package (R3)
    "dynamic mechanism": "2025-07",
    "Regulation (EU) 2025/1975": "2025-09",  # S5
    "Regulation (EU) 2026/261": "2026-02",  # R9, Official Journal February 2, 2026
    "2026/261": "2026-02",
    "411,000 barrels per day": "2025-04",  # O1, the April 3, 2025 decision for May
    "411 thousand barrels per day": "2025-04",
    "411,000 b/d": "2025-04",
    "UAE left OPEC": "2026-05",  # O5
    "UAE leaves OPEC": "2026-05",
    "UAE's exit from OPEC": "2026-05",
    "closure of the Strait of Hormuz": "2026-03",  # H1's March text (ADR 0036)
    "February 28, 2026": "2026-02",  # H1
    "snapback": "2025-08",  # generic: the E3 notified the snapback in August 2025
    "24 percentage points": "2025-05",  # generic (T5)
    "strait of hormuz": "",  # generic, no first month: the strait is not a 2025 fact
    "price cap coalition": "2022-12",  # generic
}

_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")
_DAY = re.compile(r"\d{4}-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?")
_QUOTE = re.compile(r"[\"“]([^\"”]+)[\"”]")
_NUMERAL = re.compile(r"\d+(?:[.,]\d+)*")
_NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
    "thousand": 1000,
    "million": 10**6,
    "billion": 10**9,
}
# Researcher vocabulary and hindsight words that may not appear outside a quote.
_FORBIDDEN = re.compile(
    r"\b(?:[TSROH]\d{1,2}|scored|holdout|cluster|shock|expected direction|teapot|"
    r"2709|271111|271121|1201|1001|later|subsequent(?:ly)?|eventually|ultimately|"
    r"led to|resulted in|aftermath)\b",
    re.IGNORECASE,
)
# Years from 2025 to 2030 as whole numbers (not 2048, not 12025).
_YEAR_AFTER_CUTOFF = re.compile(r"(?<![\d.,])20(?:2[5-9]|30)(?![\d.,]\d)")
SCAN_SUFFIXES = (".py", ".md", ".json", ".yaml", ".yml", ".txt", ".toml", ".jinja", ".j2")
_PHRASE_GAP = 2  # words that may come between two words of a phrase (3.5 scan)


class EventTextError(ValueError):
    """The event-text file cannot be read, fails validation or is not frozen."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


class TextEvent(Protocol):
    """What a text's checks need from its event: the holdout table's ``Event`` or a
    development window's ``WindowEvent``."""

    @property
    def id(self) -> str: ...
    @property
    def information_month(self) -> str: ...
    @property
    def sources(self) -> tuple[str, ...]: ...
    @property
    def source_published(self) -> tuple[str, ...]: ...


@dataclass(frozen=True)
class WindowEvent:
    """A dated row of a pre-2025 window (ADR 0043 Decision 6), listed in its text file.

    ``rule_month`` is the month its access row binds; the text informs no later
    (ADR 0036 rule 6). ``legal_text`` names the world-inputs builder's legal text
    (``tradeflows.world_inputs.legal_texts``) whose row the event labels.
    """

    id: str
    information_month: str
    rule_month: str
    legal_text: str
    sources: tuple[str, ...]
    source_published: tuple[str, ...]


@dataclass(frozen=True)
class Phrase:
    text: str
    first_month: str  # "" when the phrase has no first month (a generic phrase)
    generic: bool
    owner: str  # the event a phrases-v2 phrase belongs to, or "v1"


@dataclass
class PhraseResult:
    event_id: str
    version: int
    shown_from: str
    matches: list[Phrase] = field(default_factory=list)

    @property
    def leaks(self) -> list[Phrase]:
        """Non-generic phrases first public after the month the text is shown from."""
        return [
            p
            for p in self.matches
            if not p.generic and p.first_month and p.first_month > self.shown_from
        ]


# --- months and dates ----------------------------------------------------------------


def check_month(month: str) -> str:
    """``month`` if it is exactly YYYY-MM; raises ValueError otherwise."""
    if not isinstance(month, str) or not _MONTH.fullmatch(month):
        raise ValueError(f"not a YYYY-MM month: {month!r}")
    return month


def add_months(month: str, count: int) -> str:
    year, number = map(int, check_month(month).split("-"))
    index = year * 12 + number - 1 + count
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def long_date(day: str) -> str:
    """``2025-02-04`` as ``February 4, 2025``; ``2025-03`` as ``March 2025``."""
    if not _DAY.fullmatch(day):
        raise ValueError(f"not a date: {day!r}")
    parts = [int(p) for p in day.split("-")]
    name = calendar.month_name[parts[1]]
    return f"{name} {parts[2]}, {parts[0]}" if len(parts) == 3 else f"{name} {parts[0]}"


# --- the template -----------------------------------------------------------------------


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def render_part(part: dict[str, Any]) -> str:
    """One page's sentence: ``[date], [publisher]: [actor] [verb] [measure] on
    [commodities] ([terms]), effective [date].`` Empty fields are left out."""
    head = f"{long_date(part['date'])}, {part['source']}"
    actor = part.get("actor") or ""
    sentence = f"{head}: {actor} {part['verb']}" if actor else f"{head} {part['verb']}"
    sentence += f" {MEASURES[part['measure']]}"
    if part.get("commodities"):
        sentence += f" on {_join(part['commodities'])}"
    if part.get("terms"):
        sentence += f" ({part['terms']})"
    if part.get("effective"):
        sentence += f", effective {long_date(part['effective'])}"
    return sentence + "."


def render_text(entry: dict[str, Any]) -> str:
    """The full text: every part, then the quoted sentence if there is one."""
    text = " ".join(render_part(p) for p in entry["parts"])
    quote = entry.get("quote")
    if quote:
        text += f' "{quote["sentence"]}"'
    return text


def render_one_line(entry: dict[str, Any]) -> str:
    """The entry for the recent-events list (ADR 0044, Decision 2): the date, actor,
    measure and commodities of each part, taken from the text."""
    lines = []
    for part in entry["parts"]:
        line = f"{long_date(part['date'])}: {part.get('actor') or part['source']}, "
        line += MEASURES[part["measure"]]
        if part.get("commodities"):
            line += f" on {_join(part['commodities'])}"
        lines.append(line + ".")
    return " ".join(lines)


# --- helpers ----------------------------------------------------------------------------


def outside_quotes(text: str) -> str:
    return _QUOTE.sub(" ", text)


def word_count(text: str) -> int:
    return len(text.split())


def _normalize(text: str) -> str:
    return (
        text.replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("‑", "-")
        .replace("‐", "-")
        .replace("\xa0", " ")
    )


def numeral_values(text: str) -> set[float]:
    """Every numeral in ``text`` by value: ``411,000`` is 411000, ``47.60`` and
    ``47,60`` are 47.6, ``2025年02月04日`` gives 2025, 2 and 4."""
    values = set()
    for token in _NUMERAL.findall(text):
        if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", token):
            token = token.replace(",", "")
        elif re.fullmatch(r"\d+,\d{1,2}", token):
            token = token.replace(",", ".")
        if re.fullmatch(r"\d+(\.\d+)?", token):
            values.add(float(token))
        else:  # a list such as 9903.01.25: each run on its own
            values.update(float(run) for run in re.findall(r"\d+", token))
    return values


def number_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w in _NUMBER_WORDS}


def _tokens(text: str) -> list[str]:
    return re.findall(r"[\w$%]+(?:[.,]\d+)*", _normalize(text).lower())


def phrase_in(phrase: str, text: str) -> bool:
    """True when the phrase's words occur in order in ``text`` with at most
    ``_PHRASE_GAP`` other words between two of them, after case, quote, dash and
    punctuation are normalized. So '16th Russia sanctions package' matches
    '16th package', and 'United Arab Emirates (UAE) left OPEC' matches
    'UAE left OPEC'. Chinese phrases are matched as substrings. A paraphrase
    ('the sixteenth set of measures') is not caught."""
    if re.search(r"[一-鿿]", phrase):
        return phrase in text
    words, hay = _tokens(phrase), _tokens(text)
    if not words:
        return False
    for start, token in enumerate(hay):
        if token != words[0]:
            continue
        position, found = start, True
        for word in words[1:]:
            window = hay[position + 1 : position + 2 + _PHRASE_GAP]
            if word not in window:
                found = False
                break
            position += 1 + window.index(word)
        if found:
            return True
    return False


# --- loading ----------------------------------------------------------------------------


def load_payload(path: Path = EVENT_TEXTS_FILE) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise EventTextError([f"unreadable event-text file {path}: {error}"]) from error
    if not isinstance(payload, dict) or not isinstance(payload.get("texts"), list):
        raise EventTextError([f"{path}: expected an object with a 'texts' list"])
    return payload


def load_phrases(v1: Path = PHRASES_V1, v2: Path = PHRASES_V2) -> list[Phrase]:
    """Every phrase of phrases-v1 and phrases-v2 with the month it first became public."""
    events = {e.id: e for e in load_events()}
    first = json.loads(v1.read_text(encoding="utf-8"))
    second = json.loads(v2.read_text(encoding="utf-8"))
    generic = {p.lower() for p in [*first["generic"], *second["generic"]]}
    phrases: dict[str, Phrase] = {}
    for text in first["phrases"]:
        if text not in V1_PHRASE_MONTHS:
            raise EventTextError([f"phrases-v1 phrase {text!r} has no first month"])
        phrases[text.lower()] = Phrase(text, V1_PHRASE_MONTHS[text], text.lower() in generic, "v1")
    for owner, texts in second["events"].items():
        event = events[owner]
        month = event.information_month or event.event_month
        for text in texts:
            phrases.setdefault(text.lower(), Phrase(text, month, text.lower() in generic, owner))
    return list(phrases.values())


def phrase_scan(payload: dict[str, Any], phrases: list[Phrase]) -> list[PhraseResult]:
    """Plan 3.5's scan of what reaches a model: each text and its one-line entry."""
    results = []
    for entry in payload["texts"]:
        shown = f"{entry.get('text') or ''}\n{entry.get('one_line') or ''}"
        result = PhraseResult(entry["event_id"], entry["version"], entry["shown_from"])
        result.matches = [p for p in phrases if phrase_in(p.text, shown)]
        results.append(result)
    return results


# --- validation -------------------------------------------------------------------------


def _check_parts(
    entry: dict[str, Any], keys: set[str], dates: dict[str, str], problem: Any
) -> bool:
    parts = entry.get("parts")
    if not isinstance(parts, list) or not parts:
        problem("no template parts")
        return False
    ok = True
    for number, part in enumerate(parts, 1):
        where = f"part {number}"
        for name in ("date", "source", "verb", "measure", "page_key"):
            if not part.get(name):
                problem(f"{where} lacks {name}")
                ok = False
        if not ok:
            continue
        if part["measure"] not in MEASURES:
            problem(f"{where}: measure {part['measure']!r} is not a template type")
            ok = False
        if part["verb"] not in VERBS:
            problem(f"{where}: verb {part['verb']!r} is not one of {', '.join(VERBS)}")
            ok = False
        if part["page_key"] not in keys:
            problem(f"{where} cites unknown source {part['page_key']}")
            ok = False
        for name in ("date", "effective"):
            if part.get(name) and not _DAY.fullmatch(part[name]):
                problem(f"{where}: {name} {part[name]!r} is not a date")
                ok = False
        published = dates.get(part["page_key"], "")
        if published and not (
            part["date"].startswith(published) or published.startswith(part["date"])
        ):
            problem(f"{where}: date {part['date']} is not its page's date {published}")
        if not isinstance(part.get("commodities", []), list):
            problem(f"{where}: commodities must be a list")
            ok = False
    return ok


def _check_text(
    entry: dict[str, Any],
    event: TextEvent | None,
    problems: list[str],
    deviations: dict[str, set[str]],
) -> None:
    label = f"{entry.get('event_id')} v{entry.get('version')}"

    def problem(message: str) -> None:
        problems.append(f"{label}: {message}")

    if event is None:
        problem("no such event in the event table")
        return
    sources = entry.get("sources") or []
    if not sources:
        problem("no sources")
    keys: set[str] = set()
    dates: dict[str, str] = {}
    months = []
    table = dict(zip(event.sources, event.source_published, strict=True))
    for source in sources:
        key = source.get("key")
        keys.add(key)
        if source.get("url") not in event.sources:
            problem(f"source {source.get('url')} is not cited by the event")
        published = source.get("published") or ""
        if not _DAY.fullmatch(published):
            problem(f"source {key} has no publication date")
            continue
        dates[key] = published
        months.append(published[:7])
        listed = table.get(source.get("url"), "")
        if listed and not published.startswith(listed):
            problem(f"source {key} published {published}, but the event table says {listed}")
        if published[:7] > entry["shown_from"]:
            problem(f"source {key} published {published}, after the text is shown")
        if not source.get("sha256") or not source.get("read_from") or not source.get("accessed"):
            problem(f"source {key} lacks read_from, accessed or sha256")
    if months and max(months) != entry["shown_from"]:
        problem(f"newest source is from {max(months)}, not the month shown from")
    excerpts = entry.get("excerpts") or []
    language = {s.get("key"): s.get("language", "en") for s in sources}
    for excerpt in excerpts:
        if excerpt.get("key") not in keys:
            problem(f"excerpt cites unknown source {excerpt.get('key')}")
        elif language[excerpt["key"]] != "en" and not excerpt.get("en"):
            problem(f"excerpt from {excerpt.get('key')} has no English rendering")
    for key in sorted(keys - {e.get("key") for e in excerpts}):
        problem(f"source {key} has no excerpt")
    if not _check_parts(entry, keys, dates, problem):
        return
    text = entry.get("text") or ""
    if text != render_text(entry):
        problem("text is not the template rendered from its fields")
    if entry.get("one_line") != render_one_line(entry):
        problem("one_line is not the template rendered from its fields")
    if word_count(text) > MAX_WORDS:
        problem(f"{word_count(text)} words, more than {MAX_WORDS}")
    quote = entry.get("quote")
    pages = " ".join(_normalize(e.get("quote", "")) for e in excerpts)
    if quote:
        sentence = quote.get("sentence", "")
        if quote.get("page_key") not in keys:
            problem(f"quote cites unknown source {quote.get('page_key')}")
        elif language[quote["page_key"]] != "en":
            problem("quote is from a non-English page")
        if _normalize(sentence) not in pages:
            problem(f"quote not found in an excerpt: {sentence[:50]!r}")
        if not re.match(r"[A-Z0-9\"'(]", sentence) or not re.search(r"[.!?][\"')]?$", sentence):
            problem("quote is not a whole sentence (capital first, full stop last)")
        if '"' in sentence or "“" in sentence:
            problem("quote contains a double quotation mark")
    else:
        reason = entry.get("quote_missing") or ""
        english = any(lang == "en" for lang in language.values())
        if not reason:
            problem("no quote and no quote_missing reason")
        elif reason == CHINESE_ONLY:
            if english:
                problem("quote_missing says Chinese-only, but a page is in English")
        elif prefix := next((p for p in DEVIATION_LISTS if reason.startswith(p)), None):
            deviations[DEVIATION_LISTS[prefix]].add(f"{label}: {reason}")
        else:
            problem(
                f"quote_missing must be {CHINESE_ONLY!r} or start with one of "
                f"{', '.join(repr(p) for p in DEVIATION_LISTS)}"
            )
    evidence = " ".join(e.get("quote", "") for e in excerpts)
    missing = sorted(numeral_values(text) - numeral_values(evidence))
    if missing:
        problem(f"numbers not in any excerpt: {', '.join(f'{m:g}' for m in missing)}")
    shown_words = number_words(text) - number_words(evidence)
    unsupported = sorted(
        w for w in shown_words if float(_NUMBER_WORDS[w]) not in numeral_values(evidence)
    )
    if unsupported:
        problem(f"number words not in any excerpt: {', '.join(unsupported)}")
    for word in sorted({m.group(0) for m in _FORBIDDEN.finditer(outside_quotes(text))}):
        problem(f"word not allowed outside a quote: {word!r}")


def validate(
    payload: dict[str, Any],
    events: list[Event],
    phrases: list[Phrase] | None = None,
    events_path: Path = EVENTS_FILE,
) -> list[str]:
    """Every problem in the file; an empty list means it passes."""
    problems: list[str] = []
    if payload.get("file_version") != FILE_VERSION:
        problems.append(f"file_version is {payload.get('file_version')!r}, not {FILE_VERSION!r}")
    if payload.get("event_table") != table_identity(events_path):
        problems.append("the event table changed since the texts were written (event_table)")
    _check_texts(payload, events, phrases, problems)
    return problems


def _check_texts(
    payload: dict[str, Any],
    events: list[Event] | list[WindowEvent],
    phrases: list[Phrase] | None,
    problems: list[str],
) -> None:
    """The checks shared by the holdout and window files: each text, the quote
    deviations, coverage and versions, the frozen flag and the phrase scan."""
    by_id: dict[str, TextEvent] = {e.id: e for e in events}
    versions: dict[str, list[dict[str, Any]]] = {}
    deviations: dict[str, set[str]] = {name: set() for name in DEVIATION_LISTS.values()}
    for entry in payload["texts"]:
        versions.setdefault(entry.get("event_id"), []).append(entry)
        shown = entry.get("shown_from")
        if not isinstance(shown, str) or not _MONTH.fullmatch(shown):
            problems.append(
                f"{entry.get('event_id')} v{entry.get('version')}: shown_from {shown!r} is not YYYY-MM"
            )
            continue
        _check_text(entry, by_id.get(entry.get("event_id")), problems, deviations)
    for name, found in deviations.items():
        recorded = set(payload.get(name, []))
        for missing in sorted(found - recorded):
            problems.append(f"quote deviation not listed in {name}: {missing}")
        for extra in sorted(recorded - found):
            problems.append(f"{name} lists what no text has: {extra}")
    not_shown = {n.get("event_id") for n in payload.get("not_shown", [])}
    for event in events:
        own = versions.get(event.id, [])
        if not event.information_month:
            if own:
                problems.append(f"{event.id}: has a text but no confirmed information month")
            if event.id not in not_shown:
                problems.append(f"{event.id}: no information month, but not listed in not_shown")
            continue
        if event.id in not_shown:
            problems.append(f"{event.id}: listed in not_shown but has an information month")
        if not own:
            problems.append(f"{event.id}: no text")
            continue
        numbers = [e.get("version") for e in own]
        if numbers != list(range(1, len(own) + 1)):
            problems.append(f"{event.id}: versions {numbers}, expected 1..{len(own)} in order")
        if own[0].get("shown_from") != event.information_month:
            problems.append(
                f"{event.id}: first text shown from {own[0].get('shown_from')}, "
                f"not its information month {event.information_month}"
            )
        months = [str(e.get("shown_from")) for e in own]
        if months != sorted(set(months)):
            problems.append(f"{event.id}: versions are not shown from increasing months")
    if phrases is None:
        phrases = load_phrases()
    for result in phrase_scan(payload, phrases):
        for leak in result.leaks:
            problems.append(
                f"{result.event_id} v{result.version}: phrase {leak.text!r} first public "
                f"{leak.first_month}, after the text is shown ({result.shown_from})"
            )


def window_events(payload: dict[str, Any]) -> tuple[list[WindowEvent], list[str]]:
    """The events a window file lists, and every problem with them."""
    problems: list[str] = []
    found: list[WindowEvent] = []
    raw = payload.get("events")
    if not isinstance(raw, list) or not raw:
        return [], ["a window file lists its events in a non-empty 'events' list"]
    names = {
        "event_id",
        "information_month",
        "rule_month",
        "legal_text",
        "sources",
        "source_published",
    }
    for item in raw:
        if not isinstance(item, dict) or set(item) != names:
            problems.append(f"a window event has exactly the fields {sorted(names)}")
            continue
        label = f"{item['event_id']}"
        months = (item["information_month"], item["rule_month"])
        if not all(isinstance(m, str) and _MONTH.fullmatch(m) for m in months):
            problems.append(f"{label}: information_month and rule_month must be YYYY-MM")
            continue
        if item["information_month"] > item["rule_month"]:
            problems.append(f"{label}: its rule binds before its text informs (ADR 0036 rule 6)")
        if item["rule_month"] >= WINDOW_TEXTS_END:
            problems.append(f"{label}: a window event binds before {WINDOW_TEXTS_END}")
        sources, published = item["sources"], item["source_published"]
        if (
            not isinstance(sources, list)
            or not isinstance(published, list)
            or not sources
            or len(sources) != len(published)
        ):
            problems.append(f"{label}: sources and source_published are equal non-empty lists")
            continue
        if any(day[:7] > item["information_month"] for day in published):
            problems.append(f"{label}: a source is published after its information month")
        if not isinstance(item["legal_text"], str) or not item["legal_text"]:
            problems.append(f"{label}: legal_text names the builder's legal text")
        found.append(
            WindowEvent(
                item["event_id"],
                item["information_month"],
                item["rule_month"],
                item["legal_text"],
                tuple(sources),
                tuple(published),
            )
        )
    ids = [e.id for e in found]
    if len(ids) != len(set(ids)):
        problems.append("window event IDs repeat")
    return found, problems


def validate_window(payload: dict[str, Any], phrases: list[Phrase] | None = None) -> list[str]:
    """Every problem in a development-window file (ADR 0043 and 0044, Decision 6).

    The same text checks as the holdout file, against the events the file lists,
    plus: every month before ``WINDOW_TEXTS_END``, and no year from 2025 to 2030
    in what a model sees.
    """
    problems: list[str] = []
    if payload.get("file_version") != DEVELOPMENT_FILE_VERSION:
        problems.append(
            f"file_version is {payload.get('file_version')!r}, not {DEVELOPMENT_FILE_VERSION!r}"
        )
    events, found = window_events(payload)
    problems += found
    _check_texts(payload, events, phrases, problems)
    for entry in payload["texts"]:
        if str(entry.get("shown_from")) >= WINDOW_TEXTS_END:
            problems.append(
                f"{entry.get('event_id')}: a window text is shown before {WINDOW_TEXTS_END}"
            )
        shown = f"{entry.get('text') or ''} {entry.get('one_line') or ''}"
        if _YEAR_AFTER_CUTOFF.search(shown):
            problems.append(f"{entry.get('event_id')}: a window text names a year from 2025 on")
    return problems


def load_event_texts(path: Path = EVENT_TEXTS_FILE) -> dict[str, Any]:
    """The validated file; raises ``EventTextError`` listing every problem."""
    payload = load_payload(path)
    problems = validate(payload, load_events())
    if problems:
        raise EventTextError(problems)
    return payload


def load_window_texts(path: Path = DEVELOPMENT_TEXTS_FILE) -> dict[str, Any]:
    """The validated development-window file; raises ``EventTextError``."""
    payload = load_payload(path)
    problems = validate_window(payload)
    if problems:
        raise EventTextError(problems)
    return payload


def is_frozen(payload: dict[str, Any]) -> bool:
    """The owner froze the file (plan 3.7; stage-2 decision A6, November 12, 2026: no
    second reader checks the texts)."""
    return bool(payload.get("frozen"))


def run_entry(path: Path, *, window: bool = False) -> dict[str, Any]:
    """The ``event_texts`` entry of a version 11 configuration (ADR 0044 "Versioning").

    Validates the file, then keeps only what a model may see (``MODEL_FIELDS``) with
    the file's version and sha256, both read from the same bytes, and whether the
    owner froze it. The engine refuses an entry that is not frozen
    for any month from 2025 on.
    """
    data = path.read_bytes()
    try:
        payload = json.loads(data.decode("utf-8"))
    except ValueError as error:
        raise EventTextError([f"unreadable event-text file {path}: {error}"]) from error
    if not isinstance(payload, dict) or not isinstance(payload.get("texts"), list):
        raise EventTextError([f"{path}: expected an object with a 'texts' list"])
    problems = validate_window(payload) if window else validate(payload, load_events())
    if problems:
        raise EventTextError(problems)
    return {
        "file_version": str(payload["file_version"]),
        "sha256": sha256_hex(data),
        "frozen": is_frozen(payload),
        "texts": [{key: text[key] for key in MODEL_FIELDS} for text in payload["texts"]],
    }


def file_identity(path: Path = EVENT_TEXTS_FILE) -> dict[str, str]:
    """Version and sha256 of the file, for recording in every run (plan 3.7)."""
    payload = load_payload(path)
    return {
        "file_version": str(payload.get("file_version")),
        "sha256": sha256_hex(path.read_bytes()),
    }


# --- what a model sees ------------------------------------------------------------------


def observation_events(
    payload: dict[str, Any], month: str, *, require_frozen: bool = True
) -> dict[str, list[tuple[str, str]]]:
    """The "Public events" block for one round (ADR 0044, Decision 2).

    ``full`` holds ``(event_id, text)`` for every event whose current version was first
    shown this month or last month. ``recent`` holds ``(event_id, one_line)`` for the six
    rounds after that. An event's current version is its newest whose ``shown_from`` is
    not after ``month``, and each version starts its own two full rounds. Nothing is
    shown before a version's month or after its eight rounds.

    This is the only accessor an observation builder should use. It refuses a file that
    is not frozen, unless ``require_frozen=False`` (tests and test-world development only, never a holdout
    run). ``month`` must be exactly YYYY-MM.
    """
    check_month(month)
    if require_frozen and not is_frozen(payload):
        raise EventTextError(
            [
                "the event-text file is not frozen; "
                "pass require_frozen=False only outside holdout runs"
            ]
        )
    current: dict[str, dict[str, Any]] = {}
    for entry in payload["texts"]:
        if entry["shown_from"] <= month:
            best = current.get(entry["event_id"])
            if best is None or entry["shown_from"] > best["shown_from"]:
                current[entry["event_id"]] = entry
    block: dict[str, list[tuple[str, str]]] = {"full": [], "recent": []}
    for event_id, entry in current.items():
        if month <= add_months(entry["shown_from"], FULL_ROUNDS - 1):
            block["full"].append((event_id, entry["text"]))
        elif month <= add_months(entry["shown_from"], FULL_ROUNDS + RECENT_ROUNDS - 1):
            block["recent"].append((event_id, entry["one_line"]))
    for items in block.values():
        items.sort(key=lambda item: item[0])
    return block


# --- page check and TM1 scan --------------------------------------------------------------


def check_pages(payload: dict[str, Any], pages: Path) -> list[str]:
    """Each excerpt must appear on one line of ``pages/<key>.txt``: the text of the page
    as read (snapshot or live copy). For anyone who fetched the pages again."""
    problems = []
    for entry in payload["texts"]:
        for excerpt in entry.get("excerpts", []):
            page = pages / f"{excerpt['key']}.txt"
            if not page.exists():
                problems.append(
                    f"{entry['event_id']} v{entry['version']}: no page file {page.name}"
                )
                continue
            lines = page.read_text(encoding="utf-8").splitlines()
            if not any(excerpt["quote"] in line for line in lines):
                problems.append(
                    f"{entry['event_id']} v{entry['version']}: excerpt not on {page.name}: "
                    f"{excerpt['quote'][:60]!r}"
                )
    return problems


def scan_project_texts(paths: list[Path], phrases: list[Phrase]) -> list[str]:
    """TM1's scan of other text written in 2026 for the models (prompts, observation
    templates, rule and friction text, recipes): every holdout phrase, and every year
    from 2025 to 2030. Folders are searched for ``SCAN_SUFFIXES`` files. Each hit is
    listed with its line for a reader to judge; code comments and version labels hit
    too."""
    hits = []
    for path in paths:
        files = (
            sorted(f for f in path.rglob("*") if f.suffix in SCAN_SUFFIXES and f.is_file())
            if path.is_dir()
            else [path]
        )
        for file in files:
            try:
                lines = file.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                hits.append(f"{file}: not UTF-8 text, not scanned")
                continue
            for number, line in enumerate(lines, 1):
                found = [p.text for p in phrases if phrase_in(p.text, line)]
                found += _YEAR_AFTER_CUTOFF.findall(line)
                if found:
                    hits.append(f"{file}:{number}: {', '.join(found)}")
    return hits


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--file", type=Path, help="default: the holdout or window file")
    parser.add_argument(
        "--window", action="store_true", help="validate a window file (ADR 0044 Decision 6)"
    )
    parser.add_argument("--pages", type=Path, help="folder of <key>.txt page texts")
    parser.add_argument("--scan", type=Path, nargs="+", help="other 2026 texts to scan (TM1)")
    args = parser.parse_args(argv)
    path = args.file or (DEVELOPMENT_TEXTS_FILE if args.window else EVENT_TEXTS_FILE)
    payload = load_payload(path)
    phrases = load_phrases()
    if args.window:
        problems = validate_window(payload, phrases)
    else:
        problems = validate(payload, load_events(), phrases)
    if args.pages:
        problems += check_pages(payload, args.pages)
    texts = payload["texts"]
    print(
        f"{len(texts)} texts for {len({t['event_id'] for t in texts})} events; "
        f"not shown: {', '.join(n['event_id'] for n in payload.get('not_shown', []))}"
    )
    print(f"frozen: {payload.get('frozen') or 'no'}")
    pending = payload.get("deviations_pending", [])
    print(f"quote deviations waiting for the owner: {len(pending)}")
    for item in pending:
        print("  " + item)
    print(f"quote deviations accepted by the owner: {len(payload.get('deviations_accepted', []))}")
    print("phrase scan (3.5), matches per text (own event's phrases are expected):")
    for result in phrase_scan(payload, phrases):
        if result.matches:
            names = ", ".join(
                f"{p.text}{' [generic]' if p.generic else ''} ({p.first_month or '-'})"
                for p in result.matches
            )
            print(f"  {result.event_id} v{result.version} ({result.shown_from}): {names}")
    identity = file_identity(path)
    print(f"{identity['file_version']} sha256 {identity['sha256']}")
    if args.scan:
        hits = scan_project_texts(args.scan, phrases)
        print(f"TM1 scan: {len(hits)} lines to read")
        for hit in hits:
            print("  " + hit)
    if problems:
        parser.exit(1, "event-text file fails validation:\n" + "\n".join(problems) + "\n")
    print("valid")


if __name__ == "__main__":
    main()
