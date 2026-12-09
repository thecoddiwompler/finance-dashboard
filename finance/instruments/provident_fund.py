from ..models import AssetClass, Liquidity, TaxClass, TxnType
from .base import BalanceAccount


class ProvidentFund(BalanceAccount):
    """Government-backed retirement savings: locked in, interest credited yearly, tax-exempt."""

    default_asset_class = AssetClass.DEBT
    default_liquidity = Liquidity.LOCKED
    switches_carry_cost = True   # a transfer between employers or banks moves the account, it isn't a withdrawal

    @property
    def tax_class(self):
        return TaxClass.EXEMPT

    def note(self, as_of):
        if self.valuations:
            day = self.valuations[-1][0]
            return f"Balance on {day.day} {day:%b %Y}, plus later entries"
        return "Contributions plus credited interest"


class EPF(ProvidentFund):
    """Employees' Provident Fund. Contributions carry a note of "employee" or "employer".

    meta.eps: {"paid", "months"}, the pension (EPS) paid in through this account and the wage months
    it covers. It isn't part of the value: it pays a pension rather than being money you can withdraw.
    """

    kind = "epf"
    label = "EPF"

    def deductions(self):
        return [(t.date, t.amount, "80C") for t in self.transactions
                if t.type is TxnType.DEPOSIT and t.note.lower() == "employee"]


class PPF(ProvidentFund):
    """Public Provident Fund: 15-year account, deposits qualify for 80C."""

    kind = "ppf"
    label = "PPF"

    def deductions(self):
        return [(t.date, t.amount, "80C") for t in self.transactions if t.type is TxnType.DEPOSIT]
