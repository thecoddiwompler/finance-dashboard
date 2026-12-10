"""last-transactions.md in the data folder: where each instrument's records stop, so you know which
dates new rows start from. Rewritten whenever you import or start the dashboard."""

from datetime import datetime

from . import ledger
from .instruments import INSTRUMENT_TYPES
from .models import TxnType

UNIT_NAMES = {"units": "unit", "g": "g", "piece": "piece"}


def _inr(amount):
    """₹12,34,567: Indian digit grouping."""
    digits = str(round(abs(amount)))
    head, groups = digits[:-3], [digits[-3:]]
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join(groups)


def _transactions(inst):
    """(date, what, holding, amount) for each of a holding's transactions. Charges are left out: each
    belongs to a transaction on the same day, which says more."""
    for t in inst.transactions:
        if t.type is TxnType.FEE:
            continue
        if t.type is TxnType.SPLIT:
            amount = f"{t.ratio:g} for 1"
        elif t.type is TxnType.BONUS:
            amount = f"{t.units:g} {inst.unit}"
        else:
            amount = _inr(t.amount)
        yield t.date, t.type.value.replace("_", " ").capitalize(), inst.name, amount


def _readings(inst):
    """The same for the balances and prices you recorded, such as a statement's closing NAV."""
    for day, value in inst.valuations:
        yield day, "Value" if inst.kind == "other" else "Balance", inst.name, _inr(value)
    for day, price in zip(inst.manual_prices.dates, inst.manual_prices.values):
        yield day, "Price", inst.name, f"{_inr(price)} per {UNIT_NAMES.get(inst.unit, inst.unit)}"


def write_last_transactions(paths, now=None):
    now = now or datetime.now()
    book = ledger.load(paths)
    rows = []
    for kind, cls in INSTRUMENT_TYPES.items():
        members = [i for i in book.instruments if i.kind == kind]
        transactions = sorted((e for i in members for e in _transactions(i)), key=lambda e: e[0])
        readings = sorted((e for i in members for e in _readings(i)), key=lambda e: e[0])
        latest = transactions or readings   # cash has only balances: its last balance is its last transaction
        if not latest:
            continue
        day, what, holding, amount = latest[-1]
        more = sum(1 for e in latest if e[0] == day) - 1
        if more:
            what += f" (+{more} more that day)"
        up_to = max(day, readings[-1][0] if readings else day)
        rows.append(f"| {cls.label} | {day.isoformat()} | {what} | {holding.replace('|', '/')} | {amount} "
                    f"| {up_to.isoformat()} |")

    lines = ["# Last transactions", "",
             "The latest transaction for each instrument, from the last import. *Records up to* also counts the "
             f"balances and prices you recorded, such as a statement's closing NAV. Written {now:%d %b %Y, %H:%M}.", ""]
    if book.stale:
        lines += [f"Files changed since the last import ({', '.join(book.stale)}): run `python -m finance import` "
                  "to bring this up to date.", ""]
    if rows:
        lines += ["| Instrument | Last transaction | Type | Holding | Amount | Records up to |",
                  "|---|---|---|---|---|---|", *rows]
    else:
        lines.append("Nothing imported yet.")
    paths.last_transactions.write_text("\n".join(lines) + "\n")
    return paths.last_transactions
