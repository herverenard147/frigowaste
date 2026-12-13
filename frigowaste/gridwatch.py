"""Turns nLine GridWatch Accra readings (2-minute samples with is_powered) into outage events per site.
Data: nLine GridWatch Accra dataset, CC BY-NC 4.0, https://nline.io/public-data (attribution required, non-commercial).
Readings: gs bucket nline-public-data, one CSV per day. Each day is downloaded, reduced to events, and deleted.

Rules (all mine, stated so they can be disputed):
- the unit is the DEVICE (core_id), not site_id, which groups about 19 devices (found after a first run produced 47k flapping events in one day).
- an outage starts at the first reading with is_powered=false and ends at the first later reading with true;
  the real start is up to one sampling step earlier, so durations are within about 2 min.
- if a site is silent for more than GAP_S while off, the outage is CENSORED (end unknown) and flagged.
- if the reading before the first 'false' is more than GAP_S old, the start is flagged unsure.
- events longer than MAX_H are treated as an unplugged or moved device, not a grid outage, by `clean`.
"""
import argparse
import csv
import os
import tempfile
import urllib.request
from datetime import date, datetime, timedelta

URL = "https://storage.googleapis.com/nline-public-data/ghana/gridwatch_data/csv/{d}.csv"
GAP_S = 20 * 60
MAX_H = 24.0


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)


def process_rows(rows, state):
    """rows: iterable of (site, district, time_str, powered_bool). state: dict carried across calls (per-site memory).
    Returns finished events [(site, district, start, end, status, start_ok)], status 'restored' or 'censored'."""
    data = sorted(((s, _ts(t), d, p) for s, d, t, p in rows), key=lambda r: (r[0], r[1]))
    out = []
    for site, t, district, powered in data:
        st = state.get(site)
        if st is None:
            st = state[site] = {"last": None, "off": None, "start_ok": True}
        if st["last"] is not None and (t - st["last"]).total_seconds() > GAP_S and st["off"] is not None:
            out.append((site, district, st["off"], st["last"], "censored", st["start_ok"]))
            st["off"] = None
        if not powered and st["off"] is None:
            st["off"] = t
            st["start_ok"] = st["last"] is not None and (t - st["last"]).total_seconds() <= GAP_S
        elif powered and st["off"] is not None:
            out.append((site, district, st["off"], t, "restored", st["start_ok"]))
            st["off"] = None
        st["last"] = t
    return out


def read_day(path):
    with open(path, newline="") as f:
        r = csv.reader(f)
        h = next(r)
        ti, si, pi, di = h.index("time"), h.index("core_id"), h.index("is_powered"), h.index("district")   # core_id = one device; site_id groups ~19 devices
        for row in r:
            yield row[si], row[di], row[ti], row[pi] == "true"


def fetch_day(d, dest):
    with urllib.request.urlopen(URL.format(d=d.isoformat()), timeout=120) as resp, open(dest, "wb") as f:
        while chunk := resp.read(1 << 20):
            f.write(chunk)


def clean(events):
    """Keeps restored events with a reliable start and a duration between 2 minutes and MAX_H hours."""
    return [e for e in events if e[4] == "restored" and e[5] and 120 <= (e[3] - e[2]).total_seconds() <= MAX_H * 3600]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="d0", required=True)
    ap.add_argument("--to", dest="d1", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d, end = date.fromisoformat(a.d0), date.fromisoformat(a.d1)
    state, n_ev = {}, 0
    with open(a.out, "w", newline="") as fo, tempfile.TemporaryDirectory() as tmp:
        w = csv.writer(fo)
        w.writerow(["device", "district", "start", "end", "status", "start_ok"])
        while d <= end:
            p = os.path.join(tmp, f"{d}.csv")
            for attempt in range(3):
                try:
                    fetch_day(d, p)
                    break
                except Exception as e:
                    if attempt == 2:
                        print(f"{d}: download failed ({e}); stopping", flush=True)
                        return
            for ev in process_rows(read_day(p), state):
                w.writerow([ev[0], ev[1], ev[2].isoformat(), ev[3].isoformat(), ev[4], int(ev[5])])
                n_ev += 1
            fo.flush()
            os.remove(p)
            print(f"{d} done, {n_ev} events", flush=True)
            d += timedelta(days=1)


if __name__ == "__main__":
    main()
