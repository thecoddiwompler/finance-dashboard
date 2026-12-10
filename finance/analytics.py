"""Everything the dashboard shows, computed from the ledger."""

from collections import defaultdict
from datetime import date, timedelta

from . import ledger, prices, tax
from .config import load_settings
from .instruments import INSTRUMENT_TYPES, UnitHolding
from .instruments.mutual_fund import MutualFund
from .models import AssetClass, Liquidity, TaxClass, TxnType
from .xirr import xirr

# "What if every rupee had gone into Nifty 50?" uses this index fund's NAV as the index.
BENCHMARK = {"name": "Nifty 50", "feed": {"kind": "mfapi", "code": "120716"}}
FD_RATE = 0.07
MIN_NEW_MONEY = 500  # below this, a day's net inflow is leftover from a sell-and-rebuy, not an investment
KIND_ORDER = list(INSTRUMENT_TYPES)
ASSET_CLASS_ORDER = [a.value for a in AssetClass]
LIQUIDITY_ORDER = [l.value for l in Liquidity]


def _r(x, digits=2):
    return None if x is None else round(x, digits)


def price_feeds(instruments):
    unique = {}
    for feed in [i.price_feed() for i in instruments] + [BENCHMARK["feed"]]:
        if feed:
            unique[(feed["kind"], str(feed["code"]))] = feed
    return list(unique.values())


def net_daily(instruments):
    """Investment cash flows netted per day within each instrument type, so a same-day sell-and-rebuy
    (tax harvesting, moving between AMCs) isn't counted as new money in and out. Types aren't netted
    against each other, so the portfolio's money in and out are the sum of its tabs'. XIRR is
    unaffected by this."""
    daily = defaultdict(float)
    for inst in instruments:
        for day, amount in inst.external:
            daily[day, inst.kind] += amount
    return sorted((day, amount) for (day, _), amount in daily.items())


