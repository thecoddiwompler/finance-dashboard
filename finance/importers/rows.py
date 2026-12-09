"""Row-to-transaction helpers shared by the CSV importers."""

from ..models import Txn, TxnType


def trade(row, kind):
    """A BUY or SELL row: units plus price or amount (amount defaults to units × price)."""
    units = row.number("units", required=True)
    if units <= 0:
        raise row.error("'units' must be positive")
    price, amount = row.number("price"), row.number("amount")
    if amount is None and price is None:
        raise row.error("give 'price' or 'amount'")
    amount = units * price if amount is None else amount
    return Txn(row.date(), TxnType(kind), amount=amount, units=units,
               price=price if price is not None else amount / units, note=row.text("note", ""))


def money(row, kind, column="amount", note=None):
    """A row that only moves rupees: dividend, fee, deposit, withdrawal, interest."""
    amount = row.number(column, required=True)
    if amount < 0:
        raise row.error(f"'{column}' must be positive; the type gives the direction")
    return Txn(row.date(), TxnType(kind), amount=amount, note=note if note is not None else row.text("note", ""))
