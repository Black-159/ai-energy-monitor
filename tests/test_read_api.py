"""Gerçek Supabase query builder, sahte HTTP sınırı: canlı veri/anahtar gerekmez."""
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx
from supabase import create_client
from supabase.lib.client_options import SyncClientOptions


APP_FILE = Path(os.environ.get("IOT_APP_FILE", Path(__file__).parents[1] / "main.py"))


class ReadApiTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.failure = None
        self.rows = [
            {"id": 8, "created_at": "2026-11-14T19:14:33+00:00", "device_id": "esp32-demo", "voltage": 237.13, "current": 3.85, "power": 912.95},
            {"id": 10, "created_at": "2026-11-14T19:14:36+00:00", "device_id": "other", "voltage": 5, "current": 0.2, "power": 1},
            {"id": 9, "created_at": "2026-11-14T19:14:36+00:00", "device_id": "esp32-demo", "voltage": 228.38, "current": 3.15, "power": 719.4},
        ]
        self.transport_client = httpx.Client(transport=httpx.MockTransport(self.handle_request))
        database = create_client("https://example.supabase.co", "test-only-key", options=SyncClientOptions(
            httpx_client=self.transport_client, postgrest_client_retry=False))
        spec = importlib.util.spec_from_file_location("iot_app_under_test", APP_FILE)
        self.module = importlib.util.module_from_spec(spec)
        with patch("dotenv.load_dotenv"), patch.dict(os.environ, {
            "SUPABASE_URL": "https://example.supabase.co", "SUPABASE_KEY": "test-only-key"
        }), patch("supabase.create_client", return_value=database):
            spec.loader.exec_module(self.module)
        # Keep tests independent of the user's selected local runtime profile.
        self.module.MODE="ac";self.module.DEVICE_ID="ac-demo-01";self.module.SOURCE="simulator"
        self.module.AC_SIMULATION_AI=False
        self.client = TestClient(self.module.app)

    def tearDown(self):
        self.client.close()
        self.transport_client.close()

    def handle_request(self, request):
        self.requests.append(request)
        if self.failure == "network":
            raise httpx.ConnectError("private connection details", request=request)
        if self.failure == "database":
            return httpx.Response(503, json={"message": "private database details", "code": "unavailable", "details": None, "hint": None})
        if request.method == "POST":
            return httpx.Response(201, json=[self.rows[0]])
        rows = list(self.rows)
        device = request.url.params.get("device_id")
        if device:
            rows = [row for row in rows if "eq." + row["device_id"] == device]
        for term in reversed(request.url.params.get("order", "").split(",")):
            if term:
                key, direction = term.split(".")
                rows.sort(key=lambda row: row[key], reverse=direction == "desc")
        limit = int(request.url.params.get("limit", len(rows)))
        return httpx.Response(200, json=rows[:limit])

    def test_latest_first_and_stable_order_for_equal_timestamps(self):
        response = self.client.get("/api/veriler")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.json()], [10, 9, 8])
        self.assertEqual(self.requests[-1].url.path, "/rest/v1/energy_measurements")
        self.assertEqual(self.requests[-1].url.params["limit"], "20")

    def test_limit_reduces_results(self):
        response = self.client.get("/api/veriler?limit=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.json()], [10])

    def test_device_filter_and_limit_apply_together(self):
        response = self.client.get("/api/veriler", params={"device_id": "esp32-demo", "limit": 1})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.json()], [9])

    def test_empty_results_are_a_successful_empty_list(self):
        response = self.client.get("/api/veriler?device_id=missing")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_invalid_limits_rejected_before_database_access(self):
        for value in ("0", "-1", "101", "abc", "1.5"):
            with self.subTest(value=value):
                self.assertEqual(self.client.get("/api/veriler", params={"limit": value}).status_code, 422)
        self.assertEqual(self.requests, [])

    def test_invalid_device_filter_rejected(self):
        for value in ("", "a" * 129):
            with self.subTest(length=len(value)):
                self.assertEqual(self.client.get("/api/veriler", params={"device_id": value}).status_code, 422)
        self.assertEqual(self.requests, [])

    def test_database_error_is_sanitized(self):
        self.failure = "database"
        response = self.client.get("/api/veriler")
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private", response.text)
        self.assertIn("detail", response.json())

    def test_network_error_is_sanitized(self):
        self.failure = "network"
        response = self.client.get("/api/veriler")
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private", response.text)

    def test_existing_post_still_inserts_original_fields(self):
        import json
        payload = {"device_id": "esp32-demo", "voltage": 5, "current": 0.2, "power": 1}
        response = self.client.post("/api/veri-ekle", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(self.requests[-1].content), payload)
        self.assertEqual(response.json()["kaydedilen"][0]["id"], 8)


if __name__ == "__main__":
    unittest.main()
