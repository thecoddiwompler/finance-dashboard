"""Behaviour shared by every instrument.

Each subclass says what an instrument *is* (asset class, liquidity, tax treatment, price feed).
The two bases below say how it is *valued*:

- UnitHolding: held in units with a market price (funds, shares, NPS, gold). FIFO lots, capital gains.
- BalanceAccount: held as a rupee balance (EPF, PPF, deposits, bank, property). Valued from statements.
"""

from abc import ABC, abstractmethod
from bisect import bisect_right
from datetime import date
from math import prod
from typing import ClassVar

from .. import tax
from ..models import AssetClass, Liquidity, Lot, Realized, TaxClass, TxnType
from ..prices import PriceHistory

EPS = 1e-4


class Instrument(ABC):
    kind: ClassVar[str]
    label: ClassVar[str]                           # plural, for grouping: "Mutual funds"
    default_asset_class: ClassVar[AssetClass] = AssetClass.OTHER
    default_liquidity: ClassVar[Liquidity] = Liquidity.MARKET
    counts_in_returns: ClassVar[bool] = True       # False for bank balances: cash, not an investment
    unit: ClassVar[str] = "units"                  # what a UnitHolding's units count: "g" for gold

    def __init__(self, record):
        self.id = record.id
        self.name = record.name
        self.asset_class = AssetClass(record.asset_class or self.default_asset_class)
        self.category = record.category or self.label
        self.provider = record.provider
        self.meta = record.meta
        self.transactions = sorted(record.transactions, key=lambda t: t.date)  # stable: keeps same-day order
        self.valuations = sorted(record.valuations)
        self.manual_prices = PriceHistory(record.prices)
        self.rebuild()

    def rebuild(self):
        """Derive everything from self.transactions; call again if they change."""
        self.flows = []       # (date, amount): this holding's own cash flows, switches included
        self.external = []    # (date, amount): money crossing the portfolio boundary
        self.realized = []
        self.invested = self.withdrawn = self.fees = self.income = 0.0
        self.replay()

    # ---- What it is ----
    @property
    def liquidity(self):
        return Liquidity(self.meta.get("liquidity") or self.default_liquidity)

    @property
    def tax_class(self):
        return TaxClass.UNLISTED

    def price_feed(self):
        return self.meta.get("price_feed")

    def use_price_feed(self, history):
        """Attach a cached market price history (see prices.py)."""

    def deductions(self):
        """[(date, amount, section)] that qualify for an old-regime deduction (80C, 80CCD)."""
        return []

    def note(self, as_of):
        """Short description for the holdings table when there are no units to show."""
        return None

    # ---- How it moved ----
    @abstractmethod
    def replay(self):
        """Walk the transactions once, filling flows, external, realized and running state."""

    @abstractmethod
    def value_on(self, day):
        ...

    @abstractmethod
    def cost_on(self, day):
        ...

    @abstractmethod
    def is_active(self, day):
        ...

    def valuation_date(self):
        """Date of the latest real-world price or balance, or None when the value is computed (FDs)."""
        return None

    @property
    def first_date(self):
        dates = [t.date for t in self.transactions[:1]] + [d for d, _ in self.valuations[:1]]
        return min(dates) if dates else None

    @property
    def last_date(self):
        dates = [t.date for t in self.transactions[-1:]] + [d for d, _ in self.valuations[-1:]]
        return max(dates) if dates else None

    def _money(self, day, amount, external=True):
        """Record a cash flow; amount < 0 is money you put in."""
        self.flows.append((day, amount))
        if external and self.counts_in_returns:
            self.external.append((day, amount))


