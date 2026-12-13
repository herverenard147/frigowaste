"""Spoilage budget model for refrigerated stock.

Each product has a safe maximum temperature and an excursion budget in
degree-hours: the area between the measured temperature and the safe maximum,
summed over time. When the budget is used up the lot is considered lost.
The values in data/products.json are placeholders to be set from the shop's own
HACCP plan; they are not food-safety advice.
"""
import csv
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

MAX_GAP = timedelta(minutes=60)   # longer silence = sensor probably failed
TREND_POINTS = 6                  # readings used to estimate the warming rate


@dataclass(frozen=True)
class Product:
    name: str
    safe_max_c: float
    budget: float
    kg: float
    price_fcfa_kg: float = 0.0
    max_hours_above: float | None = None   # hard limit: cumulative hours above safe_max


@dataclass
class Status:
    product: str
    used: float
    budget: float
    state: str                     # OK, WARN, LOSS
    kg_at_risk: float
    value_at_risk_fcfa: float
    minutes_to_loss: float | None  # None = not heading to loss on current trend
    action: str
    hours_above: float = 0.0


@dataclass
class Report:
    statuses: list
    warnings: list = field(default_factory=list)


def load_products(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    products = []
    for name, v in raw.items():
        if name.startswith("_"):
            continue
        try:
            p = Product(name, float(v["safe_max_c"]), float(v["budget_degree_hours"]),
                        float(v["kg"]), float(v.get("price_fcfa_kg", 0)),
                        None if v.get("max_hours_above") is None else float(v["max_hours_above"]))
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"product {name!r}: invalid or missing field ({e})") from e
        if p.budget <= 0 or p.kg < 0 or p.price_fcfa_kg < 0 or (p.max_hours_above is not None and p.max_hours_above <= 0):
            raise ValueError(f"product {name!r}: budget must be > 0, kg and price >= 0, max_hours_above > 0")
        products.append(p)
    if not products:
        raise ValueError("no product defined")
    return products


def parse_readings(lines, label="input"):
    """CSV lines with columns timestamp (ISO 8601), temp_c. Sorted by time, bad rows rejected."""
    rows = []
    for n, r in enumerate(csv.DictReader(lines), start=2):
        try:
            rows.append((datetime.fromisoformat(r["timestamp"]), float(r["temp_c"])))
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"{label} line {n}: invalid row ({e})") from e
    if len(rows) < 2:
        raise ValueError(f"{label}: at least 2 readings are needed")
    rows.sort()
    return rows


def read_readings(path):
    with open(path, newline="", encoding="utf-8") as f:
        return parse_readings(f, path)


def gaps(readings):
    """(start, end) pairs where the sensor was silent longer than MAX_GAP."""
    return [(a[0], b[0]) for a, b in zip(readings, readings[1:]) if b[0] - a[0] > MAX_GAP]


def excursion(readings, safe_max):
    """Degree-hours above safe_max, trapezoid rule.

    A silent gap is billed at the worse of its two edge readings (worst case)
    instead of the trapezoid, because the room may have warmed in between.
    """
    total = 0.0
    for (t0, c0), (t1, c1) in zip(readings, readings[1:]):
        hours = (t1 - t0).total_seconds() / 3600
        if t1 - t0 > MAX_GAP:
            total += hours * max(max(c0, c1) - safe_max, 0)
        else:
            total += hours * (max(c0 - safe_max, 0) + max(c1 - safe_max, 0)) / 2
    return total


def hours_above(readings, safe_max):
    """Cumulative hours spent above safe_max, interpolating the crossing inside an interval.

    A silent gap counts fully as above when either edge reading is above (worst case).
    """
    total = 0.0
    for (t0, c0), (t1, c1) in zip(readings, readings[1:]):
        dt = (t1 - t0).total_seconds() / 3600
        if t1 - t0 > MAX_GAP:
            total += dt if max(c0, c1) > safe_max else 0.0
        elif c0 > safe_max and c1 > safe_max:
            total += dt
        elif c0 > safe_max:
            total += dt * (c0 - safe_max) / (c0 - c1)
        elif c1 > safe_max:
            total += dt * (c1 - safe_max) / (c1 - c0)
    return total


def warming_rate(readings):
    """Degrees per hour over the last readings (least squares). 0 if too short."""
    pts = readings[-TREND_POINTS:]
    if len(pts) < 3:
        return 0.0
    t0 = pts[0][0]
    xs = [(t - t0).total_seconds() / 3600 for t, _ in pts]
    ys = [c for _, c in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return 0.0 if den == 0 else sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def minutes_until_budget(readings, product, used):
    """Minutes before the budget is used up if the last warming trend continues.

    Returns 0 when already lost, None when the room is not warming (or is
    already cooling) so no loss is predicted on the current trend.
    """
    if used >= product.budget:
        return 0.0
    rate = warming_rate(readings)
    temp = readings[-1][1]
    if rate <= 0 and temp <= product.safe_max_c:
        return None
    left = product.budget - used
    if rate <= 0:                      # steady above the limit
        over = temp - product.safe_max_c
        return None if over <= 0 else left / over * 60
    # temperature after h hours: temp + rate*h ; excess integral above safe_max
    over0 = temp - product.safe_max_c
    # solve over0*h + rate*h^2/2 = left  (valid when over0 >= 0)
    if over0 >= 0:
        a, b, c = rate / 2, over0, -left
        h = (-b + (b * b - 4 * a * c) ** 0.5) / (2 * a)
        return h * 60
    # still below the limit but warming: first reach the limit, then accumulate
    h0 = -over0 / rate
    h = h0 + (2 * left / rate) ** 0.5
    return h * 60


def assess(readings, products, warn_ratio=0.5):
    report = Report([])
    for a, b in gaps(readings):
        report.warnings.append(f"sensor silent from {a.isoformat()} to {b.isoformat()}: billed at worst case")
    for p in products:
        used = excursion(readings, p.safe_max_c)
        hrs = hours_above(readings, p.safe_max_c)
        eta = minutes_until_budget(readings, p, used)
        hour_lost = p.max_hours_above is not None and hrs >= p.max_hours_above
        hour_warn = p.max_hours_above is not None and hrs >= warn_ratio * p.max_hours_above
        if used >= p.budget or hour_lost:
            state, action = "LOSS", "Retirer et jeter selon le plan HACCP"
        elif used >= warn_ratio * p.budget or hour_warn or (eta is not None and eta <= 120):
            state, action = "WARN", "Vendre ou transferer en priorite vers une chambre sure"
        else:
            state, action = "OK", "Aucune action"
        kg = p.kg if state != "OK" else 0.0
        report.statuses.append(Status(p.name, round(used, 2), p.budget, state, kg,
                                      round(kg * p.price_fcfa_kg), None if eta is None else round(eta),
                                      action, round(hrs, 2)))
    order = {"LOSS": 0, "WARN": 1, "OK": 2}
    report.statuses.sort(key=lambda s: (order[s.state], -s.value_at_risk_fcfa))
    return report
