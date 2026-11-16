"""USDA WASDE editions: Russia's wheat trade, as each edition printed it.

ADR 0043 Decision 4 (owner, November 15, 2026): a round uses the latest edition published
before the first day of the round's month. These are the editions that can precede rounds
from July 2021 to May 2022. Transcribed by hand from each edition's text file, table "World
Wheat Supply and Use", Russia row (page 18 for the prior marketing year, page 19 for the
current one, where the last month row is the edition's own). The files are not kept in git;
``docs/research/m6-sources-2026-11-15/wasde-russia-wheat.md`` records each URL and sha256.
"""

from __future__ import annotations

BASE = "https://esmis.nal.usda.gov/sites/default/release-files/3t945q76s/"

# edition release date -> (report number, path after BASE); dates are the ESMIS listing's
EDITIONS: dict[str, tuple[int, str]] = {
    "2021-06-10": (613, "kh04fk547/3197zh727/latest.txt"),
    "2021-07-12": (614, "b2774s581/hx11zc10z/latest.txt"),
    "2021-08-12": (615, "9019t127d/v405t727t/wasde0821.txt"),
    "2021-09-10": (616, "gf06h129z/c247fr540/wasde0921.txt"),
    "2021-10-12": (617, "cc08jf37b/6d570x89h/wasde1021.txt"),
    "2021-11-09": (618, "wp989j89k/t148gj30v/wasde1121.txt"),
    "2021-12-09": (619, "m039m632s/td96m352w/wasde1221.txt"),
    "2022-01-12": (620, "pv63h1937/s1785p515/wasde0122.txt"),
    "2022-02-09": (621, "w0893f10d/2514pn640/wasde0222.txt"),
    "2022-03-09": (622, "fj237573x/4b29c983s/wasde0322.txt"),
    "2022-04-08": (623, "jw828h37k/qn59r7817/wasde0422.txt"),
}

# (edition release date, marketing year) -> (exports, imports), million metric tons.
# Russia's wheat marketing year runs July to June. "2020/21" is the edition's estimate
# (Est.) for the year before; "2021/22" its projection (Proj.).
WASDE_RUSSIA_WHEAT: dict[tuple[str, str], tuple[float, float]] = {
    ("2021-06-10", "2020/21"): (38.50, 0.45),
    ("2021-06-10", "2021/22"): (40.00, 0.50),
    ("2021-07-12", "2020/21"): (38.50, 0.45),
    ("2021-07-12", "2021/22"): (40.00, 0.50),
    ("2021-08-12", "2020/21"): (38.50, 0.40),
    ("2021-08-12", "2021/22"): (35.00, 0.50),
    ("2021-09-10", "2020/21"): (38.50, 0.40),
    ("2021-09-10", "2021/22"): (35.00, 0.50),
    ("2021-10-12", "2020/21"): (38.50, 0.40),
    ("2021-10-12", "2021/22"): (35.00, 0.50),
    ("2021-11-09", "2020/21"): (38.50, 0.40),
    ("2021-11-09", "2021/22"): (36.00, 0.50),
    ("2021-12-09", "2020/21"): (38.50, 0.40),
    ("2021-12-09", "2021/22"): (36.00, 0.50),
    ("2022-01-12", "2020/21"): (39.10, 0.40),
    ("2022-01-12", "2021/22"): (35.00, 0.50),
    ("2022-02-09", "2020/21"): (39.10, 0.40),
    ("2022-02-09", "2021/22"): (35.00, 0.50),
    ("2022-03-09", "2020/21"): (39.10, 0.40),
    ("2022-03-09", "2021/22"): (32.00, 0.30),
    ("2022-04-08", "2020/21"): (39.10, 0.40),
    ("2022-04-08", "2021/22"): (33.00, 0.30),
}  # fmt: skip


def marketing_year(month: str) -> str:
    """Russia's wheat marketing year (July to June) holding ``month``, e.g. ``2021/22``."""
    year = int(month[:4]) - (1 if int(month[5:7]) < 7 else 0)
    return f"{year}/{(year + 1) % 100:02d}"


def edition_before(month: str) -> str | None:
    """The latest edition released before the first day of ``month`` (``YYYY-MM``)."""
    before = [d for d in EDITIONS if d < f"{month}-01"]
    return max(before) if before else None


def url(edition: str) -> str:
    return BASE + EDITIONS[edition][1]
