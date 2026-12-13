import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from frigowaste.backup import Load, Supply, plan, plan_expected
from frigowaste.outages import (Outage, expected_remaining, fuel_budget, hour_profile, percentile,
                                read_log, scenarios, summary)

T0 = datetime(2026, 1, 1, 8, 0)


def log(*hours, gap_days=1):
    t, out = T0, []
    for h in hours:
        out.append(Outage(t, t + timedelta(hours=h)))
        t = t + timedelta(hours=h, days=gap_days)
    return out


class StatsTest(unittest.TestCase):
    def test_percentile(self):
        self.assertEqual(percentile([1, 2, 3, 4], 0.5), 2.5)
        self.assertEqual(percentile([5], 0.9), 5)

    def test_summary_rate_and_flags(self):
        s = summary(log(1, 2, 3), window_days=30)
        self.assertEqual(s["n"], 3)
        self.assertEqual(s["cuts_per_30_days"], 3.0)
        self.assertEqual(s["median_h"], 2.0)
        self.assertFalse(s["reliable"])

    def test_hour_profile_sums_to_one(self):
        same_hour = [Outage(T0 + timedelta(days=i), T0 + timedelta(days=i, hours=1)) for i in range(3)]
        p = hour_profile(same_hour)
        self.assertAlmostEqual(sum(p), 1.0)
        self.assertEqual(p[8], 1.0)

    def test_expected_remaining_conditional(self):
        d = [1, 2, 4, 8]
        self.assertAlmostEqual(expected_remaining(d, 0), 3.75)
        self.assertAlmostEqual(expected_remaining(d, 2), 4.0)    # cuts over 2 h: 4 and 8 -> (2+6)/2
        self.assertIsNone(expected_remaining(d, 8))              # outside history

    def test_scenarios_conditional_and_thinned(self):
        self.assertEqual(scenarios([1, 2, 4], elapsed=1.5), [0.5, 2.5])
        many = scenarios([i / 10 for i in range(1, 101)], k=10)
        self.assertEqual(len(many), 10)

    def test_fuel_budget_spreads_tank(self):
        self.assertAlmostEqual(fuel_budget(30, 0.5, 6), 10.0)     # 3 cuts expected
        self.assertEqual(fuel_budget(30, 0.1, 5), 30)             # fewer than 1 cut: all of it


class LogFileTest(unittest.TestCase):
    def _read(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "l.csv"
            p.write_text(text)
            return read_log(p)

    def test_reads_and_sorts(self):
        o = self._read("start,end\n2026-01-02T10:00,2026-01-02T11:00\n2026-01-01T10:00,2026-01-01T12:30\n")
        self.assertEqual(o[0].hours, 2.5)

    def test_rejects_bad_rows(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            self._read("start,end\n2026-01-01T10:00,2026-01-01T09:00\n")
        with self.assertRaisesRegex(ValueError, "overlap"):
            self._read("start,end\n2026-01-01T10:00,2026-01-01T12:00\n2026-01-01T11:00,2026-01-01T13:00\n")
        with self.assertRaises(ValueError):
            self._read("start,end\n")

    def test_synthetic_example_loads(self):
        self.assertGreaterEqual(len(read_log("data/coupures_exemple_SYNTHETIQUE.csv")), 20)


FREE = Supply(gen_kw=10, fuel_l=1000, idle_l_h=0, slope_l_kwh=0)


class ExpectedPlanTest(unittest.TestCase):
    def test_single_duration_matches_deterministic_plan(self):
        loads = [Load("a", 1, 1000, 0.5), Load("b", 2, 300, 0)]
        sup = Supply(gen_kw=3, fuel_l=100, idle_l_h=0.9, slope_l_kwh=0.25)
        det = plan(loads, sup, 3)
        exp = plan_expected(loads, sup, [3])
        self.assertEqual(sorted(det.powered), sorted(exp.powered))
        self.assertAlmostEqual(det.fuel_l, exp.expected_fuel, places=2)

    def test_tank_running_dry_in_long_scenarios_is_reported(self):
        loads = [Load("a", 1, 1000)]
        sup = Supply(gen_kw=2, fuel_l=2.0, idle_l_h=0.0, slope_l_kwh=1.0)   # 1 L/h: empty after 2 h
        ep = plan_expected(loads, sup, [1, 4])
        self.assertEqual(ep.prob_tank_empty, 0.5)
        # loss: scenario 1 -> 0 ; scenario 4 -> 2 h unpowered = 2000 ; mean 1000
        self.assertEqual(ep.expected_loss_with, 1000)
        self.assertAlmostEqual(ep.expected_fuel, 1.5)                        # (1 + 2) / 2

    def test_heavy_tail_changes_the_choice_under_a_tight_tank(self):
        # 'steady' burns little; 'big' is valuable but empties the tank early (1.7 h with both on)
        loads = [Load("big", 3, 3000), Load("steady", 0.5, 2000)]
        sup = Supply(gen_kw=4, fuel_l=6.0, idle_l_h=0.0, slope_l_kwh=1.0)
        short = plan_expected(loads, sup, [1, 1, 1])
        long_tail = plan_expected(loads, sup, [1, 1, 12])
        self.assertEqual(sorted(short.powered), ["big", "steady"])
        self.assertEqual(long_tail.powered, ["steady"])    # keep the small load alive for the whole cut

    def test_inputs_validated(self):
        with self.assertRaises(ValueError):
            plan_expected([Load("a", 1, 1)], FREE, [])
        with self.assertRaises(ValueError):
            plan_expected([Load("a", 1, 1)], FREE, [0, 1])

    def test_battery_as_energy_source(self):
        loads = [Load("a", 1, 1000)]
        batt = Supply(gen_kw=1, fuel_l=2.0, idle_l_h=0, slope_l_kwh=1.0)    # 2 kWh at 1 kW
        ep = plan_expected(loads, batt, [1, 3])
        self.assertEqual(ep.powered, ["a"])
        self.assertEqual(ep.prob_tank_empty, 0.5)


if __name__ == "__main__":
    unittest.main()
