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
    def test_free_session_live_and_manual_events_without_training(self):
        from analysis import free_experiment as free
        from analysis.dc_fan_detector import CurrentBand, Sample
        clock = validate_dc_fan.timestamp("2026-12-08T16:22:30")
        samples = [Sample(clock + timedelta(seconds=s), .14 if 0 <= s < 3 else .1, 1.2)
                   for s in range(-15, 10)]
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            with (patch.object(run_experiment, "check_live_measurement") as check,
                  patch.object(free, "verified_band", return_value=CurrentBand(.09, .12)),
                  patch.object(run_experiment, "now", side_effect=[
                      clock, clock, clock + timedelta(seconds=3),
                      clock + timedelta(seconds=4), clock + timedelta(seconds=10)]),
                  patch("builtins.input", side_effect=["d", "", "f 16:22:20 2,5", "q"]),
                  patch.dict("sys.modules", {"main": SimpleNamespace(supabase=object())}),
                  patch.object(free, "read_samples", return_value=samples),
                  patch.object(free, "sleep") as wait,
                  patch.object(validate_dc_fan, "main") as calibrate):
                self.assertEqual(run_experiment.main(["--serbest", "--output-dir", directory]), 0)
                check.assert_called_once()
                wait.assert_not_called()
                calibrate.assert_not_called()
            path = next(Path(directory).glob("*/session.json"))
            events = json.loads(path.read_text(encoding="utf-8"))["events"]
            self.assertEqual([(e["kind"], e["seconds"]) for e in events], [("brake", 2.5), ("stop", 3)])
            report = path.with_name("session-report.md").read_text(encoding="utf-8")
            self.assertIn("Yakalanan 1 · Ayrı alarm yok 1 · Veri yetersiz 0", report)

    def test_free_session_replay_and_missing_data(self):
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            path = Path(directory) / "session.json"
            path.write_text(json.dumps({
                "mode": "free", "low_a": .0891, "high_a": .12214,
                "events": [{"kind": "stop", "start": "2026-12-08T16:24:10+03:00", "seconds": 3}],
            }), encoding="utf-8")
            archive = Path(__file__).resolve().parents[1] / "docs" / "dc_fan_deney_2026-12-08.json"
            report = path.with_name("session-report.md")
            self.assertEqual(run_experiment.main(["--session", str(path), "--measurements", str(archive)]), 0)
            self.assertIn("200.50 | Yakalandı · yüksek akım | 2.63", report.read_text(encoding="utf-8"))
            empty = path.with_name("empty.json")
            empty.write_text("[]", encoding="utf-8")
            self.assertEqual(run_experiment.main(["--session", str(path), "--measurements", str(empty)]), 1)
            self.assertIn("Ayrı alarm yok 0 · Veri yetersiz 1", report.read_text(encoding="utf-8"))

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
