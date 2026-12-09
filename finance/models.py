"""Plain data types shared by importers, instruments and analytics."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum


class TxnType(StrEnum):
    BUY = "BUY"                              # units bought, or money put into a balance account
    SELL = "SELL"
    SWITCH_IN = "SWITCH_IN"                  # moved in from another of your holdings: not new money
    SWITCH_OUT = "SWITCH_OUT"
    DEPOSIT = "DEPOSIT"                      # balance accounts: contribution
    WITHDRAWAL = "WITHDRAWAL"
    DIVIDEND = "DIVIDEND"                    # income paid out to you (dividend, rent)
    DIVIDEND_REINVEST = "DIVIDEND_REINVEST"
    INTEREST = "INTEREST"                    # unit holdings: paid out (SGB). Balance accounts: credited inside (EPF, PPF)
    BONUS = "BONUS"                          # free units at zero cost
    SPLIT = "SPLIT"                          # every unit becomes `ratio` units
    FEE = "FEE"                              # paid on top: stamp duty, STT, brokerage


class AssetClass(StrEnum):
    EQUITY = "equity"
    DEBT = "debt"
    CASH = "cash"
    GOLD = "gold"
    REAL_ESTATE = "real_estate"
    OTHER = "other"


class Liquidity(StrEnum):
    LIQUID = "liquid"      # money in hand within days at no cost: bank, liquid funds, FDs
    MARKET = "market"      # sellable, but at market price
    LOCKED = "locked"      # retirement accounts, property


class TaxClass(StrEnum):
    EQUITY = "equity"      # listed shares and equity funds (s.112A): LT after 12 months, ₹1.25L exemption
    DEBT = "debt"          # debt funds: slab if bought from 1 Apr 2023, else LT after 24 months
    LISTED = "listed"      # other listed securities (gold ETFs, SGBs): LT after 12 months
    UNLISTED = "unlisted"  # physical gold, property, other assets: LT after 24 months
    SLAB = "slab"          # always income at your slab rate: FD interest
    EXEMPT = "exempt"      # EPF, PPF, NPS Tier I


@dataclass
class Txn:
    date: date
    type: TxnType
    amount: float = 0.0              # rupees, always positive; `type` gives the direction
    units: float | None = None
    price: float | None = None
    ratio: float | None = None       # SPLIT only
    note: str = ""
    share: str = ""                  # whose contribution, "employee" or "employer" (NPS): decides the deduction

    @classmethod
    def from_dict(cls, d):
        def opt(key):
            return float(d[key]) if d.get(key) is not None else None
        return cls(date=date.fromisoformat(d["date"]), type=TxnType(d["type"]), amount=float(d.get("amount") or 0),
                   units=opt("units"), price=opt("price"), ratio=opt("ratio"), note=d.get("note") or "",
                   share=d.get("share") or "")

    def to_dict(self):
        out = {"date": self.date.isoformat(), "type": self.type.value, "amount": round(self.amount, 2)}
        for key in ("units", "price", "ratio"):
            if getattr(self, key) is not None:
                out[key] = getattr(self, key)
        for key in ("note", "share"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        return out


@dataclass
class Record:
    """An instrument as stored in the ledger: what it is, plus its raw history."""
    kind: str
    id: str
    name: str
    asset_class: str | None = None
    category: str | None = None
    provider: str | None = None
    meta: dict = field(default_factory=dict)
    transactions: list[Txn] = field(default_factory=list)
    prices: list[tuple[date, float]] = field(default_factory=list)      # observed unit prices: NAV, share price, ₹/gram
    valuations: list[tuple[date, float]] = field(default_factory=list)  # observed balances or values

    @classmethod
    def from_dict(cls, d):
        return cls(kind=d["kind"], id=d["id"], name=d["name"], asset_class=d.get("asset_class"),
                   category=d.get("category"), provider=d.get("provider"), meta=d.get("meta") or {},
                   transactions=[Txn.from_dict(t) for t in d.get("transactions", [])],
                   prices=[(date.fromisoformat(day), float(v)) for day, v in d.get("prices", [])],
                   valuations=[(date.fromisoformat(day), float(v)) for day, v in d.get("valuations", [])])

    def to_dict(self):
        return {"kind": self.kind, "id": self.id, "name": self.name, "asset_class": self.asset_class,
                "category": self.category, "provider": self.provider, "meta": self.meta,
                "transactions": [t.to_dict() for t in self.transactions],
                "prices": [[day.isoformat(), v] for day, v in sorted(self.prices)],
                "valuations": [[day.isoformat(), v] for day, v in sorted(self.valuations)]}


@dataclass
class Lot:
    date: date
    units: float
    cost: float


@dataclass
class Realized:
    """One lot (or part of one) sold."""
    name: str
    tax_class: TaxClass
    bought: date
    sold: date
    units: float
    cost: float
    proceeds: float
    term: str | None   # "LT", "ST", or None when not taxed as capital gains

    @property
    def gain(self):
        return self.proceeds - self.cost
