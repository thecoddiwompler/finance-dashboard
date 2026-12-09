from ..models import Record, Txn, TxnType
from .base import CsvImporter, group_rows
from .rows import money

UNIT_TYPES = {"BUY", "SELL", "SWITCH_IN", "SWITCH_OUT", "DIVIDEND_REINVEST"}


class MutualFundsImporter(CsvImporter):
    """standard/mutual_funds/FY….csv: one row per transaction, per scheme.

    type: BUY | SELL | SWITCH_IN | SWITCH_OUT | DIVIDEND_REINVEST (units, price, amount)
          DIVIDEND (amount paid out) · FEE (amount: stamp duty or STT, right after its transaction)
          PRICE (price: a NAV, e.g. the one a statement valued the scheme at)
    The scheme's own columns (isin to category) repeat on every row. balance_units, when filled,
    is the statement's unit balance after the row, and is checked against the running total.
    """

    key = "mutual_funds"
    title = "Mutual funds"
    columns = ("date", "type", "isin", "amfi_code", "scheme", "name", "amc", "plan", "asset_class", "category",
               "units", "price", "amount", "balance_units", "note")
    TYPES = UNIT_TYPES | {"DIVIDEND", "FEE", "PRICE"}

    def build(self, rows, warnings):
        records = []
        for isin, group in group_rows(rows, lambda r: r.text("isin", required=True)).items():
            first = group[0]
            plan = first.text("plan", required=True)
            if plan not in ("Direct", "Regular"):
                raise first.error(f"'plan' is {plan!r}; expected Direct or Regular")
            amfi = first.text("amfi_code")
            record = Record(kind="mutual_fund", id=isin, name=first.text("name", required=True),
                            asset_class=first.choice("asset_class", {"equity", "debt", "gold", "other"}),
                            category=first.text("category", required=True), provider=first.text("amc", required=True),
                            meta={"full_name": first.text("scheme", required=True), "isin": isin, "plan": plan,
                                  "price_feed": {"kind": "mfapi", "code": amfi} if amfi else None})
            held, checked = 0.0, False
            for row in group:
                kind = row.choice("type", self.TYPES)
                if kind == "PRICE":
                    record.prices.append((row.date(), row.number("price", required=True)))
                    continue
                if kind in UNIT_TYPES:
                    units = row.number("units", required=True)
                    amount = row.number("amount", required=True)
                    record.transactions.append(Txn(row.date(), TxnType(kind), amount=amount, units=units,
                                                   price=row.number("price"), note=row.text("note", "")))
                    held += -units if kind in ("SELL", "SWITCH_OUT") else units
                else:
                    record.transactions.append(money(row, kind))
                balance = row.number("balance_units")
                if balance is not None and abs(balance - held) > 0.001 and not checked:
                    warnings.append(f"{record.name}: {held:.3f} units after the row on {row.date()}, "
                                    f"but balance_units says {balance:.3f}.")
                    checked = True
            records.append(record)
        return records
