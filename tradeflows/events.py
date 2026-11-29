"""The holdout event table: the 38 test events of the holdout plan, one row each.

    uv run python -m tradeflows.events                      # validate and summarize
    uv run python -m tradeflows.events --csv events.csv     # also write a flat CSV

Unlike the trade tables, this table is written by hand from documents in the
repository (the holdout plan's Section 2 and the November 3, 2026 anticipation
results), three pages added on November 4, 2026 for H1, H3 and H4 (each named,
with an archived copy and the sentences relied on, in the event's
``information_note``) and H2's three April pages, added to the plan with the owner's
decision of November 8, 2026 on H2's month, so it lives in git as ``tradeflows/holdout_events.json``. Every
fact in it comes from those sources; a field they do not fill is left blank and its
reason is recorded in the event's ``blanks``. Columns and rules are in
``tradeflows/README.md``; the choice between announcement and effective dates is ADR
0036.

No field is text for the models. ``description`` and the notes are researcher-only:
they mix facts from pages published after an event's ``information_month`` (H1's
description has March to May shut-ins, H4's September facts), and must never be put in
an observation. The real-data world writes the model-visible text from the pages published by
that month (ADR 0036).

``load_events`` parses and validates the file and raises ``EventTableError`` listing
every problem found: unknown country or body codes, unknown or repeated products, dates
out of order, missing or undated sources, a rule that binds before its text reaches the
models, and labels without their evidence.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
from dataclasses import dataclass, fields
from datetime import date
from pathlib import Path
from typing import Any

from tradeflows.snapshot import sha256_hex

EVENTS_FILE = Path(__file__).with_name("holdout_events.json")
TABLE_VERSION = "holdout-events-7"

CUTOFF = "2024-12-31"  # Olmo 3's stated training-data cutoff
FIRST_MONTH = "2025-01"  # first holdout test month
LAST_MONTH = "2026-09"  # the unscored buffer month after the August 2026 test end

# Actors and targets: the four simulated countries and other countries as ISO 3166-1
# alpha-3 codes, and the bodies that act in the shortlist under codes of their own.
SIMULATED = ("CHN", "USA", "RUS", "IRN")
ACTORS = {
    "CHN": "China",
    "USA": "United States",
    "RUS": "Russia",
    "IRN": "Iran",
    "GBR": "United Kingdom",
    "ARE": "United Arab Emirates",
    "EU": "European Union",
    "UNSC": "UN Security Council",
    "OPEC": "OPEC",
    "OPECPLUS": "OPEC+ (the eight countries unwinding voluntary cuts, Russia among them)",
}
WORLD = "W"  # the passive world market (ADR 0031); a link node, never an actor
NODES = (*SIMULATED, WORLD)

# The five simulated commodity series (holdout plan 1.0) as HS codes.
PRODUCTS = {
    "2709": "crude_oil",
    "271111": "lng",
    "271121": "pipeline_gas",  # natural gas in gaseous state
    "1201": "soybeans",
    "1001": "wheat",
}

MEASURES = (
    "tariff",
    "tariff_reduction",
    "purchase_commitment",
    "agreement",
    "sanction",
    "price_cap",
    "import_ban",
    "export_restriction",  # no event in the shortlist (holdout plan 2.6)
    "production_decision",
    "membership_change",
    "supply_disruption",
    "blockade",
)

SECTIONS = {"2.1": "T", "2.2": "S", "2.3": "R", "2.4": "O", "2.5": "H"}
STATED = "stated"  # the plan gives a separate effective date
ONE_DATE = "one_date"  # the plan gives one date, which is both (holdout plan, Section 2)
ANTICIPATED = "anticipated"
SURPRISE = "surprise"
DIRECTIONS = ("+", "-")
# Measures that restrict trade, which Section 2.7 dates for 1.1(g), and measures that
# ease it, which have no 1.1(g) date (ADR 0036).
RESTRICTIONS = ("tariff", "sanction", "price_cap", "import_ban", "export_restriction", "blockade")
EASING = ("tariff_reduction", "agreement", "purchase_commitment")
BLANKABLE = ("actor", "target", "products", "information_month")

_DATE = re.compile(r"\d{4}-\d{2}(-\d{2})?")
_URL = re.compile(r"https?://\S+")


class EventTableError(ValueError):
    """The event table cannot be read or fails validation."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Link:
    """A scored link the event is expected to move (holdout plan 2.7)."""

    exporter: str
    importer: str
    product: str
    direction: str
    note: str

    def label(self) -> str:
        return f"{self.exporter}>{self.importer} {self.product} {self.direction}"


