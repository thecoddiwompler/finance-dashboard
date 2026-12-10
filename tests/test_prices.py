"""Price feeds, offline: a made-up IBJA page and a fake fetcher."""

import html
import json
import socket

import pytest

from finance import prices

GOLD = {"labels": ["04/12/2026", "07/12/2026", "08/12/2026"],
        "purity999": [100000, 101000, 102000], "purity916": [91600, 92500, 93400]}        # ₹ per 10 g
SILVER = {"labels": ["04/12/2026", "07/12/2026", "08/12/2026"], "silverRate": [150000, 151000, 152000]}   # ₹ per kg
HEADER = "".join(f"<th>{c}</th>" for c in ("999", "995", "916", "750", "585", "Silver 999", "Platinum 999"))
TABLE_ROWS = "".join(f"<tr><td>{day}</td>" + "".join(f"<td>{v}</td>" for v in values) + "</tr>"
                     for day, values in [("07/12/2026", (100500, 100000, 92000, 75300, 58700, 150500, 40000)),   # AM
                                         ("07/12/2026", (101000, 100500, 92500, 75700, 59000, 151000, 41000))])  # PM
PAGE = f"""<html><body>
<input type="hidden" id="HdnGold" value="{html.escape(json.dumps(GOLD))}" />
<input type="hidden" id="HdnSilver" value="{html.escape(json.dumps(SILVER))}" />
<h2>Previous Dates Rate</h2><table><tr>{HEADER}</tr>{TABLE_ROWS}</table>
<p>*Gold rates per 10gm &amp; Silver rate per 1kg</p>
</body></html>"""


@pytest.mark.parametrize("dead, tried", [(socket.AF_INET6, [socket.AF_INET]),            # IPv6 never waited on
                                         (socket.AF_INET, [socket.AF_INET, socket.AF_INET6])])  # IPv6 still a fallback
def test_connect_tries_ipv4_first(monkeypatch, dead, tried):
    attempts = []

    class FakeSocket:
        def __init__(self, family, *args):
            self.family = family

        def settimeout(self, seconds):
            self.timeout = seconds

        def connect(self, addr):
            attempts.append(self.family)
            if self.family == dead:
                raise TimeoutError("timed out")

        def close(self):
            pass

    monkeypatch.setattr(prices.socket, "getaddrinfo", lambda *a, **k: [
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:db8::1", 443, 0, 0)),
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", 443))])
    monkeypatch.setattr(prices.socket, "socket", FakeSocket)
    sock = prices._connect(("example.test", 443), 20)
    assert attempts == tried and sock.timeout == 20


def test_ibja_rates_per_gram():
    assert prices.parse_ibja(PAGE, "999") == [["2026-12-04", 10000.0], ["2026-12-07", 10100.0], ["2026-12-08", 10200.0]]
    assert prices.parse_ibja(PAGE, "916")[1] == ["2026-12-07", 9250.0]     # PM table beats AM


def test_ibja_other_fineness_scales_history_but_uses_exact_recent_rates():
    points = dict(prices.parse_ibja(PAGE, "750"))
    assert points["2026-12-04"] == pytest.approx(10000 * 750 / 999, abs=0.01)   # scaled from 999
    assert points["2026-12-07"] == 7570.0                                      # the table's exact rate


def test_ibja_silver_and_platinum():
    assert prices.parse_ibja(PAGE, "silver-999") == [["2026-12-04", 150.0], ["2026-12-07", 151.0], ["2026-12-08", 152.0]]
    assert dict(prices.parse_ibja(PAGE, "silver-925"))["2026-12-08"] == pytest.approx(152 * 925 / 999, abs=0.01)
    assert prices.parse_ibja(PAGE, "platinum-999") == [["2026-12-07", 4100.0]]   # the table only, no chart
    assert prices.parse_ibja(PAGE, "platinum-950") == [["2026-12-07", pytest.approx(4100 * 950 / 999, abs=0.01)]]
    assert prices.ibja_code("gold", "916") == "916" and prices.ibja_code("silver", "925") == "silver-925"


def test_ibja_layout_change_is_an_error():
    with pytest.raises(ValueError, match="layout may have changed"):
        prices.parse_ibja("<html>nothing here</html>", "999")


def test_refresh_keeps_days_the_source_no_longer_shows(tmp_path, monkeypatch):
    windows = iter([[["2026-08-10", 150.0], ["2026-08-11", 151.0]], [["2026-08-11", 152.0], ["2026-12-08", 129.0]]])
    monkeypatch.setitem(prices.FEEDS, "fake", (lambda code: next(windows), False))
    feed = {"kind": "fake", "code": "999"}
    prices.refresh([feed], tmp_path, force=True)
    prices.refresh([feed], tmp_path, force=True)
    history = prices.load(feed, tmp_path)
    assert [str(d) for d in history.dates] == ["2026-08-10", "2026-08-11", "2026-12-08"]
    assert history.values == [150.0, 152.0, 129.0]   # the fresher value wins for a day seen twice
