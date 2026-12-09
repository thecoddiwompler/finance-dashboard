"""The standard format, and each instrument's importer. All data is made up."""

from datetime import date

import pytest

from finance.importers import BY_KEY, IMPORTERS, StatementError
from finance.models import TxnType

from .conftest import read

D = date.fromisoformat
FUND = {"isin": "INF000X01011", "amfi_code": "100001", "scheme": "Example Nifty 50 Index Fund - Direct Growth",
        "name": "Example Nifty 50 Index Fund", "amc": "Example MF", "plan": "Direct", "asset_class": "equity",
        "category": "Large cap index"}


# ---- The standard itself ----

@pytest.mark.parametrize("importer", IMPORTERS, ids=lambda i: i.key)
def test_header_only_file_has_no_rows(paths, write_text, importer):
    for part in importer.layout():
        write_text(f"{importer.key}/{part}".rstrip("/"), "FY2024-25.csv", importer.template(part))
    result = read(importer.key, paths)
    assert result.records == [] and result.warnings == []


def test_header_must_match_exactly(paths, write_text):
    write_text("ppf", "FY2024-25.csv", "date,type,amount\n2024-05-01,DEPOSIT,500\n")
    with pytest.raises(StatementError, match="ppf/FY2024-25.csv: the header must be exactly\n    date,type,account,amount,note"):
        read("ppf", paths)


@pytest.mark.parametrize("name", ["ppf.csv", "FY2024.csv", "FY2024-26.csv", "2024-25.csv"])
def test_files_must_be_named_by_financial_year(paths, write_text, name):
    write_text("ppf", name, BY_KEY["ppf"].template())
    with pytest.raises(StatementError, match="named by financial year, like FY2024-25.csv"):
        read("ppf", paths)


def test_rows_must_belong_to_their_files_year(paths, write_rows):
    write_rows("ppf", "FY2024-25", [{"date": "2024-04-01", "type": "DEPOSIT", "amount": "500"},
                                    {"date": "2025-04-01", "type": "DEPOSIT", "amount": "500"}])
    with pytest.raises(StatementError, match="line 3: 2025-04-01 is outside FY2024-25"):
        read("ppf", paths)


def test_dates_must_be_iso(paths, write_rows):
    write_rows("ppf", "FY2024-25", [{"date": "27-03-2025", "type": "DEPOSIT", "amount": "500"}])
    with pytest.raises(StatementError, match="'date' is '27-03-2025'; dates must be YYYY-MM-DD"):
        read("ppf", paths)


def test_other_files_are_reported_not_read(paths, write_rows):
    write_rows("ppf", "FY2024-25", [{"date": "2024-05-01", "type": "DEPOSIT", "amount": "500"}])
    (paths.standard / "ppf" / "passbook.pdf").write_bytes(b"%PDF")
    assert [p.name for p in BY_KEY["ppf"].find(paths.standard)] == ["FY2024-25.csv"]
    assert [p.name for p in BY_KEY["ppf"].ignored(paths.standard)] == ["passbook.pdf"]


def test_files_combine_in_year_order(paths, write_rows):
    write_rows("ppf", "FY2025-26", [{"date": "2025-04-03", "type": "DEPOSIT", "amount": "2000"}])
    write_rows("ppf", "FY2024-25", [{"date": "2025-03-27", "type": "DEPOSIT", "amount": "500", "note": "opened"}])
    result = read("ppf", paths)
    (ppf,) = result.records
    assert [(t.date, t.amount, t.note) for t in ppf.transactions] == [(D("2025-03-27"), 500, "opened"),
                                                                     (D("2025-04-03"), 2000, "")]
    assert result.period == (D("2025-03-27"), D("2025-04-03"))


# ---- Instruments ----

