from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
import sqlite3
import sys
import unittest
from unittest.mock import patch

import httpx

from notify import telegram


class TelegramTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 9, tzinfo=timezone.utc)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.since = telegram.configure_store(self.db, "42", self.now)

    def at(self, seconds):
        return self.now + timedelta(seconds=seconds)

    def test_alarm_and_measurement_transitions_are_delivered_once(self):
        alarm = {
            "started_at": self.at(1).isoformat(), "detected_at": self.at(2).isoformat(),
            "ended_at": None, "kind": "high_current", "start_current": .198, "start_power": 2.33,
        }
        telegram.queue_notifications(self.db, "42", self.since, [alarm], self.at(3))
        telegram.track_measurements(self.db, "42", self.since, self.at(1).isoformat(), self.at(16))
        telegram.track_measurements(self.db, "42", self.since, self.at(1).isoformat(), self.at(18))
        alarm["ended_at"] = self.at(20).isoformat()
        telegram.queue_notifications(self.db, "42", self.since, [alarm], self.at(20))
        telegram.track_measurements(self.db, "42", self.since, self.at(21).isoformat(), self.at(21))

        sent = []
        def receive(request):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})

        with httpx.Client(transport=httpx.MockTransport(receive)) as client:
            telegram.deliver_pending(self.db, client, "1:fake", "42")
            telegram.queue_notifications(self.db, "42", self.since, [alarm], self.at(22))
            telegram.track_measurements(self.db, "42", self.since, self.at(21).isoformat(), self.at(22))
            telegram.deliver_pending(self.db, client, "1:fake", "42")
        self.assertEqual(len(sent), 4)
        for payload, text in zip(sent, ("Alarm başladı", "Ölçüm kesildi", "Alarm tamamlandı", "Ölçüm geri geldi")):
            self.assertEqual(payload["chat_id"], "42")
            self.assertIn(text, payload["text"])
        self.assertIn("198.0 mA", sent[0]["text"])
        self.assertIn("2.33 W", sent[0]["text"])
        self.assertIn("03:00:01 TSİ", sent[0]["text"])
        self.assertIn("03:00:20 TSİ", sent[2]["text"])
        self.assertIn("Süre · 19 sn", sent[2]["text"])
        self.assertIn("Veri aralığı · 20 sn", sent[3]["text"])

    def test_shadow_scores_cannot_queue_telegram_notifications(self):
        alarm = dict(alarm_type="ai", kind="high_current", started_at=self.at(1).isoformat(),
                     detected_at=self.at(2).isoformat(), ended_at=None, start_current=.198)
        telegram.queue_notifications(self.db, "42", self.since, [alarm], self.at(3))
        self.assertEqual(self.db.execute("SELECT count(*) FROM notifications").fetchone()[0], 0)

    def test_connection_failure_can_retry_but_ambiguous_delivery_is_not_repeated(self):
        telegram.track_measurements(self.db, "42", self.since, None, self.at(16))
        for error, expected in [(httpx.ConnectError, 0), (httpx.ReadTimeout, -1)]:
            def fail(request):
                raise error("mock network fault", request=request)
            with httpx.Client(transport=httpx.MockTransport(fail)) as client, self.assertRaises(error):
                telegram.deliver_pending(self.db, client, "1:fake", "42")
            self.assertEqual(self.db.execute("SELECT sent FROM notifications").fetchone()[0], expected)
        with patch.object(telegram, "send_message") as send:
            telegram.deliver_pending(self.db, None, "1:fake", "42")
        send.assert_not_called()

    def test_cli_test_uses_configured_chat_over_http(self):
        sent = []
        def receive(request):
            sent.append((request.url.path, json.loads(request.content)))
            return httpx.Response(200, json={"ok": True})

        with (closing(httpx.Client(transport=httpx.MockTransport(receive))) as client,
              patch.object(telegram.httpx, "Client", return_value=client),
              patch.object(telegram, "bot_config", return_value=("1:fake", "42")),
              patch.object(sys, "argv", ["notify.telegram", "--test"])):
            telegram.main()
        self.assertEqual(sent[0][0], "/bot1:fake/sendMessage")
        self.assertEqual(sent[0][1]["chat_id"], "42")
        self.assertIn("test bildirimi", sent[0][1]["text"])

    def test_cli_can_preview_a_high_current_alarm(self):
        sent = []

        def receive(request):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True})

        with (closing(httpx.Client(transport=httpx.MockTransport(receive))) as client,
              patch.object(telegram.httpx, "Client", return_value=client),
              patch.object(telegram, "bot_config", return_value=("1:fake", "42")),
              patch.object(sys, "argv", ["notify.telegram", "--test-high-current"])):
            telegram.main()
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["chat_id"], "42")
        self.assertIn("[TEST] dc-fan-01 | Alarm başladı\nYüksek akım | Başlangıç akımı 198.0 mA",
                      sent[0]["text"])
