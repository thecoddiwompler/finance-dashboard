"""Where personal data lives. It is always outside this repository, so the code can be shared safely."""

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = Path.home() / "Documents" / "finance-data"
DATA_DIR_ENV = "FINANCE_DATA_DIR"


class DataDirError(RuntimeError):
    pass


@dataclass(frozen=True)
class DataPaths:
    root: Path

    @property
    def standard(self):
        """The only files the app reads: standard/<instrument>/FY2024-25.csv, one per financial year."""
        return self.root / "standard"

    @property
    def ledger(self):
        """Normalised holdings written by `python -m finance import`. Don't edit by hand."""
        return self.root / "ledger"

    @property
    def prices(self):
        return self.root / "cache" / "prices"


def data_paths(override=None):
    root = Path(override or os.environ.get(DATA_DIR_ENV) or DEFAULT_DATA_DIR).expanduser().resolve()
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise DataDirError(
            f"The data folder {root} is inside the code repository {REPO_ROOT}. "
            f"Personal data must live outside it: set {DATA_DIR_ENV} or pass --data-dir.")
    return DataPaths(root)