@dataclass(frozen=True)
class Event:
    id: str
    section: str
    announcement_date: str
    effective_date: str
    effective_basis: str
    date_note: str
    event_month: str
    information_month: str
    actor: tuple[str, ...]
    target: tuple[str, ...]
    countries_plan: str
    measures: tuple[str, ...]
    description: str
    commodities_plan: str
    products: tuple[str, ...]
    links: tuple[Link, ...]
    context: str
    compliance_date: str
    compliance_note: str
    rule_month_override: str
    rule_month_note: str
    sources: tuple[str, ...]
    source_published: tuple[str, ...]
    information_note: str
    anticipation: str
    anticipation_partly: bool
    anticipation_signal: str
    signal_dates: tuple[str, ...]
    signal_urls: tuple[str, ...]
    anticipation_note: str
    known: bool
    known_source: str
    excluded_from: str
    excluded_to: str
    blanks: dict[str, str]
    note: str

    @property
    def scored(self) -> bool:
        """True when the event has a scored link; otherwise it is context only."""
        return bool(self.links)

    @property
    def effective_month(self) -> str:
        return self.effective_date[:7]

    @property
    def rule_month(self) -> str:
        """The month an engine rule binds from (ADR 0036): the month of the 1.1(g)
        compliance date, the first date a scored link is restricted, when the plan gives
        one; otherwise the effective month. For example, R9 applies in March but its first
        phase-out is in April (it is text only in the window by the owner's November 8 rule,
        ADR 0042, so no engine rule uses this month).

        An owner decision can set ``rule_month_override``, with its reason in
        ``rule_month_note``, without changing the plan's dates. Overrides and their
        reasons are recorded per event in ``holdout_events.json``
        (``rule_month_override`` and ``rule_month_note``)."""
        return self.rule_month_override or (self.compliance_date or self.effective_date)[:7]

    def informs_by(self, month: str) -> bool:
        """True when the event's text has reached the models by ``month`` (YYYY-MM).

        The real-data world rule table must hold this for every rule it enforces in its
        binding month, including actor-level and context-only rules (ADR 0036)."""
        return bool(self.information_month) and self.information_month <= month

    @property
    def anticipation_label(self) -> str:
        """The research label: anticipated, partly anticipated or surprise."""
        return "partly anticipated" if self.anticipation_partly else self.anticipation


_KEYS = {f.name for f in fields(Event)}
_LINK_KEYS = {f.name for f in fields(Link)}
_LISTS = {
    "actor",
    "target",
    "measures",
    "products",
    "sources",
    "source_published",
    "signal_dates",
    "signal_urls",
}
_BOOLS = {"anticipation_partly", "known"}


# --- dates ----------------------------------------------------------------------


def valid_date(text: str) -> bool:
    """``YYYY-MM-DD``, or ``YYYY-MM`` when the source gives only the month."""
    if not _DATE.fullmatch(text):
        return False
    try:
        date.fromisoformat(text if len(text) == 10 else text + "-01")
    except ValueError:
        return False
    return True


def before(a: str, b: str) -> bool:
    """True when date ``a`` is strictly before ``b`` at the precision both have.

    A month-only date is compared by month, so ``2025-04`` is not before
    ``2025-04-03``.
    """
    n = min(len(a), len(b))
    return a[:n] < b[:n]


# --- reading --------------------------------------------------------------------


def _parse_event(raw: Any, position: int, problems: list[str]) -> Event | None:
    where = f"event {position + 1}"
    if not isinstance(raw, dict):
        problems.append(f"{where}: not an object")
        return None
    where = f"{raw.get('id', where)}"
    missing, unknown = _KEYS - raw.keys(), raw.keys() - _KEYS
    if missing or unknown:
        problems.append(f"{where}: missing keys {sorted(missing)}, unknown keys {sorted(unknown)}")
        return None
    values: dict[str, Any] = {}
    for key in _KEYS:
        value = raw[key]
        if key in _LISTS:
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                problems.append(f"{where}: {key} must be a list of strings")
                return None
            value = tuple(value)
        elif key in _BOOLS:
            if not isinstance(value, bool):
                problems.append(f"{where}: {key} must be true or false")
                return None
        elif key == "blanks":
            if not isinstance(value, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in value.items()
            ):
                problems.append(f"{where}: blanks must map field names to reasons")
                return None
            value = dict(value)
        elif key == "links":
            links = []
            for item in value if isinstance(value, list) else [None]:
                if not isinstance(item, dict) or item.keys() != _LINK_KEYS:
                    problems.append(f"{where}: each link needs exactly {sorted(_LINK_KEYS)}")
                    return None
                if not all(isinstance(v, str) for v in item.values()):
                    problems.append(f"{where}: link fields must be strings")
                    return None
                links.append(Link(**item))
            value = tuple(links)
        elif not isinstance(value, str):
            problems.append(f"{where}: {key} must be a string")
            return None
        values[key] = value
    return Event(**values)


