"""Gerçek 12 V DC fan profili (dc + device): canlı Supabase/MQTT/donanım kullanmaz."""
import importlib.util
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import test_read_api
from analysis.dc_fan_detector import CurrentBand, Sample

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mqtt"))
import subscriber
from settings import validate_profile

FAN_ID = "dc-fan-01"


def load_settings(env):
    spec = importlib.util.spec_from_file_location("settings_under_test", ROOT / "settings.py")
    module = importlib.util.module_from_spec(spec)
    with patch("dotenv.load_dotenv"), patch.dict(os.environ, env):
        spec.loader.exec_module(module)
    return module


def fan_payload(**changes):
    data = dict(device_id=FAN_ID, voltage=11.92, current=0.152, power=1.81,
                measured_at="2026-12-04T10:00:00+00:00",
                measurement_id="7f1c2a9e-4b1d-4c55-9a43-2f1b6c0d8e11", source="device")
    data.update(changes)
    return json.dumps(data).encode()


class ProfileValidationTests(unittest.TestCase):
    def test_allowed_profiles_and_labels(self):
        self.assertEqual(validate_profile("dc", FAN_ID, "device"), "12 V DC fan")
        self.assertEqual(validate_profile("dc", "sim-dc-01", "simulator"), "5 V DC deneyi")
        self.assertEqual(validate_profile("ac", "ac-demo-01", "simulator"), "230 V AC enerji izleme")
        self.assertEqual(validate_profile("ac", "esp32-ac", "device"), "230 V AC enerji izleme")

    def test_rejected_profiles(self):
        for args in (("dc", "sim-dc-01", "device"), ("dc", FAN_ID, "simulator"),
                     ("ac", "sim-dc-01", "simulator"), ("dc", " ", "device"),
                     ("dc", "x" * 129, "device"), ("solar", FAN_ID, "device"), ("dc", FAN_ID, "esp32")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                validate_profile(*args)

    def test_settings_module_accepts_real_dc_environment(self):
        module = load_settings({"MONITOR_MODE": "dc", "MONITOR_DEVICE_ID": FAN_ID, "MONITOR_SOURCE": "device"})
        self.assertEqual((module.MODE, module.DEVICE_ID, module.SOURCE), ("dc", FAN_ID, "device"))
        with self.assertRaises(ValueError):
            load_settings({"MONITOR_MODE": "dc", "MONITOR_DEVICE_ID": FAN_ID, "MONITOR_SOURCE": "simulator"})


class RealDcApiTests(unittest.TestCase):
    setUp = test_read_api.ReadApiTests.setUp
    tearDown = test_read_api.ReadApiTests.tearDown
    handle_request = test_read_api.ReadApiTests.handle_request

    def use_profile(self, mode, device_id, source):
        self.module.MODE, self.module.DEVICE_ID, self.module.SOURCE = mode, device_id, source

    def test_config_shows_12v_fan_and_ai_disabled(self):
        self.use_profile("dc", FAN_ID, "device")
        with patch.object(self.module, "verified_band", return_value=None):
            config = self.client.get("/api/config").json()
            self.assertEqual(self.client.get("/api/dc-fan/bant").status_code, 404)
        self.assertEqual((config["device_id"], config["source"], config["mode"]), (FAN_ID, "device", "dc"))
        self.assertEqual(config["label"], "12 V DC fan")
        self.assertFalse(config["ai_ready"])
        self.assertFalse(config["ac_simulation_ai"])
        self.assertIn("AI alarmı kapalı", config["notice"])

    def test_ai_and_analysis_routes_stay_closed_before_database(self):
        self.use_profile("dc", FAN_ID, "device")
        self.assertEqual(self.client.get("/api/analiz/olcumler").status_code, 503)
        alarm = dict(device_id=FAN_ID, alarm_type="ai", start_measurement_id="7f1c2a9e-4b1d-4c55-9a43-2f1b6c0d8e11",
                     started_at="2026-12-04T10:00:00+00:00", ended_at="2026-12-04T10:00:05+00:00", start_power=2.0)
        self.assertEqual(self.client.post("/api/analiz/alarmlar", json=alarm).status_code, 422)
        self.assertEqual(self.client.post("/api/analiz/alarmlar", json=dict(alarm, device_id="sim-dc-01")).status_code, 503)
        with patch.object(self.module, "AC_SIMULATION_AI", True):
            self.assertEqual(self.client.get("/api/ac/olcumler").status_code, 503)
        self.assertEqual(self.requests, [])

    def test_verified_rule_serves_active_and_completed_fan_alarms(self):
        self.use_profile("dc", FAN_ID, "device")
        start = datetime.now(timezone.utc) - timedelta(seconds=5)
        samples = [
            Sample(start + timedelta(seconds=i), current, current * 12)
            for i, current in enumerate((0.130, 0.130, 0.102, 0.060, 0.060, 0.060))
        ]
        with patch.object(self.module, "verified_band", return_value=CurrentBand(0.094, 0.110)):
            with patch.object(self.module, "read_samples", return_value=samples):
                config = self.client.get("/api/config").json()
                response = self.client.get("/api/analiz/alarmlar")
                self.assertEqual(self.client.get("/api/dc-fan/bant").json(), {
                    "low": 94, "high": 110, "gapMs": 1800, "duration": 0.75,
                })
        self.assertTrue(config["dc_fan_rule_ready"])
        self.assertFalse(config["ai_ready"])
        self.assertEqual(response.status_code, 200)
        active, completed = response.json()
        self.assertEqual(active["kind"], "low_current")
        self.assertIsNone(active["ended_at"])
        self.assertEqual(completed["kind"], "high_current")
        self.assertIsNotNone(completed["ended_at"])

    def test_fan_measurement_is_stored_with_device_and_source(self):
        response = self.client.post("/api/veri-ekle", json=json.loads(fan_payload()))
        self.assertEqual(response.status_code, 200)
        body = json.loads(self.requests[-1].content)
        self.assertEqual((body["device_id"], body["source"], body["power"]), (FAN_ID, "device", 1.81))
        for ac_field in ("power_factor", "energy_wh", "frequency_hz"):
            self.assertNotIn(ac_field, body)

    def test_panel_query_filters_device_and_source(self):
        self.use_profile("dc", FAN_ID, "device")
        self.assertEqual(self.client.get("/api/veriler", params={"device_id": FAN_ID, "source": "device"}).status_code, 200)
        params = self.requests[-1].url.params
        self.assertEqual(params["device_id"], "eq." + FAN_ID)
        self.assertEqual(params["source"], "eq.device")

    def test_legacy_5v_simulation_profile_still_works(self):
        self.use_profile("dc", "sim-dc-01", "simulator")
        self.assertEqual(self.client.get("/api/dc-fan/bant").status_code, 404)
        config = self.client.get("/api/config").json()
        self.assertEqual(config["label"], "5 V DC deneyi")
        self.assertTrue(config["ai_ready"])
        self.assertEqual(self.client.get("/api/analiz/olcumler").status_code, 200)
        params = self.requests[-1].url.params
        self.assertEqual((params["device_id"], params["source"]), ("eq.sim-dc-01", "eq.simulator"))

    def test_ac_profile_config_unchanged(self):
        self.assertEqual(self.client.get("/api/dc-fan/bant").status_code, 404)
        config = self.client.get("/api/config").json()
        self.assertEqual((config["mode"], config["label"], config["notice"]), ("ac", "230 V AC enerji izleme", None))
        self.assertFalse(config["ai_ready"])

    def test_demo_is_offline_and_does_not_read_live_measurements_or_rule(self):
        with patch.object(self.module, "verified_band", side_effect=AssertionError):
            page = self.client.get("/fan-deneyi")
            chart = self.client.get("/fan-chart.js")
        self.assertEqual(self.requests, [])
        self.assertEqual(page.status_code, 200)
        self.assertEqual(chart.status_code, 200)
        self.assertIn(chart.text, page.text)
        self.assertIn("Kayıttan oynatma", page.text)
        self.assertNotIn("/*ARCHIVE*/", page.text)
        self.assertNotIn("fetch(", page.text)
        self.assertNotIn(" src=", page.text)
        archive = json.loads(page.text.split("const demo = ", 1)[1].split(";", 1)[0])
        self.assertEqual(archive["recovered"], 660)
        self.assertEqual(archive["band"]["high"], 122.14)
        self.assertEqual([e["detected"] - e["at"] for e in archive["events"]],
                         [2631, 5631, 3631, 1631, 2631])
        self.assertEqual(max(e["peak"] for e in archive["events"]), 200.5)


class RealDcSubscriberTests(unittest.TestCase):
    def test_accepts_only_expected_device_and_source(self):
        with patch.object(subscriber, "DEVICE_ID", FAN_ID), patch.object(subscriber, "EXPECTED_SOURCE", "device"):
            stored = subscriber.parse_payload(fan_payload())
            self.assertEqual((stored["device_id"], stored["source"]), (FAN_ID, "device"))
            for bad in (fan_payload(source="simulator"), fan_payload(device_id="sim-dc-01"),
                        fan_payload(measured_at=None), fan_payload(measurement_id="not-a-uuid"),
                        fan_payload(current=-0.0001)):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    subscriber.parse_payload(bad)

    def test_source_check_is_optional_for_existing_profiles(self):
        with patch.object(subscriber, "DEVICE_ID", FAN_ID), patch.object(subscriber, "EXPECTED_SOURCE", None):
            self.assertEqual(subscriber.parse_payload(fan_payload(source="simulator"))["source"], "simulator")


if __name__ == "__main__":
    unittest.main()
