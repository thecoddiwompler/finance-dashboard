from ..models import Record, Txn, TxnType
from .base import CsvImporter, group_rows

UNIT_TYPES = {"BUY", "SELL", "SWITCH_IN", "SWITCH_OUT", "FEE"}


class NpsImporter(CsvImporter):
    """standard/nps/FY….csv: one row per scheme transaction, NAV or balance.

    type: BUY (a contribution; share: employee or employer) · SELL (a withdrawal)
          SWITCH_IN | SWITCH_OUT (units moving between your own schemes: fund-manager or allocation
          changes, mergers, dormancy moves) · FEE (charges, taken by cancelling units)
          — all with units, price (NAV) and amount
          PRICE (price: a NAV) · BALANCE (units: the statement's balance, checked against the running total)
    scheme names the holding (e.g. "Alpha Scheme E · Tier I Direct"); scheme_class is E, C, G or A
    for the classic schemes. tier is I or II.
    """

    key = "nps"
    title = "NPS"
    columns = ("date", "type", "tier", "scheme", "scheme_title", "fund_manager", "scheme_class", "plan",
               "asset_class", "category", "share", "units", "price", "amount", "note")
    TYPES = UNIT_TYPES | {"PRICE", "BALANCE"}

    def build(self, rows, warnings):
        groups = group_rows(rows, lambda r: (r.choice("tier", {"I", "II"}), r.text("scheme", required=True)))
        records = []
        for (tier, scheme), group in groups.items():
            first = group[0]
            letter = first.text("scheme_class")
            if letter and letter not in ("E", "C", "G", "A"):
                raise first.error(f"'scheme_class' is {letter!r}; expected E, C, G, A or empty")
            manager = first.text("fund_manager")
            record = Record(kind="nps", id=f"NPS:{tier}:{first.text('scheme_title') or scheme}", name=scheme,
                            asset_class=first.choice("asset_class", {"equity", "debt", "other"}),
                            category=first.text("category", required=True), provider=manager,
                            meta={"tier": tier, **({"scheme": letter} if letter else {})})
            prices, held = set(), 0.0
            for row in group:
                kind = row.choice("type", self.TYPES)
                if kind == "BALANCE":
                    balance = row.number("units", required=True)
                    if abs(balance - held) > 0.001:
                        warnings.append(f"{scheme}: {held:.4f} units on {row.date()}, but the balance row says {balance:.4f}.")
                        held = balance
                    continue
                price = row.number("price", required=kind == "PRICE")
                if price:
                    prices.add((row.date(), price))
                if kind == "PRICE":
                    continue
                # Every contribution says whose it is: it decides the deduction (80CCD(1) or 80CCD(2)).
                share = row.choice("share", {"employee", "employer"}) if kind == "BUY" else ""
                units = row.number("units", required=True)
                record.transactions.append(Txn(row.date(), TxnType(kind), amount=row.number("amount", required=True),
                                               units=units, price=price, note=row.text("note", ""), share=share))
                held += units if kind in ("BUY", "SWITCH_IN") else -units
            record.prices = sorted(prices)
            records.append(record)
        return records
