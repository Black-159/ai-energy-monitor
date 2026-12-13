import json
import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import httpx

import test_dc_device_profile
import test_read_api


class HistorySummaryTests(unittest.TestCase):
    setUp = test_read_api.ReadApiTests.setUp
    tearDown = test_read_api.ReadApiTests.tearDown
    filters = {"device_id": "dc-fan-01", "source": "device"}

    def handle_request(self, request):
        self.requests.append(request)
        if self.failure is not None:
            return httpx.Response(404, json={"message": "Internal details", "code": self.failure})
        if request.url.path.endswith("/rpc/measurement_bucket_summary"):
            return httpx.Response(200, json=[{
                "bucket_start": "2026-12-04T10:00:00+00:00", "avg_power": 1.8,
                "min_power": 1.8, "max_power": 1.8, "avg_voltage": 12,
                "avg_current": 0.15, "measurement_count": 60,
            }])
        if request.url.path.endswith("/rpc/measurement_energy_summary"):
            return httpx.Response(200, json={
                "energy_wh": 1.8, "avg_power": 1.8, "max_power": 1.8,
                "measurement_count": 3601, "covered_seconds": 3600, "gap_seconds": 61,
            })
        raise AssertionError(f"Unexpected request: {request.url.path}")

    def test_summary_passes_filters_window_and_bucket_to_rpc(self):
        for hours, bucket, expected in [(1, None, 60), (2, None, 300), (24, None, 300),
                                        (25, None, 900), (168, None, 900), (168, 60, 60)]:
            with self.subTest(hours=hours, bucket=bucket):
                query = dict(self.filters, hours=hours)
                if bucket is not None:
                    query["bucket"] = bucket
                response = self.client.get("/api/veriler/ozet", params=query)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()[0]["avg_power"], 1.8)
                request = self.requests[-1]
                self.assertEqual(request.url.path, "/rest/v1/rpc/measurement_bucket_summary")
                params = json.loads(request.content)
                self.assertEqual((params["p_device_id"], params["p_source"], params["p_bucket_seconds"]),
                                 ("dc-fan-01", "device", expected))
                self.assertEqual(datetime.fromisoformat(params["p_end"]) - datetime.fromisoformat(params["p_start"]),
                                 timedelta(hours=hours))

    def test_invalid_hours_source_and_bucket_are_rejected_before_rpc(self):
        for path in ("/api/veriler/ozet", "/api/ozet"):
            for invalid in ({"hours": 0}, {"hours": 169}, {"hours": "1.5"}, {"source": "other"}, {"device_id": ""}):
                with self.subTest(path=path, invalid=invalid):
                    query = dict(self.filters, hours=1) | invalid
                    self.assertEqual(self.client.get(path, params=query).status_code, 422)
        query = dict(self.filters, hours=1, bucket=120)
        self.assertEqual(self.client.get("/api/veriler/ozet", params=query).status_code, 422)
        self.assertEqual(self.requests, [])

    def test_missing_migration_has_503_and_database_details_are_hidden(self):
        for error_code in ("PGRST202", "42883"):
            self.failure = error_code
            for path in ("/api/veriler/ozet", "/api/ozet"):
                with self.subTest(path=path, code=error_code):
                    response = self.client.get(path, params=dict(self.filters, hours=1))
                    self.assertEqual(response.status_code, 503)
                    self.assertIn("003 geçişini çalıştırın", response.json()["detail"])
                    self.assertNotIn("Internal", response.text)

    def test_other_rpc_errors_return_503_without_migration_message(self):
        self.failure = "42501"
        response = self.client.get("/api/veriler/ozet", params=dict(self.filters, hours=1))
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("Internal", response.text)
        self.assertNotIn("003", response.text)

    def test_energy_summary_and_gap_are_returned_without_a_tariff(self):
        with patch.dict(os.environ):
            os.environ.pop("ELECTRICITY_PRICE_TL_KWH", None)
            response = self.client.get("/api/ozet", params=dict(self.filters, hours=24))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.requests[-1].url.path, "/rest/v1/rpc/measurement_energy_summary")
        params = json.loads(self.requests[-1].content)
        self.assertEqual((params["p_device_id"], params["p_source"]), ("dc-fan-01", "device"))
        self.assertEqual(response.json(), {
            "energy_wh": 1.8, "avg_power": 1.8, "max_power": 1.8,
            "measurement_count": 3601, "covered_seconds": 3600, "gap_seconds": 61, "cost_tl": None,
        })

    def test_configured_price_is_applied_in_kwh(self):
        with patch.dict(os.environ, {"ELECTRICITY_PRICE_TL_KWH": "2.50"}):
            response = self.client.get("/api/ozet", params=dict(self.filters, hours=1))
        self.assertEqual(response.status_code, 200)
        self.assertAlmostEqual(response.json()["cost_tl"], 0.0045)

    def test_invalid_tariffs_return_null(self):
        for tariff in ("", "invalid", "-5", "inf", "NaN"):
            with self.subTest(tariff=tariff), patch.dict(os.environ, {"ELECTRICITY_PRICE_TL_KWH": tariff}):
                response = self.client.get("/api/ozet", params=dict(self.filters, hours=1))
                self.assertEqual(response.status_code, 200)
                self.assertIsNone(response.json()["cost_tl"])

    def test_config_keeps_all_previous_fields_for_each_profile(self):
        fields = {"device_id", "source", "mode", "label", "notice", "ai_ready",
                  "ac_simulation_ai", "ac_model_id", "alarm_endpoint", "stale_after_seconds"}
        profiles = (
            ("ac", "ac-demo-01", "simulator", "230 V AC enerji izleme", False, "/api/ac/alarmlar"),
            ("dc", "sim-dc-01", "simulator", "5 V DC deneyi", True, "/api/analiz/alarmlar"),
            ("dc", "dc-fan-01", "device", "12 V DC fan", False, "/api/analiz/alarmlar"),
        )
        for mode, device_id, source, label, ai_ready, alarm_endpoint in profiles:
            with (self.subTest(device=device_id),
                  patch.object(self.module, "verified_band", return_value=None),
                  patch.object(self.module, "DEVICE_STALE_SECONDS", 23)):
                self.module.MODE, self.module.DEVICE_ID, self.module.SOURCE = mode, device_id, source
                response = self.client.get("/api/config")
                self.assertEqual(response.status_code, 200)
                config = response.json()
                self.assertEqual(config.keys(), fields)
                self.assertEqual(
                    {key: value for key, value in config.items() if key != "notice"},
                    dict(mode=mode, device_id=device_id, source=source, label=label, ai_ready=ai_ready,
                         alarm_endpoint=alarm_endpoint, ac_simulation_ai=False, ac_model_id=None,
                         stale_after_seconds=23),
                )
                if mode == "dc":
                    self.assertIn("simülasyon" if ai_ready else "AI alarmı kapalı", config["notice"])
                else:
                    self.assertIsNone(config["notice"])

    def test_stale_setting_defaults_to_15_and_accepts_an_override(self):
        with patch.dict(os.environ):
            os.environ.pop("DEVICE_STALE_SECONDS", None)
            self.assertEqual(test_dc_device_profile.load_settings({}).DEVICE_STALE_SECONDS, 15)
            self.assertEqual(test_dc_device_profile.load_settings({"DEVICE_STALE_SECONDS": "42"}).DEVICE_STALE_SECONDS, 42)