def test_mutual_funds(paths, write_rows):
    write_rows("mutual_funds", "FY2024-25", [
        {**FUND, "date": "2024-06-03", "type": "BUY", "units": "100", "price": "10", "amount": "999.95",
         "balance_units": "100", "note": "Purchase"},
        {**FUND, "date": "2024-06-03", "type": "FEE", "amount": "0.05", "note": "*** Stamp Duty ***"},
        {**FUND, "date": "2024-09-03", "type": "SELL", "units": "40", "price": "12", "amount": "480",
         "balance_units": "60"},
        {**FUND, "date": "2025-03-28", "type": "PRICE", "price": "12.5"},
    ])
    result = read("mutual_funds", paths)
    (fund,) = result.records
    assert (fund.id, fund.name, fund.asset_class, fund.category, fund.provider) == (
        "INF000X01011", "Example Nifty 50 Index Fund", "equity", "Large cap index", "Example MF")
    assert fund.meta == {"full_name": FUND["scheme"], "isin": "INF000X01011", "plan": "Direct",
                         "price_feed": {"kind": "mfapi", "code": "100001"}}
    assert [(t.type, t.amount, t.units) for t in fund.transactions] == [
        (TxnType.BUY, 999.95, 100), (TxnType.FEE, 0.05, None), (TxnType.SELL, 480, 40)]
    assert fund.prices == [(D("2025-03-28"), 12.5)] and result.warnings == []


def test_mutual_fund_balance_units_are_checked(paths, write_rows):
    write_rows("mutual_funds", "FY2024-25", [
        {**FUND, "date": "2024-06-03", "type": "BUY", "units": "100", "price": "10", "amount": "1000",
         "balance_units": "110"}])
    assert read("mutual_funds", paths).warnings == [
        "Example Nifty 50 Index Fund: 100.000 units after the row on 2024-06-03, but balance_units says 110.000."]


def test_mutual_fund_plan_must_be_direct_or_regular(paths, write_rows):
    write_rows("mutual_funds", "FY2024-25", [{**FUND, "plan": "direct-growth", "date": "2024-06-03",
                                              "type": "PRICE", "price": "10"}])
    with pytest.raises(StatementError, match="'plan' is 'direct-growth'"):
        read("mutual_funds", paths)


def test_stocks(paths, write_rows):
    write_rows("stocks", "FY2022-23", [
        {"date": "2023-01-10", "time": "10:00:00", "type": "BUY", "isin": "INE000A01011", "symbol": "ABCB",
         "exchange": "BSE", "units": "4", "price": "100"},
        {"date": "2023-01-12", "time": "10:00:00", "type": "BUY", "isin": "INE000A01011", "symbol": "ABCN",
         "exchange": "NSE", "units": "2", "price": "110", "trade_id": "1"},
        {"date": "2023-01-12", "time": "10:00:00", "type": "BUY", "isin": "INE000A01011", "symbol": "ABCN",
         "exchange": "NSE", "units": "2", "price": "110", "trade_id": "2"},   # a second fill of one order
    ])
    write_rows("stocks", "FY2023-24", [   # a same-day sell listed before its buy: time decides
        {"date": "2023-05-02", "time": "14:00:00", "type": "SELL", "symbol": "XYZ", "exchange": "NSE", "units": "5", "price": "60"},
        {"date": "2023-05-02", "time": "10:00:00", "type": "BUY", "symbol": "XYZ", "exchange": "NSE", "units": "5", "price": "50"},
        {"date": "2024-01-15", "type": "SPLIT", "isin": "INE000A01011", "symbol": "ABCN", "exchange": "NSE", "ratio": "2"},
        {"date": "2024-02-15", "type": "DIVIDEND", "isin": "INE000A01011", "symbol": "ABCN", "exchange": "NSE", "amount": "30"},
    ])
    result = read("stocks", paths)
    abc, xyz = result.records
    assert (abc.id, abc.name, abc.provider) == ("INE000A01011", "ABCN", "BSE, NSE")
    assert abc.meta == {"isin": "INE000A01011", "symbols": {"BSE": "ABCB", "NSE": "ABCN"},
                        "price_feed": {"kind": "yahoo", "code": "ABCN.NS"}}
    assert [(t.type, t.units, t.amount) for t in abc.transactions] == [
        (TxnType.BUY, 4, 400), (TxnType.BUY, 2, 220), (TxnType.BUY, 2, 220),
        (TxnType.SPLIT, None, 0), (TxnType.DIVIDEND, None, 30)]
    assert xyz.id == "NSE:XYZ" and [t.type for t in xyz.transactions] == [TxnType.BUY, TxnType.SELL]
    assert result.warnings == []


def test_stocks_sold_more_than_bought_is_reported(paths, write_rows):
    write_rows("stocks", "FY2023-24", [
        {"date": "2023-05-02", "type": "SELL", "symbol": "XYZ", "exchange": "NSE", "units": "5", "price": "60"}])
    assert read("stocks", paths).warnings[0].startswith("XYZ: sold more than bought by 02 May 2023")


