from datetime import datetime, timedelta, timezone
import unittest

import numpy as np

from analysis import dc_fan_ml as ml

START = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def series(amps, gaps=()):
    at, t = [], START
    for i in range(len(amps)):
        t += timedelta(seconds=5 if i in gaps else 1)
        at.append(t)
    amps = np.asarray(amps, dtype=float)
    return ml.Series(at, np.full(len(amps), 11.8), amps, amps * 11.8)


class FeatureTests(unittest.TestCase):
    def test_features_are_deviation_from_recent_normal(self):
        amps = [0.100] * 130 + [0.130, 0.130, 0.130]
        feats = ml.features(series(amps))
        self.assertTrue(np.isnan(feats[:ml.BASELINE // 2 + ml.WINDOW - 1]).all())
        self.assertAlmostEqual(feats[-1][0], 30.0, places=6)
        self.assertAlmostEqual(feats[-1][2], 0.0, places=6)
        self.assertAlmostEqual(feats[100][0], 0.0, places=6)

    def test_same_level_on_another_day_gives_same_features(self):
        low = ml.features(series([0.100] * 100))[-1]
        high = ml.features(series([0.105] * 100))[-1]
        np.testing.assert_allclose(low[[0, 2]], high[[0, 2]])

    def test_gap_inside_window_blocks_features(self):
        feats = ml.features(series([0.100] * 100, gaps={98}))
        self.assertTrue(np.isnan(feats[98:100]).all())


class DecisionTests(unittest.TestCase):
    def test_threshold_ignores_nan_and_uses_quantile(self):
        scores = [*range(1, 1001), float("nan")]
        self.assertAlmostEqual(ml.threshold_from(scores, 0.995), np.quantile(range(1, 1001), 0.995))

    def test_threshold_needs_scores(self):
        with self.assertRaises(ValueError):
            ml.threshold_from([float("nan")])

    def test_alarm_needs_two_contiguous_flags(self):
        s = series([0.1] * 6, gaps={3})
        alarms = ml.confirmed_runs([False, True, False, True, True, True], s)
        self.assertEqual(alarms, [s.at[4]])
        alarms = ml.confirmed_runs([False, False, True, True, False, False], s)
        self.assertEqual(alarms, [])  # gap at index 3 resets the run

    def test_rule_matches_band(self):
        s = series([0.100, 0.130, 0.130, 0.100, 0.080, 0.080])
        alarms = ml.rule_alarms(s, (0.0891, 0.12214))
        self.assertEqual(alarms, [s.at[2], s.at[5]])


if __name__ == "__main__":
    unittest.main()
