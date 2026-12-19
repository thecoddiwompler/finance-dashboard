"""Guards that keep personal data out of this repository."""

import pytest

from finance.config import REPO_ROOT, DataDirError, data_paths

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules"}
DATA_SUFFIXES = {".pdf", ".csv", ".xls", ".xlsx", ".json", ".tsv"}


def test_data_folder_cannot_live_inside_the_repo():
    with pytest.raises(DataDirError):
        data_paths(REPO_ROOT / "data")
    with pytest.raises(DataDirError):
        data_paths(REPO_ROOT)


def test_data_folder_from_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("FINANCE_DATA_DIR", str(tmp_path / "mine"))
    assert data_paths().root == (tmp_path / "mine").resolve()


def test_repo_contains_no_statement_or_ledger_files():
    offenders = [
        str(p.relative_to(REPO_ROOT)) for p in REPO_ROOT.rglob("*")
        if p.is_file() and not SKIP_DIRS.intersection(p.relative_to(REPO_ROOT).parts)
        and (p.suffix.lower() in DATA_SUFFIXES or {"archive", "statements", "ledger"} & set(p.relative_to(REPO_ROOT).parts))
    ]
    assert offenders == [], f"Personal data files in the repo: {offenders}"
