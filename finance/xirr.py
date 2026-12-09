"""XIRR: the annualised return of irregular cash flows (what Excel's XIRR computes)."""


def xirr(flows):
    """flows: [(date, amount)], money you put in negative, money you got back positive.

    Returns the annual rate as a fraction (0.12 = 12%), or None when undefined.
    """
    flows = [(d, a) for d, a in flows if abs(a) > 1e-9]
    if not flows or all(a >= 0 for _, a in flows) or all(a <= 0 for _, a in flows):
        return None
    start = min(d for d, _ in flows)
    years = [((d - start).days / 365.0, a) for d, a in flows]
    if max(t for t, _ in years) < 1 / 365:
        return None

    def npv(rate):
        return sum(a / (1 + rate) ** t for t, a in years)

    # Bisection on (-99.99%, 10000%): slower than Newton but never diverges.
    low, high = -0.9999, 100.0
    f_low, f_high = npv(low), npv(high)
    if f_low * f_high > 0:
        return None
    for _ in range(200):
        mid = (low + high) / 2
        f_mid = npv(mid)
        if abs(f_mid) < 1e-7:
            break
        if f_low * f_mid < 0:
            high, f_high = mid, f_mid
        else:
            low, f_low = mid, f_mid
    return (low + high) / 2
