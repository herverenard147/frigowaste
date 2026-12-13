"""Out-of-sample validation of the learning model on synthetic worlds with known effects.
python3 -m frigowaste.validate [--seeds 8] [--out data/validation.json]
For each world and history size n: fit/select on the first n cuts (learn.check), then forecast the next HOLD cuts
walk-forward and compare mean CRPS (hours, lower is better) of: prior only, own history, the model's own choice."""
import argparse
import json
import statistics as st

from . import learn, simworld

HOLD = 30
SIZES = (15, 30, 60, 120)


def one(kind, n, seed):
    data = simworld.generate(kind, n + HOLD, seed)
    train = data[:n]
    chk = learn.check(train)
    params = chk["params"]
    res = {
        "ctx": bool(params["ctx"]),
        "prior": learn.backtest(data, {"n0": 1e12, "ctx": False}, last=10 ** 6, first=n),
        "plain": learn.backtest(data, {"n0": learn.N0, "ctx": False}, last=10 ** 6, first=n),
        "model": learn.backtest(data, params, last=10 ** 6, first=n),
        "always_ctx": learn.backtest(data, learn.DEFAULT, last=10 ** 6, first=n),
    }
    return res


def run(seeds, sizes=SIZES, worlds=simworld.WORLDS, base=0):
    table = {}
    for kind in worlds:
        for n in sizes:
            rs = [one(kind, n, base + 1000 * i + n) for i in range(seeds)]
            table[f"{kind}/{n}"] = {
                "ctx_adopted": round(sum(r["ctx"] for r in rs) / seeds, 2),
                "crps_prior": round(st.mean(r["prior"] for r in rs), 3),
                "crps_plain": round(st.mean(r["plain"] for r in rs), 3),
                "crps_model": round(st.mean(r["model"] for r in rs), 3),
                "crps_always_ctx": round(st.mean(r["always_ctx"] for r in rs), 3),
            }
    return table


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=8)
    ap.add_argument("--out", default=None)
    ap.add_argument("--base", type=int, default=0, help="seed offset")
    a = ap.parse_args()
    t = run(a.seeds, base=a.base)
    print(f"{'world/n':16}{'ctx':>5}{'prior':>8}{'plain':>8}{'model':>8}{'alwaysctx':>10}")
    for k, v in t.items():
        print(f"{k:16}{v['ctx_adopted']:>5}{v['crps_prior']:>8}{v['crps_plain']:>8}{v['crps_model']:>8}{v['crps_always_ctx']:>10}")
    if a.out:
        json.dump({"margin": learn.CTX_MARGIN, "seed_base": a.base, "seeds": a.seeds, "hold": HOLD, "table": t}, open(a.out, "w"), indent=1)
