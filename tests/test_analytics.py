"""End to end: standard CSVs → import → ledger → analytics, with made-up numbers and no network."""

import json
import time
from datetime import date

import pytest

from finance import analytics, ledger, prices, tax
from finance.__main__ import main
from finance.importers import BY_KEY
from finance.web import create_app

TODAY = date(2026, 12, 8)


def import_all(paths, *keys):
    for key in keys:
        importer = BY_KEY[key]
        files = importer.find(paths.standard)
        ledger.write(paths, importer, importer.read(files), files)


def stock(day, kind, symbol, units="", price=""):
    return {"date": day, "type": kind, "symbol": symbol, "exchange": "NSE", "units": units, "price": price}


@pytest.fixture
def portfolio(paths, write_rows):
    write_rows("stocks", "FY2022-23", [stock("2023-01-02", "BUY", "AAA", "100", "100")])
    write_rows("stocks", "FY2023-24", [stock("2024-01-02", "BUY", "BBB", "10", "100")])
    write_rows("stocks", "FY2026-27", [
        stock("2026-04-06", "SELL", "BBB", "10", "200"), stock("2026-04-06", "BUY", "BBB", "10", "200"),
        stock("2026-06-02", "BUY", "AAA", "100", "150"),
        stock("2026-12-07", "PRICE", "AAA", price="200"), stock("2026-12-07", "PRICE", "BBB", price="250")])
    write_rows("cash", "FY2026-27", [{"date": "2026-12-01", "account": "Savings", "balance": "200000"}])
    write_rows("epf", "FY2025-26", [
        {"date": "2025-04-30", "type": "CONTRIBUTION", "account": "Employer", "employee": "100000", "employer": "0"},
        {"date": "2026-03-31", "type": "INTEREST", "account": "Employer", "employee": "8000", "employer": "0"},
        {"date": "2026-03-31", "type": "CLOSING_BALANCE", "account": "Employer", "employee": "108000", "employer": "0"}])
    import_all(paths, "stocks", "cash", "epf")
    return analytics.analyze(paths, today=TODAY)


def test_summary(portfolio):
    s = portfolio["summary"]
    # AAA 200 × 200 + BBB 10 × 250 + EPF 108,000 + cash 200,000
    assert s["value"] == pytest.approx(40000 + 2500 + 108000 + 200000)
    assert s["invest_value"] == pytest.approx(40000 + 2500 + 108000)   # cash isn't an investment
    assert s["invest_cost"] == pytest.approx(10000 + 15000 + 2000 + 100000)
    assert s["liquid_value"] == pytest.approx(200000)                   # EPF is locked
    assert portfolio["as_of"] == "2026-12-07"
    assert [k["kind"] for k in portfolio["kinds"]] == ["stock", "epf", "cash"]


def test_same_day_sell_and_rebuy_is_not_new_money(portfolio):
    s = portfolio["summary"]
    assert s["money_in"] == pytest.approx(10000 + 15000 + 1000 + 100000)  # BBB's 2,000 round trip nets to zero
    assert s["money_out"] == 0


def test_prices_are_refreshed_for_holdings_only(paths, write_rows, monkeypatch):
    # A sold holding's prices change nothing now, and some are gone from Yahoo for good (delisted)
    write_rows("stocks", "FY2024-25", [stock("2024-05-02", "BUY", "OLD", "1", "100"),
                                       stock("2024-05-02", "BUY", "NEW", "1", "100"),
                                       stock("2024-06-03", "SELL", "OLD", "1", "120")])
    import_all(paths, "stocks")
    asked = []
    monkeypatch.setattr(prices, "refresh", lambda feeds, cache_dir, force=False: asked.extend(f["code"] for f in feeds) or {})
    create_app(paths).refresh_prices(force=True)
    assert sorted(asked) == sorted(["NEW.NS", analytics.BENCHMARK["feed"]["code"]])

    # "Prices checked" goes by the same holdings, so a sold one's old cache doesn't make prices look stale
    for code, age in (("NEW_NS", 60), ("OLD_NS", 10 * 86400)):
        (paths.prices / f"yahoo_{code}.json").write_text(json.dumps({"fetched_at": time.time() - age, "points": []}))
    assert time.time() - analytics.analyze(paths)["prices_fetched_at"] < 3600


