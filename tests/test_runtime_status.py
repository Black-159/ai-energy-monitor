import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import runtime_support as runtime

class RuntimeStatusTests(unittest.TestCase):
    def test_status_is_fresh_scoped_and_stale_snapshots_are_offline(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(runtime,"RUNTIME",Path(folder)):
            runtime.snapshot("subscriber",device_id="ac-demo-01",status="running",terminal_error=None)
            self.assertEqual(runtime.read_snapshot("subscriber","ac-demo-01")["status"],"running")
            self.assertEqual(runtime.read_snapshot("subscriber","other"),{"status":"offline"})
            path=Path(folder)/"subscriber.json";data=json.loads(path.read_text());data["updated_at"]="2000-01-01T00:00:00+00:00";path.write_text(json.dumps(data))
            self.assertEqual(runtime.read_snapshot("subscriber","ac-demo-01"),{"status":"offline"})
    def test_terminal_failure_remains_visible_after_stop(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(runtime,"RUNTIME",Path(folder)):
            runtime.snapshot("subscriber",device_id="ac-demo-01",status="stopped",terminal_error="storage_error")
            self.assertEqual(runtime.read_snapshot("subscriber","ac-demo-01")["terminal_error"],"storage_error")
