"""Evaluates the learning model on real outage events extracted from GridWatch Accra (see gridwatch.py).
python3 -m frigowaste.analyse_real data/gridwatch_events_2022-03-04.csv [--min-events 20] [--max-devices 150] [--out data/real_eval.json]
Per device: fit/select on the first two thirds of its events, forecast the last third walk-forward, compare mean CRPS (hours).
Devices at the same site share outages, so devices are NOT independent: confidence intervals are over devices and too narrow."""
import argparse
import csv
import json
import random
import statistics as st
from collections import defaultdict
from datetime import datetime

from . import gridwatch, learn, prior
from .outages import Outage


def load(path):
    ev = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            ev.append((r["device"], r["district"], datetime.fromisoformat(r["start"]), datetime.fromisoformat(r["end"]), r["status"], r["start_ok"] == "1"))
    return ev


def per_device(events):
    d = defaultdict(list)
    for dev, _, a, b, *_ in gridwatch.clean(events):
        d[dev].append(Outage(a, b))
    out = {}
    for dev, lst in d.items():
        lst.sort(key=lambda o: o.start)
        ok = [lst[0]]
        for o in lst[1:]:                      # drop overlaps produced by flapping
            if o.start >= ok[-1].end:
                ok.append(o)
        out[dev] = ok
    return out


def hour_stats(devs):
    cnt, dur = [0] * 24, [[] for _ in range(24)]
    for lst in devs.values():
        for o in lst:
            cnt[o.start.hour] += 1
            dur[o.start.hour].append(o.hours)
    return cnt, [round(st.median(x), 2) if x else None for x in dur]


def evaluate(devs, min_events, max_devices, seed=1):
    keys = sorted(k for k, v in devs.items() if len(v) >= min_events)
    random.Random(seed).shuffle(keys)
    keys = keys[:max_devices]
    rows = []
    for k in keys:
        o = devs[k][-150:]
        cut = (2 * len(o)) // 3
        chk = learn.check(o[:cut])
        row = {
            "n": len(o), "ctx": bool(chk["params"]["ctx"]),
            "prior": learn.backtest(o, {"n0": 1e12, "ctx": False}, last=10 ** 6, first=cut),
            "plain": learn.backtest(o, {"n0": learn.N0, "ctx": False}, last=10 ** 6, first=cut),
            "model": learn.backtest(o, chk["params"], last=10 ** 6, first=cut),
            "always_ctx": learn.backtest(o, learn.DEFAULT, last=10 ** 6, first=cut),
        }
        if all(v is not None for v in row.values()):
            rows.append(row)
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("events")
    ap.add_argument("--min-events", type=int, default=20)  # needs more than learn.MIN_TRAIN + test points
    ap.add_argument("--max-devices", type=int, default=150)
    ap.add_argument("--out")
    a = ap.parse_args()
    ev = load(a.events)
    devs = per_device(ev)
    allc = [o.hours for v in devs.values() for o in v]
    cnt, med = hour_stats(devs)
    print(f"{len(ev)} raw events, {sum(len(v) for v in devs.values())} clean cuts on {len(devs)} devices; "
          f"median {st.median(allc):.2f} h, mean {st.mean(allc):.2f} h, p90 {sorted(allc)[int(len(allc) * .9)]:.2f} h (default prior mean {prior.DEFAULT.mean_hours():.2f} h, Ivorian-only {prior.mean_hours():.2f} h)")
    print("cuts by start hour:", cnt)
    print("median hours by start hour:", med)
    rows = evaluate(devs, a.min_events, a.max_devices)
    res = {"devices_tested": len(rows)}
    if rows:
        for k in ("prior", "plain", "model", "always_ctx"):
            res["crps_" + k] = round(st.mean(r[k] for r in rows), 3)
        res["ctx_adopted"] = round(sum(r["ctx"] for r in rows) / len(rows), 2)
        res["model_beats_prior_share"] = round(sum(r["model"] < r["prior"] for r in rows) / len(rows), 2)
        res["model_beats_plain_share"] = round(sum(r["model"] < r["plain"] for r in rows) / len(rows), 2)
        res["mean_events"] = round(st.mean(r["n"] for r in rows), 1)
    print(json.dumps(res, indent=1))
    if a.out:
        json.dump({"cuts": len(allc), "devices": len(devs), "hour_counts": cnt, "hour_median_h": med, **res}, open(a.out, "w"), indent=1)
