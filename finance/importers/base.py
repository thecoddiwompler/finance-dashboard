"""The standard format every importer reads, and the checks that enforce it.

<data folder>/standard/<instrument>/FY2024-25.csv: one CSV per financial year, whose header is exactly
the instrument's `columns`, dates in YYYY-MM-DD, and every row dated inside that financial year.
An instrument split into `parts` has a sub-folder per part instead, each with its own columns:
standard/jewellery/gold/FY2024-25.csv.
"""

import csv
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import ClassVar

FILE_NAME = re.compile(r"^FY(\d{4})-(\d{2})\.csv$")


class StatementError(ValueError):
    """A file that isn't in the standard format, pointing at the file and line."""


@dataclass
class ImportResult:
    records: list
    period: tuple | None = None          # (first, last) date covered
    warnings: list[str] = field(default_factory=list)


def shown(path):
    """How messages name a file: its path inside standard/, like jewellery/gold/FY2024-25.csv."""
    parts = path.parts
    if "standard" in parts:
        return "/".join(parts[len(parts) - parts[::-1].index("standard"):])
    return f"{path.parent.name}/{path.name}"


class Row:
    def __init__(self, values, path, line):
        self.values, self.path, self.line = values, path, line

    def error(self, message):
        return StatementError(f"{shown(self.path)}, line {self.line}: {message}")

    def text(self, column, default=None, required=False):
        value = (self.values.get(column) or "").strip()
        if not value and required:
            raise self.error(f"'{column}' is empty")
        return value or default

    def choice(self, column, allowed, default=None):
        value = self.text(column, default=default, required=default is None)
        normalized = value.strip().upper() if all(a.isupper() for a in allowed) else value.strip().lower()
        if normalized not in allowed:
            raise self.error(f"'{column}' is {value!r}; expected one of {', '.join(sorted(allowed))}")
        return normalized

    def number(self, column, required=False):
        raw = self.text(column, required=required)
        if raw is None:
            return None
        try:
            return float(raw.replace(",", ""))
        except ValueError:
            raise self.error(f"'{column}' is {raw!r}, not a number") from None

    def date(self, column="date", required=True):
        raw = self.text(column, required=required)
        if raw is None:
            return None
        try:
            return datetime.strptime(raw, "%Y-%m-%d").date()
        except ValueError:
            raise self.error(f"'{column}' is {raw!r}; dates must be YYYY-MM-DD") from None


def financial_year(path):
    """FY2024-25.csv → (1 Apr 2024, 31 Mar 2025)."""
    match = FILE_NAME.match(path.name)
    if not match or (int(match.group(1)) + 1) % 100 != int(match.group(2)):
        raise StatementError(f"{shown(path)}: files must be named by financial year, like FY2024-25.csv")
    start = int(match.group(1))
    return date(start, 4, 1), date(start + 1, 3, 31)


def read_csv(path, columns):
    with path.open(newline="", encoding="utf-8-sig") as handle:  # utf-8-sig: Excel's BOM
        reader = csv.reader(handle)
        header = [h.strip() for h in next(reader, [])]
        if header != list(columns):
            raise StatementError(f"{shown(path)}: the header must be exactly\n    {','.join(columns)}\n"
                                 f"  but is\n    {','.join(header)}")
        return [Row(dict(zip(columns, cells)), path, line)
                for line, cells in enumerate(reader, start=2) if any(c.strip() for c in cells)]


class CsvImporter(ABC):
    """One instrument's standard CSVs. `python -m finance init` writes `columns` as a header-only file."""

    key: ClassVar[str]                    # standard/<key>/ in, ledger/<key>.json out
    title: ClassVar[str]
    columns: ClassVar[tuple[str, ...]]
    parts: ClassVar[dict[str, tuple[str, ...]]] = {}   # sub-folder → its columns, when split (jewellery/gold/)
    date_column: ClassVar[str] = "date"   # the date that decides which financial year a row belongs to

    def layout(self):
        """{sub-folder: columns}, with '' for files that sit in standard/<key>/ itself."""
        return self.parts or {"": self.columns}

    def columns_for(self, path):
        """The header a file must have."""
        return self.parts[path.parent.name] if self.parts else self.columns

    def find(self, standard_dir):
        """FY files, part by part, each part's in FY order."""
        files = []
        for part in self.layout():
            folder = standard_dir / self.key / part
            if folder.is_dir():
                files += sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".csv"
                                and not p.name.startswith((".", "~$")))
        return files

    def ignored(self, standard_dir):
        """Anything else in the folders, e.g. an .xlsx not yet saved as CSV, or a CSV beside the parts."""
        root, found = standard_dir / self.key, []
        for part in self.layout():
            folder = root / part
            if folder.is_dir():
                found += [p for p in folder.iterdir() if not p.name.startswith(".")
                          and (p.is_dir() or p.suffix.lower() != ".csv")]
        if self.parts and root.is_dir():
            found += [p for p in root.iterdir() if not p.name.startswith(".") and p.name not in self.parts]
        return sorted(found)

    def read(self, paths):
        rows = []
        for path in paths:  # files in FY order, rows in file order: same-day order is kept
            first, last = financial_year(path)
            for row in read_csv(path, self.columns_for(path)):
                day = row.date(self.date_column)
                if not first <= day <= last:
                    raise row.error(f"{day} is outside {path.stem}; move the row to its financial year's file")
                rows.append(row)
        warnings = []
        records = self.build(rows, warnings)
        days = [row.date(self.date_column) for row in rows]
        return ImportResult(records, period=(min(days), max(days)) if days else None, warnings=warnings)

    @abstractmethod
    def build(self, rows, warnings):
        """Turn rows into Records; append anything worth a look to `warnings`."""

    def template(self, part=""):
        return ",".join(self.layout()[part]) + "\n"


def group_rows(rows, key):
    groups = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return groups


def first_text(rows, column):
    return next((r.text(column) for r in rows if r.text(column)), None)
