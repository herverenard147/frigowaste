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
