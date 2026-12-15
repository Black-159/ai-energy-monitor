from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from analysis.dc_fan_detector import CurrentBand, Sample, detect, read_completed_alarms
from analysis.validate_dc_fan import Label, replay, timestamp

START = datetime(2026, 12, 8, 13, tzinfo=timezone.utc)
SECOND = timedelta(seconds=1)


def samples(*measurements):
    return [Sample(START + index * SECOND, amps, amps * 12) for index, amps in measurements]


class FanDetectionTests(unittest.TestCase):
    def test_weekly_history_keeps_completed_alarms_and_ignores_active_alarm(self):
        now = START + timedelta(days=7)
        band = CurrentBand(.090, .120)
        rows = [
            *samples((10, .140), (11, .140), (12, .101)),
            *samples((1800, .140), (1801, .100), (1801.5, .140), (1802, .100)),
            Sample(now - 9 * SECOND, .070, .8),
            Sample(now - 8 * SECOND, .070, .8),
            Sample(now - 3 * SECOND, .140, 1.68),
            Sample(now - 2 * SECOND, .140, 1.68),
        ]
        candidates = [row.at for row in reversed(rows) if band.classify(row.current)]

        def read_window(database, start, end, *, windows):
            return [row for row in rows if start <= row.at < end
                    and any(a <= row.at < b for a, b in windows)]

        with (patch("analysis.dc_fan_detector.excursion_times", return_value=candidates),
              patch("analysis.dc_fan_detector.read_samples", side_effect=read_window) as read):
            history = read_completed_alarms(None, START, now, band, limit=100,
                                            stale_after=15 * SECOND)
        read.assert_called_once()
        self.assertEqual(history, [alarm for alarm in reversed(
            detect(rows, band, observed_until=now, stale_after=15 * SECOND)
        ) if alarm.ended_at is not None])
        self.assertEqual([alarm.start.at for alarm in history], [now - 9 * SECOND, START + 10 * SECOND])
        self.assertEqual([alarm.as_dict()["start_current"] for alarm in history], [.070, .140])

    def test_history_batches_preserve_order_limit_and_gaps(self):
        rows = [s for i in range(26) for s in samples((10*i, .14), (10*i+1, .15))]
        band = CurrentBand(.09, .12)
        now = START + 300 * SECOND
        def read_batch(database, start, end, *, windows):
            return [s for s in rows if any(a <= s.at < b for a,b in windows)]
        with (patch("analysis.dc_fan_detector.excursion_times", return_value=[s.at for s in reversed(rows)]),
              patch("analysis.dc_fan_detector.read_samples", side_effect=read_batch) as read):
            alarms = read_completed_alarms(None, START, now, band, limit=17, stale_after=15 * SECOND)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(alarms, detect(rows, band, observed_until=now, stale_after=15 * SECOND)[::-1][:17])

    def test_recorded_experiment_matches_fixed_rule_without_false_alarms(self):
        fixture = Path(__file__).resolve().parents[1] / "docs" / "dc_fan_deney_2026-12-08.json"
        rows = json.loads(fixture.read_text(encoding="utf-8"))
        start = timestamp("2026-12-08T15:51:00")
        end = timestamp("2026-12-08T16:24:18")
        recorded = [Sample.from_row(row) for row in rows]
        alarms = detect([sample for sample in recorded if start <= sample.at < end],
                        CurrentBand(.08910, .12214), observed_until=end)
        events = [("16:21:30", 10), ("16:22:10", 10), ("16:22:50", 10),
                  ("16:23:30", 3), ("16:24:10", 3)]
        self.assertEqual(len(alarms), len(events))
        for alarm, (event_time, duration) in zip(alarms, events):
            with self.subTest(event=event_time):
                event_start = timestamp("2026-12-08T" + event_time)
                self.assertEqual(alarm.kind, "high_current")
                self.assertGreaterEqual(alarm.start.at, event_start - SECOND)
                self.assertGreaterEqual(alarm.detected_at, event_start)
                self.assertLessEqual(alarm.detected_at, event_start + (duration + 1) * SECOND)
                self.assertIsNotNone(alarm.ended_at)

    def test_replay_reports_largest_measurement_gap(self):
        rows = samples((0, .102), (2, .102), (10, .102))
        passed, band, report = replay(rows, START, START + 11 * SECOND, [], START + 12 * SECOND)
        self.assertFalse(passed)
        self.assertIsNone(band)
        self.assertIn("16:00:02 – 16:00:10 (TSİ), 8.00 sn.", "\n".join(report))

    def test_short_stop_and_brake_are_detected_but_isolated_spike_is_not(self):
        rows = samples(
            (0, .102), (1, .139), (2, .102), (3, .125), (4, .125),
            (5, .102), (6, .030), (7, .031), (8, .102),
        )
        alarms = detect(rows, CurrentBand(.094, .110), observed_until=START + 8 * SECOND)
        self.assertEqual([alarm.kind for alarm in alarms], ["high_current", "low_current"])
        self.assertEqual([alarm.detected_at for alarm in alarms], [START + 4 * SECOND, START + 7 * SECOND])

    def test_missing_sample_does_not_confirm_excursion_or_startup_gap(self):
        rows = samples((0, .130), (2, .130), (3, .105))
        self.assertEqual(detect(rows, CurrentBand(.094, .110), observed_until=START + 3 * SECOND), [])

    def test_replay_matches_three_brakes_and_two_short_stops(self):
        normal_end = START + 1800 * SECOND
        end = normal_end + 120 * SECOND
        events = [(1810, 10, .125), (1830, 10, .125), (1850, 10, .125), (1870, 2, .035), (1890, 3, .035)]
        labels = [
            Label("Fren" if amps > .102 else "Durdurma", START + index * SECOND, duration * SECOND)
            for index, duration, amps in events
        ]
        changed = {
            step: amps for index, duration, amps in events
            for step in range(index, index + duration)
        }
        rows = samples(*[(index, changed.get(index, .102)) for index in range(1920)])
        passed, _, report = replay(rows, START, normal_end, labels, end)
        self.assertTrue(passed)
        self.assertIn("Yakalanan 5/5, kaçırılan 0, yanlış alarm 0.", report)

    def test_replay_reports_missed_event_without_arming(self):
        normal_end = START + 1800 * SECOND
        end = normal_end + 20 * SECOND
        rows = samples(*[(index, .102) for index in range(1820)])
        labels = [Label("Durdurma 1", normal_end + 5 * SECOND, 2 * SECOND)]
        passed, _, report = replay(rows, START, normal_end, labels, end)
        self.assertFalse(passed)
        self.assertIn("Kaçırıldı", "\n".join(report))


if __name__ == "__main__":
    unittest.main()
