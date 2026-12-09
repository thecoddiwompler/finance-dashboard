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

    meta.pension: the pension (EPS) balance from the passbook, shown but not counted: it pays a
    pension rather than being money you can withdraw.
    """

    kind = "epf"
    label = "EPF"

    def note(self, as_of):
        pension = self.meta.get("pension")
        if not pension:
            return super().note(as_of)
        amount = f"₹{pension / 1e5:.2f}L" if pension >= 1e5 else f"₹{pension:,.0f}"
        return f"{super().note(as_of)} · pension (EPS) {amount} not included"

    def deductions(self):
        return [(t.date, t.amount, "80C") for t in self.transactions
                if t.type is TxnType.DEPOSIT and t.note.lower() == "employee"]


class PPF(ProvidentFund):
    """Public Provident Fund: 15-year account, deposits qualify for 80C."""

    kind = "ppf"
    label = "PPF"

    def deductions(self):
        return [(t.date, t.amount, "80C") for t in self.transactions if t.type is TxnType.DEPOSIT]
