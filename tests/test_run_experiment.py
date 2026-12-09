from contextlib import redirect_stdout
from datetime import datetime, timedelta
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from analysis import run_experiment, validate_dc_fan


class RunExperimentTests(unittest.TestCase):
    def test_preflight_reports_clock_skew_for_current_measurement(self):
        clock = validate_dc_fan.timestamp("2026-12-09T03:00:00+03:00")

        def respond(request):
            if request.url.path == "/api/config":
                return httpx.Response(200, json={"mode": "dc", "device_id": "dc-fan-01", "source": "device"})
            return httpx.Response(200, json=[{
                "measured_at": "2026-12-09T03:00:06.4+03:00",
                "created_at": "2026-12-09T03:00:07+03:00",
            }])

        client = httpx.Client(base_url="http://127.0.0.1:8000", transport=httpx.MockTransport(respond))
        with (patch.object(run_experiment.httpx, "Client", return_value=client),
              patch.object(run_experiment, "now", return_value=clock)):
            with self.assertRaisesRegex(ValueError, r"6\.4 sn ileride.*Windows saatini eşitle"):
                run_experiment.check_live_measurement()

    def test_records_five_events_with_sufficient_spacing(self):
        clock = datetime(2026, 12, 8, 15, 51, tzinfo=validate_dc_fan.TR)

        def advance(seconds):
            nonlocal clock
            clock += timedelta(seconds=seconds)

        with (TemporaryDirectory() as directory, patch("builtins.input"),
              patch.object(run_experiment, "check_live_measurement") as preflight,
              patch.object(run_experiment, "now", side_effect=lambda: clock),
              patch.object(run_experiment, "sleep", side_effect=advance),
              redirect_stdout(StringIO())):
            path = run_experiment.record_experiment(Path(directory))
            session = json.loads(path.read_text(encoding="utf-8"))

        preflight.assert_called_once_with()
        self.assertEqual(session["normal_start"], "2026-12-08T15:51:00+03:00")
        self.assertEqual(session["normal_end"], "2026-12-08T16:21:00+03:00")
        events = session["events"]
        self.assertEqual([event["kind"] for event in events], ["brake"] * 3 + ["stop"] * 2)
        self.assertEqual([event["seconds"] for event in events], [10, 10, 10, 3, 3])
        for previous, current in zip(events, events[1:]):
            spacing = datetime.fromisoformat(current["start"]) - datetime.fromisoformat(previous["start"])
            self.assertGreater(spacing.total_seconds(), previous["seconds"] + 1)

    def test_saved_session_reuses_validator_without_arming_rule(self):
        def at(clock):
            return "2026-12-08T" + clock + "+03:00"

        session = {
            "normal_start": at("15:51:00"),
            "normal_end": at("16:21:00"),
            "events": [
                {"kind": kind, "start": at(clock), "seconds": seconds}
                for (kind, seconds), clock in zip(run_experiment.EVENTS, (
                    "16:21:30", "16:22:10", "16:22:50", "16:23:30", "16:24:10",
                ))
            ],
        }
        data = Path(__file__).resolve().parents[1] / "docs" / "dc_fan_deney_2026-12-08.json"
        samples = [validate_dc_fan.Sample.from_row(row) for row in json.loads(data.read_text(encoding="utf-8"))]
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            root = Path(directory)
            rule, path = root / "rule.json", root / "session.json"
            rule.write_text("untouched", encoding="utf-8")
            path.write_text(json.dumps(session), encoding="utf-8")
            with (patch.object(validate_dc_fan, "RULE_FILE", rule),
                  patch.dict("sys.modules", {"main": SimpleNamespace(supabase=object())}),
                  patch.object(validate_dc_fan, "read_samples", return_value=samples) as live):
                self.assertEqual(run_experiment.main(["--session", str(path)]), 0)
                live.assert_called_once()
                self.assertEqual(run_experiment.main(["--session", str(path), "--measurements", str(data)]), 0)
                self.assertEqual(rule.read_text(encoding="utf-8"), "untouched")
                self.assertIn("Yakalanan 5/5, kaçırılan 0, yanlış alarm 0.",
                              (root / "session-report.md").read_text(encoding="utf-8"))
