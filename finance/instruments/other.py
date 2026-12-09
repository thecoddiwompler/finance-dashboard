from ..models import AssetClass, Liquidity, TaxClass
from .base import BalanceAccount


class OtherAsset(BalanceAccount):
    """Anything valued by hand: property, crypto, unlisted shares, a business stake.

    Set asset_class per asset; meta.liquidity defaults to locked.
    """

    kind = "other"
    label = "Other assets"
    default_asset_class = AssetClass.OTHER
    default_liquidity = Liquidity.LOCKED

    @property
    def tax_class(self):
        return TaxClass.UNLISTED

    def note(self, as_of):
        if not self.valuations:
            return "At cost"
        day = self.valuations[-1][0]
        return f"Valued on {day.day} {day:%b %Y}"
