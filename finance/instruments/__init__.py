"""Instrument types. To add one: subclass UnitHolding or BalanceAccount, register it here,
and write an importer for it in finance/importers/."""

from .base import BalanceAccount, Instrument, UnitHolding, carry_switch_costs
from .cash import Cash
from .fixed_deposit import FixedDeposit
from .gold import Gold
from .jewellery import Jewellery
from .mutual_fund import MutualFund
from .nps import NPSScheme
from .other import OtherAsset
from .provident_fund import EPF, PPF
from .stock import Stock

# Dashboard order for grouping
INSTRUMENT_TYPES = {cls.kind: cls for cls in (MutualFund, Stock, NPSScheme, EPF, PPF, FixedDeposit, Gold, Jewellery,
                                              Cash, OtherAsset)}


def from_record(record):
    try:
        return INSTRUMENT_TYPES[record.kind](record)
    except KeyError:
        raise ValueError(f"Unknown instrument kind {record.kind!r} for {record.name}") from None


__all__ = ["INSTRUMENT_TYPES", "BalanceAccount", "Instrument", "UnitHolding", "carry_switch_costs", "from_record"]
