import datetime as dt
import math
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
        self.assertEqual(f.debt_ms(30_000_000, 20_000_000, 76, 20), 5_000_000)
        self.assertEqual(f.debt_ms(30_000_000, 20_000_000, 77, 20), 6_428_571)
        self.assertEqual(f.debt_ms(30_000_000, 20_000_000, 90, 6), 5_000_000)
        self.assertEqual(f.debt_ms(40_000_000, 20_000_000, 70, 20), f.DEBT_CAP_MS)
        self.assertEqual(f.debt_ms(20_000_000, 25_000_000, 90, 20), 0)

    def test_strain_need_and_baseline(self):
        self.assertEqual(f.strain_need_ms(17), f.STRAIN_NEED_MAX_MS / 2)
        self.assertAlmostEqual(f.strain_need_ms(17 + 3.5 * math.log(3)), f.STRAIN_NEED_MAX_MS * 0.75, places=3)
        day = dt.datetime(2026, 11, 2)
        self.assertAlmostEqual(f.baseline_ms(day) - f.baseline_ms(day + dt.timedelta(days=1)), 283.885, places=3)


class Strain(unittest.TestCase):
    def test_rest_gives_the_floor_and_effort_raises_it_up_to_21(self):
        self.assertAlmostEqual(f.day_strain([60] * 1440, 60, 187), 3.756623, places=3)
        scores = [f.day_strain([60] * 1380 + [h] * 60, 60, 187) for h in (60, 110, 130, 150, 170)]
        self.assertEqual(scores, sorted(scores))
        self.assertEqual(f.day_strain([187] * 1440, 60, 187), 21)

    def test_muscular_minutes_count_per_session_after_twelve(self):
        hr = [70] * 1440
        self.assertEqual(f.day_strain(hr, 60, 187, (12, 12)), f.day_strain(hr, 60, 187))
        self.assertGreater(f.day_strain(hr, 60, 187, (24,)), f.day_strain(hr, 60, 187, (12, 12)))
        self.assertGreater(f.activity_strain([100] * 1800, 60, 187, True), f.activity_strain([100] * 1800, 60, 187))


class Zones(unittest.TestCase):
    def test_edges_of_heart_rate_reserve(self):
        self.assertEqual(f.zone_seconds([89, 90, 109, 110, 120, 130, 140, 150], 50, 150), [1, 2, 1, 1, 1, 2])


class Recovery(unittest.TestCase):
    def test_a_night_at_the_own_baseline(self):
        past = [50, 60] * 15
        spread = f.st.stdev(map(math.log, past))
        week = math.log(55) - math.log(60 if [*past[-7:]].count(60) > 3 else 50)
        month = math.log(55) - (math.log(50) + math.log(60)) / 2
        z = (0.630701 + 2.959245 * week + 5.13287 * week ** 2 + 3.871758 * month ** 2 + 0.512569 * month / spread
             - 1.217057 * max(month - week, 0) - 0.62106 * math.log(spread / 0.15) - 0.119744)
        self.assertAlmostEqual(f.recovery(past, 55, 75, 0), 100 / (1 + math.exp(-z)), places=9)

    def test_unusable_input_is_refused(self):
        for past, hrv in (([50], 55), ([50, 60], 0)):
            with self.assertRaises(ValueError):
                f.recovery(past, hrv, 80, 80)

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
