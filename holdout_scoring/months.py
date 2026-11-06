"""Calendar months, the test window and its sub-periods (holdout plan 4.1, 7.1).

Months are ``"YYYY-MM"`` strings everywhere in this package.
"""

from __future__ import annotations

import re

_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


class MonthError(ValueError):
    """A month string is not ``YYYY-MM``."""


def parse_month(month: str) -> tuple[int, int]:
    match = _MONTH.match(month)
    if match is None:
        raise MonthError(f"not a YYYY-MM month: {month!r}")
    return int(match.group(1)), int(match.group(2))


def month_index(month: str) -> int:
    """Months since January of year 0, so differences are month counts."""
    year, mon = parse_month(month)
    return year * 12 + (mon - 1)


def from_index(index: int) -> str:
    year, mon0 = divmod(index, 12)
    return f"{year:04d}-{mon0 + 1:02d}"


def add_months(month: str, count: int) -> str:
    return from_index(month_index(month) + count)


def months_between(first: str, last: str) -> list[str]:
    """Every month from ``first`` to ``last`` inclusive; empty if ``last`` is earlier."""
    start, end = month_index(first), month_index(last)
    return [from_index(i) for i in range(start, end + 1)]


def calendar_month(month: str) -> int:
    return parse_month(month)[1]


TEST_START = "2025-01"
TEST_END = "2026-08"
TEST_MONTHS: tuple[str, ...] = tuple(months_between(TEST_START, TEST_END))

SUB_PERIODS: dict[str, tuple[str, ...]] = {
    "A": tuple(months_between("2025-01", "2025-12")),
    "B": tuple(months_between("2026-01", "2026-02")),
    "C": tuple(months_between("2026-03", "2026-08")),
}

assert len(TEST_MONTHS) == 20
assert sum(len(v) for v in SUB_PERIODS.values()) == 20
