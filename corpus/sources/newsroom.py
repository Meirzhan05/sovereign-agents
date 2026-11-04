"""Iranian English news sites on the shared "Newsroom" CMS: Tehran Times and Mehr News.

Both publish dated archives that can be filtered by section, and robots.txt allows them
(only ``/search`` is disallowed). Collection is a stratified sample: for each month from
``start`` to the cutoff and each wanted section (Politics, Economy), the archive is listed
on a few days of the month and up to ``per_month`` articles are taken, spread evenly over
the month. Raw layout per site::

    robots.txt                       copy taken when collection started
    collection.json                  user agent, settings, terms seen, start time
    listing/<section>-<yyyy-mm>.json archive items found for that month (resume point)
    articles/<id>.html               raw article page
    articles/<id>.json               url, section asked for, download time, SHA-256
    failed.json                      pages and listings still failing after retries
    unavailable.json                 pages the site answered 404/410 for (not asked again)

The ``.json`` is written after the page, so a page without it is an interrupted download.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from corpus.schema import CUTOFF, ORIGINAL_ENGLISH, TERMS_UNCLEAR, UNKNOWN_ORIGIN, Document
from corpus.sources import Rejected, Source, guarded
from corpus.text import clean_text, html_to_text

USER_AGENT = (
    "sovereign-agents-corpus/0.1 (academic research; polite rate-limited client; "
    "https://github.com/Meirzhan05/sovereign-agents)"
)
# Iran has kept UTC+3:30 all year since 2022 and in every December before that, so the
# cutoff day is judged correctly; earlier summer dates can be an hour early at midnight.
TEHRAN = timezone(timedelta(hours=3, minutes=30))
SAMPLE_DAYS = (8, 16, 24, 31)  # 31 means the month's last day
FAILED = "failed.json"
UNAVAILABLE = "unavailable.json"


@dataclass(frozen=True)
class Site:
    key: str
    base: str
    sections: dict[str, int]  # section name -> archive topic id

    def archive_url(self, day: date, topic: int) -> str:
        return (
            f"{self.base}/page/archive.xhtml?mn={day.month}&wide=0&dy={day.day}&ms=0&pi=1"
            f"&yr={day.year}&tp={topic}"
        )


TEHRAN_TIMES_SITE = Site("tehran_times", "https://www.tehrantimes.com", {"Politics": 698, "Economy": 697})
MEHR_SITE = Site("mehr_news_en", "https://en.mehrnews.com", {"Politics": 560, "Economy": 557})


# --- parsing ----------------------------------------------------------------------------

_LISTED = re.compile(
    r'href="(/news/(\d+)/[^"]*)".*?(\d{4}-\d{2}-\d{2} \d{2}:\d{2})', re.S
)
_META = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR = re.compile(r'(\w[\w:.-]*)="([^"]*)"')
_SUMMARY = re.compile(r'<p class="summary[^"]*"[^>]*>(.*?)</p>', re.S)
_DIV = re.compile(r"<(/?)div\b", re.I)
# Desk sign-off lines that close an article, as seen on both sites: codes joined by a
# slash ("MA/MA", "PT/SH/HRGH", "ZZ/ IRN83338285", "HJ/FNA 13980403000279", "MNA/SPUTNIK",
# "SHANA/MNA", "KI/"), or one of the bare desk codes found closing the downloaded articles
# (agency and wire codes such as "MNA" and "END", editors' initials such as "KI"). Any
# other bare line, such as "US", "UN." or "IRGC", is text and stays.
_DESK_CODES = (
    "MNA END IRN HRGH MA KI MS LR NA MP MG MAS PT MR MAH SH FA HJ MHA MH HA YNG TM SP HR "
    "PR ZG RHM"
).split()
_SIGN_OFF = re.compile(
    r"^(?:[A-Z]{2,5}(?:\s*/+\s*(?:[A-Z]{1,8}\s*\d*|\d+)?)+\.?|(?:"
    + "|".join(_DESK_CODES)
    + r")\.?)$"
)


def parse_listing(markup: str) -> list[dict[str, str]]:
    """Archive items as {id, path, listed} (listed is Tehran local time, as shown)."""
    items: dict[str, dict[str, str]] = {}
    for chunk in re.split(r"<li\b", markup)[1:]:
        head = chunk[: chunk.find(">")]
        if "news" not in head:
            continue
        match = _LISTED.search(chunk.split("</li>")[0])
        if match and match.group(2) not in items:
            path, item_id, listed = match.groups()
            items[item_id] = {"id": item_id, "path": path, "listed": listed}
    return list(items.values())


def meta_tags(markup: str) -> dict[str, str]:
    """``property``/``name`` -> ``content`` for every meta tag (first value wins)."""
    tags: dict[str, str] = {}
    for tag in _META.findall(markup):
        attrs = dict(_ATTR.findall(tag))
        content = attrs.get("content")
        if content is None:
            continue
        for key in (attrs.get("property"), attrs.get("name"), attrs.get("itemprop")):
            if key:
                tags.setdefault(key, content)
    return tags


def _div_contents(markup: str, class_name: str) -> str:
    """Inner HTML of the first ``<div class="class_name">``, following nested divs."""
    opening = re.search(rf'<div\b[^>]*\bclass="{class_name}"[^>]*>', markup)
    if opening is None:
        return ""
    depth = 1
    for tag in _DIV.finditer(markup, opening.end()):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return markup[opening.end():tag.start()]
    return markup[opening.end():]


def article_text(markup: str) -> str:
    """Lead summary plus body, without desk sign-offs."""
    body = _div_contents(markup, "item-text")
    summary = _SUMMARY.search(markup)
    parts = [body]
    if summary and summary.group(0) not in body:
        parts.insert(0, summary.group(0))
    # Line breaks inside the markup are plain whitespace; tags mark the paragraphs.
    paragraphs = html_to_text(" ".join(parts).replace("\n", " ")).split("\n")
    while paragraphs and (not paragraphs[-1].strip() or _SIGN_OFF.match(paragraphs[-1].strip())):
        paragraphs.pop()
    return clean_text("\n".join(paragraphs))


def published_day(value: str) -> date | None:
    """Tehran calendar day of an ISO timestamp such as ``2019-06-15T18:39:05Z``."""
    try:
        moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(TEHRAN).date()


def make_reader(
    source_name: str, wanted: tuple[str, ...]
) -> Callable[[Path], Iterator[Document | Rejected]]:
    def read(raw: Path) -> Iterator[Document | Rejected]:
        source = _SOURCES[source_name]
        folder = raw / "articles"
        for page in sorted(folder.glob("*.html")):
            if not page.with_suffix(".json").exists():
                yield Rejected(page.stem, "missing_metadata")
        for meta_path in sorted(folder.glob("*.json")):
            item_id = meta_path.stem
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except ValueError:
                yield Rejected(item_id, "invalid_record_json")
                continue
            page = meta_path.with_suffix(".html")
            if not page.exists():
                yield Rejected(item_id, "missing_text_file")
                continue
            markup = page.read_text(encoding="utf-8", errors="replace")
            tags = meta_tags(markup)
            day = published_day(tags.get("article:published_time", ""))
            if day is None:
                yield Rejected(item_id, "no_date")
                continue
            section = tags.get("article:section", "").strip()
            if section not in wanted:
                yield Rejected(item_id, "off_topic_section")
                continue
            status, note = _TRANSLATION[source_name]
            yield guarded(
                item_id,
                country="iran",
                source=source.name,
                url=meta.get("url", ""),
                date=day,
                document_type=f"news_article_{section.lower()}",
                translation_status=status,
                translation_note=note,
                license=source.license,
                license_class=source.license_class,
                text=article_text(markup),
                title=html_to_text(tags.get("og:title", "")),
            )

    return read


# --- collection -------------------------------------------------------------------------


class NotAvailable(Exception):
    """The server answered that the page does not exist."""


def ascii_url(url: str) -> str:
    """Percent-encode non-ASCII characters in the path (such as "Erdoğan"); escapes that are
    already there and the path's ASCII punctuation are left as they are."""
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(
        parts._replace(path=urllib.parse.quote(parts.path, safe="/%:@!$&'()*+,;="))
    )