def test_pension_adds_up_across_employers(paths, write_rows):
    def pay(day, account, month):
        return {"date": day, "type": "CONTRIBUTION", "account": account, "wage_month": month,
                "employee": "1800", "employer": "550", "pension": "1250"}
    # May 2024 is paid by both employers in the month of the move: it's one month of service
    write_rows("epf", "FY2024-25", [pay("2024-05-01", "Old", "Apr-2024"), pay("2024-06-01", "Old", "May-2024"),
                                    pay("2024-06-15", "New", "May-2024"), pay("2024-07-01", "New", "Jun-2024")])
    import_all(paths, "epf")
    epf = analytics.analyze(paths, today=TODAY)["by_kind"][0]
    assert epf["pension"] == {"paid": 5000, "months": 3, "first": "2024-04", "accounts": [
        {"name": "Old", "paid": 2500, "months": 2, "first": "2024-04", "last": "2024-05"},
        {"name": "New", "paid": 2500, "months": 1, "first": "2024-05", "last": "2024-06"}]}
    assert epf["value"] == pytest.approx(4 * (1800 + 550))   # EPS isn't part of the value


def test_types_are_not_netted_against_each_other(paths, write_rows):
    # A stock sold on the day an EPF contribution lands is money out and money in, not a move
    write_rows("stocks", "FY2024-25", [stock("2024-05-02", "BUY", "AAA", "10", "100"),
                                       stock("2025-03-03", "SELL", "AAA", "10", "120")])
    write_rows("epf", "FY2024-25", [
        {"date": "2025-03-03", "type": "CONTRIBUTION", "account": "Employer", "employee": "1000", "employer": "0"}])
    import_all(paths, "stocks", "epf")
    result = analytics.analyze(paths, today=TODAY)
    s = result["summary"]
    assert (s["money_in"], s["money_out"]) == (1000 + 1000, 1200)
    assert s["money_in"] == sum(v["money_in"] for v in result["by_kind"])
    assert s["money_out"] == sum(v["money_out"] for v in result["by_kind"])


def test_harvest_plan_uses_long_term_lots_only(portfolio):
    tax_view = portfolio["tax"]
    # AAA's first lot (2023) is long-term with ₹10,000 gain; its 2026 lot is still short-term.
    # BBB's original lot was sold in the round trip, so all of BBB is short-term.
    assert tax_view["unrealized"]["equity_lt"] == pytest.approx(10000)
    assert tax_view["harvestable"] == 10000
    assert tax_view["plan"] == [{"name": "AAA", "units": 100.0, "amount": 20000, "gain": 10000}]
    assert tax_view["by_fy"][0]["fy"] == "FY 2026-27" and tax_view["by_fy"][0]["equity_lt"] == pytest.approx(1000)


def test_holdings_grouped_in_type_order(portfolio):
    assert [h["kind"] for h in portfolio["holdings"]] == ["stock", "stock", "epf", "cash"]
    aaa = portfolio["holdings"][0]   # 100 units from 2023 are long-term, the 100 from 2026 aren't; price 200
    assert (aaa["lt_share"], aaa["lt_gain"]) == (50, 100 * 200 - 10000)
    assert portfolio["holdings"][2]["lt_gain"] is None                 # EPF is tax-exempt: no long-term
    cash = portfolio["holdings"][-1]
    assert cash["xirr"] is None and cash["note"] == "Balance on 1 Dec 2026"


