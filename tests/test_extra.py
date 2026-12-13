import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from frigowaste import alert, html_report
from frigowaste.events import find_events
from frigowaste.model import Product, assess
from frigowaste.transfer import SELL, Room, plan

T0 = datetime(2026, 1, 1)


def series(temps, step_min=10):
    return [(T0 + timedelta(minutes=i * step_min), c) for i, c in enumerate(temps)]


class EventsTest(unittest.TestCase):
    def test_short_spike_is_a_door(self):
        ev = find_events(series([2, 5, 2, 2]), 4)
        self.assertEqual([e.kind for e in ev], ["door"])
        self.assertEqual(ev[0].peak_c, 5)

    def test_long_excursion_is_a_fault(self):
        ev = find_events(series([2, 6, 7, 8, 9, 2]), 4)
        self.assertEqual(ev[0].kind, "fault")
        self.assertEqual(ev[0].minutes, 40)   # 10:10 to 10:50, first reading back below

    def test_big_but_short_spike_is_a_fault(self):
        self.assertEqual(find_events(series([2, 12, 2]), 4)[0].kind, "fault")

    def test_excursion_open_at_end_of_log(self):
        ev = find_events(series([2, 6, 7]), 4)
        self.assertEqual(len(ev), 1)

    def test_no_event(self):
        self.assertEqual(find_events(series([1, 2, 3]), 4), [])


class TransferTest(unittest.TestCase):
    def setUp(self):
        r = series([1, 1, 2, 3, 4, 5], step_min=15)
        self.products = [Product("viande", 4.0, 2.0, 60, 3000), Product("lait", 4.0, 2.0, 30, 2000)]
        self.report = assess(r, self.products)

    def test_best_value_per_kg_gets_space_first_and_rest_is_sold(self):
        states = {s.product: s.state for s in self.report.statuses}
        self.assertEqual(states, {"viande": "WARN", "lait": "WARN"})
        moves = plan(self.report.statuses, {"viande": 3000, "lait": 2000}, [Room("B", 40)])
        self.assertEqual(moves[0].product, "viande")
        self.assertEqual((moves[0].kg, moves[0].destination), (40, "B"))
        sold = {m.product: m.kg for m in moves if m.destination == SELL}
        self.assertEqual(sold, {"viande": 20, "lait": 30})

    def test_total_moved_equals_total_at_risk(self):
        moves = plan(self.report.statuses, {"viande": 3000, "lait": 2000}, [Room("B", 25), Room("C", 10)])
        self.assertAlmostEqual(sum(m.kg for m in moves), 90)

    def test_lost_lots_are_not_moved(self):
        r = series([10] * 12, step_min=30)
        rep = assess(r, [Product("poisson", 2.0, 1.0, 40, 3500)])
        self.assertEqual(plan(rep.statuses, {"poisson": 3500}, [Room("B", 100)]), [])


class OutputTest(unittest.TestCase):
    def test_alert_ok(self):
        rep = assess(series([1.5] * 6), [Product("viande", 4.0, 10, 60, 3000)])
        self.assertIn("Aucune action", alert.message("A", rep, [], []))

    def test_html_is_self_contained_and_escaped(self):
        r = series([1, 2, 6, 7, 8, 3])
        prods = [Product("viande", 4.0, 2.0, 60, 3000)]
        rep = assess(r, prods)
        html = html_report.render("<script>x</script>", r, prods, rep, [], find_events(r, 4), "msg")
        self.assertNotIn("<script>x", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertIn("<svg", html)


class CliTest(unittest.TestCase):
    def test_cli_writes_html_and_exit_code(self):
        from frigowaste.__main__ import main
        from frigowaste.simulate import generate
        with tempfile.TemporaryDirectory() as d:
            csv_path, out = Path(d) / "o.csv", Path(d) / "r.html"
            generate(csv_path)
            code = main(["frigowaste", str(csv_path), "--html", str(out), "--json"])
            self.assertEqual(code, 1)
            self.assertIn("FrigoWaste", out.read_text(encoding="utf-8"))

    def test_cli_input_error_exit_2(self):
        from frigowaste.__main__ import main
        self.assertEqual(main(["frigowaste", "/nonexistent.csv"]), 2)


if __name__ == "__main__":
    unittest.main()
