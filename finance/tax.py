"""Indian capital-gains rules. Re-check these after every Budget."""

from datetime import date, timedelta

from .models import TaxClass

BUDGET_2024 = date(2024, 7, 23)          # new holding periods and rates apply to sales from this date
SPECIFIED_DEBT_FROM = date(2023, 4, 1)   # debt fund units bought from here are taxed at slab
EQUITY_LTCG_EXEMPTION = 125_000          # per financial year, s.112A
EQUITY_LTCG_RATE = 0.125
EQUITY_STCG_RATE = 0.20

# The new regime (s.115BAC, the default from FY 2023-24) drops almost every deduction. Of the ones
# tracked here it keeps only 80CCD(2), your employer's NPS contribution.
NEW_REGIME_DEDUCTIONS = {"80CCD(2)"}

_LONG_TERM_DAYS = {  # (before Budget 2024, from Budget 2024)
    TaxClass.EQUITY: (365, 365),
    TaxClass.LISTED: (1095, 365),
    TaxClass.DEBT: (1095, 730),
    TaxClass.UNLISTED: (1095, 730),
}


def term(tax_class, bought, sold):
    """'LT' or 'ST' for a sale, or None when the gain isn't taxed as a capital gain."""
    if tax_class is TaxClass.EXEMPT:
        return None
    if tax_class is TaxClass.SLAB or (tax_class is TaxClass.DEBT and bought >= SPECIFIED_DEBT_FROM):
        return "ST"
    before, after = _LONG_TERM_DAYS[tax_class]
    return "LT" if (sold - bought).days > (after if sold >= BUDGET_2024 else before) else "ST"


def long_term_from(tax_class, bought):
    """First day a sale would count as long-term under current rules, or None if it never will."""
    if tax_class not in _LONG_TERM_DAYS or (tax_class is TaxClass.DEBT and bought >= SPECIFIED_DEBT_FROM):
        return None
    return bought + timedelta(days=_LONG_TERM_DAYS[tax_class][1] + 1)


def regime(fy_start_year, new_regime_from):
    """'new' or 'old' for a financial year, given the first new-regime year (None: never) from settings."""
    return "new" if new_regime_from is not None and fy_start_year >= new_regime_from else "old"


def allowed(section, regime):
    """Whether a deduction (80C, 80CCD(1), 80CCD(2)) can be claimed under the 'old' or 'new' regime."""
    return regime == "old" or section in NEW_REGIME_DEDUCTIONS


def fy_start(day):
    return day.year if day.month >= 4 else day.year - 1


def fy_label(start_year):
    return f"FY {start_year}-{(start_year + 1) % 100:02d}"