def test_one_view_per_instrument_type(portfolio):
    views = {v["kind"]: v for v in portfolio["by_kind"]}
    assert list(views) == ["stock", "epf", "cash"]                       # tab order
    assert sum(v["value"] for v in views.values()) == pytest.approx(portfolio["summary"]["value"])
    stocks = views["stock"]
    assert stocks["money_in"] == pytest.approx(26000)                    # BBB's round trip nets out here too
    assert stocks["lifetime_gain"] == pytest.approx(15500 + 1000)        # on paper + booked
    assert stocks["timeline"]["d"][0] == "2023-01-02" and stocks["timeline"]["value"][-1] == 42500
    assert views["epf"]["timeline"]["d"][0] > "2025-04-30"               # starts when EPF does, not the portfolio
    assert views["cash"]["xirr"] is None and views["cash"]["monthly"] == []
    assert all(t["kind"] in views for t in portfolio["transactions"])


def test_year_by_year_per_type(portfolio):
    epf = next(v for v in portfolio["by_kind"] if v["kind"] == "epf")
    assert [y["fy"] for y in epf["by_fy"]] == ["FY 2026-27", "FY 2025-26"]
    assert epf["by_fy"][1] == {"fy": "FY 2025-26", "end": "2026-03-31", "value": 108000, "money_in": 100000,
                               "money_out": 0, "income": 8000, "realized": 0,
                               "deductions": 0, "regime": "new"}     # EPF is 80C, which the new regime drops
    stocks = next(v for v in portfolio["by_kind"] if v["kind"] == "stock")
    quiet_year = next(y for y in stocks["by_fy"] if y["fy"] == "FY 2024-25")   # no activity, still listed
    assert quiet_year["value"] == 11000 and quiet_year["money_in"] == 0
    assert stocks["by_fy"][0]["realized"] == 1000


def test_tax_saving_follows_the_regime_in_settings(paths, portfolio):
    assert portfolio["settings"]["new_regime_from"] == "FY 2023-24"     # no settings.toml: the legal default
    paths.settings.write_text('[tax]\nnew_regime_from = "never"\n')
    old = analytics.analyze(paths, today=TODAY)
    epf = next(v for v in old["by_kind"] if v["kind"] == "epf")
    assert (epf["by_fy"][1]["deductions"], epf["by_fy"][1]["regime"]) == (100000, "old")
    assert old["tax"]["by_fy"][-1] == {"fy": "FY 2025-26", "equity_lt": 0, "equity_st": 0, "other_lt": 0, "other_st": 0,
                                       "deductions": 100000, "regime": "old"}


def test_stale_after_a_file_changes(paths, write_rows, portfolio):
    assert ledger.stale(paths) == []
    write_rows("cash", "FY2026-27", [{"date": "2026-12-01", "account": "Savings", "balance": "2500000"}])
    assert ledger.stale(paths) == ["Cash"]


def test_empty_data_folder(paths):
    result = analytics.analyze(paths, today=TODAY)
    assert result["empty"] and result["data_dir"] == str(paths.root)


def test_cli_init_and_import(tmp_path, capsys):
    root = tmp_path / "data"
    this_year = tax.fy_label(tax.fy_start(date.today())).replace("FY ", "FY")
    assert main(["--data-dir", str(root), "init"]) == 0
    template = root / "standard" / "cash" / f"{this_year}.csv"
    assert template.read_text() == "date,account,balance,note\n"
    assert 'new_regime_from = "FY2023-24"' in (root / "settings.toml").read_text()
    first_day = f"{this_year[2:6]}-04-01"
    template.write_text(f"date,account,balance,note\n{first_day},Savings,1000,\n")
    assert main(["--data-dir", str(root), "import", "cash"]) == 0
    assert "Cash: 1 holding(s)" in capsys.readouterr().out
    (root / "standard" / "cash" / "cash.csv").write_text("date,account,balance,note\n")
    assert main(["--data-dir", str(root), "import", "cash"]) == 1   # not named by financial year
    assert "named by financial year" in capsys.readouterr().out
    assert main(["--data-dir", str(root), "import", "nonsense"]) == 2