def analyze(paths, today=None, settings=None):
    today = today or date.today()
    settings = settings or load_settings(paths)
    book = ledger.load(paths)
    base = {"today": today.isoformat(), "data_dir": str(paths.root), "stale": book.stale, "sources": book.sources,
            "settings": {"file": str(paths.settings), "new_regime_from":
                         tax.fy_label(settings.new_regime_from) if settings.new_regime_from is not None else None}}
    if not book.instruments:
        return {**base, "empty": True}

    instruments = book.instruments
    for inst in instruments:
        history = prices.load(inst.price_feed(), paths.prices) if inst.price_feed() else None
        if history:
            inst.use_price_feed(history)
    active = [i for i in instruments if i.is_active(today)]
    dates = [d for d in (i.valuation_date() for i in active) if d]
    as_of = min(today, max(dates)) if dates else today

    value = {i: i.value_on(as_of) for i in active}
    cost = {i: i.cost_on(as_of) for i in active}
    total_value, total_cost = sum(value.values()), sum(cost.values())
    investing = [i for i in instruments if i.counts_in_returns]
    invest_value = sum(value[i] for i in active if i.counts_in_returns)
    invest_cost = sum(cost[i] for i in active if i.counts_in_returns)
    external = net_daily(investing)
    money_in = sum(-a for _, a in external if a < 0)
    money_out = sum(a for _, a in external if a > 0)
    realized = [r for i in instruments for r in i.realized]

    samples = _weekly(external[0][0] if external else as_of, as_of)
    curves = {i: ([i.value_on(d) for d in samples], [i.cost_on(d) for d in samples]) for i in instruments}
    bench = prices.load(BENCHMARK["feed"], paths.prices)
    timeline, benchmark = _timeline(investing, external, samples, curves, bench, as_of, money_in - money_out)
    fd_value = _fd_value(external, as_of)
    monthly = _monthly(external, as_of)
    equity_sales = [r for r in realized if r.tax_class is TaxClass.EQUITY]
    funds = [i for i in active if isinstance(i, MutualFund)]
    fund_value = sum(value[i] for i in funds)
    last_short_sale = max((r.sold for r in equity_sales if r.term == "ST"), default=None)
    last_investment = max((d for d, a in external if -a >= MIN_NEW_MONEY), default=None)

    return {
        **base,
        "as_of": as_of.isoformat(),
        "prices_fetched_at": prices.last_fetched(price_feeds(active), paths.prices),   # refresh skips sold holdings
        "kinds": [{"kind": k, "label": INSTRUMENT_TYPES[k].label, "count": sum(1 for i in active if i.kind == k)}
                  for k in KIND_ORDER if any(i.kind == k for i in active)],
        "missing_kinds": [cls.label for k, cls in INSTRUMENT_TYPES.items() if not any(i.kind == k for i in instruments)],
        "summary": {
            "value": _r(total_value), "cost": _r(total_cost), "unrealized": _r(total_value - total_cost),
            "unrealized_pct": _r((total_value - total_cost) / total_cost * 100 if total_cost else None),
            "invest_value": _r(invest_value), "invest_cost": _r(invest_cost),
            "realized": _r(sum(r.gain for r in realized)),
            "income": _r(sum(i.income for i in instruments)), "fees": _r(sum(i.fees for i in instruments)),
            "money_in": _r(money_in), "money_out": _r(money_out), "net_invested": _r(money_in - money_out),
            "lifetime_gain": _r(invest_value - (money_in - money_out)),
            "xirr": _r(xirr(external + [(as_of, invest_value)]), 4),
            "active_count": len(active), "exited_count": sum(1 for i in instruments if i not in value and i.flows),
            "direct_share": _r(sum(value[i] for i in funds if i.meta.get("plan") == "Direct") / fund_value * 100)
            if fund_value else None,
            "liquid_value": _r(sum(value[i] for i in active if i.liquidity is Liquidity.LIQUID)),
            "locked_value": _r(sum(value[i] for i in active if i.liquidity is Liquidity.LOCKED)),
            "has_cash": any(i.kind == "cash" for i in instruments),
            "first_date": external[0][0].isoformat() if external else as_of.isoformat(),
            "equity_sold": round(sum(r.proceeds for r in equity_sales)),
            "equity_sold_short_term": round(sum(r.proceeds for r in equity_sales if r.term == "ST")),
            "last_short_term_sale": last_short_sale.isoformat() if last_short_sale else None,
            "last_investment": last_investment.isoformat() if last_investment else None,
        },
        "benchmark": benchmark,
        "fd": {"rate": FD_RATE, "value": _r(fd_value), "gain": _r(fd_value - (money_in - money_out))},
        "timeline": timeline,
        "monthly": monthly,
        "discipline": _discipline(monthly, external, today),
        "allocation": {
            "asset_class": _group(active, value, lambda i: i.asset_class.value, ASSET_CLASS_ORDER),
            "kind": _group(active, value, lambda i: i.kind, KIND_ORDER, {k: c.label for k, c in INSTRUMENT_TYPES.items()}),
            "category": _group(active, value, lambda i: i.category),
            "liquidity": _group(active, value, lambda i: i.liquidity.value, LIQUIDITY_ORDER),
        },
        "by_kind": _by_kind(instruments, value, cost, total_value, samples, curves, bench, as_of, settings),
        "holdings": _holdings(active, value, cost, as_of, today, total_value),
        "exited": _exited(instruments, value),
        "tax": _tax(instruments, active, value, cost, realized, as_of, today, settings),
        "transactions": sorted(
            ({"date": t.date.isoformat(), "name": i.name, "kind": i.kind, "kind_label": i.label, "type": t.type.value,
              "units": t.units, "unit": i.unit, "price": t.price, "amount": t.amount, "note": t.note}
             for i in instruments for t in i.transactions if t.type.value != "FEE"),
            key=lambda t: t["date"], reverse=True),
    }


