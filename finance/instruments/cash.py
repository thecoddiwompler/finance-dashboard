from ..models import AssetClass, Liquidity, TaxClass
from .base import BalanceAccount


class Cash(BalanceAccount):
    """A bank or savings account, from balances you record. Counts towards net worth and your
    emergency reserve, but not towards investment returns."""

    kind = "cash"
    label = "Bank balances"
    default_asset_class = AssetClass.CASH
    default_liquidity = Liquidity.LIQUID
    counts_in_returns = False
    opening_balance_is_deposit = False

    @property
    def tax_class(self):
        return TaxClass.SLAB

    def cost_on(self, day):
        return self.value_on(day)  # no gain or loss on cash

    def note(self, as_of):
        if not self.valuations:
            return None
        day = self.valuations[-1][0]
        return f"Balance on {day.day} {day:%b %Y}"
