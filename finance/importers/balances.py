"""Importers for accounts valued as a rupee balance: EPF, PPF, bank accounts, other assets."""

from datetime import datetime

from ..models import AssetClass, Liquidity, Record, Txn, TxnType
from .base import CsvImporter, group_rows
from .rows import money


class EpfImporter(CsvImporter):
    """standard/epf/FY….csv: one row per passbook entry, all employers' accounts together.

    type: OPENING_BALANCE (dated 1 April) · CONTRIBUTION · TRANSFER_IN | TRANSFER_OUT (moving your
          balance between your own employers' accounts) · WITHDRAWAL (paid out to you)
          INTEREST (credited, usually 31 March) · CLOSING_BALANCE (checked against the running total)
    account names the employer's account. employee and employer are the two EPF shares. pension
    (EPS) is kept out of every value, as it pays a pension rather than being money you can withdraw:
    meta.eps records what each account paid into it and the wage months it covers (its service).
    """

    key = "epf"
    title = "EPF"
    columns = ("date", "type", "account", "wage_month", "employee", "employer", "pension", "epf_wages",
               "eps_wages", "note")
    TYPES = {"OPENING_BALANCE", "CONTRIBUTION", "TRANSFER_IN", "TRANSFER_OUT", "WITHDRAWAL", "INTEREST",
             "CLOSING_BALANCE"}

    def build(self, rows, warnings):
        records = []
        for account, group in group_rows(rows, lambda r: r.text("account", required=True)).items():
            record = Record(kind="epf", id=f"EPF:{account}", name=f"EPF · {account}", asset_class="debt",
                            category="Provident fund", provider=account)
            balance, started, eps_paid, eps_months = [0.0, 0.0], False, 0.0, set()
            for row in group:
                kind = row.choice("type", self.TYPES)
                shares = [row.number("employee") or 0.0, row.number("employer") or 0.0]
                total, day, note = sum(shares), row.date(), row.text("note", "")
                if kind in ("OPENING_BALANCE", "CLOSING_BALANCE"):
                    if kind == "OPENING_BALANCE" and not started:
                        if total > 0.5:  # history before the first passbook: an opening balance
                            record.valuations.append((day, total))
                        eps_paid += row.number("pension") or 0.0
                        balance = shares
                    elif any(abs(a - b) > 1 for a, b in zip(balance, shares)):
                        warnings.append(f"{record.name}: {kind.lower().replace('_', ' ')} on {day} is "
                                        f"{shares[0]:,.0f} + {shares[1]:,.0f}, the entries add up to "
                                        f"{balance[0]:,.0f} + {balance[1]:,.0f}.")
                        balance = shares
                    started = True
                    continue
                started = True
                sign = -1 if kind in ("TRANSFER_OUT", "WITHDRAWAL") else 1
                balance = [b + sign * s for b, s in zip(balance, shares)]
                if kind == "CONTRIBUTION":
                    record.transactions += [Txn(day, TxnType.DEPOSIT, amount=amount, note=share)
                                            for amount, share in zip(shares, ("employee", "employer")) if amount > 0]
                    # Only contributions count: a transfer's pension figure was already paid in at the old employer
                    if (row.number("pension") or 0.0) > 0:
                        eps_paid += row.number("pension")
                        eps_months.add(self._wage_month(row))
                elif total > 0:
                    txn_type = {"TRANSFER_IN": TxnType.SWITCH_IN, "TRANSFER_OUT": TxnType.SWITCH_OUT,
                                "WITHDRAWAL": TxnType.WITHDRAWAL, "INTEREST": TxnType.INTEREST}[kind]
                    record.transactions.append(Txn(day, txn_type, amount=total, note=note))
            if eps_paid > 0.5:
                record.meta["eps"] = {"paid": round(eps_paid, 2), "months": sorted(eps_months)}
            records.append(record)
        return records

    @staticmethod
    def _wage_month(row):
        """'Apr-2023' → '2023-04'; without one, the month the contribution was credited."""
        text = row.text("wage_month", "")
        if not text:
            return row.date().strftime("%Y-%m")
        try:
            return datetime.strptime(text, "%b-%Y").strftime("%Y-%m")
        except ValueError:
            raise row.error(f"'wage_month' is '{text}'; write it like Apr-2023") from None


class PpfImporter(CsvImporter):
    """standard/ppf/FY….csv: from your PPF passbook.

    type: DEPOSIT · INTEREST (credited each 31 March) · WITHDRAWAL · BALANCE (balance on that date)
    """

    key = "ppf"
    title = "PPF"
    columns = ("date", "type", "account", "amount", "note")
    TYPES = {"DEPOSIT", "INTEREST", "WITHDRAWAL", "BALANCE"}

    def build(self, rows, warnings):
        records = []
        for account, group in group_rows(rows, lambda r: r.text("account", "")).items():
            record = Record(kind="ppf", id=f"PPF:{account}", name=f"PPF · {account}" if account else "PPF",
                            asset_class="debt", category="Provident fund")
            for row in group:
                kind = row.choice("type", self.TYPES)
                if kind == "BALANCE":
                    record.valuations.append((row.date(), row.number("amount", required=True)))
                else:
                    record.transactions.append(money(row, kind))
            records.append(record)
        return records


class CashImporter(CsvImporter):
    """standard/cash/FY….csv: cash, as the balance of each bank or savings account. Add a row whenever
    you want to update one."""

    key = "cash"
    title = "Cash"
    columns = ("date", "account", "balance", "note")

    def build(self, rows, warnings):
        records = []
        for account, group in group_rows(rows, lambda r: r.text("account", required=True)).items():
            records.append(Record(kind="cash", id=f"CASH:{account}", name=account, asset_class="cash",
                                  category="Savings account",
                                  valuations=[(row.date(), row.number("balance", required=True)) for row in group]))
        return records


class OtherAssetsImporter(CsvImporter):
    """standard/other/FY….csv: property, crypto, unlisted shares, anything you value by hand.

    type: BUY | SELL | FEE (amount) · INCOME (rent, payouts) · VALUE (what it's worth on that date)
    asset_class: equity | debt | cash | gold | real_estate | other (default other)
    liquidity: liquid | market | locked (default locked)
    """

    key = "other"
    title = "Other assets"
    columns = ("date", "type", "name", "asset_class", "liquidity", "amount", "note")
    TYPES = {"BUY", "SELL", "FEE", "INCOME", "VALUE"}

    def build(self, rows, warnings):
        records = []
        for name, group in group_rows(rows, lambda r: r.text("name", required=True)).items():
            first = group[0]
            asset_class = first.choice("asset_class", {a.value for a in AssetClass}, default="other")
            liquidity = first.choice("liquidity", {l.value for l in Liquidity}, default="locked")
            record = Record(kind="other", id=f"OTHER:{name}", name=name, asset_class=asset_class,
                            category=asset_class.replace("_", " ").capitalize(), meta={"liquidity": liquidity})
            for row in group:
                kind = row.choice("type", self.TYPES)
                if kind == "VALUE":
                    record.valuations.append((row.date(), row.number("amount", required=True)))
                else:
                    record.transactions.append(money(row, "DIVIDEND" if kind == "INCOME" else kind))
            records.append(record)
        return records