def _by_kind(instruments, value, cost, total, samples, curves, bench, as_of, settings):
    """One view per instrument type with any history, for its own tab."""
    views = []
    for kind, cls in INSTRUMENT_TYPES.items():
        members = [i for i in instruments if i.kind == kind]
        if not members:
            continue
        active = [i for i in members if i in value]
        v, c = sum(value[i] for i in active), sum(cost[i] for i in active)
        external = net_daily(members)
        money_in = sum(-a for _, a in external if a < 0)
        money_out = sum(a for _, a in external if a > 0)
        realized = [r for i in members for r in i.realized]
        returns = cls.counts_in_returns and bool(external)

        series = {"d": [], "value": [], "cost": [], "bench": []}
        bench_values = _replay(bench, external, samples) if returns else [None] * len(samples)
        for n, day in enumerate(samples):
            day_value = sum(curves[i][0][n] for i in members)
            day_cost = sum(curves[i][1][n] for i in members)
            if series["d"] or day_value or day_cost:   # the chart starts when this type does
                series["d"].append(day.isoformat())
                series["value"].append(round(day_value))
                series["cost"].append(round(day_cost))
                series["bench"].append(bench_values[n])

        benchmark = fd = None
        if returns:
            fd_value = _fd_value(external, as_of)
            fd = {"rate": FD_RATE, "value": _r(fd_value), "gain": _r(fd_value - (money_in - money_out))}
            if bench:
                benchmark = {"name": BENCHMARK["name"], "value": bench_values[-1],
                             "gain": _r(bench_values[-1] - (money_in - money_out)),
                             "xirr": _r(xirr(external + [(as_of, bench_values[-1])]), 4)}
        views.append({
            "kind": kind, "label": cls.label, "counts_in_returns": cls.counts_in_returns,
            "value": _r(v), "cost": _r(c), "unrealized": _r(v - c), "unrealized_pct": _r((v - c) / c * 100 if c else None),
            "weight": _r(v / total * 100 if total else 0),
            "money_in": _r(money_in), "money_out": _r(money_out), "net_invested": _r(money_in - money_out),
            "lifetime_gain": _r(v - (money_in - money_out)) if returns else None,
            "realized": _r(sum(r.gain for r in realized)), "income": _r(sum(i.income for i in members)),
            "fees": _r(sum(i.fees for i in members)),
            "xirr": _r(xirr(external + [(as_of, v)]), 4) if returns else None,
            "active_count": len(active), "exited_count": sum(1 for i in members if i not in value and i.flows),
            "first_date": min((i.first_date for i in members if i.first_date), default=as_of).isoformat(),
            "benchmark": benchmark, "fd": fd, "timeline": series, "monthly": _monthly(external, as_of),
            "allocation": {
                "asset_class": _group(active, value, lambda i: i.asset_class.value, ASSET_CLASS_ORDER),
                "category": _group(active, value, lambda i: i.category),
                "provider": _group(active, value, lambda i: i.provider or "Not recorded"),
                "liquidity": _group(active, value, lambda i: i.liquidity.value, LIQUIDITY_ORDER),
            },
            "by_fy": _years(members, external, as_of, settings),
            "pension": _pension(members),
        })
    return views


def _pension(members):
    """EPS across all your employers: what each paid in, and the wage months covered (your service).
    Closed accounts count too: EPS stays where it was paid in, and service adds up across employers."""
    accounts = sorted(((i, i.meta["eps"]) for i in members if i.meta.get("eps")),
                      key=lambda a: a[1]["months"][:1] or ["9999-12"])
    if not accounts:
        return None
    seen, rows = set(), []
    for i, eps in accounts:
        new = [m for m in eps["months"] if m not in seen]   # a month paid by both employers in a move counts once
        seen.update(eps["months"])
        rows.append({"name": i.provider or i.name, "paid": _r(eps["paid"]), "months": len(new),
                     "first": eps["months"][0] if eps["months"] else None,
                     "last": eps["months"][-1] if eps["months"] else None})
    return {"paid": _r(sum(eps["paid"] for _, eps in accounts)), "months": len(seen),
            "first": min(seen) if seen else None, "accounts": rows}


def _deductions_by_fy(instruments, settings):
    """{FY start: amount}: what you could deduct each year under that year's regime (settings.toml)."""
    out = defaultdict(float)
    for inst in instruments:
        for day, amount, section in inst.deductions():
            year = tax.fy_start(day)
            if tax.allowed(section, tax.regime(year, settings.new_regime_from)):
                out[year] += amount
    return out


