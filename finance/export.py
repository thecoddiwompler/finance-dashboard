"""Everything the dashboard shows, as one JSON file to analyse elsewhere (an LLM, a spreadsheet),
with the conventions needed to read it. Local file paths are left out: they say nothing about the
money, and they name your user account."""

from datetime import datetime

from . import analytics

CONVENTIONS = [
    "Amounts are Indian rupees (INR). Dates are YYYY-MM-DD. A financial year (FY) runs 1 April to 31 March: "
    "'FY 2025-26' is April 2025 to March 2026.",
    "Rates are fractions a year (xirr 0.092 = 9.2% a year). Fields ending in _pct, weight and share are "
    "percentages (0-100).",
    "summary.value is everything, cash included. invest_value and invest_cost leave cash out, and so do all "
    "returns, XIRR, money in/out and the timelines: cash isn't an investment (counts_in_returns false).",
    "cost is what was paid for what is held now (units matched oldest-first, FIFO). unrealized = value - cost, "
    "a gain on paper. realized = gains booked by selling. income = dividends and credited interest.",
    "money_in and money_out are money that crossed into or out of the investments, netted per day within each "
    "instrument type, so a same-day sell-and-rebuy isn't new money. Moves between your own holdings don't count. "
    "net_invested = money_in - money_out; lifetime_gain = invest_value - net_invested.",
    "transactions[].amount is always positive; type gives the direction. BUY, DEPOSIT: money in. SELL, "
    "WITHDRAWAL: money out. SWITCH_IN, SWITCH_OUT: moves between your own holdings. DIVIDEND, INTEREST: income. "
    "FEE: charges. BONUS, SPLIT: change units, not money.",
    "Changing NPS scheme or moving EPF between employers isn't a sale: it books no gain, and its cost moves "
    "with the money. Mutual fund switches are sales.",
    "holdings are open positions; exited are closed ones (moved true: switched or transferred, not sold). "
    "lt_share is the % of a holding's units held long enough for long-term tax; lt_gain is the gain on those "
    "units.",
    "tax applies Indian capital-gains rules for sales from 23 Jul 2024: listed equity is long-term after 12 "
    "months, LTCG taxed 12.5% above Rs 1.25 lakh a year, STCG 20%. Debt funds bought from April 2023 and FD "
    "interest are taxed at the slab rate. Deductions per FY follow the tax regime in settings "
    "(new_regime_from): in a new-regime year only the employer's NPS contribution (80CCD(2)) counts. "
    "These are estimates.",
    "by_kind has one entry per instrument type, with the summary's fields plus: timeline (weekly value, cost and "
    "benchmark), monthly flows, allocation, by_fy (year by year) and, for EPF, pension. pension (EPS) is paid in "
    "by employers and counted in no value: a monthly pension needs 10 years of service.",
    "benchmark replays the exact cash flows into a Nifty 50 index fund; fd replays them into a 7% FD. "
    "discipline describes investing habits over the last 12 months.",
    "Prices: mutual fund NAVs from AMFI's daily NAV file, stocks from Yahoo Finance, gold and silver from IBJA. FDs are valued "
    "by compounding their rate quarterly. as_of is the valuation date.",
]


def build(paths, now=None):
    now = now or datetime.now()
    portfolio = analytics.analyze(paths)
    portfolio.pop("data_dir", None)
    portfolio.get("settings", {}).pop("file", None)
    return {"about": {"what": "A personal investment portfolio, exported from a local finance dashboard.",
                      "exported_at": now.isoformat(timespec="seconds"), "currency": "INR",
                      "conventions": CONVENTIONS},
            "portfolio": portfolio}
