"""Turns hand-written notes into a readings CSV, for shops without a sensor.

Accepted lines (one reading per line), time first or last:
    12:30 6.5      12h30 6      6,5C 12:30      2026-12-01 08:15 4
Lines starting with # and blank lines are ignored. Anything else is an error
that names the line, never silently skipped.
"""
import re
import sys
from datetime import date, datetime

TIME = re.compile(r"(?<!\d)([01]?\d|2[0-3])[:hH]([0-5]\d)(?!\d)")
DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
TEMP = re.compile(r"(?<![\d:hH])(-?\d{1,2}(?:[.,]\d)?)\s*(?:°\s*C?|C)?(?![\d:])", re.I)


def parse_notes(text, default_day):
    rows, day = [], default_day
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = DATE.search(line)
        if m:
            day = date(int(m[1]), int(m[2]), int(m[3]))
            line = (line[:m.start()] + " " + line[m.end():]).strip()
        t = TIME.search(line)
        if not t:
            raise ValueError(f"line {n}: no time found in {raw!r}")
        rest = (line[:t.start()] + " " + line[t.end():]).strip()
        temps = TEMP.findall(rest)
        if len(temps) != 1:
            raise ValueError(f"line {n}: expected exactly one temperature in {raw!r}")
        temp = float(temps[0].replace(",", "."))
        if not -40 <= temp <= 60:
            raise ValueError(f"line {n}: temperature {temp} is outside -40..60 C")
        rows.append((datetime(day.year, day.month, day.day, int(t[1]), int(t[2])), temp))
    if len(rows) < 2:
        raise ValueError("at least 2 readings are needed")
    return sorted(rows)


def to_csv(rows):
    return "timestamp,temp_c\n" + "".join(f"{t.isoformat()},{c}\n" for t, c in rows)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: python -m frigowaste.manual NOTES.txt YYYY-MM-DD > readings.csv")
    try:
        d = date.fromisoformat(sys.argv[2])
        sys.stdout.write(to_csv(parse_notes(open(sys.argv[1], encoding="utf-8").read(), d)))
    except (OSError, ValueError) as e:
        sys.exit(f"error: {e}")
