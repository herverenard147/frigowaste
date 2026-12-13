import math
import unittest
from datetime import datetime, timedelta

from frigowaste import learn, prior
from frigowaste.outages import Outage

T0 = datetime(2026, 1, 1, 0, 0)


def cuts(spec):
    """spec: list of (start_hour_of_day, duration_h, day_offset)."""
    return [Outage(T0 + timedelta(days=d, hours=h), T0 + timedelta(days=d, hours=h + dur)) for h, dur, d in spec]


class PriorTest(unittest.TestCase):
    def test_sourced_means(self):
        self.assertAlmostEqual(prior.CLASSES[0][1], 0.9197, places=3)
        self.assertAlmostEqual(prior.CLASSES[1][1], 3.0833, places=3)

    def test_cdf_is_a_cdf(self):
        self.assertEqual(prior.cdf(0), 0)
        self.assertLess(prior.cdf(1), prior.cdf(5))
        self.assertAlmostEqual(prior.cdf(1000), 1.0)
        self.assertAlmostEqual(prior.mean_hours(), (33 * 0.9197 + 9 * 3.0833) / 42, places=2)


class QuantilePriorTest(unittest.TestCase):
    def test_accra_prior_is_a_proper_cdf_with_the_measured_shape(self):
        a = prior.ACCRA
        self.assertEqual(a.cdf(0.0), 0.0)
        self.assertEqual(a.cdf(100.0), 1.0)
        xs = [i / 10 for i in range(0, 300)]
        self.assertTrue(all(a.cdf(x) <= a.cdf(y) for x, y in zip(xs, xs[1:])))
        self.assertAlmostEqual(a.cdf(0.733), 0.5, delta=0.02)      # measured median 0.73 h
        self.assertGreater(1 - a.cdf(3.2), 0.18)                   # Ivorian p90 is exceeded by about 21% of Accra cuts

    def test_default_is_a_weighted_mixture(self):
        d = prior.DEFAULT
        for x in (0.5, 2.0, 8.0):
            self.assertAlmostEqual(d.cdf(x), 0.25 * prior.cdf(x) + 0.75 * prior.ACCRA.cdf(x))
        self.assertAlmostEqual(d.mean_hours(), 0.25 * prior.mean_hours() + 0.75 * prior.ACCRA.mean_hours())

    def test_explicit_prior_overrides_the_default(self):
        c1, _ = learn.belief([], params={"prior": prior.IVOIRIEN})
        c2, _ = learn.belief([])
        self.assertAlmostEqual(c1(5.0), prior.cdf(5.0))
        self.assertAlmostEqual(c2(5.0), prior.DEFAULT.cdf(5.0))


class BeliefTest(unittest.TestCase):
    def test_no_data_returns_the_prior(self):
        sc, info = learn.scenarios([], k=10)
        self.assertEqual(info["weight_data"], 0.0)
        self.assertAlmostEqual(sum(sc) / len(sc), prior.DEFAULT.mean_hours(), delta=0.6)

    def test_data_takes_over_as_it_grows(self):
        few = cuts([(8, 5.0, d) for d in range(3)])
        many = cuts([(8, 5.0, d) for d in range(60)])
        _, a = learn.belief(few)
        _, b = learn.belief(many)
        self.assertLess(a["weight_data"], b["weight_data"])
        sc, _ = learn.scenarios(many)
        self.assertGreater(sum(sc) / len(sc), 3.5)          # moved toward 5 h, far from the prior's mean

    def test_hour_of_day_matters_when_the_log_shows_it(self):
        spec = [(2, 0.5, d) for d in range(0, 40, 2)] + [(18, 5.0, d) for d in range(1, 40, 2)]
        log = cuts(spec)
        night, _ = learn.scenarios(log, hour=2)
        evening, _ = learn.scenarios(log, hour=18)
        self.assertLess(sum(night) / len(night), sum(evening) / len(evening))

    def test_context_lowers_effective_sample_size(self):
        log = cuts([(h, 2.0, d) for d in range(30) for h in (3,)])
        _, plain = learn.belief(log)
        _, ctx = learn.belief(log, hour=15)
        self.assertLessEqual(ctx["n_eff"], plain["n_eff"])

    def test_clustering_weights(self):
        # second cut starts 1 h after the first ended: short gap
        log = cuts([(0, 1.0, 0), (2, 1.0, 0), (0, 1.0, 5)])
        g = learn.gaps_before(log)
        self.assertIsNone(g[0])
        self.assertAlmostEqual(g[1], 1.0)
        w_short = learn.weights(log, gap_h=1.0)
        w_long = learn.weights(log, gap_h=30.0)
        self.assertEqual(w_short[1], 1.0)
        self.assertEqual(w_long[1], 0.5)

    def test_elapsed_shifts_scenarios_up_and_stays_positive(self):
        log = cuts([(8, 1.0, d) for d in range(30)])
        s0, _ = learn.scenarios(log, elapsed=0)
        s5, _ = learn.scenarios(log, elapsed=5)
        self.assertTrue(all(x > 0 for x in s5))
        self.assertGreater(sum(s5) / len(s5), 0)
        self.assertEqual(len(s0), 20)

    def test_impossible_elapsed_is_refused(self):
        with self.assertRaises(ValueError):
            learn.scenarios([], elapsed=10000)


class RiskTest(unittest.TestCase):
    def test_no_data_uses_prior_rate(self):
        p = learn.risk_next([], 0, 12, 24)
        expected = 1 - math.exp(-3.5 / 30)
        self.assertAlmostEqual(p, expected, places=3)

    def test_hour_factors_mean_one(self):
        f = learn.hour_factors(cuts([(5, 1, d) for d in range(10)]))
        self.assertAlmostEqual(sum(f) / 24, 1.0)
        self.assertGreater(f[5], f[10])

    def test_risk_is_higher_in_the_busy_hours(self):
        log = cuts([(18, 1, d) for d in range(40)])
        busy = learn.risk_next(log, 40, 17, 2)
        quiet = learn.risk_next(log, 40, 3, 2)
        self.assertGreater(busy, quiet)
        self.assertTrue(0 < quiet < busy < 1)

    def test_longer_horizon_never_lowers_risk(self):
        log = cuts([(18, 1, d) for d in range(20)])
        self.assertLessEqual(learn.risk_next(log, 20, 6, 1), learn.risk_next(log, 20, 6, 5))


if __name__ == "__main__":
    unittest.main()
