"""Where personal data lives, and your settings. Both are always outside this repository, so the code
can be shared safely."""

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = Path.home() / "Documents" / "finance-data"
DATA_DIR_ENV = "FINANCE_DATA_DIR"

# Written by `python -m finance init` when the data folder has no settings.toml yet.
SETTINGS_TEMPLATE = """\
# Your settings for the finance dashboard. Edit this file, then reload the dashboard.

[tax]
# The first financial year you filed your return under the new tax regime, like "FY2023-24",
# or "never" if you have always chosen the old regime. In a new-regime year only your employer's
# NPS contribution (80CCD(2)) counts as tax-saving; in an old-regime year 80C and 80CCD(1) count too.
new_regime_from = "FY2023-24"
"""
_FY = re.compile(r"^FY ?(\d{4})-(\d{2})$")


class DataDirError(RuntimeError):
    pass


class SettingsError(ValueError):
    """settings.toml can't be read or has a value that doesn't make sense."""


@dataclass(frozen=True)
class Settings:
    """Your choices that change the numbers, from settings.toml in the data folder."""
    # Start year of the first financial year under the new tax regime; None if never. Without a
    # settings file: FY 2023-24, the year the new regime became the default.
    new_regime_from: int | None = 2023


def load_settings(paths):
    path = paths.settings
    if not path.exists():
        return Settings()
    try:
        tax = tomllib.loads(path.read_text(encoding="utf-8")).get("tax", {})
    except tomllib.TOMLDecodeError as exc:
        raise SettingsError(f"{path}: {exc}") from None
    raw = str(tax.get("new_regime_from", "FY2023-24")).strip()
    if raw.lower() == "never":
        return Settings(new_regime_from=None)
    match = _FY.match(raw)
    if not match or (int(match.group(1)) + 1) % 100 != int(match.group(2)):
        raise SettingsError(f'{path}: new_regime_from is {raw!r}; write a financial year like "FY2023-24", or "never".')
    return Settings(new_regime_from=int(match.group(1)))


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

    @property
    def last_transactions(self):
        """Written by import and serve: the latest entry per instrument (report.py)."""
        return self.root / "last-transactions.md"

    @property
    def settings(self):
        """Your settings, such as the year you moved to the new tax regime. See SETTINGS_TEMPLATE."""
        return self.root / "settings.toml"


def data_paths(override=None):
    root = Path(override or os.environ.get(DATA_DIR_ENV) or DEFAULT_DATA_DIR).expanduser().resolve()
    if root == REPO_ROOT or REPO_ROOT in root.parents:
        raise DataDirError(
            f"The data folder {root} is inside the code repository {REPO_ROOT}. "
            f"Personal data must live outside it: set {DATA_DIR_ENV} or pass --data-dir.")
    return DataPaths(root)
