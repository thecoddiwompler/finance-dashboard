from ..models import Record, Txn, TxnType
from .base import CsvImporter, group_rows
from .rows import money, trade

YAHOO_SUFFIX = {"NSE": ".NS", "BSE": ".BO"}


class StocksImporter(CsvImporter):
    """standard/stocks/FY….csv: one row per trade, corporate action or price.

    type: BUY | SELL (units, price; amount defaults to units × price) · DIVIDEND | FEE (amount)
          BONUS (units received) · SPLIT (ratio: new units per old unit) · PRICE (price; optional)
    Rows replay in (date, time) order. A company is matched by isin, so its NSE and BSE symbols
    combine; without an isin, by exchange and symbol. Splits and bonuses you don't record are worked
    out from the price history (see Stock).
    """

    key = "stocks"
    title = "Stocks & ETFs"
    columns = ("date", "time", "type", "isin", "symbol", "exchange", "series", "units", "price", "amount",
               "ratio", "trade_id", "order_id", "note")
    TYPES = {"BUY", "SELL", "DIVIDEND", "FEE", "BONUS", "SPLIT", "PRICE"}

    def build(self, rows, warnings):
        rows = sorted(rows, key=lambda r: (r.date(), r.text("time", "")))  # same-day trades in execution order

        def company(row):
            return row.text("isin") or f"{row.choice('exchange', set(YAHOO_SUFFIX))}:{row.text('symbol', required=True).upper()}"

        records = []
        for key, group in group_rows(rows, company).items():
            symbols = {}  # the same company can trade under different NSE and BSE symbols
            for row in group:
                symbols.setdefault(row.choice("exchange", set(YAHOO_SUFFIX)), row.text("symbol", required=True).upper())
            exchange = "NSE" if "NSE" in symbols else "BSE"
            isin = group[0].text("isin")
            record = Record(kind="stock", id=key, name=symbols[exchange], asset_class="equity", category="Stocks",
                            provider=", ".join(sorted(symbols)),
                            meta={"isin": isin, "symbols": symbols,
                                  "price_feed": {"kind": "yahoo", "code": symbols[exchange] + YAHOO_SUFFIX[exchange]}})
            held = 0.0
            for row in group:
                kind = row.choice("type", self.TYPES)
                if kind == "PRICE":
                    record.prices.append((row.date(), row.number("price", required=True)))
                elif kind in ("BUY", "SELL"):
                    txn = trade(row, kind)
                    record.transactions.append(txn)
                    held += txn.units if kind == "BUY" else -txn.units
                    if held < -1e-6:
                        warnings.append(f"{record.name}: sold more than bought by {txn.date:%d %b %Y}. "
                                        "Shares from an IPO, a transfer or an earlier year may be missing.")
                        held = 0.0
                elif kind == "BONUS":
                    units = row.number("units", required=True)
                    record.transactions.append(Txn(row.date(), TxnType.BONUS, units=units, note=row.text("note", "")))
                    held += units
                elif kind == "SPLIT":
                    ratio = row.number("ratio", required=True)
                    if ratio <= 0:
                        raise row.error("'ratio' must be positive")
                    record.transactions.append(Txn(row.date(), TxnType.SPLIT, ratio=ratio, note=row.text("note", "")))
                    held *= ratio
                else:
                    record.transactions.append(money(row, kind))
            records.append(record)
        return records
