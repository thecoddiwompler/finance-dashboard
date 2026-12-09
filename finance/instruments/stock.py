from ..models import AssetClass, TaxClass, Txn, TxnType
from .base import UnitHolding

# Splits, bonuses and consolidations come in a handful of ratios.
CORPORATE_ACTION_FACTORS = (0.1, 0.2, 0.25, 0.5, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 40, 50, 100)


class Stock(UnitHolding):
    """A listed share or equity ETF. Prices from Yahoo Finance via meta.price_feed (e.g. RELIANCE.NS)."""

    kind = "stock"
    label = "Stocks & ETFs"
    default_asset_class = AssetClass.EQUITY

    @property
    def tax_class(self):
        return TaxClass.EQUITY if self.asset_class is AssetClass.EQUITY else TaxClass.LISTED

    def use_price_feed(self, history):
        """Yahoo restates past prices for every later split and bonus, but its list of those events
        misses bonuses. So each trade's factor is read off the prices themselves (your trade price
        against that day's adjusted close) and the trade is restated in today's shares: same rupees,
        units × factor. Holdings with SPLIT/BONUS rows you recorded yourself are left as they are."""
        recorded = any(t.type in (TxnType.SPLIT, TxnType.BONUS) for t in self.transactions)
        if history.adjusted and not recorded:
            restated = [self._restate(t, history) for t in self.transactions]
            if any(new is not old for new, old in zip(restated, self.transactions)):
                self.transactions = restated
                self.rebuild()
        super().use_price_feed(history)

    @staticmethod
    def _restate(t, history):
        if t.type not in (TxnType.BUY, TxnType.SELL) or not t.units or not t.price:
            return t
        point = history.point_at(t.date)
        if not point or (t.date - point[0]).days > 5:
            return t
        ratio = t.price / point[1]
        if 0.8 <= ratio <= 1.25:
            return t
        factor = min(CORPORATE_ACTION_FACTORS, key=lambda f: abs(ratio / f - 1))
        if abs(ratio / factor - 1) > 0.12:
            return t  # not a recognisable ratio: leave it rather than guess
        note = f"{t.note} · {t.units:g} @ ₹{t.price:,.2f} before later splits/bonuses (×{factor:g})".strip(" ·")
        return Txn(t.date, t.type, amount=t.amount, units=t.units * factor, price=t.price / factor, note=note)
