import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock
import requests
from mqtt.delivery import Outbox, deliver_once

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.path=Path(self.tmp.name)/"queue.sqlite"
        self.data=dict(measurement_id="id-1",device_id="ac-demo-01",power=50)
    def tearDown(self):self.tmp.cleanup()
    def test_persists_across_restart_and_deduplicates(self):
        q=Outbox(self.path);q.put(self.data);q.put(self.data)
        self.assertEqual(Outbox(self.path).counts(),{"pending":1,"dead":0})
    def test_changed_payload_with_same_id_is_rejected(self):
        q=Outbox(self.path);q.put(self.data)
        with self.assertRaises(ValueError):q.put(dict(self.data,power=60))
    def test_timeout_and_503_retry_then_success_deletes(self):
        q=Outbox(self.path);q.put(self.data);session=Mock()
        session.post.side_effect=requests.Timeout()
        deliver_once(q,session,"http://local",now=100)
        self.assertEqual(q.counts()["pending"],1)
        session.post.side_effect=None;session.post.return_value.status_code=503
        deliver_once(q,session,"http://local",now=200)
        self.assertEqual(q.counts()["pending"],1)
        session.post.return_value.status_code=200
        deliver_once(q,session,"http://local",now=300)
        self.assertEqual(q.counts()["pending"],0)
    def test_verified_duplicate_acknowledges_but_conflict_is_quarantined(self):
        q=Outbox(self.path);q.put(self.data);session=Mock();r=session.post.return_value;r.status_code=409
        r.json.return_value={"duplicate":True,"measurement_id":"id-1"}
        deliver_once(q,session,"http://local",now=100)
        self.assertEqual(q.counts(),{"pending":0,"dead":0})
        q.put(self.data);r.json.return_value={"detail":"conflict"}
        deliver_once(q,session,"http://local",now=100)
        self.assertEqual(q.counts()["dead"],1)
    def test_capacity_is_bounded_without_silently_discarding(self):
        q=Outbox(self.path,capacity=1);q.put(self.data)
        with self.assertRaises(OverflowError):q.put(dict(self.data,measurement_id="id-2"))

    def test_retry_does_not_allow_later_measurements_to_overtake(self):
        q=Outbox(self.path);q.put(self.data);q.put(dict(self.data,measurement_id="id-2"))
        session=Mock();session.post.side_effect=requests.Timeout()
        deliver_once(q,session,"http://local",now=100)
        session.post.reset_mock();session.post.side_effect=None;session.post.return_value.status_code=200
        self.assertEqual(deliver_once(q,session,"http://local",now=100.5),"idle")
        session.post.assert_not_called()
        deliver_once(q,session,"http://local",now=102)
        self.assertEqual(session.post.call_args.kwargs["json"]["measurement_id"],"id-1")
        deliver_once(q,session,"http://local",now=102)
        self.assertEqual(session.post.call_args.kwargs["json"]["measurement_id"],"id-2")
