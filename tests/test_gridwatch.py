import unittest
from datetime import datetime

from frigowaste import gridwatch as g


def rows(site, spec):
    """spec: list of (minute_offset, powered) on 2022-03-01 from 10:00."""
    return [(site, "D", f"2022-03-01T{10 + m // 60:02d}:{m % 60:02d}:00.000Z", p) for m, p in spec]


class ExtractTest(unittest.TestCase):
    def test_simple_outage(self):
        ev = g.process_rows(rows("1", [(0, True), (2, True), (4, False), (6, False), (8, False), (10, True)]), {})
        (e,) = ev
        self.assertEqual(e[4], "restored")
        self.assertTrue(e[5])
        self.assertEqual((e[3] - e[2]).total_seconds(), 6 * 60)

    def test_unsorted_input_and_two_sites_do_not_mix(self):
        r = rows("1", [(10, True), (4, False), (0, True), (6, False)]) + rows("2", [(0, True), (2, True)])
        ev = g.process_rows(r, {})
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0][0], "1")

    def test_silence_while_off_is_censored_not_restored(self):
        ev = g.process_rows(rows("1", [(0, True), (2, False), (4, False), (60, True)]), {})
        self.assertEqual([e[4] for e in ev], ["censored"])

    def test_unsure_start_after_a_gap(self):
        ev = g.process_rows(rows("1", [(0, True), (120, False), (122, True)]), {})
        self.assertFalse(ev[0][5])
        self.assertEqual(g.clean(ev), [])

    def test_outage_continues_across_calls_via_state(self):
        st = {}
        a = g.process_rows(rows("1", [(0, True), (2, False), (4, False)]), st)
        b = g.process_rows(rows("1", [(6, False), (8, True)]), st)
        self.assertEqual(a, [])
        self.assertEqual(len(b), 1)
        self.assertEqual((b[0][3] - b[0][2]).total_seconds(), 6 * 60)

    def test_clean_drops_unplugged_devices_and_blips(self):
        t = datetime(2022, 3, 1)
        from datetime import timedelta as td
        ev = [("1", "D", t, t + td(hours=30), "restored", True), ("1", "D", t, t + td(seconds=60), "restored", True),
              ("1", "D", t, t + td(hours=2), "restored", True), ("1", "D", t, t + td(hours=2), "censored", True)]
        self.assertEqual(len(g.clean(ev)), 1)


if __name__ == "__main__":
    unittest.main()
