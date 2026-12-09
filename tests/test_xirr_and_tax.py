from datetime import date

import pytest

from finance import tax
from finance.models import TaxClass
from finance.xirr import xirr


def test_xirr_one_year_ten_percent():
    assert xirr([(date(2024, 1, 1), -1000), (date(2025, 1, 1), 1100)]) == pytest.approx(0.0997, abs=1e-3)


def test_xirr_undefined_without_both_directions():
    assert xirr([(date(2024, 1, 1), -1000), (date(2025, 1, 1), -100)]) is None
    assert xirr([]) is None


def test_equity_long_term_after_twelve_months():
    bought = date(2024, 1, 1)
    assert tax.term(TaxClass.EQUITY, bought, date(2024, 12, 31)) == "ST"  # 365 days
    assert tax.term(TaxClass.EQUITY, bought, date(2025, 1, 1)) == "LT"    # 366 days


def test_debt_bought_from_april_2023_is_always_slab():
    assert tax.term(TaxClass.DEBT, date(2023, 4, 1), date(2028, 1, 1)) == "ST"
    assert tax.long_term_from(TaxClass.DEBT, date(2023, 4, 1)) is None


def test_older_debt_holding_period_depends_on_sale_date():
    bought = date(2022, 1, 1)
    assert tax.term(TaxClass.DEBT, bought, date(2024, 6, 1)) == "ST"   # before Budget 2024: needs 36 months
    assert tax.term(TaxClass.DEBT, bought, date(2024, 8, 1)) == "LT"   # after: 24 months is enough


def test_exempt_and_slab():
    assert tax.term(TaxClass.EXEMPT, date(2020, 1, 1), date(2025, 1, 1)) is None
    assert tax.term(TaxClass.SLAB, date(2020, 1, 1), date(2025, 1, 1)) == "ST"


def test_financial_year():
    assert tax.fy_start(date(2026, 3, 31)) == 2025
    assert tax.fy_start(date(2026, 4, 1)) == 2026
    assert tax.fy_label(2026) == "FY 2026-27"


def test_new_regime_keeps_only_the_employers_nps_deduction():
    assert all(tax.allowed(section, "old") for section in ("80C", "80CCD(1)", "80CCD(2)"))
    assert [s for s in ("80C", "80CCD(1)", "80CCD(2)") if tax.allowed(s, "new")] == ["80CCD(2)"]
