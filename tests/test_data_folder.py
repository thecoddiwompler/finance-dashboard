"""Checks YOUR data folder, not the code: every file the app reads is in the standard format, every
balance in it reconciles, and the ledger the dashboard shows is exactly what those files say.

Skipped unless asked for, as it reads personal data:

    FINANCE_CHECK_DATA=1 python -m pytest tests/test_data_folder.py

It never prints amounts; failures name the file, line and problem.
"""

import json
import os

import pytest

from finance import ledger
from finance.config import data_paths
from finance.importers import IMPORTERS
from finance.importers.base import financial_year, read_csv

pytestmark = pytest.mark.skipif(os.environ.get("FINANCE_CHECK_DATA") != "1",
                                reason="set FINANCE_CHECK_DATA=1 to check your own data folder")
by_key = pytest.mark.parametrize("importer", IMPORTERS, ids=lambda i: i.key)


@pytest.fixture(scope="module")
def paths():
    return data_paths()


@by_key
def test_only_standard_files(paths, importer):
    assert importer.ignored(paths.standard) == [], "only FY….csv files belong in standard/"
    for path in importer.find(paths.standard):
        financial_year(path)                     # named FY2024-25.csv
        read_csv(path, importer.columns_for(path))   # header is exactly the standard columns


@by_key
def test_every_row_is_valid_and_balances_reconcile(paths, importer):
    result = importer.read(importer.find(paths.standard))  # types, numbers, ISO dates, rows inside their FY
    assert result.warnings == []                            # balance rows match the running totals


@by_key
def test_ledger_is_exactly_what_the_files_say(paths, importer):
    files = importer.find(paths.standard)
    expected = json.loads(json.dumps([r.to_dict() for r in importer.read(files).records], ensure_ascii=False))
    path = paths.ledger / f"{importer.key}.json"
    actual = json.loads(path.read_text())["instruments"] if path.exists() else []
    assert actual == expected, "run `python -m finance import`"


def test_ledger_is_up_to_date(paths):
    assert ledger.stale(paths) == []
