from datetime import date

from ..models import AssetClass, Liquidity, TaxClass
from .base import BalanceAccount

PERIODS_PER_YEAR = {"monthly": 12, "quarterly": 4, "half-yearly": 2, "yearly": 1}


class FixedDeposit(BalanceAccount):
    """A cumulative bank FD. Valued by compounding meta.rate from the deposit date to today or maturity.

    meta: rate (0.071 for 7.1%), maturity (ISO date), compounding (monthly | quarterly | half-yearly | yearly | simple).
    """

    kind = "fixed_deposit"
    label = "Fixed deposits"
    default_asset_class = AssetClass.DEBT
    default_liquidity = Liquidity.LIQUID  # can be broken early, at a small penalty

    @property
    def tax_class(self):
        return TaxClass.SLAB

    @property
    def maturity(self):
        return date.fromisoformat(self.meta["maturity"])

    def value_on(self, day):
        deposits = [t for t in self.transactions if t.type in self.MONEY_IN]
        closures = [t for t in self.transactions if t.type in self.MONEY_OUT]
        if not deposits or day < deposits[0].date or (closures and day >= closures[0].date):
            return 0.0
        principal, start = sum(t.amount for t in deposits), deposits[0].date
        rate, years = float(self.meta["rate"]), (min(day, self.maturity) - start).days / 365
        compounding = self.meta.get("compounding", "quarterly")
        if compounding == "simple":
            return principal * (1 + rate * years)
        periods = PERIODS_PER_YEAR[compounding]
        return principal * (1 + rate / periods) ** (periods * years)

    def note(self, as_of):
        when = "matured" if as_of >= self.maturity else "matures"
        return f"{float(self.meta['rate']) * 100:.2f}% a year · {when} {self.maturity.day} {self.maturity:%b %Y}"
