from ..models import Record, Txn, TxnType
from .base import CsvImporter


class FixedDepositImporter(CsvImporter):
    """standard/fixed_deposits/FY….csv: one row per event, for cumulative FDs (interest paid at maturity).

    type: DEPOSIT (amount: principal; rate: e.g. 7.1 or 0.071; maturity_date)
          MATURITY (amount: principal returned; interest: interest received; maturity_date: the FD's,
          as on its DEPOSIT row, which identifies it). Use MATURITY for breaking an FD early too.
    Until it matures, an FD is valued by compounding its rate quarterly.
    """

    key = "fixed_deposits"
    title = "Fixed deposits"
    columns = ("date", "type", "amount", "interest", "rate", "maturity_date", "note")
    TYPES = {"DEPOSIT", "MATURITY"}

    def build(self, rows, warnings):
        records, open_fds = [], []
        for row in rows:
            kind, day = row.choice("type", self.TYPES), row.date()
            principal, maturity = row.number("amount", required=True), row.date("maturity_date")
            if principal <= 0:
                raise row.error("'amount' must be positive")
            if kind == "DEPOSIT":
                rate = row.number("rate", required=True)
                if maturity <= day:
                    raise row.error("'maturity_date' must be after the deposit date")
                record = Record(
                    kind="fixed_deposit", id=f"FD:{day}:{principal:.0f}:{maturity}:{len(records) + 1}",
                    name=row.text("note") or f"FD · {day.day} {day:%b %Y}", asset_class="debt",
                    category="Fixed deposit", transactions=[Txn(day, TxnType.DEPOSIT, amount=principal)],
                    meta={"rate": rate / 100 if rate > 1 else rate, "maturity": maturity.isoformat(),
                          "compounding": "quarterly"})
                records.append(record)
                open_fds.append(record)
                continue
            match = next((r for r in open_fds if r.meta["maturity"] == maturity.isoformat()
                          and abs(r.transactions[0].amount - principal) < 0.5), None)
            if match is None:
                raise row.error(f"no open FD of {principal:,.0f} maturing {maturity} to close; "
                                "check amount and maturity_date against its DEPOSIT row")
            interest = row.number("interest", required=True)
            if interest < 0:
                raise row.error("'interest' can't be negative")
            match.transactions.append(Txn(day, TxnType.WITHDRAWAL, amount=principal + interest,
                                          note=f"Principal {principal:,.0f} + interest {interest:,.2f}"))
            open_fds.remove(match)
        return records
