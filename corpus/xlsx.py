"""Minimal streaming reader for the first sheet of an .xlsx file (standard library only)."""

from __future__ import annotations

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree as ET

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_COLUMN = re.compile(r"[A-Z]+")


def _column_index(ref: str) -> int:
    letters = _COLUMN.match(ref)
    if letters is None:
        raise ValueError(f"bad cell reference {ref!r}")
    index = 0
    for char in letters.group():
        index = index * 26 + (ord(char) - 64)
    return index - 1


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    strings: list[str] = []
    with archive.open("xl/sharedStrings.xml") as handle:
        for _, element in ET.iterparse(handle):
            if element.tag == _NS + "si":
                strings.append("".join(t.text or "" for t in element.iter(_NS + "t")))
                element.clear()
    return strings


def iter_rows(path: Path, sheet: str = "xl/worksheets/sheet1.xml") -> Iterator[dict[str, str]]:
    """Yield each data row as a dict keyed by the header row's values."""
    with zipfile.ZipFile(path) as archive:
        strings = _shared_strings(archive)
        header: list[str] | None = None
        with archive.open(sheet) as handle:
            for _, element in ET.iterparse(handle):
                if element.tag != _NS + "row":
                    continue
                cells: dict[int, str] = {}
                for cell in element.iter(_NS + "c"):
                    kind = cell.get("t")
                    if kind == "inlineStr":
                        value = "".join(t.text or "" for t in cell.iter(_NS + "t"))
                    else:
                        raw = cell.find(_NS + "v")
                        value = raw.text or "" if raw is not None else ""
                        if kind == "s" and value:
                            value = strings[int(value)]
                    cells[_column_index(cell.get("r", "A"))] = value
                element.clear()
                width = max(cells) + 1 if cells else 0
                values = [cells.get(i, "") for i in range(width)]
                if header is None:
                    header = values
                    continue
                yield {name: values[i] if i < len(values) else "" for i, name in enumerate(header)}
