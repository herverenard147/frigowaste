"""Detects and classifies temperature excursions in a log."""
from dataclasses import dataclass
from datetime import datetime, timedelta

DOOR_MAX = timedelta(minutes=20)    # shorter than this: a door left open, not a fault
DOOR_MAX_PEAK_ABOVE = 4.0           # and not more than this many degrees above the limit


@dataclass(frozen=True)
class Event:
    start: datetime
    end: datetime
    peak_c: float
    kind: str                       # "door" or "fault"

    @property
    def minutes(self):
        return round((self.end - self.start).total_seconds() / 60)


def find_events(readings, limit_c):
    """Contiguous runs of readings above limit_c. The run ends at the first reading back below."""
    events, run = [], []
    for t, c in readings:
        if c > limit_c:
            run.append((t, c))
        elif run:
            events.append(_close(run, t, limit_c))
            run = []
    if run:                                         # still above limit at the end of the log
        events.append(_close(run, run[-1][0], limit_c))
    return events


def _close(run, end, limit_c):
    start, peak = run[0][0], max(c for _, c in run)
    short = (end - start) < DOOR_MAX and peak - limit_c <= DOOR_MAX_PEAK_ABOVE
    return Event(start, end, peak, "door" if short else "fault")
