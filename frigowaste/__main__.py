import argparse
import json
import sys
from dataclasses import asdict

from . import alert, html_report, transfer
from .events import find_events
from .model import assess, load_products, read_readings


def main(argv):
    ap = argparse.ArgumentParser(prog="frigowaste")
    ap.add_argument("readings", help="CSV: timestamp,temp_c")
    ap.add_argument("--products", default="data/products.json")
    ap.add_argument("--rooms", default="data/rooms.json", help="other rooms able to take stock")
    ap.add_argument("--name", default="Chambre froide A")
    ap.add_argument("--html", metavar="FILE", help="write a self-contained HTML report")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv[1:])
    try:
        readings = read_readings(args.readings)
        products = load_products(args.products)
        rooms = transfer.load_rooms(args.rooms)
        report = assess(readings, products)
    except (OSError, ValueError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    events = find_events(readings, min(p.safe_max_c for p in products))
    moves = transfer.plan(report.statuses, {p.name: p.price_fcfa_kg for p in products}, rooms)
    text = alert.message(args.name, report, moves, events)
    if args.html:
        with open(args.html, "w", encoding="utf-8") as f:
            f.write(html_report.render(args.name, readings, products, report, moves, events, text))
    if args.json:
        print(json.dumps({"statuses": [asdict(s) for s in report.statuses], "warnings": report.warnings,
                          "events": [{"start": e.start.isoformat(), "end": e.end.isoformat(), "kind": e.kind,
                                      "peak_c": e.peak_c} for e in events],
                          "moves": [asdict(m) for m in moves], "alert": text}, indent=2, ensure_ascii=False))
    else:
        for w in report.warnings:
            print("ATTENTION:", w)
        print(f"{'produit':<18}{'etat':<6}{'utilise/budget':>16}{'kg':>6}{'FCFA a risque':>15}{'perte dans':>12}")
        for s in report.statuses:
            eta = "-" if s.minutes_to_loss is None else f"{s.minutes_to_loss} min"
            print(f"{s.product:<18}{s.state:<6}{f'{s.used}/{s.budget}':>16}{s.kg_at_risk:>6.0f}"
                  f"{s.value_at_risk_fcfa:>15}{eta:>12}")
        print("\n" + text)
    return 1 if any(s.state == "LOSS" for s in report.statuses) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