NPS_E = {"tier": "I", "scheme": "Alpha Scheme E · Tier I", "scheme_title": "ALPHA PENSION FUND SCHEME E - TIER I",
         "fund_manager": "Alpha", "scheme_class": "E", "asset_class": "equity", "category": "Equity"}


def test_nps(paths, write_rows):
    write_rows("nps", "FY2023-24", [
        {**NPS_E, "date": "2023-04-10", "type": "BUY", "share": "employee", "units": "100", "price": "10", "amount": "1000"},
        {**NPS_E, "date": "2023-07-08", "type": "FEE", "units": "1", "price": "11", "amount": "11"},
        {**NPS_E, "date": "2024-03-31", "type": "BALANCE", "units": "99"},
        {**NPS_E, "date": "2024-03-31", "type": "PRICE", "price": "12"},
    ])
    write_rows("nps", "FY2024-25", [
        {**NPS_E, "date": "2024-05-05", "type": "SWITCH_OUT", "units": "99", "price": "13", "amount": "1287"},
        {**NPS_E, "date": "2025-03-31", "type": "BALANCE", "units": "0"},
    ])
    result = read("nps", paths)
    (nps,) = result.records
    assert (nps.id, nps.name, nps.provider) == ("NPS:I:ALPHA PENSION FUND SCHEME E - TIER I", "Alpha Scheme E · Tier I", "Alpha")
    assert nps.meta == {"tier": "I", "scheme": "E"}
    assert [(t.type, t.units, t.share) for t in nps.transactions] == [
        (TxnType.BUY, 100, "employee"), (TxnType.FEE, 1, ""), (TxnType.SWITCH_OUT, 99, "")]
    assert nps.prices == [(D("2023-04-10"), 10), (D("2023-07-08"), 11), (D("2024-03-31"), 12), (D("2024-05-05"), 13)]
    assert result.warnings == []


def test_nps_balance_is_checked_and_contributions_need_a_share(paths, write_rows):
    write_rows("nps", "FY2023-24", [
        {**NPS_E, "date": "2023-04-10", "type": "BUY", "share": "employer", "units": "100", "price": "10", "amount": "1000"},
        {**NPS_E, "date": "2024-03-31", "type": "BALANCE", "units": "101"}])
    assert read("nps", paths).warnings == [
        "Alpha Scheme E · Tier I: 100.0000 units on 2024-03-31, but the balance row says 101.0000."]
    write_rows("nps", "FY2023-24", [
        {**NPS_E, "date": "2023-04-10", "type": "BUY", "units": "100", "price": "10", "amount": "1000"}])
    with pytest.raises(StatementError, match="'share' is empty"):
        read("nps", paths)


