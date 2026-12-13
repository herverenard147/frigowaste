"""Which loads to keep on the generator (or battery) during a power cut.

Not limited to cold rooms: any load with a power draw (kW), a loss per hour when it is
off (FCFA/h) and a grace period (hours it can stay off before the loss starts, e.g. the
time a closed cold room takes to reach 5 C, see frigowaste.autonomy).

Supply: a generator with a capacity (kW) and a tank (litres), optionally plus a battery
(kW, kWh). Generator fuel follows an affine curve  L/h = idle + slope * kW  while it runs.
Defaults come from one datasheet (see README) and must be replaced with the real genset's.

A load j that is chosen stays off for its grace period, then is powered until the end of
the outage, so the generator can start late and save fuel. The search is exact (every
subset is tried), so it is limited to MAX_LOADS loads.
"""
import itertools
import json
import sys
from dataclasses import dataclass

MAX_LOADS = 16
IDLE_L_H = 0.9        # fitted on Mahindra 8 kWe genset: 2.4 L/h at 6 kW, 2.9 L/h at 8 kW
SLOPE_L_KWH = 0.25


@dataclass(frozen=True)
class Load:
    name: str
    kw: float
    loss_per_h: float          # FCFA lost per hour while off, once the grace period is over
    grace_h: float = 0.0


@dataclass(frozen=True)
class Supply:
    gen_kw: float
    fuel_l: float
    battery_kw: float = 0.0
    battery_kwh: float = 0.0
    idle_l_h: float = IDLE_L_H
    slope_l_kwh: float = SLOPE_L_KWH
    fuel_price_fcfa_l: float | None = None


@dataclass
class Plan:
    hours: float
    powered: list
    off: list
    fuel_l: float
    battery_kwh_used: float
    loss_without_backup: float
    loss_with_plan: float
    fuel_cost: float | None
    net_benefit: float
    note: str = ""


def load_loads(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    loads = []
    for name, v in raw.items():
        if name.startswith("_"):
            continue
        try:
            ld = Load(name, float(v["kw"]), float(v["loss_per_h"]), float(v.get("grace_h", 0)))
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"load {name!r}: invalid or missing field ({e})") from e
        if ld.kw <= 0 or ld.loss_per_h < 0 or ld.grace_h < 0:
            raise ValueError(f"load {name!r}: kw must be > 0, loss and grace >= 0")
        loads.append(ld)
    if not loads:
        raise ValueError("no load defined")
    return loads


def _energy_and_fuel(subset, hours, supply):
    """(kWh drawn, litres if the generator carries everything) for a chosen subset.

    Power is a step function: a load switches on at its grace time. The generator runs
    whenever the total power is positive and pays the idle consumption during that time.
    """
    starts = sorted({min(ld.grace_h, hours) for ld in subset})
    pts = starts + [hours]
    kwh = fuel = 0.0
    for a, b in zip(pts, pts[1:]):
        p = sum(ld.kw for ld in subset if min(ld.grace_h, hours) <= a)
        if p > 0 and b > a:
            kwh += p * (b - a)
            fuel += (supply.idle_l_h + supply.slope_l_kwh * p) * (b - a)
    return kwh, fuel


def _loss(ld, hours):
    return ld.loss_per_h * max(0.0, hours - ld.grace_h)


def plan(loads, supply, hours):
    if len(loads) > MAX_LOADS:
        raise ValueError(f"at most {MAX_LOADS} loads")
    if hours <= 0:
        raise ValueError("hours must be > 0")
    total_cap = supply.gen_kw + supply.battery_kw
    base_loss = sum(_loss(ld, hours) for ld in loads)
    best = None
    for r in range(len(loads) + 1):
        for sub in itertools.combinations(loads, r):
            if sum(ld.kw for ld in sub) > total_cap + 1e-9:
                continue
            kwh, fuel_all = _energy_and_fuel(sub, hours, supply)
            # battery covers energy first, up to its kWh; the generator carries the rest
            batt = min(supply.battery_kwh, kwh) if supply.battery_kw > 0 else 0.0
            fuel = fuel_all * (1 - batt / kwh) if kwh > 0 else 0.0
            if fuel > supply.fuel_l + 1e-9:
                continue
            saved = sum(_loss(ld, hours) for ld in sub)
            cost = None if supply.fuel_price_fcfa_l is None else fuel * supply.fuel_price_fcfa_l
            net = saved - (cost or 0.0)
            key = (round(net, 6), -fuel, -len(sub))
            if best is None or key > best[0]:
                best = (key, sub, fuel, batt, saved, cost, net)
    _, sub, fuel, batt, saved, cost, net = best
    powered = [ld.name for ld in sub]
    off = [ld.name for ld in loads if ld.name not in powered]
    note = ""
    if cost is not None and net < 0:
        note = "backup costs more than it saves"
    return Plan(hours, powered, off, round(fuel, 2), round(batt, 2), round(base_loss),
                round(base_loss - saved), None if cost is None else round(cost), round(net), note)


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="frigowaste.backup")
    ap.add_argument("loads", help="JSON file of loads")
    ap.add_argument("--hours", default="1,2,4,8", help="outage durations to evaluate, comma separated")
    ap.add_argument("--gen-kw", type=float, required=True)
    ap.add_argument("--fuel-l", type=float, required=True)
    ap.add_argument("--battery-kw", type=float, default=0.0)
    ap.add_argument("--battery-kwh", type=float, default=0.0)
    ap.add_argument("--fuel-price", type=float, default=None, help="FCFA per litre")
    a = ap.parse_args(argv[1:])
    try:
        loads = load_loads(a.loads)
        sup = Supply(a.gen_kw, a.fuel_l, a.battery_kw, a.battery_kwh, fuel_price_fcfa_l=a.fuel_price)
        plans = [plan(loads, sup, float(h)) for h in a.hours.split(",")]
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"{'coupure':>8} {'perte sans':>11} {'perte avec':>11} {'fuel L':>7}  alimenter")
    for p in plans:
        print(f"{p.hours:>6.1f} h {p.loss_without_backup:>11} {p.loss_with_plan:>11} {p.fuel_l:>7}  "
              f"{', '.join(p.powered) or '(rien)'}" + (f"  [{p.note}]" if p.note else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
