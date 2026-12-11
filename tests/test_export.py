"""The header's download button: everything as one JSON file. Made-up numbers only."""

from finance.__main__ import main
from finance.web import create_app


def test_export_downloads_everything_without_local_paths(paths, write_rows):
    write_rows("stocks", "FY2024-25", [{"date": "2024-05-02", "type": "BUY", "symbol": "AAA", "exchange": "NSE",
                                        "units": "10", "price": "100"}])
    write_rows("cash", "FY2025-26", [{"date": "2025-06-30", "account": "Savings", "balance": "5000"}])
    assert main(["--data-dir", str(paths.root), "import"]) == 0

    response = create_app(paths).test_client().get("/api/export")
    assert response.status_code == 200 and response.mimetype == "application/json"
    assert response.headers["Content-Disposition"].startswith('attachment; filename="money-dashboard-')
    body = response.get_json()
    assert body["about"]["currency"] == "INR" and body["about"]["conventions"]
    portfolio = body["portfolio"]
    assert portfolio["summary"]["value"] == 1000 + 5000          # what the dashboard shows
    assert [t["name"] for t in portfolio["transactions"]] == ["AAA"]
    assert "new_regime_from" in portfolio["settings"]
    # Paths name your user account and say nothing about the money
    assert str(paths.root) not in response.get_data(as_text=True)
