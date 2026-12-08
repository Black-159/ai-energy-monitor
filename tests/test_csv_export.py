import csv
from datetime import datetime, timezone
import importlib.util
from io import StringIO
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from postgrest import SyncPostgrestClient


class CsvExportTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.rows = [
            {"id": 2, "created_at": "2026-12-08T12:01:00+00:00", "measured_at": "2026-12-08T12:00:59+00:00",
             "voltage": 11.85, "current": .152, "power": 1.71},
            {"id": 1, "created_at": "2026-12-08T12:01:00+00:00", "measured_at": None,
             "voltage": 12.0, "current": .102, "power": 1.224},
        ]
        client = httpx.Client(transport=httpx.MockTransport(self.handle))
        self.addCleanup(client.close)
        database = SyncPostgrestClient("https://example.invalid/rest/v1", http_client=client)
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("csv_app_under_test", root / "main.py")
        self.module = importlib.util.module_from_spec(spec)
        with (patch.dict(os.environ, {"SUPABASE_URL": "https://example.invalid", "SUPABASE_KEY": "test-key"}),
              patch("dotenv.load_dotenv"), patch("supabase.create_client", return_value=database)):
            spec.loader.exec_module(self.module)

    def handle(self, request):
        params = request.url.params
        self.requests.append(params)
        return httpx.Response(200, json=[] if "or" in params else self.rows)

    def test_csv_uses_selected_profile_and_turkey_time(self):
        for device, source, hours in (("dc-fan-01", "device", 168), ("ac-demo-01", "simulator", None)):
            with self.subTest(device=device):
                self.module.DEVICE_ID, self.module.SOURCE = device, source
                with patch.object(self.module, "StreamingResponse",
                                  side_effect=lambda chunks, **args: (b"".join(chunks), args)):
                    content, response = self.module.export_measurements(hours)
                rows = list(csv.reader(StringIO(content.decode("utf-8-sig"))))
                self.assertEqual(rows, [
                    ["measured_at", "voltage", "current_mA", "power_W"],
                    ["2026-12-08T15:00:59+03:00", "11.85", "152", "1.71"],
                    ["", "12.0", "102", "1.224"],
                ])
                self.assertIn("attachment;", response["headers"]["Content-Disposition"])
                params = self.requests[-1]
                self.assertEqual((params["device_id"], params["source"]), ("eq." + device, "eq." + source))
                self.assertEqual(params["limit"], "500" if hours else "20")
                self.assertEqual(len(params.get_list("created_at")), 2 if hours else 1)

    def test_csv_paginates_with_timestamp_and_id(self):
        self.rows = [dict(self.rows[0], id=i) for i in range(500, 0, -1)]
        now = datetime(2026, 12, 9, tzinfo=timezone.utc)
        rows = list(self.module.csv_measurements(24, now))
        self.assertEqual(len(rows), 500)
        self.assertIn("id.lt.1", self.requests[1]["or"])
        self.assertEqual(self.requests[1]["order"], "created_at.desc,id.desc")