def _years(members, external, as_of, settings):
    """Year-by-year activity for one instrument type: money in and out, income, gains booked,
    deductions, and the value at each year's end (or today, for the year in progress)."""
    first = min((i.first_date for i in members if i.first_date), default=as_of)
    rows = {y: {"money_in": 0.0, "money_out": 0.0, "income": 0.0, "realized": 0.0}
            for y in range(tax.fy_start(first), tax.fy_start(as_of) + 1)}
    deductions = _deductions_by_fy(members, settings)

    def add(day, column, amount):
        if tax.fy_start(day) in rows:
            rows[tax.fy_start(day)][column] += amount

    for day, amount in external:
        add(day, "money_in" if amount < 0 else "money_out", abs(amount))
    for inst in members:
        for t in inst.transactions:
            if t.type in (TxnType.INTEREST, TxnType.DIVIDEND):
                add(t.date, "income", t.amount)
        for r in inst.realized:
            add(r.sold, "realized", r.gain)
    out = []
    for y, row in sorted(rows.items(), reverse=True):
        end = min(date(y + 1, 3, 31), as_of)
        out.append({"fy": tax.fy_label(y), "end": end.isoformat(), "value": round(sum(i.value_on(end) for i in members)),
                    **{k: round(v) for k, v in row.items()},
                    "deductions": round(deductions[y]), "regime": tax.regime(y, settings.new_regime_from)})
    return out


def _group(active, value, key, order=None, labels=None):
    totals = defaultdict(float)
    for inst in active:
        totals[key(inst)] += value[inst]
    total = sum(totals.values())
    rank = (lambda k: order.index(k) if k in order else len(order)) if order else (lambda k: 0)
    return [{"name": k, "label": (labels or {}).get(k, k), "value": _r(v), "weight": _r(v / total * 100 if total else 0)}
            for k, v in sorted(totals.items(), key=lambda kv: (rank(kv[0]), -kv[1]))]


def _holdings(active, value, cost, as_of, today, total):
    rows = []
    for inst in active:
        v, c = value[inst], cost[inst]
        row = {"kind": inst.kind, "kind_label": inst.label, "name": inst.name, "category": inst.category,
               "provider": inst.provider, "plan": inst.meta.get("plan"), "value": _r(v), "cost": _r(c),
               "gain": _r(v - c), "gain_pct": _r((v - c) / c * 100 if c else None),
               "xirr": _r(xirr(inst.flows + [(as_of, v)]), 4) if inst.counts_in_returns else None,
               "weight": _r(v / total * 100 if total else 0), "since": inst.first_date.isoformat(),
               "units": None, "price": None, "avg_cost": None, "lt_share": None, "lt_gain": None,
               "note": inst.note(as_of)}
        if isinstance(inst, UnitHolding):
            units = inst.units
            row.update(units=_r(units, 3), unit=inst.unit, price=_r(inst.price_on(as_of), 4), avg_cost=_r(c / units, 4))
            if inst.tax_class is not TaxClass.EXEMPT:
                # The lots you could sell today at the long-term rate: their share of the units, and their gain
                long_term = [l for l in inst.lots if tax.term(inst.tax_class, l.date, today) == "LT"]
                row["lt_share"] = _r(sum(l.units for l in long_term) / units * 100)
                price = inst.price_on(as_of)
                if price is not None:
                    row["lt_gain"] = _r(sum(l.units * price - l.cost for l in long_term))
        rows.append(row)
    return sorted(rows, key=lambda r: (KIND_ORDER.index(r["kind"]), -r["value"]))


