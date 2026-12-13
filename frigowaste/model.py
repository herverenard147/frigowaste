"""Spoilage budget model for refrigerated stock.

Each product has a safe maximum temperature and an excursion budget in
degree-hours: the area between the measured temperature and the safe maximum,
summed over time. When the budget is used up the lot is considered lost.
The numbers in DEFAULT_PRODUCTS are placeholders to be set from the shop's own
HACCP plan; they are not food-safety advice.
"""
import csv
from dataclasses import dataclass
from datetime import datetime

DEFAULT_PRODUCTS = {
    # name: (safe max C, budget in degree-hours, kg in stock)
    "poisson": (2.0, 6.0, 40.0),
    "viande": (4.0, 10.0, 60.0),
    "produits_laitiers": (4.0, 14.0, 30.0),
    "legumes": (8.0, 40.0, 80.0),
}


@dataclass
class Status:
    product: str
    used: float
    budget: float
    state: str          # OK, WARN, LOSS
    kg_at_risk: float
    action: str


def read_readings(path):
    """CSV with columns timestamp (ISO 8601), temp_c. Sorted by time."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append((datetime.fromisoformat(r["timestamp"]), float(r["temp_c"])))
    rows.sort()
    return rows


def excursion(readings, safe_max):
    """Degree-hours above safe_max, trapezoid rule between consecutive readings."""
    total = 0.0
    for (t0, c0), (t1, c1) in zip(readings, readings[1:]):
        hours = (t1 - t0).total_seconds() / 3600
        total += hours * (max(c0 - safe_max, 0) + max(c1 - safe_max, 0)) / 2
    return total


def assess(readings, products=None, warn_ratio=0.5):
    products = products or DEFAULT_PRODUCTS
    out = []
    for name, (safe, budget, kg) in products.items():
        used = excursion(readings, safe)
        if used >= budget:
            state, action, risk = "LOSS", "Retirer et jeter selon le plan HACCP", kg
        elif used >= warn_ratio * budget:
            state, action, risk = "WARN", "Vendre ou transferer en priorite vers une chambre sure", kg
        else:
            state, action, risk = "OK", "Aucune action", 0.0
        out.append(Status(name, round(used, 2), budget, state, risk, action))
    return out
