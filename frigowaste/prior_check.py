"""Does a prior fitted on Accra predict a NEW district better than the sourced Ivorian prior, and how different are districts?
python3 -m frigowaste.prior_check data/gridwatch_events_2022-03-04.csv [--out data/prior_check.json]
Leave-one-district-out: the Accra prior is fitted on the cuts of all OTHER districts only."""
import argparse
import bisect
import json
import random
import statistics as st
from collections import defaultdict
from datetime import datetime

from . import gridwatch, learn, prior
from .analyse_real import load
from .outages import Outage


class Empirical:
    def __init__(self, durations):
        self.d = sorted(durations)

    def cdf(self, x):
        return bisect.bisect_right(self.d, x) / len(self.d)


def by_district(events):
    dist = defaultdict(lambda: defaultdict(list))
    for dev, district, a, b, *_ in gridwatch.clean(events):
        dist[district][dev].append(Outage(a, b))
    for devs in dist.values():
        for k, lst in devs.items():
            lst.sort(key=lambda o: o.start)
            ok = [lst[0]]
            for o in lst[1:]:
                if o.start >= ok[-1].end:
                    ok.append(o)
            devs[k] = ok
    return dist


def crps_with_prior(cuts_list, pri, k=12):
    """Mean CRPS forecasting each cut from `pri` alone (no data)."""
    tot = n = 0
    for lst in cuts_list:
        for o in lst:
            sc, _ = learn.scenarios([], 0.0, None, None, k, {"prior": pri, "ctx": False})
            tot += learn._crps(sc, o.hours)
            n += 1
    return tot / n


def cold_start(devs, pri, max_dev=40, upto=20, seed=1):
    """Mean CRPS by number of own cuts already seen (0, 1-4, 5-9, 10-19) with prior `pri` and N0 default."""
    keys = [k for k, v in devs.items() if len(v) >= upto + 5]
    random.Random(seed).shuffle(keys)
    buckets = {"0": [], "1-4": [], "5-9": [], "10-19": []}
    for key in keys[:max_dev]:
        o = devs[key]
        for i in range(upto):
            sc, _ = learn.scenarios(o[:i], 0.0, None, None, 12, {"prior": pri, "ctx": False})
            b = "0" if i == 0 else "1-4" if i < 5 else "5-9" if i < 10 else "10-19"
            buckets[b].append(learn._crps(sc, o[i].hours))
    return {b: round(st.mean(v), 3) if v else None for b, v in buckets.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("events")
    ap.add_argument("--out")
    a = ap.parse_args()
    dist = by_district(load(a.events))
    flat = {d: [o.hours for lst in devs.values() for o in lst] for d, devs in dist.items()}
    big = sorted((d for d, v in flat.items() if len(v) >= 300), key=lambda d: -len(flat[d]))
    print(f"{len(dist)} districts, {len(big)} with >=300 cuts")
    rows, res = [], {"districts": {}}
    for d in big:
        v = sorted(flat[d])
        res["districts"][d] = {"cuts": len(v), "devices": len(dist[d]), "mean_h": round(st.mean(v), 2), "median_h": round(st.median(v), 2), "p90_h": round(v[int(len(v) * .9)], 2)}
    means = [r["mean_h"] for r in res["districts"].values()]
    res["district_mean_range_h"] = [min(means), max(means)]
    print("district mean range (h):", res["district_mean_range_h"], " Ivorian prior mean:", round(prior.mean_hours(), 2))
    tot_a = tot_i = n_t = 0
    per = {}
    for d in big:
        others = [x for dd, v in flat.items() if dd != d for x in v]
        emp = Empirical(others)
        test = [lst for lst in dist[d].values()]
        sample = random.Random(2).sample(test, min(40, len(test)))
        ci, ca = crps_with_prior(sample, prior), crps_with_prior(sample, emp)
        cs_i, cs_a = cold_start(dist[d], prior), cold_start(dist[d], emp)
        per[d] = {"crps_ivorian": round(ci, 3), "crps_accra_lodo": round(ca, 3), "cold_ivorian": cs_i, "cold_accra_lodo": cs_a}
        print(d, per[d], flush=True)
    res["leave_one_district_out"] = per
    wins = sum(v["crps_accra_lodo"] < v["crps_ivorian"] for v in per.values())
    res["accra_prior_wins_districts"] = f"{wins}/{len(per)}"
    # temporal: fit on March cuts, test on April cuts
    allc = [(o.start, o.hours) for devs in dist.values() for lst in devs.values() for o in lst]
    mar = [h for t, h in allc if t < datetime(2022, 4, 1)]
    aprl = [Outage(datetime(2022, 4, 1), datetime(2022, 4, 1)) for _ in ()]
    apr_cuts = [[Outage(o.start, o.end)] for devs in dist.values() for lst in devs.values() for o in lst if o.start >= datetime(2022, 4, 1)]
    apr_cuts = random.Random(3).sample(apr_cuts, min(1500, len(apr_cuts)))
    res["march_to_april"] = {"crps_ivorian": round(crps_with_prior(apr_cuts, prior), 3), "crps_accra_march": round(crps_with_prior(apr_cuts, Empirical(mar)), 3)}
    print(res["accra_prior_wins_districts"], res["march_to_april"])
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