def test_epf(paths, write_rows):
    old, new = "Old Company", "New Company"
    write_rows("epf", "FY2023-24", [
        {"date": "2023-04-01", "type": "OPENING_BALANCE", "account": old, "employee": "0", "employer": "0", "pension": "0"},
        {"date": "2023-05-01", "type": "CONTRIBUTION", "account": old, "wage_month": "Apr-2023", "employee": "1800",
         "employer": "550", "pension": "1250", "epf_wages": "15000", "eps_wages": "15000"},
        {"date": "2024-03-31", "type": "INTEREST", "account": old, "employee": "100", "employer": "30", "pension": "0"},
        {"date": "2024-03-31", "type": "CLOSING_BALANCE", "account": old, "employee": "1900", "employer": "580", "pension": "1250"},
    ])
    write_rows("epf", "FY2024-25", [
        {"date": "2024-04-01", "type": "OPENING_BALANCE", "account": old, "employee": "1900", "employer": "580", "pension": "1250"},
        {"date": "2024-04-01", "type": "OPENING_BALANCE", "account": new, "employee": "0", "employer": "0", "pension": "0"},
        {"date": "2024-05-01", "type": "TRANSFER_IN", "account": new, "employee": "1900", "employer": "580", "note": "from Old Company"},
        {"date": "2024-06-10", "type": "TRANSFER_OUT", "account": old, "employee": "1900", "employer": "580"},
        {"date": "2024-07-01", "type": "CONTRIBUTION", "account": new, "employee": "2400", "employer": "0", "pension": "1250"},
        {"date": "2025-03-31", "type": "CLOSING_BALANCE", "account": old, "employee": "0", "employer": "0", "pension": "1250"},
        {"date": "2025-03-31", "type": "CLOSING_BALANCE", "account": new, "employee": "4300", "employer": "580", "pension": "1250"},
    ])
    result = read("epf", paths)
    old_epf, new_epf = result.records
    assert (old_epf.id, old_epf.name, old_epf.provider) == ("EPF:Old Company", "EPF · Old Company", "Old Company")
    assert [(t.type, t.amount, t.note) for t in old_epf.transactions] == [
        (TxnType.DEPOSIT, 1800, "employee"), (TxnType.DEPOSIT, 550, "employer"), (TxnType.INTEREST, 130, ""),
        (TxnType.SWITCH_OUT, 2480, "")]
    assert [(t.type, t.amount) for t in new_epf.transactions] == [(TxnType.SWITCH_IN, 2480), (TxnType.DEPOSIT, 2400)]
    # EPS stays with the account it was paid through; a contribution without a wage month uses its date
    assert old_epf.meta == {"eps": {"paid": 1250, "months": ["2023-04"]}}
    assert new_epf.meta == {"eps": {"paid": 1250, "months": ["2024-07"]}}
    assert old_epf.valuations == [] and result.warnings == []
    write_rows("epf", "FY2025-26", [{"date": "2025-05-01", "type": "CONTRIBUTION", "account": new,
                                     "wage_month": "04/2025", "employee": "2400", "pension": "1250"}])
    with pytest.raises(StatementError, match="write it like Apr-2023"):
        read("epf", paths)


def test_epf_opening_balance_and_closing_check(paths, write_rows):
    write_rows("epf", "FY2023-24", [
        {"date": "2023-04-01", "type": "OPENING_BALANCE", "account": "Solo", "employee": "10000", "employer": "5000"},
        {"date": "2024-01-15", "type": "WITHDRAWAL", "account": "Solo", "employee": "4000", "employer": "0"},
        {"date": "2024-03-31", "type": "CLOSING_BALANCE", "account": "Solo", "employee": "6500", "employer": "5000"},
    ])
    result = read("epf", paths)
    (solo,) = result.records
    assert solo.valuations == [(D("2023-04-01"), 15000)]   # history before the first passbook
    assert [(t.type, t.amount) for t in solo.transactions] == [(TxnType.WITHDRAWAL, 4000)]
    assert result.warnings == ["EPF · Solo: closing balance on 2024-03-31 is 6,500 + 5,000, "
                               "the entries add up to 6,000 + 5,000."]


def test_fixed_deposits(paths, write_rows):
    write_rows("fixed_deposits", "FY2023-24", [
        {"date": "2024-01-01", "type": "DEPOSIT", "amount": "100000", "rate": "7.1", "maturity_date": "2025-01-01",
         "note": "HDFC 1-year"},
        {"date": "2024-01-01", "type": "DEPOSIT", "amount": "100000", "rate": "7.1", "maturity_date": "2026-01-01"},
    ])
    write_rows("fixed_deposits", "FY2024-25", [   # the first matures; the second is still running
        {"date": "2025-01-01", "type": "MATURITY", "amount": "100000", "interest": "7298.40", "maturity_date": "2025-01-01"},
    ])
    first, second = read("fixed_deposits", paths).records
    assert (first.name, second.name) == ("HDFC 1-year", "FD · 1 Jan 2024")
    assert first.meta == {"rate": pytest.approx(0.071), "maturity": "2025-01-01", "compounding": "quarterly"}
    assert [(t.type, t.amount) for t in first.transactions] == [(TxnType.DEPOSIT, 100000), (TxnType.WITHDRAWAL, 107298.40)]
    assert [t.type for t in second.transactions] == [TxnType.DEPOSIT]

    from finance.instruments import from_record
    fd = from_record(first)
    assert fd.value_on(D("2024-12-31")) > 100000 and fd.value_on(D("2025-01-02")) == 0
    assert [r.gain for r in fd.realized] == [pytest.approx(7298.40)]   # the interest, taxed at slab


