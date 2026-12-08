from datetime import datetime, timedelta, timezone
import unittest

from analysis.dc_fan_detector import CurrentBand, Sample, detect
from analysis.validate_dc_fan import Label, replay

START = datetime(2026, 12, 8, 13, tzinfo=timezone.utc)
SECOND = timedelta(seconds=1)


def samples(*measurements):
    return [Sample(START + index * SECOND, amps, amps * 12) for index, amps in measurements]


class FanDetectionTests(unittest.TestCase):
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
