import unittest

from frigowaste import learn, simworld, validate


class WorldTest(unittest.TestCase):
    def test_worlds_are_ordered_non_overlapping_and_reproducible(self):
        for kind in simworld.WORLDS:
            a = simworld.generate(kind, 40, 3)
            self.assertEqual(len(a), 40)
            self.assertTrue(all(x.end > x.start for x in a))
            self.assertTrue(all(y.start >= x.end for x, y in zip(a, a[1:])), kind)
            b = simworld.generate(kind, 40, 3)
            self.assertEqual([(x.start, x.end) for x in a], [(x.start, x.end) for x in b])
        with self.assertRaises(ValueError):
            simworld.generate("nope", 5, 1)

    def test_hour_world_has_the_planted_effect(self):
        a = simworld.generate("hour", 200, 1)
        evening = [o.hours for o in a if 18 <= o.start.hour < 22]
        other = [o.hours for o in a if not 18 <= o.start.hour < 22]
        self.assertGreater(sum(evening) / len(evening), 5 * sum(other) / len(other))

    def test_model_finds_a_planted_effect_out_of_sample(self):
        r = validate.one("hour", 60, 12345)
        self.assertTrue(r["ctx"])
        self.assertLess(r["model"], 0.7 * r["plain"])


if __name__ == "__main__":
    unittest.main()
