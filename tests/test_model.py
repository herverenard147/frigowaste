import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from frigowaste.model import assess, excursion, read_readings
from frigowaste.simulate import generate


def series(temps, step_h=1):
    t = datetime(2026, 1, 1)
    return [(t + timedelta(hours=i * step_h), c) for i, c in enumerate(temps)]


class ExcursionTest(unittest.TestCase):
    def test_below_limit_is_zero(self):
        self.assertEqual(excursion(series([1, 2, 3]), 4), 0)

    def test_constant_excess(self):
        # 2 degrees above for 3 hours = 6 degree-hours
        self.assertAlmostEqual(excursion(series([6, 6, 6, 6]), 4), 6.0)

    def test_crossing_uses_trapezoid(self):
        # 4 -> 6 over one hour above safe 4: area 1.0
        self.assertAlmostEqual(excursion(series([4, 6]), 4), 1.0)


class AssessTest(unittest.TestCase):
    def test_normal_day_all_ok(self):
        r = series([1.5] * 24)
        self.assertTrue(all(s.state == "OK" for s in assess(r)))

    def test_outage_ranks_fish_before_vegetables(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "o.csv"
            generate(p)
            states = {s.product: s.state for s in assess(read_readings(p))}
        self.assertEqual(states["poisson"], "LOSS")
        self.assertIn(states["viande"], ("WARN", "LOSS"))
        self.assertEqual(states["legumes"], "OK")


if __name__ == "__main__":
    unittest.main()