def _exited(instruments, value):
    rows = []
    for inst in instruments:
        if inst in value or not inst.flows:
            continue
        first, last = inst.first_date, inst.last_date
        rows.append({"name": inst.name, "kind": inst.kind, "kind_label": inst.label, "category": inst.category,
                     "first": first.isoformat(), "last": last.isoformat(), "held_days": (last - first).days,
                     # Money that came out: sales, payouts and switches. Interest credited to a balance
                     # is already inside the amount that came out, so it isn't added again.
                     "invested": _r(inst.invested), "withdrawn": _r(sum(a for _, a in inst.flows if a > 0)),
                     "moved": bool(inst.moved_out),
                     "gain": _r(sum(a for _, a in inst.flows)), "xirr": _r(xirr(inst.flows), 4)})
    return sorted(rows, key=lambda r: r["last"], reverse=True)


def _weekly(start, end):
    samples, day = [], start
    while day < end:
        samples.append(day)
        day += timedelta(days=7)
    samples.append(end)
    return samples


def _replay(bench, external, samples):
    """The same cash flows put into the benchmark instead: its value on each sample day."""
    if not bench:
        return [None] * len(samples)

    def bench_price(d):
        price = bench.at(d)
        return price if price is not None else bench.values[0]

    out, units, flow_i = [], 0.0, 0
    for day in samples:
        while flow_i < len(external) and external[flow_i][0] <= day:
            units -= external[flow_i][1] / bench_price(external[flow_i][0])
            flow_i += 1
        out.append(round(units * bench_price(day)))
    return out


def _fd_value(external, as_of):
    return sum(-a * (1 + FD_RATE) ** ((as_of - d).days / 365) for d, a in external)


def _timeline(investing, external, samples, curves, bench, as_of, net_invested):
    """Weekly value vs cost, plus the same cash flows replayed into the benchmark."""
    series = {"d": [d.isoformat() for d in samples],
              "value": [round(sum(curves[i][0][n] for i in investing)) for n in range(len(samples))],
              "cost": [round(sum(curves[i][1][n] for i in investing)) for n in range(len(samples))],
              "bench": _replay(bench, external, samples)}
    benchmark = None
    if bench and external:
        bench_value = series["bench"][-1]
        benchmark = {"name": BENCHMARK["name"], "value": bench_value, "gain": _r(bench_value - net_invested),
                     "xirr": _r(xirr(external + [(as_of, bench_value)]), 4)}
    return series, benchmark


def _months(start, end):
    months, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        months.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def _monthly(external, as_of):
    if not external:
        return []
    by_month = {m: {"in": 0.0, "out": 0.0} for m in _months(external[0][0], as_of)}
    for d, a in external:
        key = d.strftime("%Y-%m")
        if key in by_month:
            by_month[key]["in" if a < 0 else "out"] += abs(a)
    return [{"m": m, "in": round(v["in"]), "out": round(v["out"])} for m, v in by_month.items()]


def _discipline(monthly, external, today):
    invested = [row["in"] >= MIN_NEW_MONEY for row in monthly]
    longest = run = 0
    for hit in invested:
        run = run + 1 if hit else 0
        longest = max(longest, run)
    current = 0
    tail = invested[:-1] if invested and not invested[-1] else invested
    for hit in reversed(tail):  # a month still in progress doesn't break the streak
        if not hit:
            break
        current += 1
    last12 = monthly[-12:]
    this_fy = tax.fy_start(today)
    return {
        "months_invested_12": sum(1 for row in last12 if row["in"] >= MIN_NEW_MONEY),
        "invested_12": sum(row["in"] for row in last12),
        "withdrawn_12": sum(row["out"] for row in last12),
        "avg_monthly_12": round(sum(row["in"] for row in last12) / max(len(last12), 1)),
        "current_streak": current, "longest_streak": longest,
        "invested_this_fy": round(sum(-a for d, a in external if a < 0 and tax.fy_start(d) == this_fy)),
    }


