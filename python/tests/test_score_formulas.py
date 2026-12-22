import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "re"))
import score_formulas as f  # noqa: E402

HOUR_MS = 3_600_000


class SleepPerformance(unittest.TestCase):
    def test_matches_the_documented_formula_inside_the_fitted_range(self):
        self.assertAlmostEqual(f.sleep_performance(8 * HOUR_MS, 8 * HOUR_MS, 80), 94.81929 - 4.67893, places=9)
        self.assertAlmostEqual(f.sleep_performance(8 * HOUR_MS, 8 * HOUR_MS, 90), 94.81929 - 4.67893 + 2.3588, places=9)

    def test_no_consistency_yet_counts_as_80(self):
        self.assertEqual(f.sleep_performance(7 * HOUR_MS, 8 * HOUR_MS, 0), f.sleep_performance(7 * HOUR_MS, 8 * HOUR_MS, 80))

    def test_stays_between_0_and_100_and_never_falls_with_more_sleep(self):
        scores = [f.sleep_performance(h * HOUR_MS, 8 * HOUR_MS, 100) for h in range(0, 25)]
        self.assertEqual(scores[:3], [0, 0, 0])
        self.assertEqual(scores, sorted(scores))
        self.assertLessEqual(scores[-1], 100)

    def test_rejects_a_need_of_zero(self):
        with self.assertRaises(ValueError):
            f.sleep_performance(HOUR_MS, 0, 80)


class SleepNeed(unittest.TestCase):
    def test_debt_factor_floor_and_cap(self):
        self.assertEqual(f.debt_ms(30_000_000, 20_000_000, 5_000_000), 5_000_000)
        self.assertEqual(f.debt_ms(30_000_000, 20_000_000, 7_000_000), 6_428_571)
        self.assertEqual(f.debt_ms(40_000_000, 20_000_000, 0), f.DEBT_CAP_MS)
        self.assertEqual(f.debt_ms(20_000_000, 25_000_000, 0), 0)

    def test_strain_need_and_baseline(self):
        self.assertEqual(f.strain_need_ms(0), 0)
        self.assertLess(f.strain_need_ms(5), f.strain_need_ms(10))
        day = dt.datetime(2026, 11, 2)
        self.assertAlmostEqual(f.baseline_ms(day) - f.baseline_ms(day + dt.timedelta(days=1)), 283.885, places=3)


class DayStrain(unittest.TestCase):
    def test_counts_only_minutes_from_94_bpm(self):
        self.assertEqual(f.day_strain([]), 0)
        self.assertEqual(f.day_strain([93] * 600), 0)
        self.assertAlmostEqual(f.day_strain([100]), 0.78115, places=9)

    def test_never_exceeds_21(self):
        self.assertLess(f.day_strain([150] * 60), 21)
        self.assertEqual(f.day_strain([150] * 180), 21)


class Zones(unittest.TestCase):
    def test_edges_of_heart_rate_reserve(self):
        self.assertEqual(f.zone_seconds([89, 90, 109, 110, 120, 130, 140, 150], 50, 150), [1, 2, 1, 1, 1, 2])


class Recovery(unittest.TestCase):
    def test_first_night_uses_the_prior_and_the_sleep_it_has(self):
        self.assertAlmostEqual(f.recovery_lead([], 103.2555, 80, 60), 82.905, places=2)

    def test_direction_of_each_input(self):
        past = [(60, 80)] * 20
        base = f.recovery_lead(past, 60, 80, 60)
        self.assertGreater(f.recovery_lead(past, 70, 80, 60), base)
        self.assertGreater(f.recovery_lead(past, 60, 90, 60), base)
        self.assertLess(f.recovery_lead(past, 60, 80, 65), base)

    def test_a_night_without_hrv(self):
        self.assertEqual(f.recovery_lead([(60, 80), (0, 10)], 60, 80, 60), f.recovery_lead([(60, 80)], 60, 80, 60))
        with self.assertRaises(ValueError):
            f.recovery_lead([(60, 80)], 0, 80, 60)


if __name__ == "__main__":
    unittest.main()
