"""last-transactions.md, written into the data folder by import and serve. Made-up numbers only."""

from finance.__main__ import main


def stock(day, kind, symbol, units, price):
    return {"date": day, "time": "10:00:00", "type": kind, "symbol": symbol, "exchange": "NSE", "units": units,
            "price": price}


def fill(write_rows):
    write_rows("stocks", "FY2024-25", [stock("2024-05-02", "BUY", "AAA", "10", "100"),
                                       stock("2025-03-03", "SELL", "AAA", "4", "308641.75"),
                                       stock("2025-03-03", "SELL", "AAA", "6", "110"),
                                       {"date": "2025-03-03", "time": "10:00:00", "type": "FEE", "symbol": "AAA",
                                        "exchange": "NSE", "amount": "15"},    # a charge isn't the last transaction
                                       {"date": "2025-03-20", "type": "PRICE", "symbol": "AAA", "exchange": "NSE",
                                        "price": "120"}])
    write_rows("cash", "FY2025-26", [{"date": "2025-04-30", "account": "Savings", "balance": "1000"},
                                     {"date": "2025-06-30", "account": "Savings", "balance": "999"}])


def test_import_writes_the_latest_entry_per_instrument(paths, write_rows):
    fill(write_rows)
    assert main(["--data-dir", str(paths.root), "import"]) == 0
    text = paths.last_transactions.read_text()
    # A recorded price is no transaction, but the records do run up to it
    assert "| Stocks & ETFs | 2025-03-03 | Sell (+1 more that day) | AAA | ₹660 | 2025-03-20 |" in text
    assert "| Cash | 2025-06-30 | Balance | Savings | ₹999 | 2025-06-30 |" in text   # cash has only balances
    assert text.index("Stocks & ETFs") < text.index("Cash")             # the dashboard's tab order
    assert "Mutual funds" not in text                                  # nothing recorded, no row


def test_indian_digit_grouping(paths, write_rows):
    write_rows("cash", "FY2025-26", [{"date": "2025-04-30", "account": "Savings", "balance": "1234567"}])
    assert main(["--data-dir", str(paths.root), "import"]) == 0
    assert "₹12,34,567" in paths.last_transactions.read_text()


def test_serve_writes_it_too(paths, write_rows, monkeypatch):
    fill(write_rows)
    assert main(["--data-dir", str(paths.root), "import"]) == 0
    paths.last_transactions.unlink()

    class App:
        def refresh_prices(self):
            pass

        def run(self, **kwargs):
            pass

    monkeypatch.setattr("finance.web.create_app", lambda _paths: App())
    assert main(["--data-dir", str(paths.root), "serve"]) == 0
    assert "| Cash | 2025-06-30 |" in paths.last_transactions.read_text()
