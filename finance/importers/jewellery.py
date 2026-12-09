import re

from ..models import Record, Txn, TxnType
from ..prices import ibja_code
from .base import CsvImporter, group_rows
from .gold import FINENESS as GOLD_FINENESS

METALS = {"gold": "Gold", "silver": "Silver", "platinum": "Platinum", "other": "Other"}   # sub-folder → label
WEIGHED = ("date", "type", "item", "purity", "units", "price", "total_weight", "note")
OTHER = ("date", "type", "item", "units", "price", "note")


def fineness(metal, purity):
    """The fineness to look up a daily rate for, or None. Gold also takes karats (22K); any metal takes
    a three-digit fineness (925), which is scaled from 999 when IBJA doesn't quote it."""
    if metal == "gold" and purity in GOLD_FINENESS:
        return GOLD_FINENESS[purity]
    return purity if re.fullmatch(r"\d{3}", purity) and purity != "000" else None


class JewelleryImporter(CsvImporter):
    """standard/jewellery/<metal>/FY….csv, a folder each for gold, silver, platinum and other (watches,
    diamonds, anything without a daily rate): one row per purchase, sale or price of a piece.

    type: BUY | SELL · PRICE (what it's worth today; needed for other)
    item: what it is (Necklace, Watch). Rows with the same item (and purity) are one holding.
    purity: gold as 24K, 22K, 18K, 14K or a fineness; silver and platinum as a fineness (999, 925, 950).
            Rates are fetched from IBJA.
    total_weight: grams, for the metals.
    units: number of pieces. Other pieces are counted in these (default 1) and have no purity or weight.
    price: per gram for the metals, per piece for other. As paid, making charges and GST included.
    """

    key = "jewellery"
    title = "Jewellery"
    parts = {"gold": WEIGHED, "silver": WEIGHED, "platinum": WEIGHED, "other": OTHER}
    TYPES = {"BUY", "SELL", "PRICE"}

    def build(self, rows, warnings):
        def key(row):
            metal = row.path.parent.name
            return metal, row.text("item", ""), row.text("purity", "", required=metal != "other").upper()

        records = []
        for (metal, item, purity), group in group_rows(rows, key).items():
            label = METALS[metal]
            name = item or (f"{purity} {metal}" if metal != "other" else "Other jewellery")
            feed = None
            if metal != "other":
                found = fineness(metal, purity)
                if found:
                    feed = {"kind": "ibja", "code": ibja_code(metal, found)}
                else:
                    warnings.append(f"Jewellery · {name}: purity {purity!r} isn't one a daily {label.lower()} rate can "
                                    f"be found for, so add PRICE rows to value it.")
            record = Record(kind="jewellery", id=f"JEWELLERY:{metal.upper()}:{purity}:{item}", name=name,
                            asset_class="gold" if metal == "gold" else "other", category=label, provider=purity or None,
                            meta={"metal": metal, "purity": purity, "price_feed": feed})
            by_piece = metal == "other"
            for row in group:
                kind = row.choice("type", self.TYPES)
                price = row.number("price", required=True)
                if kind == "PRICE":
                    record.prices.append((row.date(), price))
                    continue
                pieces = row.number("units")
                quantity = (1 if pieces is None else pieces) if by_piece else row.number("total_weight", required=True)
                if quantity <= 0 or price <= 0:
                    raise row.error(f"'{'units' if by_piece else 'total_weight'}' and 'price' must be positive")
                note = row.text("note", "")
                if pieces and not by_piece:
                    note = " · ".join(filter(None, [f"{pieces:g} piece(s)", note]))
                record.transactions.append(Txn(row.date(), TxnType(kind), amount=quantity * price, units=quantity,
                                               price=price, note=note))
            record.meta["unit"] = "piece" if by_piece else "g"
            records.append(record)
        return records
