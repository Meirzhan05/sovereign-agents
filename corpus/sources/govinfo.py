"""Compilation of Presidential Documents from govinfo (US GPO; public domain).

Listing packages needs a free api.data.gov key, read from the ``GOVINFO_API_KEY``
environment variable and sent only in the ``X-Api-Key`` header. Document text comes
from govinfo's public content links. Each downloaded document is stored as
``documents/<id>.htm`` beside ``documents/<id>.json`` metadata.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from corpus.schema import ORIGINAL_ENGLISH, PUBLIC_DOMAIN, Document
from corpus.sources import Rejected, Source, guarded
from corpus.speakers import split_dcpd
from corpus.text import html_to_text, parse_date, within_cutoff

API = "https://api.govinfo.gov"
CONTENT = "https://www.govinfo.gov/content/pkg"
KEY_ENV = "GOVINFO_API_KEY"
USER_AGENT = "sovereign-agents-corpus/0.1 (academic research; polite rate-limited client)"
UNAVAILABLE = "unavailable.json"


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


def _get(url: str, key: str | None = None, retries: int = 4) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if key:
        headers["X-Api-Key"] = key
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
            # "from None": the chained error could carry the request and its headers.
            raise RuntimeError(f"GET failed for {url.split('?')[0]}: {failure}") from None
        time.sleep(5 * (attempt + 1))
    raise AssertionError("unreachable")


def strip_api_key(value: Any) -> Any:
    """Remove any api_key query parameter from URLs in an API response before saving it."""
    if isinstance(value, dict):
        return {k: strip_api_key(v) for k, v in value.items()}
    if isinstance(value, list):
        return [strip_api_key(v) for v in value]
    if isinstance(value, str) and "api_key" in value.lower() and "://" in value:
        parts = urllib.parse.urlsplit(value)
        query = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
            if k.lower() != "api_key"
        ]
        return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))
    return value


def _api_pages(path: str, key: str, params: dict[str, str]) -> Iterator[dict[str, Any]]:
    query = {"offsetMark": "*", "pageSize": "1000", **params}
    url: str | None = f"{API}{path}?{urllib.parse.urlencode(query)}"
    while url:
        page = json.loads(_get(url, key))
        yield page
        url = page.get("nextPage")
        time.sleep(1.0)


def list_packages(key: str, start: str, end: str) -> list[dict[str, Any]]:
    """Packages in the CPD collection modified between ``start`` and ``end`` (ISO datetimes)."""
    packages: list[dict[str, Any]] = []
    for page in _api_pages(f"/collections/CPD/{start}/{end}", key, {}):
        packages.extend(page.get("packages", []))
    return packages


def _write_atomic(path: Path, data: bytes) -> None:
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(data)
    partial.replace(path)


def download(raw: Path, delay: float = 1.0, limit: int | None = None,
             include_holdout: bool = False) -> int:
    """Download Daily Compilation (DCPD) documents; returns the number of new files.

    Packages are listed by last-modified time from 1993 to now, then those issued after
    the training cutoff are skipped unless ``include_holdout`` is set.

    Each page and then its metadata are written atomically; a document counts as
    downloaded only once its metadata exists, so an interrupted run resumes cleanly.
    Packages whose page does not exist (404) are recorded in ``unavailable.json`` and
    skipped on later runs instead of stopping the download.

    The weekly compilations before 2009 (WCPD) are split into granules; they are listed
    but left for a later phase, because each issue needs one request per granule.
    """
    key = os.environ.get(KEY_ENV)
    if not key:
        raise SystemExit(
            f"{KEY_ENV} is not set. Get a free key at https://api.data.gov/signup/ and export it "
            "in your shell or put it in the project's untracked .env file."
        )
    out = raw / "documents"
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    packages = list_packages(key, "1993-01-01T00:00:00Z", now)
    listing = json.dumps(strip_api_key(packages), indent=1)
    _write_atomic(raw / "package_list.json", listing.encode())
    unavailable_path = raw / UNAVAILABLE
    unavailable: dict[str, str] = (
        json.loads(unavailable_path.read_text(encoding="utf-8")) if unavailable_path.exists() else {}
    )
    fetched = 0
    for package in packages:
        package_id = package["packageId"]
        if not package_id.startswith("DCPD-") or package_id in unavailable:
            continue
        issued = parse_date(package.get("dateIssued"))
        if issued is None or (not include_holdout and not within_cutoff(issued)):
            continue
        page_path = out / f"{package_id}.htm"
        meta_path = page_path.with_suffix(".json")
        if meta_path.exists():
            continue
        url = f"{CONTENT}/{package_id}/html/{package_id}.htm"
        try:
            _write_atomic(page_path, _get(url))
        except NotAvailable as error:
            unavailable[package_id] = str(error)
            _write_atomic(unavailable_path, json.dumps(unavailable, indent=1).encode())
            continue
        meta = {
            "packageId": package_id,
            "title": package.get("title", ""),
            "dateIssued": package.get("dateIssued", ""),
            "lastModified": package.get("lastModified", ""),
            "documentType": "presidential_document",
            "url": f"https://www.govinfo.gov/app/details/{package_id}",
        }
        _write_atomic(meta_path, json.dumps(meta, indent=1).encode())
        fetched += 1
        if limit is not None and fetched >= limit:
            break
        time.sleep(delay)
    return fetched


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
    owner_steps=(
        "Get a free key at https://api.data.gov/signup/, add GOVINFO_API_KEY=<key> to the "
        "untracked .env file (or export it in your shell), then run "
        "`uv run --env-file .env python -m corpus.download govinfo_cpd`. Expect several hours "
        "at one request per second; the download resumes where it stopped."
    ),
    notes=(
        "Only Daily Compilation documents (2009 onward) are downloaded in phase 1; the "
        "1993-2009 Weekly Compilation needs per-granule requests.",
        "Foreign leaders' turns and reporters' questions are kept in other_speakers.",
    ),
)
