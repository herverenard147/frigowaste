import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from frigowaste.model import (Product, assess, excursion, gaps, load_products,
                              minutes_until_budget, read_readings, warming_rate)
from frigowaste.simulate import generate

T0 = datetime(2026, 1, 1)


def series(temps, step_h=1.0):
    return [(T0 + timedelta(hours=i * step_h), c) for i, c in enumerate(temps)]


FISH = Product("poisson", 2.0, 6.0, 40, 3500)
VEG = Product("legumes", 8.0, 40.0, 80, 600)


class ExcursionTest(unittest.TestCase):
    def test_below_limit_is_zero(self):
        self.assertEqual(excursion(series([1, 2, 3]), 4), 0)

    def test_constant_excess(self):
        self.assertAlmostEqual(excursion(series([6, 6, 6, 6]), 4), 6.0)

    def test_crossing_uses_trapezoid(self):
        self.assertAlmostEqual(excursion(series([4, 6]), 4), 1.0)

    def test_silent_gap_is_billed_at_worst_case(self):
        r = [(T0, 1.0), (T0 + timedelta(hours=4), 5.0)]   # 4 h silence, safe 4
        self.assertEqual(len(gaps(r)), 1)
        self.assertAlmostEqual(excursion(r, 4), 4 * 1.0)   # worst edge 5 -> 1 above, 4 h


class TrendTest(unittest.TestCase):
    def test_rate_of_linear_warming(self):
        self.assertAlmostEqual(warming_rate(series([1, 2, 3, 4, 5, 6])), 1.0)

    def test_no_eta_when_cooling_below_limit(self):
        r = series([5, 4, 3, 2, 1, 0.5])
        self.assertIsNone(minutes_until_budget(r, FISH, excursion(r, 2.0)))

    def test_eta_steady_above_limit(self):
        r = series([3, 3, 3, 3, 3, 3])                    # 1 above 2, rate 0
        used = excursion(r, 2.0)                           # 5 degree-hours used
        self.assertAlmostEqual(minutes_until_budget(r, FISH, used), 60.0)

    def test_eta_zero_when_lost(self):
        r = series([10] * 6)
        self.assertEqual(minutes_until_budget(r, FISH, excursion(r, 2.0)), 0.0)

    def test_eta_warming_from_below_limit(self):
        r = series([0, 1, 2, 3, 4, 5], step_h=0.5)         # +2 C/h, reaches 2 C in a while
        eta = minutes_until_budget(r, FISH, 0.0)
        self.assertIsNotNone(eta)
        self.assertGreater(eta, 0)


class AssessTest(unittest.TestCase):
    def test_normal_day_all_ok(self):
        rep = assess(series([1.5] * 24), [FISH, VEG])
        self.assertTrue(all(s.state == "OK" for s in rep.statuses))
        self.assertTrue(all(s.value_at_risk_fcfa == 0 for s in rep.statuses))

    def test_warming_raises_warn_before_loss(self):
        r = series([1, 1, 2, 3, 4, 5], step_h=0.25)        # warming fast, little used yet
        s = assess(r, [FISH]).statuses[0]
        self.assertEqual(s.state, "WARN")
        self.assertIsNotNone(s.minutes_to_loss)

    def test_outage_orders_by_state_then_value(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "o.csv"
            generate(p)
            rep = assess(read_readings(p), load_products("data/products.json"))
        names = [s.product for s in rep.statuses]
        states = {s.product: s.state for s in rep.statuses}
        self.assertEqual(states["plats_cuisines"], "LOSS")      # 2-hour rule
        self.assertEqual(states["viande"], "WARN")
        self.assertEqual(names[0], "poisson")
        self.assertEqual(states["legumes"], "OK")
        self.assertEqual(names[-1], "legumes")


class InputTest(unittest.TestCase):
    def test_bad_csv_row_is_rejected_with_line_number(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "b.csv"
            p.write_text("timestamp,temp_c\n2026-01-01T00:00:00,2\nnot-a-date,3\n")
            with self.assertRaisesRegex(ValueError, "line 3"):
                read_readings(p)

    def test_too_few_readings(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.csv"
            p.write_text("timestamp,temp_c\n2026-01-01T00:00:00,2\n")
            with self.assertRaises(ValueError):
                read_readings(p)

    def test_invalid_product_config(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "p.json"
            p.write_text(json.dumps({"x": {"safe_max_c": 4, "budget_degree_hours": 0, "kg": 1}}))
            with self.assertRaises(ValueError):
                load_products(p)


if __name__ == "__main__":
    unittest.main()
