import unittest

from frigowaste.backup import Load, Supply, load_loads, plan

S = Supply(gen_kw=5, fuel_l=100, idle_l_h=1.0, slope_l_kwh=0.25)


class PlanTest(unittest.TestCase):
    def test_single_load_is_powered_and_loss_removed(self):
        p = plan([Load("a", 1, 1000)], S, 4)
        self.assertEqual(p.powered, ["a"])
        self.assertEqual(p.loss_without_backup, 4000)
        self.assertEqual(p.loss_with_plan, 0)
        self.assertAlmostEqual(p.fuel_l, (1.0 + 0.25) * 4)

    def test_capacity_limit_keeps_the_most_valuable(self):
        loads = [Load("big", 4, 10000), Load("small1", 2, 1000), Load("small2", 2, 1000)]
        p = plan(loads, Supply(gen_kw=4, fuel_l=100), 2)
        self.assertEqual(p.powered, ["big"])

    def test_fuel_limit_forces_a_cheaper_choice(self):
        loads = [Load("hungry", 4, 5000), Load("frugal", 0.5, 4000)]
        # 'hungry' needs (0.9+0.25*4)*3 = 5.7 L, tank has 3.2 L
        p = plan(loads, Supply(gen_kw=5, fuel_l=3.2), 3)
        self.assertEqual(p.powered, ["frugal"])

    def test_grace_period_saves_fuel(self):
        no_grace = plan([Load("a", 1, 1000, 0)], S, 4).fuel_l
        grace = plan([Load("a", 1, 1000, 3)], S, 4).fuel_l
        self.assertAlmostEqual(grace, 1.25 * 1)       # runs only the last hour
        self.assertGreater(no_grace, grace)

    def test_load_that_never_loses_before_the_end_is_left_off(self):
        p = plan([Load("a", 1, 1000, grace_h=10)], S, 4)
        self.assertEqual(p.powered, [])
        self.assertEqual(p.loss_without_backup, 0)

    def test_idle_consumption_is_shared_between_loads(self):
        two = plan([Load("a", 1, 1000), Load("b", 1, 1000)], S, 1).fuel_l
        one = plan([Load("a", 1, 1000)], S, 1).fuel_l
        self.assertLess(two, 2 * one)                  # one idle cost, not two

    def test_fuel_price_can_make_backup_not_worth_it(self):
        sup = Supply(gen_kw=5, fuel_l=100, idle_l_h=1.0, slope_l_kwh=0.25, fuel_price_fcfa_l=1000)
        p = plan([Load("fan", 1, 100)], sup, 2)       # saves 200, costs 2.5 L * 1000
        self.assertEqual(p.powered, [])
        self.assertEqual(p.net_benefit, 0)

    def test_battery_extends_capacity_and_saves_fuel(self):
        loads = [Load("a", 3, 1000), Load("b", 3, 1000)]
        without = plan(loads, Supply(gen_kw=3, fuel_l=100), 2)
        with_batt = plan(loads, Supply(gen_kw=3, fuel_l=100, battery_kw=3, battery_kwh=12), 2)
        self.assertEqual(len(without.powered), 1)
        self.assertEqual(len(with_batt.powered), 2)
        self.assertGreater(with_batt.battery_kwh_used, 0)

    def test_exact_search_beats_greedy_ratio(self):
        # greedy by value/kW would take 'x' (best ratio) and block the better pair
        loads = [Load("x", 3, 3300), Load("y", 2, 2000), Load("z", 2, 2000)]
        p = plan(loads, Supply(gen_kw=4, fuel_l=1000, idle_l_h=0, slope_l_kwh=0), 1)
        self.assertEqual(sorted(p.powered), ["y", "z"])

    def test_inputs_validated(self):
        with self.assertRaises(ValueError):
            plan([Load("a", 1, 1)], S, 0)
        with self.assertRaises(ValueError):
            plan([Load(str(i), 0.1, 1) for i in range(17)], S, 1)


class LoadFileTest(unittest.TestCase):
    def test_example_file_loads(self):
        self.assertEqual(len(load_loads("data/charges.json")), 6)


if __name__ == "__main__":
    unittest.main()
