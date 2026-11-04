"""Download the phase-1 corpora into the raw data folder (outside git).

    uv run python -m corpus.download            # the ready-made dataset files
    uv run python -m corpus.download govinfo_cpd                 # hours; resumes
    uv run python -m corpus.download tehran_times mehr_news_en   # hours; resumes

Each source goes into its own folder. Files that already exist are not fetched again.
Archives are unpacked into an ``extracted`` folder beside them.
"""

from __future__ import annotations

import argparse
import shutil
import tarfile
import urllib.request
from pathlib import Path

from corpus import raw_dir
from corpus.sources import govinfo, newsroom

DATAVERSE = "https://dataverse.harvard.edu/api/access/datafile/"
USER_AGENT = "sovereign-agents-corpus/0.1 (academic research)"

FILES: dict[str, dict[str, str]] = {
    "unsc_debates_v6": {
        "Codebook.pdf": DATAVERSE + "10809808",
        "meta.tsv": DATAVERSE + "10809806",
        "speaker.tsv": DATAVERSE + "10809807",
        "speeches.tar": DATAVERSE + "10809805",
    },
    "cmfa_presscon_v6": {
        "readme.txt": DATAVERSE + "13349336",
        "changelog.txt": DATAVERSE + "13349338",
        "CODEBOOK_CMFA_PressCon_v6.pdf": DATAVERSE + "13349337",
        "CMFA_PressCon_v6.xlsx": DATAVERSE + "13349339",
    },
    "comai_russian_institutions_2024": {
        "0-about_this_release.pdf": (
            "https://repository.de.dariah.eu/1.0/dhcrud/21.11113/0000-0013-BE19-A/data"
        ),
        "kremlin.ru_en_2024.csv.gz": (
            "https://github.com/giocomai/tadadit/releases/download/kremlin.ru_en_2024/"
            "kremlin.ru_en_2024.csv.gz"
        ),
        "mid.ru_en_2024.csv.gz": (
            "https://github.com/giocomai/tadadit/releases/download/mid.ru_en_2024/"
            "mid.ru_en_2024.csv.gz"
        ),
    },
    "miller_center_speeches": {
        "miller_center_speeches.tgz": "https://data.millercenter.org/miller_center_speeches.tgz",
    },
}

ARCHIVES = {
    "unsc_debates_v6": "speeches.tar",
    "miller_center_speeches": "miller_center_speeches.tgz",
}


def fetch(url: str, target: Path) -> None:
    partial = target.with_name(target.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=300) as response, open(partial, "wb") as out:
        shutil.copyfileobj(response, out)
    partial.rename(target)


def extract(archive: Path) -> None:
    target = archive.parent / "extracted"
    if target.exists():
        return
    staging = archive.parent / "extracted.part"
    staging.mkdir(exist_ok=True)
    with tarfile.open(archive) as tar:
        tar.extractall(staging, filter="data")
    staging.rename(target)


def download_files(name: str, root: Path) -> None:
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    for filename, url in FILES[name].items():
        target = folder / filename
        if target.exists():
            print(f"  have {name}/{filename}")
            continue
        print(f"  get  {name}/{filename}")
        fetch(url, target)
    if name in ARCHIVES:
        extract(folder / ARCHIVES[name])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("sources", nargs="*", help="source folders to fetch (default: all automatic)")
    parser.add_argument("--raw", type=Path, default=raw_dir(), help="raw data folder")
    parser.add_argument("--limit", type=int, default=None, help="crawled sources: stop after N documents")
    parser.add_argument("--per-month", type=int, default=30,
                        help="news sites: articles per section per month (default 30)")
    args = parser.parse_args(argv)
    wanted = args.sources or list(FILES)
    for name in wanted:
        print(name)
        if name in FILES:
            download_files(name, args.raw)
        elif name == govinfo.SOURCE.name:
            count = govinfo.download(args.raw / govinfo.SOURCE.raw_subdir, limit=args.limit)
            print(f"  fetched {count} new documents")
        elif name in newsroom.SITES:
            site = newsroom.SITES[name]
            count = newsroom.collect(site, args.raw / site.key, per_month=args.per_month, limit=args.limit)
            print(f"  fetched {count} new articles")
        elif name == "ungdc_v14":
            print("  needs the Dataverse guestbook form; see corpus/README.md")
        else:
            raise SystemExit(f"unknown source {name!r}")


if __name__ == "__main__":
    main()