def _tax(instruments, active, value, cost, realized, as_of, today, settings):
    this_fy = tax.fy_start(today)
    by_fy = defaultdict(lambda: {"equity_lt": 0.0, "equity_st": 0.0, "other_lt": 0.0, "other_st": 0.0})
    for r in realized:
        if r.term is not None:
            bucket = "equity" if r.tax_class is TaxClass.EQUITY else "other"
            by_fy[tax.fy_start(r.sold)][f"{bucket}_{r.term.lower()}"] += r.gain
    deductions = _deductions_by_fy(instruments, settings)

    unrealized = {"equity_lt": 0.0, "equity_st": 0.0, "other": 0.0, "exempt": 0.0}
    upcoming = {"value": 0.0, "gain": 0.0, "next_date": None}
    harvestable_funds = []
    for inst in active:
        if not inst.counts_in_returns:
            continue
        if not isinstance(inst, UnitHolding):
            unrealized["exempt" if inst.tax_class is TaxClass.EXEMPT else "other"] += value[inst] - cost[inst]
            continue
        price = inst.price_on(as_of)
        if price is None:
            continue
        lt_gain = 0.0
        for lot in inst.lots:
            gain = lot.units * price - lot.cost
            term = tax.term(inst.tax_class, lot.date, today)
            if term is None:
                unrealized["exempt"] += gain
            elif inst.tax_class is not TaxClass.EQUITY:
                unrealized["other"] += gain
            elif term == "LT":
                unrealized["equity_lt"] += gain
                lt_gain += gain
            else:
                unrealized["equity_st"] += gain
                turns_lt = tax.long_term_from(inst.tax_class, lot.date)
                if turns_lt and turns_lt <= today + timedelta(days=60):
                    upcoming["value"] += lot.units * price
                    upcoming["gain"] += gain
                    upcoming["next_date"] = min(filter(None, [upcoming["next_date"], turns_lt]))
        if inst.tax_class is TaxClass.EQUITY and lt_gain > 0:
            harvestable_funds.append((lt_gain, inst, price))

    ltcg_this_fy = by_fy[this_fy]["equity_lt"]
    remaining = max(0.0, tax.EQUITY_LTCG_EXEMPTION - max(0.0, ltcg_this_fy))
    need, plan = remaining, []
    for _, inst, price in sorted(harvestable_funds, key=lambda x: -x[0]):
        if need < 1:
            break
        gain_acc = units_acc = 0.0
        for lot in inst.lots:  # FIFO: the oldest units are always sold first
            if tax.term(TaxClass.EQUITY, lot.date, today) != "LT":
                break
            lot_gain = lot.units * price - lot.cost
            if lot_gain > 0 and gain_acc + lot_gain >= need:
                units_acc += (need - gain_acc) / (lot_gain / lot.units)
                gain_acc = need
                break
            gain_acc += lot_gain
            units_acc += lot.units
        if gain_acc > 0:
            plan.append({"name": inst.name, "units": _r(units_acc, 3), "amount": round(units_acc * price),
                         "gain": round(gain_acc)})
            need -= gain_acc
    harvestable = remaining - max(need, 0.0)

    fy_end = date(this_fy + 1, 3, 31)
    return {
        "fy": tax.fy_label(this_fy), "fy_end": fy_end.isoformat(), "days_left": (fy_end - today).days,
        "ltcg_realized": round(ltcg_this_fy), "stcg_realized": round(by_fy[this_fy]["equity_st"]),
        "exemption": tax.EQUITY_LTCG_EXEMPTION, "remaining": round(remaining), "harvestable": round(harvestable),
        "tax_saving": round(harvestable * tax.EQUITY_LTCG_RATE), "plan": plan,
        "unrealized": {k: round(v) for k, v in unrealized.items()},
        "upcoming_lt": {"value": round(upcoming["value"]), "gain": round(upcoming["gain"]),
                        "next_date": upcoming["next_date"].isoformat() if upcoming["next_date"] else None},
        "rates": {"ltcg": tax.EQUITY_LTCG_RATE, "stcg": tax.EQUITY_STCG_RATE},
        "by_fy": [{"fy": tax.fy_label(y), **{k: round(v) for k, v in by_fy[y].items()},
                   "deductions": round(deductions[y]), "regime": tax.regime(y, settings.new_regime_from)}
                  for y in sorted(set(by_fy) | set(deductions), reverse=True)
                  if any(abs(v) >= 1 for v in [*by_fy[y].values(), deductions[y]])],
    }