def parse(payload: Any) -> list[Event]:
    """Events from the decoded JSON, in file order; raises on any structural problem."""
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        raise EventTableError(["the table must be an object with an events list"])
    problems: list[str] = []
    if payload.get("table_version") != TABLE_VERSION:
        problems.append(
            f"table_version is {payload.get('table_version')!r}, expected {TABLE_VERSION!r}"
        )
    events = [_parse_event(raw, i, problems) for i, raw in enumerate(payload["events"])]
    if problems:
        raise EventTableError(problems)
    return [e for e in events if e is not None]


# --- validation -----------------------------------------------------------------


def _check_codes(event: Event, field: str, problems: list[str]) -> None:
    codes: tuple[str, ...] = getattr(event, field)
    for code in codes:
        if code not in ACTORS:
            problems.append(f"{event.id}: unknown {field} code {code!r}")
    if len(set(codes)) != len(codes):
        problems.append(f"{event.id}: repeated {field} code")


def _check_event(event: Event, problems: list[str]) -> None:
    def problem(text: str) -> None:
        problems.append(f"{event.id}: {text}")

    prefix = SECTIONS.get(event.section)
    if prefix is None:
        problem(f"unknown section {event.section!r}")
    elif not re.fullmatch(prefix + r"[1-9]\d*", event.id):
        problem(f"id does not belong to section {event.section}")
    for key in ("description", "countries_plan", "commodities_plan"):
        if not getattr(event, key).strip():
            problem(f"{key} is blank")

    # Dates: announcement, effective and compliance dates in order, inside the holdout.
    # A malformed date skips only the comparisons that need it, and dates out of order
    # skip the rule-month check, which would only repeat the problem.
    dated = True
    for key in ("announcement_date", "effective_date"):
        if not valid_date(getattr(event, key)):
            problem(f"{key} {getattr(event, key)!r} is not YYYY-MM-DD or YYYY-MM")
            dated = False
    announced, effective = event.announcement_date, event.effective_date
    if valid_date(announced):
        if not FIRST_MONTH <= announced[:7] <= LAST_MONTH:
            problem(f"announced outside the holdout months {FIRST_MONTH} to {LAST_MONTH}")
        if event.event_month != announced[:7]:
            problem(f"event_month {event.event_month} is not the announcement month")
    ordered = dated
    if dated and before(effective, announced):
        problem("effective date is before the announcement date")
        ordered = False
    if event.effective_basis not in (STATED, ONE_DATE):
        problem(f"unknown effective_basis {event.effective_basis!r}")
    elif event.effective_basis == ONE_DATE and effective != announced:
        problem("effective_basis one_date needs the effective date to equal the announcement")
    elif event.effective_basis == STATED and effective == announced:
        problem("effective_basis stated needs an effective date that differs from the announcement")
    if event.compliance_date:
        if not valid_date(event.compliance_date):
            problem(f"compliance_date {event.compliance_date!r} is not a date")
            ordered = False
        elif valid_date(effective) and before(event.compliance_date, effective):
            problem("compliance date is before the effective date")
            ordered = False
        # A 1.1(g) date marks the first restriction of a scored link: an easing or
        # context-only event has none, and one would silently move its rule month.
        # Missing or unknown measures are reported below instead.
        restricts = any(m in RESTRICTIONS for m in event.measures)
        eases = any(m in EASING for m in event.measures)
        known = bool(event.measures) and all(m in MEASURES for m in event.measures)
        if known and (not event.scored or not restricts or eases):
            problem("a compliance date needs a scored event that restricts trade and eases none")
    if event.rule_month_override:
        if not (len(event.rule_month_override) == 7 and valid_date(event.rule_month_override)):
            problem(f"rule_month_override {event.rule_month_override!r} is not YYYY-MM")
            ordered = False
        elif valid_date(effective) and event.rule_month_override < effective[:7]:
            problem("rule_month_override is before the effective month")
            ordered = False
        if not event.scored:
            problem("rule_month_override on an event with no scored link")
        if not event.rule_month_note.strip():
            problem("rule_month_override needs its reason in rule_month_note")
    elif event.rule_month_note:
        problem("rule_month_note without a rule_month_override")

    # Who, what and which products; a blank needs a recorded reason, and only a blank.
    _check_codes(event, "actor", problems)
    _check_codes(event, "target", problems)
    for key, reason in event.blanks.items():
        if key not in BLANKABLE:
            problem(f"blanks names {key!r}, which may not be blank")
        elif getattr(event, key):
            problem(f"blanks explains {key}, which is filled")
        elif not reason.strip():
            problem(f"blank {key} has no reason")
    for key in BLANKABLE:
        if not getattr(event, key) and key not in event.blanks:
            problem(f"{key} is blank without a reason in blanks")
    if not event.measures:
        problem("no measure type")
    for measure in event.measures:
        if measure not in MEASURES:
            problem(f"unknown measure type {measure!r}")
    if len(set(event.measures)) != len(event.measures):
        problem("repeated measure type")
    for product in event.products:
        if product not in PRODUCTS:
            problem(f"unknown product {product!r}")
    if len(set(event.products)) != len(event.products):
        problem("repeated product")

    # Links and direction (holdout plan 2.7); a context-only event says why.
    seen = set()
    for link in event.links:
        for node in (link.exporter, link.importer):
            if node not in NODES:
                problem(f"unknown link node {node!r}")
        if link.exporter == link.importer:
            problem(f"link {link.label()} has the same exporter and importer")
        if link.product not in PRODUCTS:
            problem(f"unknown link product {link.product!r}")
        elif link.product not in event.products:
            problem(f"link product {link.product} is not among the event's products")
        if link.direction not in DIRECTIONS:
            problem(f"link direction {link.direction!r} is not + or -")
        triple = (link.exporter, link.importer, link.product)
        if triple in seen:
            problem(f"link {link.label()} is repeated")
        seen.add(triple)
    if bool(event.links) == bool(event.context.strip()):
        problem("an event needs either scored links or a context reason, not both")

    # Sources, the date each was published and the month the text may reach the models
    # (ADR 0036): the earliest confirmed publication month among the cited pages.
    if not event.sources:
        problem("no source")
    for url in (*event.sources, *event.signal_urls):
        if not _URL.fullmatch(url):
            problem(f"source {url!r} is not a URL")
    if len(set(event.sources)) != len(event.sources):
        problem("repeated source")
    if len(event.source_published) != len(event.sources):
        problem("source_published needs one date per source")
    published = [day for day in event.source_published if day]
    for day in published:
        if not valid_date(day):
            problem(f"source_published {day!r} is not a date")
        elif valid_date(announced) and before(day, announced):
            problem(f"source published {day}, before the announcement")
    if len(published) < len(event.source_published) and not event.information_note.strip():
        problem("a source without a publication date needs an information_note")
    months = [day[:7] for day in published]
    if all(valid_date(day) for day in published):  # else the earliest month is unknown
        if months and event.information_month != min(months):
            problem(
                f"information_month {event.information_month or 'blank'} is not the earliest "
                f"source month {min(months)}"
            )
        elif not months and event.information_month:
            problem("information_month is set, but no source has a publication date")
    # A rule may not bind before the models are told of it (ADR 0036). A scored event
    # needs a confirmed month: with none, its text would never reach the models.
    if event.scored and not event.information_month:
        problem("a scored event needs a confirmed information_month")
    if (
        ordered
        and event.scored
        and valid_date(event.information_month)
        and event.information_month > event.rule_month
    ):
        problem(
            f"information_month {event.information_month} is after rule_month "
            f"{event.rule_month}: the rule would bind before the text reaches the models"
        )

    # Anticipation: an anticipated label carries its dated pre-cutoff signal.
    if event.anticipation == ANTICIPATED:
        if not event.anticipation_signal.strip():
            problem("anticipated without a signal")
        if len(event.signal_dates) != len(event.signal_urls):
            problem("signal_dates needs one date per signal URL")
        if not event.signal_dates:
            problem("anticipated without a signal date")
        if not event.signal_urls:
            problem("anticipated without a signal source")
        for day in event.signal_dates:
            if not valid_date(day):
                problem(f"signal date {day!r} is not a date")
            elif before(CUTOFF, day):
                problem(f"signal date {day} is after the cutoff {CUTOFF}")
    elif event.anticipation == SURPRISE:
        if event.anticipation_partly:
            problem("a surprise cannot be partly anticipated")
        if event.anticipation_signal or event.signal_dates or event.signal_urls:
            problem("a surprise has no pre-cutoff signal")
    else:
        problem(f"unknown anticipation label {event.anticipation!r}")

    # Known to the model (holdout plan 3.4): the evidence and the excluded months.
    if event.known:
        if not event.known_source.strip():
            problem("known without its evidence")
        window = (event.excluded_from, event.excluded_to)
        if not all(len(m) == 7 and valid_date(m) for m in window):
            problem("known without excluded_from and excluded_to months")
        elif event.excluded_from != event.event_month:
            problem(f"excluded_from {event.excluded_from} is not the event month")
        elif event.excluded_to < event.excluded_from:
            problem("excluded_to is before excluded_from")
    elif event.known_source or event.excluded_from or event.excluded_to:
        problem("not known, but has known evidence or excluded months")


