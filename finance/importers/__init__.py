"""Importers read <data folder>/standard/<key>/FY….csv into ledger/<key>.json.

Every instrument has one standard CSV format (its importer's `columns`). Statements in any other
shape (PDFs, broker exports) are converted to it before they reach this code.
"""

from .balances import CashImporter, EpfImporter, OtherAssetsImporter, PpfImporter
from .base import CsvImporter, ImportResult, StatementError
from .fixed_deposits import FixedDepositImporter
from .gold import GoldImporter
from .jewellery import JewelleryImporter
from .mutual_funds import MutualFundsImporter
from .nps import NpsImporter
from .stocks import StocksImporter

IMPORTERS = [MutualFundsImporter(), StocksImporter(), NpsImporter(), EpfImporter(), PpfImporter(),
             FixedDepositImporter(), GoldImporter(), JewelleryImporter(), CashImporter(), OtherAssetsImporter()]
BY_KEY = {importer.key: importer for importer in IMPORTERS}

__all__ = ["BY_KEY", "IMPORTERS", "CsvImporter", "ImportResult", "StatementError"]
