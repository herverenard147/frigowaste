import unittest

from frigowaste.store import GAP_S, Store

H = 3600.0


class AutoDetectTest(unittest.TestCase):
    def test_gap_without_clean_shutdown_is_an_outage(self):
        s = Store()
        s.startup(1000.0)
        s.beat(1060.0)
        found = s.startup(1060.0 + 2 * H)          # machine came back 2 h later
        self.assertIsNotNone(found)
        (o, src), = s.closed()
        self.assertEqual(src, "auto-gap")
        self.assertAlmostEqual(o.hours, 2.0)

    def test_clean_shutdown_is_not_an_outage(self):
        s = Store()
        s.startup(1000.0)
        s.shutdown(1100.0)
        self.assertIsNone(s.startup(1100.0 + 5 * H))
        self.assertEqual(s.closed(), [])

    def test_short_gap_is_not_an_outage(self):
        s = Store()
        s.startup(1000.0)
        self.assertIsNone(s.startup(1000.0 + GAP_S - 1))

    def test_first_start_has_nothing_to_detect(self):
        self.assertIsNone(Store().startup(5000.0))

    def test_startup_clears_the_clean_flag(self):
        s = Store()
        s.startup(0.0)
        s.shutdown()
        s.startup(10.0)                              # restart, flag cleared
        s.beat(20.0)
        self.assertIsNotNone(s.startup(20.0 + H))    # unclean this time


class MainsTest(unittest.TestCase):
    def test_false_then_true_makes_an_outage(self):
        s = Store()
        s.mains(False, 1000.0)
        self.assertEqual(s.open_outage()[1], 1000.0)
        s.mains(True, 1000.0 + 1800)
        self.assertIsNone(s.open_outage())
        (o, src), = s.closed()
        self.assertEqual(src, "mains")
        self.assertAlmostEqual(o.hours, 0.5)

    def test_repeated_false_does_not_open_twice(self):
        s = Store()
        a = s.mains(False, 1000.0)
        self.assertIsNone(s.mains(False, 1010.0))
        self.assertIsNotNone(a)

    def test_blip_shorter_than_20s_is_dropped(self):
        s = Store()
        s.mains(False, 1000.0)
        s.mains(True, 1005.0)
        self.assertEqual(s.closed(), [])
        self.assertIsNone(s.open_outage())

    def test_true_without_open_outage_is_ignored(self):
        self.assertIsNone(Store().mains(True, 10.0))


class AddTest(unittest.TestCase):
    def test_overlap_and_bad_ranges_rejected(self):
        s = Store()
        s.add_outage(1000, 5000, "manual")
        with self.assertRaises(ValueError):
            s.add_outage(4000, 6000, "manual")
        with self.assertRaises(ValueError):
            s.add_outage(9000, 8000, "manual")
        with self.assertRaises(ValueError):
            s.add_outage(9000, 9005, "manual")
        s.add_outage(5000, 6000, "manual")           # touching is fine
        self.assertEqual(len(s.closed()), 2)

    def test_timezone_changes_local_hour(self):
        s = Store(tz_offset_h=1)
        s.add_outage(8 * H, 9 * H, "manual")         # 08:00 UTC = 09:00 at UTC+1
        self.assertEqual(s.outages()[0].start.hour, 9)

    def test_window_days(self):
        s = Store()
        s.add_outage(0.0 + 86400, 86400 + 3600, "manual")
        self.assertAlmostEqual(s.window_days(now=86400 * 11), 10.0)


if __name__ == "__main__":
    unittest.main()
