from ..models import AssetClass, TaxClass
from .base import UnitHolding


class Jewellery(UnitHolding):
    """A piece of jewellery, held in grams of one metal (meta.metal) and purity. Gold, silver and platinum
    are valued at IBJA's daily rate for that fineness (meta.price_feed), or a later PRICE row. Other pieces
    (a watch) are held in pieces rather than grams (meta.unit) and valued only from PRICE rows. IBJA rates
    leave out making charges and GST, so the gain is against what the metal would fetch. Long-term for
    tax after 24 months."""

    kind = "jewellery"
    label = "Jewellery"
    default_asset_class = AssetClass.OTHER

    @property
    def unit(self):
        return self.meta.get("unit", "g")

    @property
    def tax_class(self):
        return TaxClass.UNLISTED
