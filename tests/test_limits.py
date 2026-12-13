import random
import unittest
from datetime import datetime, timedelta

from frigowaste import learn
from frigowaste.app import App, BadRequest
from frigowaste.outages import Outage
from frigowaste.store import Store

H = 3600.0
NOW = 1_800_000_000.0
T0 = datetime(2026, 1, 1)


def log(spec):
    return [Outage(T0 + timedelta(hours=h), T0 + timedelta(hours=h + d)) for h, d in spec]


class RebootTest(unittest.TestCase):
    def test_process_crash_without_reboot_is_not_a_power_cut(self):
        s = Store()
        s.startup(1000.0, uptime=5000.0)              # boot at -4000
        s.beat(1060.0)
        self.assertIsNone(s.startup(1060.0 + 2 * H, uptime=5000.0 + 60.0 + 2 * H))   # same boot time
        self.assertEqual(s.closed(), [])

    def test_reboot_after_silence_is_a_power_cut(self):
        s = Store()
        s.startup(1000.0, uptime=5000.0)
        s.beat(1060.0)
        found = s.startup(1060.0 + 2 * H, uptime=30.0)  # machine has only been up 30 s
        self.assertIsNotNone(found)
        self.assertAlmostEqual(s.outages()[0].hours, 2.0, places=1)

    def test_unknown_uptime_keeps_old_behaviour(self):
        s = Store()
        s.startup(1000.0, uptime=None)
        s.beat(1060.0)
        self.assertIsNotNone(s.startup(1060.0 + H, uptime=None))


class DeleteImportMeasureTest(unittest.TestCase):
    def app(self):
        s = Store()
        return App(s, "data/products.json", "data/rooms.json", clock=lambda: NOW), s

    def test_delete_only_closed_outages(self):
        a, s = self.app()
        oid = s.add_outage(1000, 5000, "auto-gap")
        self.assertEqual(a.delete_outage({"id": oid}), {"deleted": oid})
        with self.assertRaises(BadRequest):
            a.delete_outage({"id": oid})
        with self.assertRaises(BadRequest):
            a.delete_outage({"id": "1"})

    def test_import_is_all_or_nothing(self):
        a, s = self.app()
        good = "start,end\n2026-01-01T10:00,2026-01-01T11:00\n2026-01-02T10:00,2026-01-02T12:00\n"
        self.assertEqual(a.import_csv({"text": good}), {"imported": 2})
        self.assertEqual(len(s.closed()), 2)
        for bad in ("start,end\n2026-03-01T10:00,2026-03-01T09:00\n",
                    "start,end\n2026-03-01T10:00,2026-03-01T12:00\n2026-03-01T11:00,2026-03-01T13:00\n",
                    "start,end\n2026-01-01T10:30,2026-01-01T10:45\n",
                    "start,end\nx,y\n", "start,end\n"):
            with self.assertRaises(BadRequest):
                a.import_csv({"text": bad})
        self.assertEqual(len(s.closed()), 2)

    def test_measure(self):
        m = App.measure
        self.assertEqual(m({"watts": 150, "duty": 0.4})["kw"], 0.06)
        self.assertEqual(m({"kwh_start": 10, "kwh_end": 16, "hours": 24})["kw"], 0.25)
        for bad in ({"watts": -1}, {"watts": 100, "duty": 2}, {"kwh_start": 5, "kwh_end": 4, "hours": 1}, {"kwh_start": 1, "kwh_end": 2, "hours": 0}, {}):
            with self.assertRaises(BadRequest):
                m(bad)


def synth(n, hour_effect, seed):
    rnd = random.Random(seed)
    spec = []
    for i in range(n):
        h = rnd.choice([2, 14, 20]) if hour_effect else rnd.randrange(24)
        d = (0.3 if h < 12 else 6.0 if hour_effect else 1.5) * (0.7 + 0.6 * rnd.random()) if hour_effect else rnd.lognormvariate(0.2, 0.8)
        spec.append((i * 24 + h, d))
    return log(spec)


class CheckTest(unittest.TestCase):
    def test_too_few_cuts_is_reported_not_faked(self):
        r = learn.check(log([(i * 24, 1.0) for i in range(5)]))
        self.assertEqual(r["tested"], 0)
        self.assertFalse(r["params"]["ctx"])

    def test_data_beats_prior_when_the_shop_differs(self):
        o = log([(i * 24 + 3, 8.0 + (i % 3) * 0.2) for i in range(40)])
        r = learn.check(o)
        self.assertLess(r["crps_data"], r["crps_prior"])

    def test_context_is_kept_when_hour_really_matters(self):
        r = learn.check(synth(80, True, 1))
        self.assertTrue(r["params"]["ctx"], r)
        self.assertLess(r["crps_context"], r["crps_data"])

    def test_context_is_dropped_when_there_is_no_effect(self):
        r = learn.check(synth(80, False, 2))
        self.assertFalse(r["params"]["ctx"], r)


if __name__ == "__main__":
    unittest.main()
