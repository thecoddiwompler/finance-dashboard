"""Daily price history, cached in the data folder.

Feeds: mfapi.in for mutual fund NAVs (AMFI data), Yahoo Finance for NSE/BSE stocks and ETFs, and
IBJA benchmark rates for gold, silver and platinum by fineness. A feed is a dict like
{"kind": "mfapi", "code": "120716"}, {"kind": "yahoo", "code": "RELIANCE.NS"}, {"kind": "ibja", "code": "916"}
(gold) or {"kind": "ibja", "code": "silver-925"}.
"""

import html
import http.client
import json
import re
import socket
import ssl
import time
import urllib.request
from bisect import bisect_right
from datetime import date, datetime, timedelta, timezone
from itertools import takewhile

STALE_AFTER_SECONDS = 6 * 3600
CONNECT_TIMEOUT = 5   # per address; a server that's up answers in well under a second


class PriceHistory:
    def __init__(self, points=(), adjusted=False):
        points = sorted(points)
        self.dates = [d for d, _ in points]
        self.values = [v for _, v in points]
        self.adjusted = adjusted  # past prices are split/bonus-adjusted (Yahoo); manual prices are not

    def __bool__(self):
        return bool(self.dates)

    def point_at(self, day):
        """(date, price) on `day`, or the last one before it (weekends, holidays)."""
        i = bisect_right(self.dates, day) - 1
        return (self.dates[i], self.values[i]) if i >= 0 else None

    def at(self, day):
        point = self.point_at(day)
        return point[1] if point else None

    @property
    def latest(self):
        return (self.dates[-1], self.values[-1]) if self.dates else None


def _connect(address, timeout, source_address=None):
    """socket.create_connection, but IPv4 addresses first, each with a short connect timeout. Some
    networks advertise IPv6 that goes nowhere: Yahoo lists four IPv6 addresses first, and waiting out
    the full timeout on each cost 80 s per fetch before IPv4 was tried."""
    host, port = address
    infos = sorted(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM), key=lambda a: a[0] != socket.AF_INET)
    timeout = timeout if isinstance(timeout, (int, float)) else socket.getdefaulttimeout()
    error = OSError(f"no address for {host}")
    for family, kind, proto, _, addr in infos:
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(min(CONNECT_TIMEOUT, timeout or CONNECT_TIMEOUT))
            if source_address:
                sock.bind(source_address)
            sock.connect(addr)
            sock.settimeout(timeout)
            return sock
        except OSError as exc:
            error = exc
            sock.close()
    raise error


class _HTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect   # http.client's hook for opening the socket


class _HTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPSConnection, req, context=_TLS)


_TLS = ssl.create_default_context()
_OPENER = urllib.request.build_opener(_HTTPSHandler)


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (finance-dashboard)"})
    with _OPENER.open(request, timeout=20) as response:
        return response.read()


def _get_json(url):
    return json.loads(_get(url))


def _fetch_mfapi(code):
    payload = _get_json(f"https://api.mfapi.in/mf/{code}")
    return [[datetime.strptime(row["date"], "%d-%m-%Y").date().isoformat(), float(row["nav"])]
            for row in payload.get("data", []) if float(row["nav"]) > 0]


def _fetch_yahoo(symbol):
    payload = _get_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
                        f"?period1=0&period2={int(time.time())}&interval=1d")
    result = payload["chart"]["result"][0]
    tz = timezone(timedelta(seconds=result["meta"].get("gmtoffset", 19800)))
    closes = result["indicators"]["quote"][0]["close"]
    return [[datetime.fromtimestamp(ts, tz).date().isoformat(), round(close, 4)]
            for ts, close in zip(result.get("timestamp", []), closes) if close]


IBJA_FINENESS = ("999", "995", "916", "750", "585")   # the gold finenesses IBJA publishes
# Where each metal's rates are on ibjarates.com: the hidden chart field and its series, and the
# recent-days table's columns, each by fineness; and how many grams a quoted rate is for.
IBJA_METALS = {
    "gold": {"chart": "HdnGold", "series": {f: f"purity{f}" for f in IBJA_FINENESS},
             "columns": {f: f for f in IBJA_FINENESS}, "grams": 10},
    "silver": {"chart": "HdnSilver", "series": {"999": "silverRate"}, "columns": {"999": "Silver 999"}, "grams": 1000},
    "platinum": {"chart": None, "series": {}, "columns": {"999": "Platinum 999"}, "grams": 10},
}
_IBJA_DATE = re.compile(r"\d{2}/\d{2}/20\d{2}")


def ibja_code(metal, fineness):
    """The feed code for a metal and fineness. Gold's is the bare fineness, as its cache files already use."""
    return fineness if metal == "gold" else f"{metal}-{fineness}"


def _ibja_day(text):
    return datetime.strptime(text, "%d/%m/%Y").date().isoformat()


