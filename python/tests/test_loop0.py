"""LOOPØ adapter on a recording of its simulator (written by re/loop0_check.py --fixture)."""
import json
import os
import sys
import unittest
from collections import namedtuple

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))

from whoop5 import loop0  # noqa: E402
from whoop5.experimental import skin_temp_baseline, sleep_periods  # noqa: E402

Info = namedtuple("Info", "protocol")
Rec = namedtuple("Rec", "index time hr_x10 rmssd_ms temp_c100 steps confidence flags")
Page = namedtuple("Page", "ppg acc")
T0 = 1_800_000_000


def rec(i, **kw):
    return Rec(i, T0 + 60 * i, 600, 50, 3300, 0, 90, 0)._replace(**kw)


class Loop0(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(HERE, "loop0_sim.json"), encoding="utf-8") as f:
            sim = json.load(f)
        cls.log, cls.ppg = [Rec(*r) for r in sim["log"]], [tuple(s) for s in sim["ppg"]]

    def test_simulated_night(self):
        rows = loop0.minutes(self.log)
        records = loop0.as_r18(rows)
        (sleep,) = sleep_periods(records)  # one night, with the 12 minutes awake inside it
        self.assertEqual(sleep["asleep_s"], 472 * 60)  # what LOOPØ's own night() says
        self.assertLessEqual(abs(sleep["onset_unix"] - self.log[120].time), 60)
        self.assertTrue(45 < loop0.nightly_hrv(rows, sleep) < 75)
        self.assertTrue(33 < skin_temp_baseline(records, [sleep])[0]["mean_c"] < 34.1)
        self.assertTrue(all(r["simulated"] for r in rows))

    def test_night_with_missing_minutes(self):
        log = [r._replace(hr_x10=0, rmssd_ms=0, temp_c100=0) if 200 <= r.index < 210 else r for r in self.log]
        rows = loop0.minutes(log)
        records = loop0.as_r18(rows)
        (sleep,) = sleep_periods(records)
        self.assertEqual(sleep["asleep_s"], 472 * 60)
        self.assertTrue(45 < loop0.nightly_hrv(rows, sleep) < 75)
        self.assertTrue(33 < skin_temp_baseline(records, [sleep])[0]["mean_c"] < 34.1)

    def test_pulse_from_light(self):
        still = [(t, 0, 0, 1) for t, _ in self.ppg]
        windows = loop0.pulse_from_light([Page(self.ppg, still)])
        self.assertEqual(len(windows), 2)
        for w in windows:
            self.assertAlmostEqual(w["heart_rate_bpm"], 62, delta=2)
        cut = self.ppg[:400] + [(t + 5, v) for t, v in self.ppg[400:]]  # no window may span lost samples
        (w,) = loop0.pulse_from_light([Page(cut, [])])
        self.assertAlmostEqual(w["start_unix"], cut[400][0])
        moving = [(t, 0, 0, 1 + k % 2 / 5) for k, (t, _) in enumerate(self.ppg)]
        for acc in (moving, []):  # a moving wrist, or no motion data: no rate
            for w in loop0.pulse_from_light([Page(self.ppg, acc)]):
                self.assertIsNone(w["heart_rate_bpm"])
        flat = [(T0 + k / 25, 7) for k in range(750)]
        self.assertIsNone(loop0.pulse_from_light([Page(flat, [(t, 0, 0, 1) for t, _ in flat])])[0]["heart_rate_bpm"])

    def test_minute_means(self):
        rows = loop0.minutes([rec(0), rec(1, hr_x10=800), rec(2, hr_x10=0), rec(3), rec(9), rec(10, hr_x10=620)])
        self.assertEqual(loop0.minute_means(rows), [70, 61])  # not across a missing reading or a gap

    def test_missing_values_are_none(self):
        (none, charging, fault) = loop0.minutes([
            rec(0, hr_x10=0, rmssd_ms=0, temp_c100=0), rec(1, flags=loop0.CHARGING), rec(2, flags=loop0.SENSOR_FAULT)])
        for r in (none, charging):
            self.assertEqual((r["heart_rate"], r["rmssd_ms"], r["skin_temp_c"]), (None, None, None))
        self.assertEqual((fault["heart_rate"], fault["skin_temp_c"]), (None, 33.0))

    def test_clock_not_set_and_dead_sensor_are_left_out(self):
        log = [rec(0, time=60), rec(1), rec(2), rec(3, time=T0 + 120), rec(4, time=T0 + 120)]
        self.assertEqual([r["unix_s"] for r in loop0.minutes(log)], [T0 + 60, T0 + 120])

    def test_other_protocol_is_refused(self):
        loop0.check_protocol(Info(5))
        with self.assertRaises(ValueError):
            loop0.check_protocol(Info(6))


if __name__ == "__main__":
    unittest.main()
