"""Feeds the sensor's serial log into the store. Lines: EV,<uptime_ms>,<0|1> (mains) and T,<uptime_ms>,<celsius>.
The device has no clock: the epoch of uptime 0 is given with --start (or inferred so the last line is 'now').
uptime_ms is 32 bits and wraps every 49.7 days; wraps are unrolled here."""
import argparse
import csv
import sys
from datetime import datetime

from .store import Store

WRAP = 1 << 32


def parse(lines):
    """Returns [(kind, ms_unrolled, value)] in file order; unknown or malformed lines raise ValueError with the line number."""
    out, offset, prev = [], 0, None
    for n, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            kind, ms, val = line.split(",")
            ms = int(ms)
            if kind == "EV":
                if val not in ("0", "1"):
                    raise ValueError("mains value must be 0 or 1")
                val = val == "1"
            elif kind == "T":
                val = float(val)
            else:
                raise ValueError("unknown record")
            if not 0 <= ms < WRAP:
                raise ValueError("uptime out of 32-bit range")
        except ValueError as e:
            raise ValueError(f"line {n}: {line!r}: {e}") from e
        if prev is not None and ms + offset < prev - 2 * 3600 * 1000:      # went back by a lot: counter wrapped
            offset += WRAP
        prev = max(prev or 0, ms + offset)
        out.append((kind, ms + offset, val))
    return out


def ingest(store, records, start_epoch):
    """Applies mains events in time order. Returns (events_applied, temperature_rows)."""
    ev = sorted((r for r in records if r[0] == "EV"), key=lambda r: r[1])
    for _, ms, ok in ev:
        store.mains(ok, start_epoch + ms / 1000)
    temps = [(start_epoch + ms / 1000, v) for k, ms, v in records if k == "T"]
    return len(ev), temps


def main():
    ap = argparse.ArgumentParser(prog="frigowaste.replay")
    ap.add_argument("log")
    ap.add_argument("--start", required=True, help="local time of uptime 0, ISO 8601")
    ap.add_argument("--db", default="frigowaste.db")
    ap.add_argument("--tz", type=float, default=0.0)
    ap.add_argument("--temps-csv", help="write temperatures as timestamp,temp_c for the cold-room tab")
    a = ap.parse_args()
    store = Store(a.db, a.tz)
    start = datetime.fromisoformat(a.start)
    if start.tzinfo is None:
        start = start.replace(tzinfo=store.tz)
    with open(a.log, encoding="utf-8") as f:
        n, temps = ingest(store, parse(f), start.timestamp())
    print(f"{n} mains events applied; {len(store.closed())} closed outages in {a.db}")
    if a.temps_csv:
        with open(a.temps_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["timestamp", "temp_c"])
            for ts, v in temps:
                w.writerow([store._local(ts).isoformat(timespec="seconds"), v])


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        sys.exit(f"error: {e}")
