from ..models import AssetClass, TaxClass
from .base import UnitHolding


class Gold(UnitHolding):
    """Physical gold of one purity (e.g. 22K), held in grams. Valued at IBJA's daily benchmark rate
    for that fineness (meta.price_feed), or a later PRICE row; long-term for tax after 24 months."""

    kind = "gold"
    label = "Gold"
    default_asset_class = AssetClass.GOLD
    unit = "g"

    @property
    def tax_class(self):
        return TaxClass.UNLISTED