def test_fixed_deposit_maturity_must_match_an_open_deposit(paths, write_rows):
    write_rows("fixed_deposits", "FY2024-25", [
        {"date": "2024-06-01", "type": "DEPOSIT", "amount": "50000", "rate": "7", "maturity_date": "2025-06-01"},
        {"date": "2025-03-01", "type": "MATURITY", "amount": "50000", "interest": "2500", "maturity_date": "2025-07-01"}])
    with pytest.raises(StatementError, match="line 3: no open FD of 50,000 maturing 2025-07-01 to close"):
        read("fixed_deposits", paths)


def test_gold(paths, write_rows):
    write_rows("gold", "FY2023-24", [
        {"date": "2023-05-01", "type": "BUY", "purity": "22k", "units": "2", "price_per_gram": "5500", "total_weight": "20",
         "note": "coins"},
        {"date": "2023-10-01", "type": "BUY", "purity": "24K", "price_per_gram": "6000", "total_weight": "10"},
        {"date": "2024-03-01", "type": "PRICE", "purity": "22K", "price_per_gram": "6200"},
    ])
    k22, k24 = read("gold", paths).records
    assert (k22.id, k22.name) == ("GOLD:22K", "Gold · 22K")
    assert k22.meta == {"purity": "22K", "price_feed": {"kind": "ibja", "code": "916"}}
    assert k24.meta["price_feed"] == {"kind": "ibja", "code": "999"}
    (buy,) = k22.transactions
    assert (buy.type, buy.units, buy.price, buy.amount, buy.note) == (TxnType.BUY, 20, 5500, 110000, "2 piece(s) · coins")
    assert k22.prices == [(D("2024-03-01"), 6200)] and k24.prices == []

    from finance.instruments import from_record
    assert from_record(k22).value_on(D("2024-03-02")) == 20 * 6200


def test_gold_purity_without_a_daily_rate_is_reported(paths, write_rows):
    write_rows("gold", "FY2023-24", [{"date": "2023-05-01", "type": "BUY", "purity": "20K", "price_per_gram": "5000",
                                      "total_weight": "5"}])
    result = read("gold", paths)
    assert result.records[0].meta["price_feed"] is None
    assert result.warnings[0].startswith("Gold · 20K: no daily rate is published for this purity")


def test_gold_needs_weight_and_price(paths, write_rows):
    write_rows("gold", "FY2023-24", [{"date": "2023-05-01", "type": "BUY", "purity": "22K", "price_per_gram": "5500"}])
    with pytest.raises(StatementError, match="'total_weight' is empty"):
        read("gold", paths)


def test_jewellery(paths, write_rows):
    write_rows("jewellery/gold", "FY2023-24", [
        {"date": "2023-05-01", "type": "BUY", "item": "Necklace", "purity": "22k", "price": "6500", "total_weight": "20",
         "note": "with making charges"}])
    write_rows("jewellery/silver", "FY2023-24", [
        {"date": "2023-06-01", "type": "BUY", "item": "Anklets", "purity": "925", "units": "2", "price": "90",
         "total_weight": "50"}])
    write_rows("jewellery/platinum", "FY2023-24", [
        {"date": "2023-07-01", "type": "BUY", "item": "Ring", "purity": "950", "price": "3500", "total_weight": "6"}])
    write_rows("jewellery/other", "FY2023-24", [
        {"date": "2023-08-01", "type": "BUY", "item": "Diamond studs", "units": "2", "price": "20000"},
        {"date": "2024-03-01", "type": "PRICE", "item": "Diamond studs", "price": "18000"},
        {"date": "2024-03-10", "type": "BUY", "item": "Watch", "price": "250000"},
        {"date": "2024-03-20", "type": "PRICE", "item": "Watch", "price": "230000"}])
    necklace, anklets, ring, studs, watch = read("jewellery", paths).records
    assert (necklace.name, necklace.category, necklace.provider, necklace.asset_class) == ("Necklace", "Gold", "22K", "gold")
    assert necklace.meta["price_feed"] == {"kind": "ibja", "code": "916"} and necklace.meta["metal"] == "gold"
    assert anklets.meta["price_feed"] == {"kind": "ibja", "code": "silver-925"} and anklets.asset_class == "other"
    assert ring.meta["price_feed"] == {"kind": "ibja", "code": "platinum-950"}
    assert studs.meta["price_feed"] is None and studs.prices == [(D("2024-03-01"), 18000)]
    (buy,) = anklets.transactions
    assert (buy.units, buy.price, buy.amount, buy.note) == (50, 90, 4500, "2 piece(s)")
    assert necklace.meta["unit"] == "g"

    (bought,) = watch.transactions     # other pieces are counted in pieces, one unless units says otherwise
    assert (watch.meta["unit"], bought.units, bought.price, bought.amount) == ("piece", 1, 250000, 250000)
    assert (studs.meta["unit"], studs.transactions[0].units, studs.transactions[0].amount) == ("piece", 2, 40000)

    from finance.instruments import from_record
    assert from_record(studs).value_on(D("2024-03-02")) == 2 * 18000
    assert from_record(watch).value_on(D("2024-03-21")) == 230000 and from_record(watch).unit == "piece"


