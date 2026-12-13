"""Learns outage duration and risk from the shop's own cuts, starting from the sourced prior.

Duration model: the belief about one cut's duration is a mixture of the prior (prior.py) and the
shop's past cuts. Each past cut is weighted by how similar its context was to the current one:
- time of day: circular Gaussian on the start hour (sigma 2 h), never below 0.2;
- clustering: a cut that starts within CLUSTER_GAP_H of the previous one is compared with past cuts
  that also followed a short gap (weight 1) and with those that did not (weight 0.5).
The more specific the context, the smaller the effective sample size n_eff, and the more weight
goes back to the prior: weight_data = n_eff / (n_eff + N0).
Whether these two effects exist in a given grid is not known; the weights only make them matter
when the log contains enough cuts, and the prior takes over otherwise.
"""
import math

from . import prior

N0 = 15                 # prior counts as this many observed cuts
SIGMA_H = 2.0
FLOOR = 0.2
CLUSTER_GAP_H = 6.0


def _circ(a, b):
    d = abs(a - b) % 24
    return min(d, 24 - d)


def gaps_before(outages):
    """Hours between the end of the previous cut and the start of each cut (None for the first)."""
    out = [None]
    for a, b in zip(outages, outages[1:]):
        out.append((b.start - a.end).total_seconds() / 3600)
    return out


def weights(outages, hour=None, gap_h=None):
    gaps = gaps_before(outages)
    w = []
    for o, g in zip(outages, gaps):
        x = 1.0
        if hour is not None:
            d = _circ(o.start.hour + o.start.minute / 60, hour)
            x *= max(FLOOR, math.exp(-d * d / (2 * SIGMA_H ** 2)))
        if gap_h is not None and g is not None:
            x *= 1.0 if (g < CLUSTER_GAP_H) == (gap_h < CLUSTER_GAP_H) else 0.5
        w.append(x)
    return w


def belief(outages, hour=None, gap_h=None):
    """Returns (cdf function, info dict)."""
    d = [o.hours for o in outages]
    w = weights(outages, hour, gap_h) if outages else []
    tw = sum(w)
    n_eff = (tw * tw / sum(x * x for x in w)) if tw > 0 else 0.0
    wd = n_eff / (n_eff + N0)

    def cdf(x):
        emp = sum(wi for di, wi in zip(d, w) if di <= x) / tw if tw > 0 else 0.0
        return (1 - wd) * prior.cdf(x) + wd * emp

    return cdf, {"n": len(d), "n_eff": round(n_eff, 1), "weight_data": round(wd, 2)}


def _inverse(cdf, p, hi=500.0):
    lo = 0.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if cdf(mid) >= p:
            hi = mid
        else:
            lo = mid
    return hi


def scenarios(outages, elapsed=0.0, hour=None, gap_h=None, k=20):
    """k equally likely remaining durations (hours), given the cut already lasted `elapsed` hours."""
    cdf, info = belief(outages, hour, gap_h)
    f0 = cdf(elapsed)
    if 1 - f0 < 1e-9:
        raise ValueError(f"a cut of {elapsed} h is beyond anything the model considers possible")
    out = [_inverse(cdf, f0 + (1 - f0) * (j + 0.5) / k) - elapsed for j in range(k)]
    return [max(x, 1e-3) for x in out], info


def hour_factors(outages):
    """Relative cut rate for each start hour (mean 1), smoothed by adding one pseudo-cut per hour."""
    counts = [0] * 24
    for o in outages:
        counts[o.start.hour] += 1
    sm = [c + 1 for c in counts]
    mean = sum(sm) / 24
    return [x / mean for x in sm]


def cuts_per_day(outages, window_days):
    """Prior (3.5 per 30 days) counted as one pseudo-month of observation."""
    return (prior.RATE_PER_30_DAYS + len(outages)) / (30 + window_days)


def risk_next(outages, window_days, start_hour, horizon_h):
    """Probability that at least one cut starts within the next horizon_h hours."""
    rate_h = cuts_per_day(outages, window_days) / 24
    f = hour_factors(outages)
    expected, t = 0.0, 0.0
    while t < horizon_h:
        step = min(1.0, horizon_h - t)
        expected += rate_h * f[int(start_hour + t) % 24] * step
        t += step
    return 1 - math.exp(-expected)
