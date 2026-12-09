from ..models import Liquidity, TaxClass, TxnType
from .base import EPS, UnitHolding


class NPSScheme(UnitHolding):
    """One NPS scheme (E, C, G, A or a newer one like Wealth Builder Equity) in Tier I or II.

    NAVs come from your statements. Tier I is locked until 60 and its gains aren't taxed as capital
    gains. How Tier II gains are taxed isn't settled; they're treated as slab income here.
    """

    kind = "nps"
    label = "NPS"
    switches_carry_cost = True   # changing scheme or fund manager isn't a sale

    @property
    def tier(self):
        return self.meta.get("tier", "I")

    @property
    def liquidity(self):
        return Liquidity.LOCKED if self.tier == "I" else Liquidity.MARKET

    @property
    def tax_class(self):
        return TaxClass.EXEMPT if self.tier == "I" else TaxClass.SLAB

    def deductions(self):
        """Tier I contributions: your own under 80CCD(1), your employer's under 80CCD(2)."""
        if self.tier != "I":
            return []
        return [(t.date, t.amount, "80CCD(2)" if t.share == "employer" else "80CCD(1)")
                for t in self.transactions if t.type is TxnType.BUY]

    def _charge(self, t, last_lot, last_sale):
        """NPS takes its charges by cancelling units, not from your pocket: no cash flow, fewer units,
        and what you paid stays in the cost of the units left."""
        if not t.units:
            return super()._charge(t, last_lot, last_sale)
        self.fees += t.amount
        remaining = t.units
        while remaining > EPS and self.lots:
            lot = self.lots[0]
            take = min(lot.units, remaining)
            lot.units -= take
            remaining -= take
            if lot.units <= EPS:
                self.lots.pop(0)
                if self.lots:
                    self.lots[0].cost += lot.cost