def validate(events: list[Event]) -> list[str]:
    """Every problem in the table; an empty list means it passes."""
    problems: list[str] = []
    ids = [e.id for e in events]
    for repeated in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"{repeated}: repeated id")
    for event in events:
        _check_event(event, problems)
    return problems


def load_events(path: Path = EVENTS_FILE) -> list[Event]:
    """The validated table; raises ``EventTableError`` listing every problem."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise EventTableError([f"unreadable event table {path}: {error}"]) from error
    events = parse(payload)
    problems = validate(events)
    if problems:
        raise EventTableError(problems)
    return events


def table_identity(path: Path = EVENTS_FILE) -> dict[str, str]:
    """Version and sha256 of the table file, for recording in builds and runs."""
    return {"table_version": TABLE_VERSION, "sha256": sha256_hex(path.read_bytes())}


# --- flat view ------------------------------------------------------------------

LIST_SEPARATOR = " ; "
# Every field of the table, in the table's order, plus the derived rule month.
CSV_COLUMNS = [*(f.name for f in fields(Event)), "rule_month"]


def flat_row(event: Event) -> dict[str, str]:
    """One CSV row with every field: lists joined with `` ; ``, links as
    ``USA>CHN 2709 -`` (a link note in brackets after it) and blanks as
    ``field: reason``."""
    row: dict[str, str] = {}
    for column in CSV_COLUMNS:
        value = getattr(event, column)
        if column == "links":
            row[column] = LIST_SEPARATOR.join(
                link.label() + (f" [{link.note}]" if link.note else "") for link in value
            )
        elif column == "blanks":
            row[column] = LIST_SEPARATOR.join(f"{k}: {v}" for k, v in value.items())
        elif isinstance(value, bool):
            row[column] = "true" if value else "false"
        elif isinstance(value, tuple):
            row[column] = LIST_SEPARATOR.join(value)
        else:
            row[column] = value
    return row


def to_csv(events: list[Event]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for event in events:
        writer.writerow(flat_row(event))
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--table", type=Path, default=EVENTS_FILE, help="event table JSON")
    parser.add_argument("--csv", type=Path, help="also write a flat CSV here")
    args = parser.parse_args(argv)
    try:
        events = load_events(args.table)
    except EventTableError as error:
        parser.exit(1, f"event table fails validation:\n{error}\n")
    scored = [e for e in events if e.scored]
    known = [e.id for e in events if e.known]
    labels = {
        label: sum(e.anticipation_label == label for e in events)
        for label in (ANTICIPATED, "partly anticipated", SURPRISE)
    }
    later = [e.id for e in events if e.rule_month != e.event_month]
    informed = [
        f"{e.id} {e.information_month or 'unconfirmed'}"
        for e in events
        if e.information_month != e.event_month
    ]
    identity = table_identity(args.table)
    print(f"{args.table}: {len(events)} events, valid ({identity['sha256'][:12]})")
    print(f"  scored {len(scored)}, context only {len(events) - len(scored)}")
    print(f"  known to the model: {', '.join(known)}")
    print(
        "  anticipation: "
        + ", ".join(f"{label} {count}" for label, count in labels.items())
        + " (partly is reported as anticipated)"
    )
    print(f"  rules bind in a later month than announced: {', '.join(later)}")
    print(f"  text reaches the models after the event month: {', '.join(informed)}")
    if args.csv:
        args.csv.write_text(to_csv(events), encoding="utf-8")
        print(f"wrote {args.csv}")


if __name__ == "__main__":
    main()