def _get(url: str, retries: int = 4) -> bytes:
    request = urllib.request.Request(ascii_url(url), headers={"User-Agent": USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return bytes(response.read())
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                raise NotAvailable(f"{error.code} for {url}") from None
            failure = f"HTTP {error.code}"
        except Exception as error:  # noqa: BLE001 - network errors vary; retry then re-raise
            failure = type(error).__name__
        if attempt == retries - 1:
            raise RuntimeError(f"GET failed for {url}: {failure}") from None
        time.sleep(10 * (attempt + 1))
    raise AssertionError("unreachable")


def _write_atomic(path: Path, data: bytes) -> None:
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(data)
    partial.replace(path)


def months(start: date, end: date) -> Iterator[tuple[int, int]]:
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def spread(items: list[dict[str, str]], count: int) -> list[dict[str, str]]:
    """Up to ``count`` items evenly spaced through the time-ordered list (deterministic)."""
    ordered = sorted(items, key=lambda item: (item["listed"], item["id"]))
    if len(ordered) <= count:
        return ordered
    step = len(ordered) / count
    return [ordered[int(i * step)] for i in range(count)]


def month_listing(
    site: Site, section: str, year: int, month: int, folder: Path, delay: float
) -> list[dict[str, str]]:
    """Archive items listed for one section and month, fetched once and saved.

    An empty listing is saved too, as a record, but asked again on the next run.
    """
    path = folder / "listing" / f"{section.lower()}-{year:04d}-{month:02d}.json"
    if path.exists():
        saved = list(json.loads(path.read_text(encoding="utf-8"))["items"])
        if saved:
            return saved
    last = calendar.monthrange(year, month)[1]
    prefix = f"{year:04d}-{month:02d}-"
    found: dict[str, dict[str, str]] = {}
    for sample in SAMPLE_DAYS:
        day = date(year, month, min(sample, last))
        time.sleep(delay)
        markup = _get(site.archive_url(day, site.sections[section])).decode("utf-8", "replace")
        for item in parse_listing(markup):
            # Sidebars list today's items; keep only this month's archive entries.
            if item["listed"].startswith(prefix) and item["listed"][:10] <= day.isoformat():
                found.setdefault(item["id"], item)
    items = sorted(found.values(), key=lambda item: (item["listed"], item["id"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"section": section, "month": f"{year:04d}-{month:02d}", "items": items,
              "listed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _write_atomic(path, json.dumps(record, indent=1).encode())
    return items


def collect(
    site: Site, raw: Path, start: date = date(2015, 1, 1), end: date = CUTOFF,
    per_month: int = 30, delay: float = 1.5, limit: int | None = None,
) -> int:
    """Download a stratified monthly sample of articles; returns the number of new pages."""
    raw.mkdir(parents=True, exist_ok=True)
    articles = raw / "articles"
    articles.mkdir(exist_ok=True)
    if not (raw / "robots.txt").exists():
        _write_atomic(raw / "robots.txt", _get(f"{site.base}/robots.txt"))
    settings = {
        "site": site.base, "user_agent": USER_AGENT, "sections": site.sections,
        "start": start.isoformat(), "end": end.isoformat(), "per_month": per_month,
        "sample_days": SAMPLE_DAYS, "delay_seconds": delay,
        "terms_seen": _SOURCES[site.key].license,
    }
    log_path = raw / "collection.json"
    log: dict[str, Any] = json.loads(log_path.read_text()) if log_path.exists() else {"runs": []}
    log["runs"].append({**settings, "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    _write_atomic(log_path, json.dumps(log, indent=1).encode())
    # Pages or listings that still fail after the retries (for example the site's own
    # "503 Backend fetch failed") are recorded and skipped; the next run tries them again.
    # failed.json is merged, not reset: entries for listings and pages this run tried are
    # replaced by its own results, and entries outside the run (other months, or past a
    # --limit stop) are kept unless that page has since been downloaded.
    # Pages the site says do not exist are recorded in unavailable.json and not asked again.
    failed_path, unavailable_path = raw / FAILED, raw / UNAVAILABLE
    previous: dict[str, str] = (
        json.loads(failed_path.read_text(encoding="utf-8")) if failed_path.exists() else {}
    )
    failed: dict[str, str] = {}
    tried: set[str] = set()
    unavailable: dict[str, str] = (
        json.loads(unavailable_path.read_text(encoding="utf-8")) if unavailable_path.exists() else {}
    )

    def save_failed() -> None:
        kept = {
            key: error for key, error in previous.items()
            if key not in tried and not (articles / f"{key}.json").exists()
        }
        _write_atomic(failed_path, json.dumps({**kept, **failed}, indent=1).encode())

    fetched = 0
    for year, month in months(start, end):
        for section in site.sections:
            listing_key = f"listing {section} {year:04d}-{month:02d}"
            tried.add(listing_key)
            try:
                listed = month_listing(site, section, year, month, raw, delay)
            except RuntimeError as error:
                failed[listing_key] = str(error)
                save_failed()
                continue
            for item in spread(listed, per_month):
                tried.add(item["id"])
                meta_path = articles / f"{item['id']}.json"
                if meta_path.exists() or item["id"] in unavailable:
                    continue
                url = site.base + item["path"]
                time.sleep(delay)
                try:
                    page = _get(url)
                except NotAvailable as error:
                    unavailable[item["id"]] = str(error)
                    _write_atomic(unavailable_path, json.dumps(unavailable, indent=1).encode())
                    continue
                except RuntimeError as error:
                    failed[item["id"]] = str(error)
                    save_failed()
                    continue
                _write_atomic(articles / f"{item['id']}.html", page)
                meta = {
                    "id": item["id"], "url": url, "section_requested": section,
                    "listed": item["listed"],
                    "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "sha256": hashlib.sha256(page).hexdigest(),
                }
                _write_atomic(meta_path, json.dumps(meta, indent=1).encode())
                fetched += 1
                if limit is not None and fetched >= limit:
                    save_failed()
                    return fetched
        print(f"  {site.key} {year:04d}-{month:02d}: {fetched} new so far", flush=True)
    save_failed()
    return fetched


TRANSLATION_NOTE = (
    "Written in English by an Iranian state-affiliated outlet; quotations of Iranian "
    "officials are the outlet's own English renderings of Persian remarks"
)
MEHR_TRANSLATION_NOTE = (
    "Mehr's English service publishes both English reports and its own renderings of "
    "Persian Mehr reports without marking which is which; quotations of Iranian officials "
    "are the agency's own English renderings of Persian remarks"
)
_TRANSLATION = {
    "tehran_times": (ORIGINAL_ENGLISH, TRANSLATION_NOTE),
    "mehr_news_en": (UNKNOWN_ORIGIN, MEHR_TRANSLATION_NOTE),
}
SECTIONS = ("Politics", "Economy")

TEHRAN_TIMES = Source(
    name="tehran_times",
    title="Tehran Times (English daily), Politics and Economy sections, monthly sample",
    countries=("iran",),
    landing_url="https://www.tehrantimes.com/",
    version="Stratified monthly sample 2015-2024, as downloaded",
    license=(
        "No license stated for Tehran Times' own articles; the site footer reads 'All Content "
        "by Mehr News Agency is licensed under a Creative Commons Attribution 4.0 International "
        "License.' robots.txt allows the archive (only /search is disallowed). Used for "
        "research training under the site's terms; not for redistribution."
    ),
    license_class=TERMS_UNCLEAR,
    license_url="https://www.tehrantimes.com/news/300000/about-us",
    citation="Tehran Times. https://www.tehrantimes.com/ (articles as cited by URL and date).",
    raw_subdir=TEHRAN_TIMES_SITE.key,
    read=make_reader("tehran_times", SECTIONS),
    notes=(
        "State-affiliated English daily (Islamic Ideology Dissemination Organization). News "
        "reports and commentary, not official statements; quotations of officials are the "
        "paper's own English.",
        "Sampled: up to N articles per month per section, spread over the month, from archive "
        "listings on days 8, 16, 24 and the month's last day; see collection.json.",
        "Section is checked again from each page's article:section tag.",
    ),
)

MEHR = Source(
    name="mehr_news_en",
    title="Mehr News Agency English service, Politics and Economy sections, monthly sample",
    countries=("iran",),
    landing_url="https://en.mehrnews.com/",
    version="Stratified monthly sample 2015-2024, as downloaded",
    license=(
        "Contradictory: the page's copyright meta tag says 'All Content by Mehr News Agency is "
        "licensed under a Creative Commons Attribution 4.0 International License', while the "
        "visible footer says 'All rights reserved'. robots.txt allows the archive (only "
        "/search is disallowed). Used for research training; attribute Mehr News Agency."
    ),
    license_class=TERMS_UNCLEAR,
    license_url="https://creativecommons.org/licenses/by/4.0/",
    citation="Mehr News Agency (English). https://en.mehrnews.com/ (articles as cited by URL and date).",
    raw_subdir=MEHR_SITE.key,
    read=make_reader("mehr_news_en", SECTIONS),
    notes=(
        "Semi-official news agency (Islamic Ideology Dissemination Organization); its English "
        "service largely renders Persian reports into English.",
        "Sampled like Tehran Times; see collection.json.",
    ),
)

_SOURCES = {TEHRAN_TIMES.name: TEHRAN_TIMES, MEHR.name: MEHR}
SITES = {TEHRAN_TIMES_SITE.key: TEHRAN_TIMES_SITE, MEHR_SITE.key: MEHR_SITE}
