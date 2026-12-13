"""Prior belief about outage frequency and duration in Cote d'Ivoire, used until the shop has its own log.

Sources (retrieved 2026-12-13, see data/SOURCES.md):
- World Bank Enterprise Survey 2023, Cote d'Ivoire: 3.5 electrical outages in a typical month
  for firms; 80.3% of firms report outages.
- ANARE-CI figures quoted in the JICA 2015 energy-sector diagnostic: without exceptional events,
  SAIDI 30 h 21 min and SAIFI 33 interruptions per customer per year; exceptional events add
  27 h 45 min over 9 interruptions. The report itself says the calculation method is not confirmed
  to match international rules, and the data is for 2015.
Mean duration per interruption: normal 30.35 h / 33 = 0.92 h, exceptional 27.75 h / 9 = 3.08 h.
ASSUMPTION (not in the sources): each class is exponentially distributed. The means are sourced,
the shape is not.
"""
import math

RATE_PER_30_DAYS = 3.5
CLASSES = ((33, (30 + 21 / 60) / 33), (9, (27 + 45 / 60) / 9))   # (SAIFI count, mean hours)
_TOTAL = sum(n for n, _ in CLASSES)


def cdf(x):
    if x <= 0:
        return 0.0
    return sum(n / _TOTAL * (1 - math.exp(-x / m)) for n, m in CLASSES)


def mean_hours():
    return sum(n / _TOTAL * m for n, m in CLASSES)


class Quantiles:
    """Distribution given by 200 equally spaced quantile midpoints (linear interpolation, flat beyond the ends)."""
    def __init__(self, q):
        self.q = list(q)

    def cdf(self, x):
        q = self.q
        if x <= q[0]:
            return 0.5 / len(q) if x == q[0] else 0.0
        if x >= q[-1]:
            return 1.0
        import bisect
        i = bisect.bisect_right(q, x) - 1
        span = q[i + 1] - q[i]
        frac = 0.0 if span <= 0 else (x - q[i]) / span
        return (i + 0.5 + frac) / len(q)

    def mean_hours(self):
        return sum(self.q) / len(self.q)


class Ivorian:
    cdf = staticmethod(cdf)
    mean_hours = staticmethod(mean_hours)


class Mixed:
    def __init__(self, a, b, w_b):
        self.a, self.b, self.w = a, b, w_b

    def cdf(self, x):
        return (1 - self.w) * self.a.cdf(x) + self.w * self.b.cdf(x)

    def mean_hours(self):
        return (1 - self.w) * self.a.mean_hours() + self.w * self.b.mean_hours()


from .prior_accra import QUANTILES  # noqa: E402

IVOIRIEN = Ivorian()
ACCRA = Quantiles(QUANTILES)
# Default: 25% sourced Ivorian (ANARE 2015) + 75% measured Accra (2022). The 75% is a hedge chosen on Ghanaian held-out
# districts (CRPS 1.594 vs 1.591 for Accra alone, p90 calibration 11.6% vs 9.1%); it cannot be validated for Cote d'Ivoire.
DEFAULT = Mixed(IVOIRIEN, ACCRA, 0.75)
