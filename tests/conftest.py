"""Test fixtures. Every number here is made up: never put real statements or ledgers in tests."""

import csv
from datetime import date

import pytest

from finance.config import DataPaths
from finance.importers import BY_KEY
from finance.instruments import from_record
from finance.models import Record, Txn, TxnType


@pytest.fixture
def paths(tmp_path):
    p = DataPaths(tmp_path / "finance-data")
    for folder in (p.standard, p.ledger, p.prices):
        folder.mkdir(parents=True)
    return p


@pytest.fixture
def write_rows(paths):
    """write_rows("stocks", "FY2024-25", [{...}, ...]): a standard file; unspecified columns stay empty.
    For an instrument in parts, name the part too: write_rows("jewellery/gold", ...)."""
    def write(key, fy, rows):
        path = paths.standard / key / f"{fy}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        instrument, _, part = key.partition("/")
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=BY_KEY[instrument].layout()[part], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        return path
    return write


@pytest.fixture
def write_text(paths):
    """write_text("stocks", "FY2024-25.csv", "...raw text..."): for files that break the standard."""
    def write(key, name, text):
        path = paths.standard / key / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path
    return write


def read(key, paths):
    importer = BY_KEY[key]
    return importer.read(importer.find(paths.standard))


def txn(day, kind, amount=0.0, **kw):
    return Txn(date.fromisoformat(day), TxnType(kind), amount=amount, **kw)


def make(kind, transactions=(), **kw):
    record = Record(kind=kind, id=kw.pop("id", "X"), name=kw.pop("name", "Test holding"),
                    transactions=list(transactions), **kw)
    return from_record(record)
