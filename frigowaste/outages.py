"""Outage history: how often, how long, and what to expect when the end time is unknown.

Everything is computed from the shop's own log (CSV: start,end in ISO 8601). With a short
log the numbers are rough; summary() and hour_profile() say how many cuts they rest on.
No outage-duration dataset was found for Cote d'Ivoire, so no default distribution is shipped.
"""
import csv
import sys
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Outage:
    start: datetime
    end: datetime

    @property
    def hours(self):
        return (self.end - self.start).total_seconds() / 3600


def read_log(path):
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for n, r in enumerate(csv.DictReader(f), start=2):
            try:
                o = Outage(datetime.fromisoformat(r["start"]), datetime.fromisoformat(r["end"]))
            except (KeyError, TypeError, ValueError) as e:
                raise ValueError(f"{path} line {n}: invalid row ({e})") from e
            if o.end <= o.start:
                raise ValueError(f"{path} line {n}: end must be after start")
            out.append(o)
    out.sort(key=lambda o: o.start)
    for a, b in zip(out, out[1:]):
        if b.start < a.end:
            raise ValueError(f"outages overlap: {a.start.isoformat()} and {b.start.isoformat()}")
    if not out:
        raise ValueError(f"{path}: no outage in the log")
    return out


def percentile(values, q):
    v = sorted(values)
    if len(v) == 1:
        return v[0]
    pos = q * (len(v) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def summary(outages, window_days=None):
    """Counts and duration statistics. window_days = length of the observation period;
    default is first start to last end, which overstates the rate for short logs."""
    d = [o.hours for o in outages]
    days = window_days or max((outages[-1].end - outages[0].start).total_seconds() / 86400, 1e-9)
    return {
        "n": len(d),
        "window_days": round(days, 1),
        "cuts_per_30_days": round(len(d) / days * 30, 1),
        "mean_h": round(sum(d) / len(d), 2),
        "median_h": round(percentile(d, 0.5), 2),
        "p90_h": round(percentile(d, 0.9), 2),
        "max_h": round(max(d), 2),
        "reliable": len(d) >= 20,
    }


def hour_profile(outages):
    """Share of cuts that start in each hour of the day (24 values summing to 1)."""
    counts = [0] * 24
    for o in outages:
        counts[o.start.hour] += 1
    return [c / len(outages) for c in counts]


def expected_remaining(durations, elapsed):
    """Mean time left given the cut already lasted `elapsed` hours, from past cuts that lasted
    longer. None when no past cut lasted that long (outside the history: do not extrapolate)."""
    rem = [d - elapsed for d in durations if d > elapsed]
    return None if not rem else sum(rem) / len(rem)


def scenarios(durations, elapsed=0.0, k=20):
    """Equal-weight remaining durations, conditional on having lasted `elapsed` hours.
    Thinned to at most k quantiles so the planner stays fast."""
    rem = sorted(d - elapsed for d in durations if d > elapsed)
    if len(rem) <= k:
        return rem
    return [percentile(rem, (i + 0.5) / k) for i in range(k)]


def fuel_budget(fuel_l, cuts_per_day, refill_days):
    """Fuel to spend on this cut so the tank lasts until the next refill, on average."""
    if cuts_per_day < 0 or refill_days < 0:
        raise ValueError("rates must be >= 0")
    return fuel_l / max(1.0, cuts_per_day * refill_days)


def main(argv):
    if len(argv) != 2:
        print("usage: python -m frigowaste.outages LOG.csv")
        return 2
    try:
        o = read_log(argv[1])
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    s = summary(o)
    print(f"{s['n']} coupures sur {s['window_days']} jours = {s['cuts_per_30_days']} par 30 jours")
    print(f"duree : moyenne {s['mean_h']} h, mediane {s['median_h']} h, 90% < {s['p90_h']} h, max {s['max_h']} h")
    if not s["reliable"]:
        print(f"ATTENTION: seulement {s['n']} coupures (moins de 20) : estimations fragiles.")
    prof = hour_profile(o)
    top = sorted(range(24), key=lambda h: -prof[h])[:3]
    print("heures de debut les plus frequentes : " + ", ".join(f"{h}h ({prof[h]:.0%})" for h in top))
    for e in (0.5, 1, 2, 4):
        r = expected_remaining([x.hours for x in o], e)
        print(f"deja {e} h : " + ("hors historique" if r is None else f"reste en moyenne {r:.1f} h"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
