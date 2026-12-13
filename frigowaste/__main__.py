import sys

from .model import assess, read_readings


def main(argv):
    if len(argv) != 2:
        print("usage: python -m frigowaste READINGS.csv")
        return 2
    statuses = assess(read_readings(argv[1]))
    print(f"{'produit':<20}{'utilise':>9}{'budget':>8}  {'etat':<6}{'kg a risque':>12}  action")
    for s in statuses:
        print(f"{s.product:<20}{s.used:>9}{s.budget:>8}  {s.state:<6}{s.kg_at_risk:>12}  {s.action}")
    saved = sum(s.kg_at_risk for s in statuses if s.state == "WARN")
    print(f"\nkg a sauver si on agit maintenant (etat WARN): {saved}")
    return 1 if any(s.state == "LOSS" for s in statuses) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
