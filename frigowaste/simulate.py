"""Deterministic sample data: a cold room that loses power for 5 hours."""
import csv
import sys
from datetime import datetime, timedelta


def generate(path, outage_start_h=10, outage_hours=4, step_min=10):
    t = datetime(2026, 12, 1, 0, 0)
    temp = 1.5
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "temp_c"])
        for i in range(24 * 60 // step_min):
            h = i * step_min / 60
            if outage_start_h <= h < outage_start_h + outage_hours:
                temp = min(temp + 0.35, 14.0)   # warms up without power
            else:
                temp = max(temp - 0.5, 1.5)     # compressor pulls it back
            w.writerow([(t + timedelta(minutes=i * step_min)).isoformat(), round(temp, 2)])


if __name__ == "__main__":
    generate(sys.argv[1] if len(sys.argv) > 1 else "data/outage.csv")
