from datetime import date

import pytest

from finance.instruments import carry_switch_costs
from finance.models import Liquidity, TaxClass
from finance.prices import PriceHistory

from .conftest import make, txn

D = date.fromisoformat


class TestUnitHolding:
    def test_fifo_with_stamp_duty_and_stt(self):
        fund = make("mutual_fund", [
            txn("2022-01-01", "BUY", 1000, units=100, price=10),
            txn("2022-01-01", "FEE", 0.05),                       # stamp duty: added to that lot's cost
            txn("2022-06-01", "BUY", 2000, units=100, price=20),
            txn("2023-03-01", "SELL", 4500, units=150, price=30),
            txn("2023-03-01", "FEE", 0.6),                        # STT: taken out of that sale
        ], asset_class="equity")
        first, second = fund.realized
        assert (first.units, first.cost) == (100, pytest.approx(1000.05))
        assert first.proceeds == pytest.approx(3000 - 0.4)
        assert first.term == "LT" and second.term == "ST"
        assert (second.units, second.cost) == (50, pytest.approx(1000))
        assert fund.units == pytest.approx(50) and fund.cost == pytest.approx(1000)
        assert sum(a for _, a in fund.external) == pytest.approx(-1000.05 - 2000 + 4500 - 0.6)

    def test_switches_are_not_new_money(self):
        fund = make("mutual_fund", [txn("2022-01-01", "SWITCH_IN", 500, units=5),
                                    txn("2022-02-01", "SWITCH_OUT", 600, units=5)])
        assert fund.external == []
        assert [a for _, a in fund.flows] == [-500, 600]

    def test_value_uses_latest_of_feed_and_manual_price(self):
        fund = make("mutual_fund", [txn("2024-01-01", "BUY", 1000, units=100)],
                    prices=[(D("2024-06-10"), 12.0)])
        fund.use_price_feed(PriceHistory([(D("2024-06-01"), 11.0), (D("2024-06-05"), 11.5)]))
        assert fund.price_on(D("2024-06-07")) == 11.5   # feed is newer here
        assert fund.price_on(D("2024-06-12")) == 12.0   # the recorded price is newer here
        assert fund.value_on(D("2023-12-31")) == 0
        assert fund.valuation_date() == D("2024-06-10")

    def test_split_undoes_adjusted_feed_for_earlier_dates(self):
        stock = make("stock", [txn("2024-01-01", "BUY", 1000, units=10, price=100),
                               txn("2024-03-01", "SPLIT", ratio=2)])
        stock.use_price_feed(PriceHistory([(D("2024-01-01"), 50.0), (D("2024-04-01"), 55.0)], adjusted=True))
        assert stock.units == 20 and stock.cost == 1000
        assert stock.value_on(D("2024-02-01")) == pytest.approx(10 * 50 * 2)  # 10 real shares at ₹100
        assert stock.value_on(D("2024-04-02")) == pytest.approx(20 * 55)

    def test_trades_restated_for_unlisted_splits_and_bonuses(self):
        # The feed's prices are adjusted ×8 for a later split+bonus that no transaction records.
        stock = make("stock", [txn("2025-04-21", "BUY", 47250, units=10, price=4725),
                               txn("2025-11-03", "BUY", 6000, units=10, price=600)])
        stock.use_price_feed(PriceHistory([(D("2025-04-21"), 589.0), (D("2025-11-03"), 598.0),
                                           (D("2026-12-08"), 583.4)], adjusted=True))
        assert stock.units == pytest.approx(90)                       # 10 × 8 + 10
        assert stock.cost == pytest.approx(53250)                     # rupees unchanged
        assert stock.value_on(D("2025-05-01")) == pytest.approx(80 * 589.0)
        assert stock.value_on(D("2026-12-08")) == pytest.approx(90 * 583.4)
        assert "×8" in stock.transactions[0].note

    def test_bonus_units_cost_nothing(self):
        stock = make("stock", [txn("2024-01-01", "BUY", 1000, units=10), txn("2024-02-01", "BONUS", units=10)])
        assert stock.units == 20 and stock.cost == 1000
        assert stock.lots[1].cost == 0

    def test_no_price_falls_back_to_cost(self):
        nps = make("nps", [txn("2024-01-01", "BUY", 5000, units=100)], meta={"tier": "I"})
        assert nps.value_on(D("2024-02-01")) == 5000
        assert nps.tax_class is TaxClass.EXEMPT and nps.liquidity is Liquidity.LOCKED
        assert nps.deductions() == [(D("2024-01-01"), 5000, "80CCD(1)")]    # your own contribution

    def test_employer_nps_contribution_is_80ccd2(self):
        nps = make("nps", [txn("2024-01-01", "BUY", 5000, units=100, share="employee"),
                           txn("2024-02-01", "BUY", 3000, units=60, share="employer")], meta={"tier": "I"})
        assert [section for _, _, section in nps.deductions()] == ["80CCD(1)", "80CCD(2)"]
        assert make("nps", [txn("2024-01-01", "BUY", 5000, units=100, share="employer")], meta={"tier": "II"}).deductions() == []


