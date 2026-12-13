from datetime import datetime, timedelta, timezone
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import numpy as np

import test_read_api
from analysis import fan_shadow as shadow


def readings(until, count=150):
    return [dict(id=i, device_id="dc-fan-01", source="device",
                 measured_at=(until - timedelta(seconds=count - i - 1)).isoformat(),
                 voltage=11.85, current=.105, power=1.24) for i in range(count)]


class ShadowTests(unittest.TestCase):
    def test_scores_use_last_two_decisions_and_display_only_twenty_points(self):
        until = datetime.now(timezone.utc)
        rows = readings(until)
        for scores, state in [([.7, .4], "normal"), ([.65, .7], "suspect"), ([.7, .8], "anomaly")]:
            model = Mock()
            model.score_samples.side_effect = lambda x: -np.array([.3] * (len(x)-2) + scores)
            result = shadow.evaluate(list(reversed(rows)), model, .65, until)
            self.assertEqual(result["state"], state)
            self.assertEqual(len(result["points"]), 20)
            self.assertEqual(result["points"][-1]["at"], until)

    def test_gap_resets_baseline_and_missing_sample_has_no_verdict(self):
        until = datetime.now(timezone.utc)
        rows = readings(until)
        model = Mock()
        self.assertEqual(shadow.evaluate(rows[:-1], model, .6, until)["state"], "no_data")
        result = shadow.evaluate(rows[:-4] + rows[-2:], model, .6, until)
        self.assertEqual((result["state"], result["samples"]), ("warming", 2))
        model.score_samples.assert_not_called()


class ShadowApiTests(unittest.TestCase):
    setUp = test_read_api.ReadApiTests.setUp
    tearDown = test_read_api.ReadApiTests.tearDown
    handle_request = test_read_api.ReadApiTests.handle_request

    def fetch(self, at):
        return self.client.get("/api/dc-fan/ai", params={"until": at.isoformat()})

    def test_scope_stale_and_missing_model(self):
        now = datetime.now(timezone.utc)
        self.assertEqual(self.fetch(now).status_code, 404)
        self.module.MODE, self.module.DEVICE_ID = "dc", "sim-dc-01"
        self.assertEqual(self.fetch(now).status_code, 404)
        self.module.DEVICE_ID, self.module.SOURCE = "dc-fan-01", "device"
        self.assertEqual(self.fetch(now - timedelta(hours=1)).json()["state"], "stale")
        with patch.object(shadow.ml, "MODEL_FILE", Path("missing-shadow-model.joblib")):
            self.assertEqual(self.fetch(now).json()["state"], "unavailable")
        self.assertEqual(self.requests, [])

    def test_reads_device_samples_once_and_never_writes(self):
        self.module.MODE, self.module.DEVICE_ID, self.module.SOURCE = "dc", "dc-fan-01", "device"
        now = datetime.now(timezone.utc)
        self.rows = readings(now)
        model = Mock()
        model.score_samples.side_effect = lambda x: np.full(len(x), -.5)
        with patch.object(shadow, "_load", return_value=(model, .7)), patch.object(
                shadow.ml, "MODEL_FILE", Path(__file__)):
            result = self.fetch(now).json()
        self.assertEqual(result["state"], "normal")
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].method, "GET")
        self.assertEqual(self.requests[0].url.params["device_id"], "eq.dc-fan-01")
        self.assertEqual(self.requests[0].url.params["source"], "eq.device")
