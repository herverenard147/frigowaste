import math
import unittest
from datetime import date, datetime, timedelta

from frigowaste.autonomy import fit_tau, hours_to_reach, temp_after
from frigowaste.manual import parse_notes, to_csv
from frigowaste.model import Product, assess, hours_above

T0 = datetime(2026, 1, 1)


def series(temps, step_min=30):
    return [(T0 + timedelta(minutes=i * step_min), c) for i, c in enumerate(temps)]


class HoursAboveTest(unittest.TestCase):
    def test_full_interval_above(self):
        self.assertAlmostEqual(hours_above(series([6, 6, 6], 60), 5), 2.0)

    def test_crossing_is_interpolated(self):
        # 4 -> 6 over 1 h with limit 5: above for half the interval
        self.assertAlmostEqual(hours_above(series([4, 6], 60), 5), 0.5)
        self.assertAlmostEqual(hours_above(series([6, 4], 60), 5), 0.5)

    def test_below_is_zero(self):
        self.assertEqual(hours_above(series([1, 2, 3]), 5), 0)

    def test_silent_gap_counts_fully_when_an_edge_is_above(self):
        r = [(T0, 3.0), (T0 + timedelta(hours=3), 6.0)]
        self.assertAlmostEqual(hours_above(r, 5), 3.0)

    def test_two_hour_rule_makes_loss(self):
        cooked = Product("plat", 5.0, 100.0, 10, 4000, max_hours_above=2.0)
        r = series([7] * 6, 30)          # 2.5 h above 5 C, tiny degree-hours vs budget 100
        s = assess(r, [cooked]).statuses[0]
        self.assertEqual(s.state, "LOSS")
        self.assertAlmostEqual(s.hours_above, 2.5)

    def test_two_hour_rule_warns_at_half(self):
        cooked = Product("plat", 5.0, 100.0, 10, 4000, max_hours_above=2.0)
        s = assess(series([7] * 3, 30), [cooked]).statuses[0]   # 1 h above
        self.assertEqual(s.state, "WARN")


class ManualTest(unittest.TestCase):
    D = date(2026, 12, 1)

    def test_formats(self):
        rows = parse_notes("12:30 6.5\n12h45 6,5C\n13:00 7°\n# note\n\n", self.D)
        self.assertEqual([c for _, c in rows], [6.5, 6.5, 7.0])
        self.assertEqual(rows[0][0], datetime(2026, 12, 1, 12, 30))

    def test_time_last_and_date_line(self):
        rows = parse_notes("2026-12-02 08:15 4\n5.5 09:00", self.D)
        self.assertEqual(rows[0][0], datetime(2026, 12, 2, 8, 15))
        self.assertEqual(rows[1][1], 5.5)

    def test_bad_lines_are_reported_with_line_number(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            parse_notes("08:00 4\nhello\n", self.D)
        with self.assertRaisesRegex(ValueError, "line 1"):
            parse_notes("08:00 4 5\n09:00 4", self.D)
        with self.assertRaisesRegex(ValueError, "outside"):
            parse_notes("08:00 99\n09:00 4", self.D)

    def test_needs_two_readings_and_csv_roundtrip(self):
        with self.assertRaises(ValueError):
            parse_notes("08:00 4", self.D)
        csv_text = to_csv(parse_notes("08:00 4\n09:00 5", self.D))
        self.assertEqual(csv_text.splitlines()[0], "timestamp,temp_c")
        self.assertEqual(len(csv_text.splitlines()), 3)


class AutonomyTest(unittest.TestCase):
    def test_fit_recovers_tau_from_model_data(self):
        tau, amb = 6.0, 30.0
        r = [(T0 + timedelta(minutes=10 * i), temp_after(2.0, amb, tau, i / 6)) for i in range(30)]
        self.assertAlmostEqual(fit_tau(r, amb), tau, places=6)

    def test_hours_to_reach_inverts_temp_after(self):
        h = hours_to_reach(2.0, 30.0, 6.0, 5.0)
        self.assertAlmostEqual(temp_after(2.0, 30.0, 6.0, h), 5.0)

    def test_edge_cases(self):
        self.assertEqual(hours_to_reach(6.0, 30.0, 6.0, 5.0), 0.0)
        self.assertIsNone(hours_to_reach(2.0, 30.0, 6.0, 35.0))

    def test_bad_logs_are_rejected(self):
        with self.assertRaises(ValueError):
            fit_tau(series([2, 2.1]), 30)
        with self.assertRaises(ValueError):
            fit_tau(series([5, 4, 3, 2]), 30)     # cooling, not warming


if __name__ == "__main__":
    unittest.main()