class TestBalanceAccount:
    def test_snapshot_plus_later_entries(self):
        epf = make("epf", [txn("2024-01-15", "DEPOSIT", 1000, note="employee"),
                           txn("2024-01-15", "DEPOSIT", 1000, note="employer"),
                           txn("2024-04-15", "DEPOSIT", 500, note="employee")],
                   valuations=[(D("2024-03-31"), 5000.0)])
        assert epf.value_on(D("2024-02-01")) == 2000
        assert epf.value_on(D("2024-05-01")) == 5500
        assert epf.cost_on(D("2024-05-01")) == 2500
        assert [amount for _, amount, _ in epf.deductions()] == [1000, 500]
        assert epf.tax_class is TaxClass.EXEMPT

    def test_opening_balance_counts_as_money_in(self):
        epf = make("epf", [txn("2025-04-30", "DEPOSIT", 9000, note="employee"), txn("2026-03-31", "INTEREST", 32000)],
                   valuations=[(D("2025-03-31"), 400000.0)])
        assert epf.cost_on(D("2026-04-01")) == 409000
        assert epf.value_on(D("2026-04-01")) == 441000
        assert epf.external == [(D("2025-03-31"), -400000), (D("2025-04-30"), -9000)]

    def test_interest_credited_grows_balance_not_money_in(self):
        ppf = make("ppf", [txn("2023-04-01", "DEPOSIT", 150000), txn("2024-03-31", "INTEREST", 10650)])
        assert ppf.value_on(D("2024-04-01")) == 160650
        assert ppf.external == [(D("2023-04-01"), -150000)]

    def test_withdrawal_returns_principal_first(self):
        other = make("other", [txn("2020-01-01", "BUY", 100000), txn("2025-01-01", "SELL", 150000)],
                     asset_class="real_estate")
        (sale,) = other.realized
        assert sale.gain == 50000 and sale.term == "LT"
        assert other.cost_on(D("2025-02-01")) == 0
        assert other.liquidity is Liquidity.LOCKED

    def test_fixed_deposit_compounds_quarterly(self):
        fd = make("fixed_deposit", [txn("2024-01-01", "DEPOSIT", 100000)],
                  meta={"rate": 0.07, "maturity": "2026-01-01", "compounding": "quarterly"})
        assert fd.value_on(D("2023-12-31")) == 0
        assert fd.value_on(D("2024-12-31")) == pytest.approx(100000 * (1 + 0.07 / 4) ** 4, rel=1e-3)
        assert fd.value_on(D("2030-01-01")) == fd.value_on(D("2026-01-01"))  # stops growing at maturity

    def test_closed_fixed_deposit_is_worth_nothing(self):
        fd = make("fixed_deposit", [txn("2024-01-01", "DEPOSIT", 100000), txn("2024-07-01", "WITHDRAWAL", 103000)],
                  meta={"rate": 0.07, "maturity": "2026-01-01"})
        assert fd.value_on(D("2024-08-01")) == 0
        assert not fd.is_active(D("2024-08-01"))

    def test_cash_is_net_worth_not_investment(self):
        bank = make("cash", valuations=[(D("2024-01-01"), 50000.0), (D("2024-06-01"), 80000.0)])
        assert bank.value_on(D("2024-03-01")) == 50000 and bank.cost_on(D("2024-03-01")) == 50000
        assert bank.value_on(D("2024-07-01")) == 80000
        assert bank.external == [] and not bank.counts_in_returns


