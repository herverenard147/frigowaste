"""Synthetic worlds with KNOWN ground truth, to test whether the learning model finds real effects and does
not invent absent ones. These are not claims about any real grid; every effect size is chosen by us."""
import math
import random
from datetime import datetime, timedelta

from .outages import Outage

T0 = datetime(2026, 1, 1)
WORLDS = ("plain", "hour", "cluster", "prior_like")


def _prior_draw(rnd):
    from . import prior
    n, mean = prior.CLASSES[0] if rnd.random() < prior.CLASSES[0][0] / sum(c for c, _ in prior.CLASSES) else prior.CLASSES[1]
    return rnd.expovariate(1 / mean)


def generate(kind, n, seed, rate_per_day=0.5):
    """n non-overlapping cuts in time order.
    plain: random start hour, iid lognormal durations (median 1.5 h).
    hour: cuts cluster at 02h/14h/20h; evening cuts last about 6 h, others about 0.4 h.
    cluster: a cut that starts within 6 h of the previous end lasts 4x longer.
    prior_like: durations drawn from the sourced prior itself, start hours uniform."""
    if kind not in WORLDS:
        raise ValueError(kind)
    rnd = random.Random(seed)
    t, prev_end, out = 0.0, None, []
    while len(out) < n:
        gap = rnd.expovariate(rate_per_day / 24)
        if kind == "cluster" and prev_end is not None and rnd.random() < 0.35:
            gap = rnd.uniform(0.2, 5.0)
        start = (prev_end if prev_end is not None else 0.0) + max(gap, 0.01)
        hr = start % 24
        if kind == "hour":
            hr_pick = rnd.choice((2, 14, 20))
            start = start - hr + hr_pick + (24 if hr_pick < hr else 0) + rnd.random() * 0.5
            hr = start % 24
        if kind == "hour":
            d = (6.0 if 18 <= hr < 22 else 0.4) * (0.7 + 0.6 * rnd.random())
        elif kind == "cluster":
            d = rnd.lognormvariate(math.log(0.8), 0.6) * (4.0 if gap < 6 and prev_end is not None else 1.0)
        elif kind == "prior_like":
            d = _prior_draw(rnd)
        else:
            d = rnd.lognormvariate(math.log(1.5), 0.8)
        d = max(d, 0.02)
        if prev_end is not None and start < prev_end:
            start = prev_end + 0.01
        out.append(Outage(T0 + timedelta(hours=start), T0 + timedelta(hours=start + d)))
        prev_end = start + d
    return out
