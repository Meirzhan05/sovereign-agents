"""Compilation of Presidential Documents from govinfo (US GPO; public domain).

No key is needed. Packages are listed from govinfo's public DCPD sitemaps (named in
its robots.txt); each package's MODS metadata gives the issue date and title, and its
text comes from the public content link. Each downloaded document is stored as
``documents/<id>.htm`` beside ``documents/<id>.json`` metadata.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ElementTree
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

from corpus.schema import CUTOFF, ORIGINAL_ENGLISH, PUBLIC_DOMAIN, Document
from corpus.sources import Rejected, Source, guarded
from corpus.speakers import split_dcpd
from corpus.text import html_to_text, parse_date, within_cutoff

SITEMAP_INDEX = "https://www.govinfo.gov/sitemap/DCPD_sitemap_index.xml"
METADATA = "https://www.govinfo.gov/metadata/pkg"
CONTENT = "https://www.govinfo.gov/content/pkg"
USER_AGENT = "sovereign-agents-corpus/0.1 (academic research; polite rate-limited client)"
UNAVAILABLE = "unavailable.json"
AFTER_CUTOFF = "after_cutoff.json"
FAILED = "failed.json"
_SITEMAP = re.compile(r"<loc>\s*(https://www\.govinfo\.gov/sitemap/DCPD_(\d{4})_sitemap\.xml)\s*</loc>")
# Numbered documents only; the yearly CHECKLIST, NOMINATIONS and DIGEST lists are skipped.
_PACKAGE = re.compile(r"/app/details/(DCPD-\d{9})\s*<")


def read(raw: Path) -> Iterator[Document | Rejected]:
    folder = raw / "documents"
    for page in sorted(folder.glob("*.htm")):
        # Metadata is written last, so a page without it is an interrupted download.
        if not page.with_suffix(".json").exists():
            yield Rejected(page.stem, "missing_metadata")
    for meta_path in sorted(folder.glob("*.json")):
        doc_id = meta_path.stem
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            yield Rejected(doc_id, "invalid_record_json")
            continue
        page = meta_path.with_suffix(".htm")
        if not page.exists():
            yield Rejected(doc_id, "missing_text_file")
            continue
        day = parse_date(meta.get("dateIssued"))
        if day is None:
            yield Rejected(doc_id, "no_date")
            continue
        # Foreign leaders ("President Xi.") and reporters ("Q.") are set aside.
        own, others = split_dcpd(html_to_text(page.read_text(encoding="utf-8", errors="replace")))
        yield guarded(
            doc_id,
            country="united_states",
            source=SOURCE.name,
            url=meta.get("url", ""),
            date=day,
            document_type=meta.get("documentType") or "presidential_document",
            translation_status=ORIGINAL_ENGLISH,
            license=SOURCE.license,
            license_class=SOURCE.license_class,
            text=own,
            other_speakers=others,
            title=meta.get("title", ""),
        )


# --- download -------------------------------------------------------------------------


class NotAvailable(Exception):
    """The server answered that the item does not exist (a permanent 4xx)."""


def _get(url: str, retries: int = 4) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                return bytes(r.read())
        except urllib.error.HTTPError as error:
            if error.code in (400, 404, 410):
                raise NotAvailable(f"{error.code} for {url.split('?')[0]}") from None
            failure = f"HTTP {error.code}"
        except Exception as error:  # noqa: BLE001 - network errors vary; retry then re-raise
            failure = type(error).__name__
        if attempt == retries - 1:
            raise RuntimeError(f"GET failed for {url.split('?')[0]}: {failure}") from None
        time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def list_packages(delay: float = 1.0, last_year: int = CUTOFF.year + 1) -> list[str]:
    """DCPD package ids from the yearly sitemaps up to ``last_year``, in ascending order.

    The year after the cutoff is included because a document issued in late December can
    be published in the next year's numbering; ``download`` checks each issue date.
    """
    index = _get(SITEMAP_INDEX).decode("utf-8", errors="replace")
    years = sorted({(int(year), url) for url, year in _SITEMAP.findall(index) if int(year) <= last_year})
    packages: list[str] = []
    for _, url in years:
        time.sleep(delay)
        sitemap = _get(url).decode("utf-8", errors="replace")
        packages.extend(sorted(set(_PACKAGE.findall(sitemap))))
    return packages


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(element: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    return [c for c in element if _local(c.tag) == name]


def parse_mods(xml: str) -> dict[str, str]:
    """Issue date and title of the package itself from its MODS record.

    Only the record's own ``originInfo/dateIssued`` and ``titleInfo/title`` count, not
    those of a related (host) item; namespaces and attributes are allowed. A main title
    (``titleInfo`` without ``type``) is preferred to an alternative one.
    """
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        return {"dateIssued": "", "title": ""}
    mods = root if _local(root.tag) == "mods" else next(
        (e for e in root.iter() if _local(e.tag) == "mods"), root
    )
    issued = [
        (d.text or "").strip()
        for info in _child(mods, "originInfo")
        for d in _child(info, "dateIssued")
        if (d.text or "").strip()
    ]
    infos = sorted(_child(mods, "titleInfo"), key=lambda info: "type" in info.attrib)
    titles = [
        " ".join("".join(t.itertext()).split())
        for info in infos
        for t in _child(info, "title")
        if "".join(t.itertext()).strip()
    ]
    return {
        "dateIssued": issued[0] if issued else "",
        "title": html_to_text(titles[0]) if titles else "",
    }


def _write_atomic(path: Path, data: bytes) -> None:
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(data)
    partial.replace(path)


def _load(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def download(raw: Path, delay: float = 1.0, limit: int | None = None,
             include_holdout: bool = False) -> int:
    """Download Daily Compilation (DCPD) documents; returns the number of new files.

    For each package: MODS metadata first (issue date, title), then the page, then the
    ``.json`` metadata, each written atomically. A document counts as downloaded only once
    its metadata exists, so an interrupted run resumes cleanly. Packages whose page or
    metadata does not exist (404) are recorded in ``unavailable.json``, packages that still
    fail after the retries in ``failed.json`` (tried again on the next run), and packages
    issued after the cutoff in ``after_cutoff.json`` (unless ``include_holdout``), so later runs
    skip them. ``failed.json`` is merged, not reset: packages this run reached get its own
    result, and earlier entries for packages it did not reach (past a ``limit`` or the
    stop below) are kept. In the year after the cutoff (package ids ``DCPD-<year>NNNNN``), the run stops
    at the first package issued more than a month after the cutoff, since numbering there
    follows publication order; a late date in an earlier year's numbering is only skipped.

    The weekly compilations before 2009 (WCPD) are split into granules and are left for a
    later phase.
    """
    out = raw / "documents"
    out.mkdir(parents=True, exist_ok=True)
    packages = list_packages(delay)
    _write_atomic(raw / "package_list.json", json.dumps(packages, indent=0).encode())
    unavailable_path, after_path = raw / UNAVAILABLE, raw / AFTER_CUTOFF
    unavailable, after_cutoff = _load(unavailable_path), _load(after_path)
    stop_after = CUTOFF + timedelta(days=31)
    previous = _load(raw / FAILED)
    failed: dict[str, str] = {}  # still failing after retries; tried again on the next run
    reached: set[str] = set()

    def save_failed() -> None:
        kept = {key: error for key, error in previous.items() if key not in reached}
        _write_atomic(raw / FAILED, json.dumps({**kept, **failed}, indent=1).encode())

    def past_the_end(package_id: str, issued: date) -> bool:
        return package_year(package_id) > CUTOFF.year and issued > stop_after

    fetched = 0
    for package_id in packages:
        reached.add(package_id)
        if package_id in unavailable:
            continue
        if package_id in after_cutoff and not include_holdout:
            if past_the_end(package_id, date.fromisoformat(after_cutoff[package_id])):
                break
            continue
        page_path = out / f"{package_id}.htm"
        meta_path = page_path.with_suffix(".json")
        if meta_path.exists():
            continue
        try:
            mods = parse_mods(_get(f"{METADATA}/{package_id}/mods.xml").decode("utf-8", "replace"))
            issued = parse_date(mods["dateIssued"])
            if issued is not None and not include_holdout and not within_cutoff(issued):
                after_cutoff[package_id] = issued.isoformat()
                _write_atomic(after_path, json.dumps(after_cutoff, indent=1).encode())
                if past_the_end(package_id, issued):
                    break
                time.sleep(delay)
                continue
            time.sleep(delay)
            _write_atomic(page_path, _get(f"{CONTENT}/{package_id}/html/{package_id}.htm"))
        except NotAvailable as error:
            unavailable[package_id] = str(error)
            _write_atomic(unavailable_path, json.dumps(unavailable, indent=1).encode())
            time.sleep(delay)
            continue
        except RuntimeError as error:
            failed[package_id] = str(error)
            save_failed()
            time.sleep(delay)
            continue
        meta = {
            "packageId": package_id,
            **mods,
            "documentType": "presidential_document",
            "url": f"https://www.govinfo.gov/app/details/{package_id}",
        }
        _write_atomic(meta_path, json.dumps(meta, indent=1).encode())
        fetched += 1
        if limit is not None and fetched >= limit:
            break
        time.sleep(delay)
    save_failed()
    return fetched


def package_year(package_id: str) -> int:
    """Numbering year of a package id such as ``DCPD-202400950`` (2024)."""
    return int(package_id[5:9])


SOURCE = Source(
    name="govinfo_cpd",
    title="Compilation of Presidential Documents (govinfo, US Government Publishing Office)",
    countries=("united_states",),
    landing_url="https://www.govinfo.gov/app/collection/cpd",
    version="Daily Compilation (DCPD) 2009-2024 as downloaded",
    license="Public domain (US government work)",
    license_class=PUBLIC_DOMAIN,
    license_url="https://www.govinfo.gov/about/policies",
    citation="U.S. Government Publishing Office. Compilation of Presidential Documents. govinfo.gov.",
    raw_subdir="govinfo_cpd",
    read=read,
    notes=(
        "Listed from govinfo's public DCPD sitemaps; no API key. Two requests per document "
        "(MODS metadata and HTML page) at one per second, so the full download takes hours "
        "and resumes where it stopped.",
        "Only numbered Daily Compilation documents (2009 onward) are downloaded in phase 1; "
        "the yearly checklists, nomination lists and digests are skipped, and the 1993-2009 "
        "Weekly Compilation needs per-granule requests.",
        "Foreign leaders' turns and reporters' questions are kept in other_speakers.",
    ),
)
