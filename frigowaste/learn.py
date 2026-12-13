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
import bisect
import math

from . import prior

N0 = 15                 # prior counts as this many observed cuts
SIGMA_H = 2.0
DEFAULT = {"n0": N0, "sigma": SIGMA_H, "ctx": True}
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


def weights(outages, hour=None, gap_h=None, sigma=SIGMA_H):
    gaps = gaps_before(outages)
    w = []
    for o, g in zip(outages, gaps):
        x = 1.0
        if hour is not None:
            d = _circ(o.start.hour + o.start.minute / 60, hour)
            x *= max(FLOOR, math.exp(-d * d / (2 * sigma ** 2)))
        if gap_h is not None and g is not None:
            x *= 1.0 if (g < CLUSTER_GAP_H) == (gap_h < CLUSTER_GAP_H) else 0.5
        w.append(x)
    return w


def belief(outages, hour=None, gap_h=None, params=None):
    """Returns (cdf function, info dict). params: {"n0", "sigma", "ctx"} (ctx False = ignore hour and gap)."""
    pr = {**DEFAULT, **(params or {})}
    pri = pr.get("prior", prior.DEFAULT)   # any object with cdf(x); default = prior.DEFAULT (see prior.py)
    if not pr["ctx"]:
        hour = gap_h = None
    pairs = sorted(zip([o.hours for o in outages], weights(outages, hour, gap_h, pr["sigma"]) if outages else []))
    ds = [d for d, _ in pairs]
    cum = [0.0]
    for _, w in pairs:
        cum.append(cum[-1] + w)
    tw = cum[-1]
    n_eff = (tw * tw / sum(w * w for _, w in pairs)) if tw > 0 else 0.0
    wd = n_eff / (n_eff + pr["n0"])

    def cdf(x):
        emp = cum[bisect.bisect_right(ds, x)] / tw if tw > 0 else 0.0
        return (1 - wd) * pri.cdf(x) + wd * emp

    return cdf, {"n": len(ds), "n_eff": round(n_eff, 1), "weight_data": round(wd, 2)}


def _inverse(cdf, p, hi=500.0):
    lo = 0.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if cdf(mid) >= p:
            hi = mid
        else:
            lo = mid
    return hi


def scenarios(outages, elapsed=0.0, hour=None, gap_h=None, k=20, params=None):
    """k equally likely remaining durations (hours), given the cut already lasted `elapsed` hours."""
    cdf, info = belief(outages, hour, gap_h, params)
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


# ---- does the model beat the prior on this shop's own history? ----
MIN_TRAIN = 10
MIN_TO_TUNE = 30
CTX_MARGIN = 0.05       # context must beat plain history by 5% (2% adopted a non-existent effect in 12-38% of no-effect worlds)
GRID = [{"n0": n0, "sigma": sg, "ctx": ctx} for ctx in (False, True) for n0 in (5, 15, 40) for sg in ((2.0,) if not ctx else (1.0, 2.0, 4.0))]


def _crps(samples, y):
    """CRPS of an equally-weighted sample forecast (lower is better), hours."""
    k = len(samples)
    a = sum(abs(x - y) for x in samples) / k
    b = sum(abs(x - z) for x in samples for z in samples) / (2 * k * k)
    return a - b


def backtest(outages, params, k=12, last=120, first=None):
    """Walk-forward: forecast each cut's duration from the cuts before it only. Mean CRPS (hours) or None."""
    n = len(outages)
    if n <= MIN_TRAIN:
        return None
    gaps = gaps_before(outages)
    tot, cnt = 0.0, 0
    for i in range(max(MIN_TRAIN, n - last) if first is None else first, n):
        tr = outages[:i]
        o = outages[i]
        sc, _ = scenarios(tr, 0.0, o.start.hour + o.start.minute / 60, gaps[i], k, params)
        tot += _crps(sc, o.hours)
        cnt += 1
    return tot / cnt


def check(outages):
    """Compares prior only, data without context, and data with context; picks parameters by walk-forward CRPS.
    Parameters are only tuned from MIN_TO_TUNE cuts on; the context model is chosen only if it beats the
    context-free one by more than CTX_MARGIN (otherwise the simpler model wins)."""
    n = len(outages)
    if n <= MIN_TRAIN:
        return {"tested": 0, "params": dict(DEFAULT, ctx=False), "note": f"need more than {MIN_TRAIN} cuts to test the model"}
    prior_only = backtest(outages, {"n0": 1e12, "ctx": False})
    plain = backtest(outages, {"n0": DEFAULT["n0"], "ctx": False})
    ctx = backtest(outages, DEFAULT)
    res = {"tested": min(n - MIN_TRAIN, 120), "crps_prior": round(prior_only, 3), "crps_data": round(plain, 3), "crps_context": round(ctx, 3)}
    if n < MIN_TO_TUNE:
        res.update(params=dict(DEFAULT, ctx=False), note=f"fewer than {MIN_TO_TUNE} cuts: defaults kept, context off")
        return res
    scores = [(backtest(outages, g), i) for i, g in enumerate(GRID)]
    best_plain = min((sc, i) for sc, i in scores if not GRID[i]["ctx"])
    best_ctx = min((sc, i) for sc, i in scores if GRID[i]["ctx"])
    use_ctx = best_ctx[0] < best_plain[0] * (1 - CTX_MARGIN)
    chosen = GRID[best_ctx[1] if use_ctx else best_plain[1]]
    res.update(params=dict(chosen), crps_chosen=round(min(best_ctx[0], best_plain[0]) if use_ctx else best_plain[0], 3),
               note="context kept: it predicts better on this shop's history" if use_ctx else
                    "context dropped: it does not predict better than the plain history here")
    return res
