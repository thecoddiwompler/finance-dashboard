from ..models import AssetClass, Liquidity, TaxClass, TxnType
from .base import UnitHolding


class MutualFund(UnitHolding):
    """A mutual fund scheme. NAVs from AMFI's daily file via meta.price_feed (see prices.py); meta.plan
    is "Direct" or "Regular"."""

    kind = "mutual_fund"
    label = "Mutual funds"
    default_asset_class = AssetClass.EQUITY

    @property
    def liquidity(self):
        return Liquidity.LIQUID if self.category == "Liquid" else Liquidity.MARKET

    @property
    def tax_class(self):
        if self.asset_class is AssetClass.EQUITY:
            return TaxClass.EQUITY
        if self.asset_class is AssetClass.DEBT:
            return TaxClass.DEBT
        return TaxClass.UNLISTED  # gold and international fund-of-funds

    def deductions(self):
        if self.category != "ELSS":
            return []
        return [(t.date, t.amount, "80C") for t in self.transactions if t.type is TxnType.BUY]