class UnitHolding(Instrument):
    ADDS = {TxnType.BUY, TxnType.SWITCH_IN, TxnType.DIVIDEND_REINVEST, TxnType.BONUS}
    REMOVES = {TxnType.SELL, TxnType.SWITCH_OUT}

    def replay(self):
        self.lots = []
        self._states = []    # (date, units, cost) after each transaction
        self._splits = []    # (date, factor): to undo split-adjusted price feeds for earlier dates
        self._feed = None
        last_lot = last_sale = None
        for t in self.transactions:
            if t.type in self.ADDS:
                held = self.units
                last_lot, last_sale = Lot(t.date, t.units or 0.0, 0.0 if t.type is TxnType.BONUS else t.amount), None
                self.lots.append(last_lot)
                if t.type is TxnType.BONUS and held > EPS:
                    self._splits.append((t.date, (held + last_lot.units) / held))
                if t.type in (TxnType.BUY, TxnType.SWITCH_IN):
                    self.invested += t.amount
                    self._money(t.date, -t.amount, external=t.type is TxnType.BUY)
            elif t.type in self.REMOVES:
                last_sale, last_lot = self._sell(t.date, t.units or 0.0, t.amount), None
                self.withdrawn += t.amount
                self._money(t.date, t.amount, external=t.type is TxnType.SELL)
            elif t.type is TxnType.SPLIT:
                for lot in self.lots:
                    lot.units *= t.ratio
                self._splits.append((t.date, t.ratio))
            elif t.type in (TxnType.DIVIDEND, TxnType.INTEREST):
                self.income += t.amount
                self._money(t.date, t.amount)
            elif t.type is TxnType.FEE:
                self._charge(t, last_lot, last_sale)
            self._states.append((t.date, self.units, self.cost))
        self._state_dates = [s[0] for s in self._states]

    def _charge(self, t, last_lot, last_sale):
        """A fee paid on top. Stamp duty belongs to the purchase it follows; STT comes out of the sale it follows."""
        self.fees += t.amount
        self._money(t.date, -t.amount)
        if last_lot is not None and last_lot.date == t.date:
            last_lot.cost += t.amount
        elif last_sale and last_sale[0].sold == t.date:
            sold_units = sum(r.units for r in last_sale)
            for r in last_sale:
                r.proceeds -= t.amount * r.units / sold_units

    def _sell(self, day, units, proceeds):
        records, remaining = [], units
        price = proceeds / units if units else 0.0
        while remaining > EPS and self.lots:
            lot = self.lots[0]
            take = min(lot.units, remaining)
            cost = lot.cost * take / lot.units if lot.units else lot.cost
            records.append(Realized(self.name, self.tax_class, lot.date, day, take, cost, take * price,
                                    tax.term(self.tax_class, lot.date, day)))
            lot.units -= take
            lot.cost -= cost
            remaining -= take
            if lot.units <= EPS:
                self.lots.pop(0)
        self.realized.extend(records)
        return records

    @property
    def units(self):
        return sum(lot.units for lot in self.lots)

    @property
    def cost(self):
        return sum(lot.cost for lot in self.lots)

    def use_price_feed(self, history):
        self._feed = history

    def _state(self, day):
        i = bisect_right(self._state_dates, day) - 1
        return self._states[i] if i >= 0 else (None, 0.0, 0.0)

    def price_on(self, day):
        """Actual market price on `day`: the more recent of the feed and your own recorded prices."""
        manual = self.manual_prices.point_at(day)
        fed = self._feed.point_at(day) if self._feed else None
        if fed and (not manual or fed[0] >= manual[0]):
            price = fed[1]
            if self._feed.adjusted:
                price *= prod(factor for d, factor in self._splits if d > day)
            return price
        return manual[1] if manual else None

    def value_on(self, day):
        _, units, cost = self._state(day)
        if units <= EPS:
            return 0.0
        price = self.price_on(day)
        return units * price if price is not None else cost

    def cost_on(self, day):
        _, units, cost = self._state(day)
        return cost if units > EPS else 0.0

    def is_active(self, day):
        return self._state(day)[1] > EPS

    def valuation_date(self):
        dates = [p[0] for p in (self.manual_prices.latest, self._feed.latest if self._feed else None) if p]
        return max(dates) if dates else None


class BalanceAccount(Instrument):
    MONEY_IN = {TxnType.DEPOSIT, TxnType.BUY, TxnType.SWITCH_IN}
    MONEY_OUT = {TxnType.WITHDRAWAL, TxnType.SELL, TxnType.SWITCH_OUT}
    opening_balance_is_deposit: ClassVar[bool] = True

    def replay(self):
        balance = cost = 0.0
        self._states = []    # (date, running balance from transactions, cost)
        started = None
        # A balance recorded before any entry is an opening balance (history skipped), so it counts
        # as money you put in on that date. Later balances just show growth, like credited interest.
        if self.opening_balance_is_deposit and self.valuations and (
                not self.transactions or self.valuations[0][0] < self.transactions[0].date):
            started, opening = self.valuations[0]
            balance = cost = self.invested = opening
            self._money(started, -opening)
            self._states.append((started, balance, cost))
        for t in self.transactions:
            if t.type in self.MONEY_IN:
                started = started or t.date
                balance += t.amount
                cost += t.amount
                self.invested += t.amount
                self._money(t.date, -t.amount, external=t.type is not TxnType.SWITCH_IN)
            elif t.type in self.MONEY_OUT:
                balance -= t.amount
                principal = min(cost, t.amount)  # withdrawals return principal first
                cost -= principal
                if t.amount - principal > 0.5:
                    self.realized.append(Realized(self.name, self.tax_class, started or t.date, t.date, 0.0, 0.0,
                                                  t.amount - principal, tax.term(self.tax_class, started or t.date, t.date)))
                self.withdrawn += t.amount
                self._money(t.date, t.amount, external=t.type is not TxnType.SWITCH_OUT)
            elif t.type is TxnType.INTEREST:  # credited into the account
                balance += t.amount
                self.income += t.amount
            elif t.type is TxnType.DIVIDEND:  # income paid out to you, e.g. rent
                self.income += t.amount
                self._money(t.date, t.amount)
            elif t.type is TxnType.FEE:
                cost += t.amount
                self.fees += t.amount
                self._money(t.date, -t.amount)
            self._states.append((t.date, balance, cost))
        self._state_dates = [s[0] for s in self._states]
        self._valuation_dates = [d for d, _ in self.valuations]

    def _state(self, day):
        i = bisect_right(self._state_dates, day) - 1
        return self._states[i] if i >= 0 else (None, 0.0, 0.0)

    def value_on(self, day):
        """Latest recorded balance, plus whatever moved in or out since it was recorded."""
        _, balance, _ = self._state(day)
        i = bisect_right(self._valuation_dates, day) - 1
        if i < 0:
            return max(balance, 0.0)
        snapshot_day, snapshot = self.valuations[i]
        return max(snapshot + balance - self._state(snapshot_day)[1], 0.0)

    def cost_on(self, day):
        return self._state(day)[2]

    def is_active(self, day):
        return self.value_on(day) > 0.5

    def valuation_date(self):
        dates = [self.valuations[-1][0]] if self.valuations else []
        dates += [self.transactions[-1].date] if self.transactions else []
        return max(dates) if dates else None
