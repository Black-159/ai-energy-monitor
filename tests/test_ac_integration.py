import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import test_read_api

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mqtt"))
from subscriber import parse_payload
import config
from measurement_schema import Measurement
from pydantic import ValidationError

class AcIntegrationTests(unittest.TestCase):
    setUp = test_read_api.ReadApiTests.setUp
    tearDown = test_read_api.ReadApiTests.tearDown
    handle_request = test_read_api.ReadApiTests.handle_request
    def test_ac_analysis_is_blocked_before_database(self):
        with patch.object(self.module, "MODE", "ac"):
            self.assertEqual(self.client.get("/api/analiz/olcumler").status_code, 503)
        self.assertEqual(self.requests, [])

    def test_ac_alarm_write_is_blocked(self):
        event = dict(device_id="sim-dc-01", alarm_type="ai", start_measurement_id="2e4e46c1-39ac-4a2b-a361-73f95c996a8f", started_at="2026-11-24T10:00:00Z", ended_at="2026-11-24T10:00:10Z", start_power=50)
        with patch.object(self.module, "MODE", "ac"):
            self.assertEqual(self.client.post("/api/analiz/alarmlar",json=event).status_code,503)
        self.assertEqual(self.requests, [])

    def test_ac_fields_round_trip_to_database(self):
        data = dict(device_id="ac-demo-01",voltage=230,current=1,power=115,power_factor=.5,energy_wh=12,frequency_hz=50)
        self.assertEqual(self.client.post("/api/veri-ekle",json=data).status_code,200)
        self.assertEqual(json.loads(self.requests[-1].content),data)

    def test_dc_feed_remains_scoped_to_dc_simulator(self):
        with patch.object(self.module,"MODE","dc"),patch.object(self.module,"DEVICE_ID","sim-dc-01"),patch.object(self.module,"SOURCE","simulator"):
            self.assertEqual(self.client.get("/api/analiz/olcumler").status_code,200)
        self.assertEqual(self.requests[-1].url.params["device_id"],"eq.sim-dc-01")
        self.assertEqual(self.requests[-1].url.params["source"],"eq.simulator")

    def test_ac_config_and_alarm_list_do_not_claim_ai_is_ready(self):
        with patch.object(self.module,"MODE","ac"):
            self.assertFalse(self.client.get("/api/config").json()["ai_ready"])
            self.assertEqual(self.client.get("/api/analiz/alarmlar").json(),[])
        self.assertEqual(self.requests,[])

class WireContractTests(unittest.TestCase):
    def test_numeric_strings_and_booleans_rejected(self):
        for value in (True,"230"):
            with self.subTest(value=value),self.assertRaises(ValidationError):
                Measurement(device_id="ac",voltage=value,current=1,power=115)

    def test_unix_timestamp_rejected(self):
        with self.assertRaises(ValidationError):
            Measurement(device_id="ac",voltage=230,current=1,power=115,measured_at=1795500000)

    def test_subscriber_accepts_optional_ac_fields_and_requires_identity(self):
        import subscriber
        data=dict(device_id="ac-demo-01",voltage=230,current=1,power=115,power_factor=.5,energy_wh=12,frequency_hz=50,measured_at="2026-11-24T10:00:00Z",measurement_id="2e4e46c1-39ac-4a2b-a361-73f95c996a8f",source="simulator")
        with (patch.object(subscriber,"DEVICE_ID","ac-demo-01"),
              patch.object(subscriber,"EXPECTED_SOURCE","simulator")):
            self.assertEqual(parse_payload(json.dumps(data).encode())["power_factor"],.5)
            del data["measurement_id"]
            with self.assertRaises(ValueError):parse_payload(json.dumps(data).encode())

    def test_ac_publisher_uses_shared_client_and_confirms_delivery(self):
        import publisher_ac
        from unittest.mock import MagicMock
        client=MagicMock()
        client.publish.return_value.rc=0
        client.publish.return_value.is_published.return_value=True
        def connect(*args):
            reason=MagicMock();reason.is_failure=False
            client.on_connect(client,None,None,reason,None)
        client.connect_async.side_effect=connect
        with patch.object(publisher_ac,"make_client",return_value=client) as factory,patch.object(publisher_ac,"TOPIC","test/ac/measurements"):
            publisher_ac.run(count=1,interval=.01)
        factory.assert_called_once_with("ac-pub")
        client.publish.assert_called_once()
        client.publish.return_value.wait_for_publish.assert_called_once_with(timeout=10)
        client.disconnect.assert_called_once()

    def test_ac_publisher_refuses_dc_identity_before_connecting(self):
        import publisher_ac
        with patch.object(publisher_ac,"DEVICE_ID","sim-dc-01"),patch.object(publisher_ac,"make_client") as factory:
            with self.assertRaises(ValueError):publisher_ac.run(count=1)
        factory.assert_not_called()

    def test_numeric_epoch_string_is_not_an_iso_timestamp(self):
        with self.assertRaises(ValidationError):
            Measurement(device_id="ac",voltage=230,current=1,power=115,measured_at="1700000000")

    def test_ac_metadata_cannot_enter_reserved_dc_stream(self):
        with self.assertRaises(ValidationError):
            Measurement(device_id="sim-dc-01",source="simulator",voltage=230,current=1,power=115,power_factor=.5)

    def test_legacy_mains_publisher_refuses_dc_identity(self):
        import publisher
        with patch.object(publisher,"DEVICE_ID","sim-dc-01"),patch.object(sys,"argv",["publisher.py","--count","1"]),patch.object(publisher,"make_client") as factory:
            with self.assertRaises(ValueError):publisher.main()
        factory.assert_not_called()