def _ibja_table(page):
    """{column: {date: rate}} from the recent-days tables (each gold fineness, silver and platinum, for
    about a week). The AM table comes before the PM one, so PM wins."""
    cells = [c.strip() for c in re.sub(r"<[^>]+>", "|", page[page.find("Previous Dates"):]).split("|") if c.strip()]
    columns, rates = [], {}
    for i, cell in enumerate(cells):
        if not columns and cells[i:i + len(IBJA_FINENESS)] == list(IBJA_FINENESS):
            columns = list(takewhile(lambda c: not _IBJA_DATE.fullmatch(c), cells[i:]))
        elif columns and _IBJA_DATE.fullmatch(cell):
            values = cells[i + 1:i + 1 + len(columns)]
            if len(values) == len(columns) and all(v.isdigit() for v in values):
                for column, value in zip(columns, values):
                    rates.setdefault(column, {})[_ibja_day(cell)] = int(value)
    return rates


def parse_ibja(page, code):
    """Closing (PM) ₹ per gram for one metal and fineness from the ibjarates.com home page.

    code is a gold fineness ("916") or metal-fineness ("silver-925", "platinum-950"). The page has:
    - the charts' data, hidden fields with about four months of gold 999 and 916, and silver 999;
    - the recent-days tables, every gold fineness plus silver 999 and platinum 999 for about a week.
    A fineness IBJA doesn't quote is its metal's 999 rate scaled by fineness, which matches IBJA's own
    gold rates to about 0.1%. Rates are per 10 g (gold, platinum) or per kg (silver).
    """
    metal, _, fineness = code.rpartition("-")
    spec = IBJA_METALS[metal or "gold"]
    scale = int(fineness) / 999

    def pick(found, names):
        """This fineness's own series when IBJA quotes it, else the 999 series scaled down."""
        if names.get(fineness) in found:
            return found[names[fineness]], 1
        return found.get(names.get("999"), ()), scale

    points = {}
    field = re.search(rf'id="{spec["chart"]}"[^>]*value="([^"]*)"', page) if spec["chart"] else None
    chart = json.loads(html.unescape(field.group(1))) if field else {}
    series, factor = pick(chart, spec["series"])
    points.update((_ibja_day(day), value * factor) for day, value in zip(chart.get("labels", []), series))
    recent, factor = pick(_ibja_table(page), spec["columns"])
    points.update((day, value * factor) for day, value in dict(recent).items())
    if not points:
        raise ValueError(f"no {metal or 'gold'} rates found on ibjarates.com; the page layout may have changed")
    return sorted([day, round(value / spec["grams"], 2)] for day, value in points.items())


def _fetch_ibja(code):
    return parse_ibja(_get("https://ibjarates.com/").decode("utf-8", errors="ignore"), code)


# kind -> (fetcher, whether past prices are split-adjusted)
FEEDS = {"mfapi": (_fetch_mfapi, False), "yahoo": (_fetch_yahoo, True), "ibja": (_fetch_ibja, False)}


def _cache_path(feed, cache_dir):
    return cache_dir / f"{feed['kind']}_{re.sub(r'[^A-Za-z0-9]+', '_', str(feed['code']))}.json"


def load(feed, cache_dir):
    path = _cache_path(feed, cache_dir)
    if feed["kind"] not in FEEDS or not path.exists():
        return None
    cached = json.loads(path.read_text())
    return PriceHistory(((date.fromisoformat(d), v) for d, v in cached["points"]), adjusted=FEEDS[feed["kind"]][1])


def last_fetched(feeds, cache_dir):
    times = [json.loads(p.read_text())["fetched_at"] for p in (_cache_path(f, cache_dir) for f in feeds) if p.exists()]
    return min(times) if times else None


def refresh(feeds, cache_dir, force=False):
    """Fetch stale histories. A failure keeps the old cache; returns {code: error}."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    errors = {}
    for feed in feeds:
        if feed["kind"] not in FEEDS:
            continue
        path = _cache_path(feed, cache_dir)
        if not force and path.exists() and time.time() - json.loads(path.read_text())["fetched_at"] < STALE_AFTER_SECONDS:
            continue
        try:
            fetched = FEEDS[feed["kind"]][0](feed["code"])
        except Exception as exc:  # network down, symbol unknown, API changed: keep serving the cache
            errors[str(feed["code"])] = str(exc)
            continue
        # Merge into the cache: IBJA only shows recent months, so older days live on here.
        # Fresh values win, which also picks up Yahoo restating history after a split.
        points = dict(json.loads(path.read_text())["points"]) if path.exists() else {}
        points.update(dict(fetched))
        path.write_text(json.dumps({"fetched_at": time.time(), "points": sorted([d, v] for d, v in points.items())},
                                   separators=(",", ":")))
    return errors
