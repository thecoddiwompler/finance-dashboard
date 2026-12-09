from ..models import Record, Txn, TxnType
from ..prices import IBJA_FINENESS
from .base import CsvImporter, group_rows

# Purity as people write it → the fineness IBJA publishes a daily rate for.
FINENESS = {"24K": "999", "22K": "916", "18K": "750", "14K": "585", **{f: f for f in IBJA_FINENESS}}


class GoldImporter(CsvImporter):
    """standard/gold/FY….csv: one row per purchase, sale or price, per purity.

    type: BUY | SELL (total_weight in grams, price_per_gram; units = number of pieces, optional)
          PRICE (price_per_gram: a rate you want to use; optional, today's IBJA rate is fetched)
    purity: 24K, 22K, 18K, 14K, or a fineness (999, 995, 916, 750, 585). Each is its own holding.
    """

    key = "gold"
    title = "Gold"
    columns = ("date", "type", "purity", "units", "price_per_gram", "total_weight", "note")
    TYPES = {"BUY", "SELL", "PRICE"}

    def build(self, rows, warnings):
        records = []
        for purity, group in group_rows(rows, lambda r: r.text("purity", required=True).upper()).items():
            fineness = FINENESS.get(purity)
            if not fineness:
                warnings.append(f"Gold · {purity}: no daily rate is published for this purity, so add PRICE rows "
                                f"to value it (rates are fetched for {', '.join(FINENESS)}).")
            record = Record(kind="gold", id=f"GOLD:{purity}", name=f"Gold · {purity}", asset_class="gold",
                            category="Physical gold",
                            meta={"purity": purity, "price_feed": {"kind": "ibja", "code": fineness} if fineness else None})
            for row in group:
                kind = row.choice("type", self.TYPES)
                price = row.number("price_per_gram", required=True)
                if kind == "PRICE":
                    record.prices.append((row.date(), price))
                    continue
                grams = row.number("total_weight", required=True)
                if grams <= 0 or price <= 0:
                    raise row.error("'total_weight' and 'price_per_gram' must be positive")
                pieces = row.number("units")
                note = " · ".join(filter(None, [f"{pieces:g} piece(s)" if pieces else "", row.text("note", "")]))
                record.transactions.append(Txn(row.date(), TxnType(kind), amount=grams * price, units=grams,
                                               price=price, note=note))
            records.append(record)
        return records
