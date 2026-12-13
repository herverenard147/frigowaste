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


@dataclass
class ExpectedPlan:
    powered: list
    off: list
    expected_loss_without: float
    expected_loss_with: float
    expected_fuel: float
    prob_tank_empty: float
    expected_net_benefit: float
    ranking: list


def _segments(subset, supply, horizon):
    starts = sorted({min(ld.grace_h, horizon) for ld in subset} | {0.0})
    pts = starts + [horizon]
    segs = []
    for a, b in zip(pts, pts[1:]):
        p = sum(ld.kw for ld in subset if ld.grace_h <= a)
        if b > a:
            segs.append((a, b, (supply.idle_l_h + supply.slope_l_kwh * p) if p > 0 else 0.0))
    return segs


def _fuel_until(segs, t):
    used = 0.0
    for a, b, rate in segs:
        if t <= a:
            break
        used += rate * (min(b, t) - a)
    return used


def _time_empty(segs, tank):
    used = 0.0
    for a, b, rate in segs:
        cost = rate * (b - a)
        if rate > 0 and used + cost >= tank:
            return a + (tank - used) / rate
        used += cost
    return float("inf")


def plan_expected(loads, supply, durations):
    """Best subset when the end of the cut is unknown: durations is a list of equally likely
    remaining durations (see outages.scenarios). The tank may run dry in the long scenarios:
    loads then lose power and their loss resumes. supply.fuel_l is the fuel allowed for THIS cut.
    For a battery, use Supply(gen_kw=battery_kw, fuel_l=battery_kwh, idle_l_h=0, slope_l_kwh=1)."""
    if len(loads) > MAX_LOADS:
        raise ValueError(f"at most {MAX_LOADS} loads")
    if not durations or min(durations) <= 0:
        raise ValueError("durations must be a non-empty list of positive hours")
    horizon = max(durations)
    n = len(durations)
    base = sum(_loss(ld, d) for ld in loads for d in durations) / n
    best = None
    for r in range(len(loads) + 1):
        for sub in itertools.combinations(loads, r):
            if sum(ld.kw for ld in sub) > supply.gen_kw + 1e-9:
                continue
            segs = _segments(sub, supply, horizon)
            t_empty = _time_empty(segs, supply.fuel_l)
            loss = fuel = dry = 0.0
            for d in durations:
                t_on = min(d, t_empty)
                fuel += _fuel_until(segs, t_on)
                dry += 1 if t_empty < d else 0
                for ld in loads:
                    off = max(0.0, d - ld.grace_h)
                    if ld in sub:
                        off -= max(0.0, t_on - ld.grace_h)
                    loss += ld.loss_per_h * off
            loss, fuel, dry = loss / n, fuel / n, dry / n
            cost = 0.0 if supply.fuel_price_fcfa_l is None else fuel * supply.fuel_price_fcfa_l
            net = base - loss - cost
            key = (round(net, 6), -fuel, -len(sub))
            if best is None or key > best[0]:
                best = (key, sub, loss, fuel, dry, net)
    _, sub, loss, fuel, dry, net = best
    names = [ld.name for ld in sub]
    ranking = sorted(loads, key=lambda ld: -ld.loss_per_h / (supply.slope_l_kwh * ld.kw or 1e-9))
    return ExpectedPlan(names, [ld.name for ld in loads if ld.name not in names], round(base),
                        round(loss), round(fuel, 2), round(dry, 2), round(net),
                        [ld.name for ld in ranking])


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
    ap.add_argument("--log", help="outage log CSV (start,end): plan for an unknown end time")
    ap.add_argument("--elapsed", type=float, default=0.0, help="hours the current cut has already lasted")
    ap.add_argument("--refill-days", type=float, default=None,
                    help="days until the next refill: spreads the tank over the expected cuts")
    a = ap.parse_args(argv[1:])
    if a.log:
        return _main_expected(a)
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


def _main_expected(a):
    from . import outages
    try:
        loads = load_loads(a.loads)
        log = outages.read_log(a.log)
        s = outages.summary(log)
        durations = [o.hours for o in log]
        sc = outages.scenarios(durations, a.elapsed)
        if not sc:
            print(f"error: no past cut lasted more than {a.elapsed} h; the history says nothing about this one",
                  file=sys.stderr)
            return 2
        fuel = a.fuel_l
        if a.refill_days is not None:
            fuel = outages.fuel_budget(a.fuel_l, s["cuts_per_30_days"] / 30, a.refill_days)
        loads = [Load(ld.name, ld.kw, ld.loss_per_h, max(0.0, ld.grace_h - a.elapsed)) for ld in loads]
        sup = Supply(a.gen_kw, fuel, fuel_price_fcfa_l=a.fuel_price)
        ep = plan_expected(loads, sup, sc)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"Historique : {s['n']} coupures, {s['cuts_per_30_days']} par 30 jours, mediane {s['median_h']} h"
          + ("" if s["reliable"] else "  [ATTENTION: moins de 20 coupures]"))
    print(f"Coupure deja en cours depuis {a.elapsed} h ; {len(sc)} scenarios de duree restante")
    print(f"Carburant alloue a CETTE coupure : {fuel:.1f} L" + (f" (reservoir {a.fuel_l} L etale sur {a.refill_days} jours)" if a.refill_days is not None else ""))
    print(f"Alimenter : {', '.join(ep.powered) or '(rien)'}")
    print(f"Laisser eteint : {', '.join(ep.off) or '(rien)'}")
    print(f"Perte attendue : {ep.expected_loss_without} -> {ep.expected_loss_with} FCFA ; carburant attendu {ep.expected_fuel} L ; "
          f"risque de reservoir vide : {ep.prob_tank_empty:.0%}")
    print("Priorite (valeur par litre, du dernier a couper au premier a couper) : " + " > ".join(ep.ranking))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