def test_jewellery_has_a_folder_per_metal(paths, write_rows, write_text):
    importer = BY_KEY["jewellery"]
    write_rows("jewellery/gold", "FY2023-24", [
        {"date": "2023-05-01", "type": "BUY", "item": "Chain", "purity": "22K", "price": "5000", "total_weight": "5"}])
    write_text("jewellery", "FY2023-24.csv", "date,type,item\n")     # beside the metal folders: not read
    write_text("jewellery/brass", "FY2023-24.csv", "date,type,item\n")
    assert [p.relative_to(paths.standard).as_posix() for p in importer.find(paths.standard)] == ["jewellery/gold/FY2023-24.csv"]
    assert [p.name for p in importer.ignored(paths.standard)] == ["FY2023-24.csv", "brass"]
    assert importer.template("other") == "date,type,item,units,price,note\n"    # no purity or weight
    write_text("jewellery/other", "FY2023-24.csv", importer.template("gold"))
    with pytest.raises(StatementError, match="jewellery/other/FY2023-24.csv: the header must be exactly\n"
                                             "    date,type,item,units,price,note"):
        read("jewellery", paths)


def test_jewellery_purity_weight_and_units_are_checked(paths, write_rows):
    write_rows("jewellery/gold", "FY2023-24", [
        {"date": "2023-05-01", "type": "BUY", "item": "Chain", "purity": "20K", "price": "5000", "total_weight": "5"}])
    result = read("jewellery", paths)
    assert result.records[0].meta["price_feed"] is None
    assert result.warnings[0].startswith("Jewellery · Chain: purity '20K' isn't one a daily gold rate can be found for")
    write_rows("jewellery/gold", "FY2023-24", [{"date": "2023-05-01", "type": "BUY", "item": "Chain", "price": "5000",
                                                "total_weight": "5"}])
    with pytest.raises(StatementError, match="jewellery/gold/FY2023-24.csv, line 2: 'purity' is empty"):
        read("jewellery", paths)
    write_rows("jewellery/gold", "FY2023-24", [{"date": "2023-05-01", "type": "BUY", "item": "Chain", "purity": "22K",
                                                "price": "5000"}])
    with pytest.raises(StatementError, match="'total_weight' is empty"):   # metals are always weighed
        read("jewellery", paths)
    write_rows("jewellery/gold", "FY2023-24", [])
    write_rows("jewellery/other", "FY2023-24", [{"date": "2023-05-01", "type": "BUY", "item": "Watch", "units": "0",
                                                 "price": "90000"}])
    with pytest.raises(StatementError, match="line 2: 'units' and 'price' must be positive"):
        read("jewellery", paths)


def test_cash_and_other(paths, write_rows):
    write_rows("cash", "FY2023-24", [{"date": "2024-01-01", "account": "Savings", "balance": "50000"},
                                     {"date": "2024-02-01", "account": "Savings", "balance": "60000"}])
    write_rows("other", "FY2023-24", [
        {"date": "2023-08-01", "type": "BUY", "name": "Flat", "asset_class": "real_estate", "amount": "5000000"},
        {"date": "2024-01-01", "type": "INCOME", "name": "Flat", "amount": "20000", "note": "rent"},
        {"date": "2024-03-01", "type": "VALUE", "name": "Flat", "amount": "7000000"},
    ])
    (bank,) = read("cash", paths).records
    assert len(bank.valuations) == 2
    (flat,) = read("other", paths).records
    assert flat.asset_class == "real_estate" and flat.meta == {"liquidity": "locked"}
    assert flat.transactions[1].type is TxnType.DIVIDEND and flat.valuations == [(D("2024-03-01"), 7000000)]
