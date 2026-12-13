import argparse
import json
import sys
from dataclasses import asdict

from .model import assess, load_products, read_readings


def main(argv):
    ap = argparse.ArgumentParser(prog="frigowaste")
    ap.add_argument("readings", help="CSV: timestamp,temp_c")
    ap.add_argument("--products", default="data/products.json")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv[1:])
    try:
        report = assess(read_readings(args.readings), load_products(args.products))
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"statuses": [asdict(s) for s in report.statuses],
                          "warnings": report.warnings}, indent=2, ensure_ascii=False))
    else:
        for w in report.warnings:
            print("ATTENTION:", w)
        print(f"{'produit':<18}{'etat':<6}{'utilise/budget':>16}{'kg':>6}{'FCFA a risque':>15}{'perte dans':>12}")
        for s in report.statuses:
            eta = "-" if s.minutes_to_loss is None else f"{s.minutes_to_loss} min"
            print(f"{s.product:<18}{s.state:<6}{f'{s.used}/{s.budget}':>16}{s.kg_at_risk:>6.0f}"
                  f"{s.value_at_risk_fcfa:>15}{eta:>12}")
        for s in report.statuses:
            if s.state != "OK":
                print(f"- {s.product}: {s.action}")
        warn = [s for s in report.statuses if s.state == "WARN"]
        print(f"\nA sauver si on agit maintenant : {sum(s.kg_at_risk for s in warn):.0f} kg, "
              f"{sum(s.value_at_risk_fcfa for s in warn)} FCFA")
    return 1 if any(s.state == "LOSS" for s in report.statuses) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
