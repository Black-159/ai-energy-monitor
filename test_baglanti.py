import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from main import app, supabase


class BaglantiTesti(unittest.TestCase):
    def test_baglanti_hatasi_502_dondurur(self):
        client = TestClient(app)

        with patch.object(
            supabase,
            "table",
            side_effect=httpx.ConnectError("Test bağlantı hatası")
        ):
            response = client.get("/api/veriler")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            response.json()["detail"],
            "Ölçümler şu anda okunamıyor. Lütfen tekrar deneyin."
        )