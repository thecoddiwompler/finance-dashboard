"""Price feeds, offline: a made-up IBJA page, a made-up AMFI NAV file and fake fetchers."""

import html
import json
import os
import socket
from datetime import date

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


NAV_HEADER = "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date"


def amfi_file(day="30-Dec-2026", nav="25.5"):
    """A made-up NAVAll.txt: headings, blank lines, a fund that stopped reporting and one without a NAV."""
    return "\n".join([NAV_HEADER, " ", "Open Ended Schemes(Equity Scheme - Large Cap Fund)", " ", "Example Mutual Fund", " ",
                      f"100001;INF000X01011;-;Example Nifty 50 Index Fund;Direct Plan;Growth;{nav};{day}",
                      "100002;INF000X01029;-;Example Old Fund;Direct Plan;Growth;11.2;02-Jul-2018",
                      f"100003;INF000X01037;-;Example New Fund;Direct Plan;Growth;N.A.;{day}", ""])


FUND = {"kind": "mfapi", "code": "100001"}
DAY = date(2026, 12, 31)


def test_amfi_file_read_by_column_headings():
    assert prices.parse_amfi(amfi_file()) == {"100001": (date(2026, 12, 30), 25.5), "100002": (date(2018, 7, 2), 11.2)}
    older = "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date\n" \
            "100001;INF000X01011;-;Example Nifty 50 Index Fund - Direct Plan - Growth;25.5;30-Dec-2026"
    assert prices.parse_amfi(older) == {"100001": (date(2026, 12, 30), 25.5)}
    with pytest.raises(ValueError, match="layout may have changed"):
        prices.parse_amfi("<html>Access denied</html>")


@pytest.fixture
def fake_sources(monkeypatch):
    """AMFI's file and mfapi.in's history, offline. `calls` records each request."""
    calls = {"amfi": [], "mfapi": 0}
    files = []

    def fetch_amfi(since=None):
        calls["amfi"].append(since)
        return files.pop(0) if files else None   # None: unchanged since `since`

    def fetch_mfapi(code):
        calls["mfapi"] += 1
        return [["2026-12-23", 24.0], ["2026-12-24", 24.5]]

    monkeypatch.setattr(prices, "_fetch_amfi_file", fetch_amfi)
    monkeypatch.setattr(prices, "_fetch_mfapi", fetch_mfapi)
    return calls, files


def test_funds_refresh_from_the_amfi_file(tmp_path, fake_sources):
    calls, files = fake_sources
    older = tmp_path / "amfi_NAVAll_2026-12-29.txt"
    older.write_text(amfi_file("29-Dec-2026", "25.0"))
    os.utime(older, (1_700_000_000, 1_700_000_000))
    files.append((amfi_file(), 1_800_000_000))
    assert prices.refresh([FUND], tmp_path, force=True, today=DAY) == {}
    history = prices.load(FUND, tmp_path)
    assert [(str(d), v) for d, v in zip(history.dates, history.values)] == [
        ("2026-12-23", 24.0), ("2026-12-24", 24.5), ("2026-12-30", 25.5)]   # the past from mfapi.in, the latest from AMFI
    kept = list(tmp_path.glob("amfi_NAVAll_*"))
    assert [p.name for p in kept] == ["amfi_NAVAll_2026-12-30.txt"]   # named by its NAV date; the older file is gone
    assert kept[0].stat().st_mtime == 1_800_000_000                   # AMFI's Last-Modified, for the next check

    # The next refresh asks AMFI only whether the file changed since then, and mfapi.in not at all
    assert prices.refresh([FUND], tmp_path, force=True, today=DAY) == {}
    assert calls == {"amfi": [1_700_000_000, 1_800_000_000], "mfapi": 1}
    assert [p.name for p in tmp_path.glob("amfi_NAVAll_*")] == ["amfi_NAVAll_2026-12-30.txt"]


def test_a_file_with_todays_navs_is_not_checked_again(tmp_path, fake_sources):
    calls, _ = fake_sources
    (tmp_path / "amfi_NAVAll_2026-12-31.txt").write_text(amfi_file("31-Dec-2026", "26.0"))
    assert prices.refresh([FUND], tmp_path, force=True, today=DAY) == {}
    assert calls["amfi"] == [] and prices.load(FUND, tmp_path).latest == (date(2026, 12, 31), 26.0)


def test_amfi_failure_keeps_the_cache(tmp_path, monkeypatch):
    def offline(since=None):
        raise OSError("timed out")

    (tmp_path / "mfapi_100001.json").write_text(json.dumps({"fetched_at": 0, "history": True,
                                                            "points": [["2026-12-24", 24.5]]}))
    monkeypatch.setattr(prices, "_fetch_amfi_file", offline)
    errors = prices.refresh([FUND, {"kind": "mfapi", "code": "100009"}], tmp_path, force=True, today=DAY)
    assert set(errors) == {"100001", "100009"} and "timed out" in errors["100001"]
    assert prices.load(FUND, tmp_path).latest == (date(2026, 12, 24), 24.5)
    assert json.loads((tmp_path / "mfapi_100001.json").read_text())["fetched_at"] == 0   # still due next time


def test_past_navs_are_tried_again_until_mfapi_answers(tmp_path, fake_sources, monkeypatch):
    calls, files = fake_sources
    answers = [OSError("timed out"), [["2026-12-24", 24.5]]]

    def fetch_mfapi(code):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(prices, "_fetch_mfapi", fetch_mfapi)
    files.append((amfi_file(), 1_800_000_000))
    assert "mfapi.in" in prices.refresh([FUND], tmp_path, force=True, today=DAY)["100001"]
    assert prices.load(FUND, tmp_path).latest == (date(2026, 12, 30), 25.5)   # the latest NAV is kept anyway
    assert prices.refresh([FUND], tmp_path, force=True, today=DAY) == {}
    assert answers == [] and len(prices.load(FUND, tmp_path).dates) == 2


def test_refresh_keeps_days_the_source_no_longer_shows(tmp_path, monkeypatch):
    windows = iter([[["2026-08-10", 150.0], ["2026-08-11", 151.0]], [["2026-08-11", 152.0], ["2026-12-08", 129.0]]])
    monkeypatch.setitem(prices.FEEDS, "fake", (lambda code: next(windows), False))
    feed = {"kind": "fake", "code": "999"}
    prices.refresh([feed], tmp_path, force=True)
    prices.refresh([feed], tmp_path, force=True)
    history = prices.load(feed, tmp_path)
    assert [str(d) for d in history.dates] == ["2026-08-10", "2026-08-11", "2026-12-08"]
    assert history.values == [150.0, 152.0, 129.0]   # the fresher value wins for a day seen twice