def test_physical_gold_and_jewellery_are_long_term_after_24_months():
    assert make("gold", meta={"purity": "22K"}).tax_class is TaxClass.UNLISTED
    ring = make("jewellery", [txn("2023-05-01", "BUY", 60000, units=10), txn("2025-06-01", "SELL", 90000, units=10)],
                meta={"metal": "gold", "purity": "22K"})
    assert ring.tax_class is TaxClass.UNLISTED and ring.realized[0].term == "LT"


def test_debt_fund_lots_bought_after_april_2023_are_slab():
    fund = make("mutual_fund", [txn("2023-05-01", "BUY", 1000, units=10), txn("2026-06-01", "SELL", 1300, units=10)],
                asset_class="debt", category="Debt")
    assert fund.realized[0].term == "ST"


def test_liquid_fund_counts_as_liquid():
    assert make("mutual_fund", asset_class="debt", category="Liquid").liquidity is Liquidity.LIQUID


class TestSwitchesThatArentSales:
    """NPS scheme changes and EPF transfers book no gain; their cost moves into the receiving holding."""

    def test_nps_switch_carries_cost(self):
        e = make("nps", [txn("2024-01-01", "BUY", 1000, units=100), txn("2025-01-10", "SWITCH_OUT", 1500, units=100)],
                 meta={"tier": "I"})
        c = make("nps", [txn("2025-01-14", "SWITCH_IN", 1500, units=50)], meta={"tier": "I"})
        carry_switch_costs([e, c])
        assert e.realized == [] and e.moved_out == [(D("2025-01-10"), 1500, 1000)]
        assert c.cost == pytest.approx(1000)          # the 500 gain is still on paper, in Scheme C

    def test_chain_and_split(self):
        e = make("nps", [txn("2024-01-01", "BUY", 1000, units=100), txn("2024-06-03", "SWITCH_OUT", 1200, units=100)],
                 meta={"tier": "I"})
        c = make("nps", [txn("2024-06-05", "SWITCH_IN", 1200, units=60), txn("2024-09-01", "BUY", 500, units=25),
                         txn("2025-01-03", "SWITCH_OUT", 2000, units=85)], meta={"tier": "I"})
        g = make("nps", [txn("2025-01-07", "SWITCH_IN", 1500, units=40)], meta={"tier": "I"})
        a = make("nps", [txn("2025-01-07", "SWITCH_IN", 500, units=20)], meta={"tier": "I"})
        carry_switch_costs([e, c, g, a])
        assert c.moved_out == [(D("2025-01-03"), 2000, pytest.approx(1500))]   # carried 1000 + bought 500
        assert (g.cost, a.cost) == (pytest.approx(1125), pytest.approx(375))    # split by amount
        assert sum(r.gain for inst in (e, c, g, a) for r in inst.realized) == 0

    def test_epf_transfer_in_recorded_before_the_transfer_out(self):
        old = make("epf", [txn("2023-01-01", "DEPOSIT", 8000, note="employee"), txn("2024-03-31", "INTEREST", 2000),
                           txn("2024-05-07", "SWITCH_OUT", 10000)])
        new = make("epf", [txn("2024-04-01", "SWITCH_IN", 9500), txn("2025-03-01", "SWITCH_IN", 500)])
        carry_switch_costs([old, new])
        assert old.realized == []
        assert new.cost_on(D("2025-03-02")) == pytest.approx(8000)   # all of the old account's cost, late top-up too

    def test_mutual_fund_switch_is_a_sale(self):
        a = make("mutual_fund", [txn("2024-01-01", "BUY", 1000, units=100), txn("2025-01-10", "SWITCH_OUT", 1500, units=100)])
        b = make("mutual_fund", [txn("2025-01-10", "SWITCH_IN", 1500, units=10)])
        carry_switch_costs([a, b])
        assert a.realized[0].gain == pytest.approx(500) and b.cost == pytest.approx(1500)
