"""Current-band detection and Supabase reads for the dc-fan-01 device."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
from itertools import islice
from bisect import bisect_left, bisect_right

FAN_ID = "dc-fan-01"
SOURCE = "device"
MAX_SAMPLE_GAP = timedelta(seconds=1.8)
MIN_OUTSIDE_TIME = timedelta(seconds=0.75)
LIVE_WINDOW = timedelta(minutes=10)
RULE_FILE = Path(__file__).with_name("dc_fan_rule.json")


@dataclass(frozen=True)
class Sample:
    at: datetime
    current: float
    power: float

    @classmethod
    def from_row(cls, row):
        at = datetime.fromisoformat(row["measured_at"])
        current, power = float(row["current"]), float(row["power"])
        if at.utcoffset() is None or not all(
            math.isfinite(value) and value >= 0 for value in (current, power)
        ):
            raise ValueError("Invalid fan measurement")
        return cls(at, current, power)


@dataclass(frozen=True)
class CurrentBand:
    low: float
    high: float

    def __post_init__(self):
        if not 0 < self.low < self.high < math.inf:
            raise ValueError("Invalid fan current band")

    @classmethod
    def fit(cls, samples):
        currents = [sample.current for sample in samples]
        # Use the observed training span and leave 4 mA of margin on each side.
        return cls(min(currents) - 0.004, max(currents) + 0.004)

    def classify(self, current):
        if current < self.low:
            return "low_current"
        if current > self.high:
            return "high_current"
        return None


@dataclass(frozen=True)
class FanAlarm:
    kind: str
    start: Sample
    detected_at: datetime
    ended_at: datetime | None

    def as_dict(self):
        return {
            "alarm_type": "rule",
            "kind": self.kind,
            "started_at": self.start.at,
            "detected_at": self.detected_at,
            "ended_at": self.ended_at,
            "start_current": self.start.current,
            "start_power": self.start.power,
        }


def detect(samples, band, *, observed_until, stale_after=MAX_SAMPLE_GAP):
    """Report only sustained excursions. Missing samples break continuity."""
    candidate = None
    confirmed_at = None
    previous_at = None
    alarms = []

    for sample in sorted(samples, key=lambda row: row.at):
        if sample.at == previous_at:
            continue
        kind = band.classify(sample.current)
        gap = previous_at is not None and sample.at - previous_at > MAX_SAMPLE_GAP
        if candidate and (gap or kind != candidate[0]):
            if confirmed_at is not None:
                end = previous_at if gap else sample.at
                alarms.append(FanAlarm(*candidate, confirmed_at, end))
            candidate, confirmed_at = None, None

        if kind and candidate is None:
            candidate = (kind, sample)
        elif candidate and confirmed_at is None and sample.at - candidate[1].at >= MIN_OUTSIDE_TIME:
            confirmed_at = sample.at
        previous_at = sample.at

    if candidate and confirmed_at is not None:
        end = previous_at if observed_until - previous_at > stale_after else None
        alarms.append(FanAlarm(*candidate, confirmed_at, end))
    return alarms


def read_samples(database, start, end, *, windows=None):
    samples = []
    last_id = 0
    while True:
        query = (
            database.table("energy_measurements")
            .select("id,measured_at,current,power")
            .eq("device_id", FAN_ID)
            .eq("source", SOURCE)
            .gte("measured_at", start.isoformat())
            .lt("measured_at", end.isoformat())
            .gt("id", last_id)
        )
        if windows:
            query = query.or_(",".join(
                f"and(measured_at.gte.{a.isoformat()},measured_at.lt.{b.isoformat()})"
                for a, b in windows
            ))
        rows = (
            query
            .order("id")
            .limit(500)
            .execute()
            .data
        )
        if not rows:
            return sorted(samples, key=lambda row: row.at)
        samples.extend(Sample.from_row(row) for row in rows)
        last_id = rows[-1]["id"]


def excursion_times(database, start, end, band):
    """Read only out-of-band timestamps, newest first, for historical lookup."""
    outside = f"current.lt.{band.low},current.gt.{band.high}"
    filters = outside
    while True:
        rows = (
            database.table("energy_measurements")
            .select("id,measured_at")
            .eq("device_id", FAN_ID)
            .eq("source", SOURCE)
            .gte("measured_at", start.isoformat())
            .lt("measured_at", end.isoformat())
            .or_(filters)
            .order("measured_at", desc=True)
            .order("id", desc=True)
            .limit(500)
            .execute()
            .data
        )
        if not rows:
            return
        for row in rows:
            yield datetime.fromisoformat(row["measured_at"])
        tail = rows[-1]
        at = tail["measured_at"]
        before = f"measured_at.lt.{at},and(measured_at.eq.{at},id.lt.{tail['id']})"
        filters = f"and(or({outside}),or({before}))"


def excursion_windows(times):
    """Join consecutive out-of-band samples into small candidate time windows."""
    first = last = None
    for at in times:
        if first is None or first - at > MAX_SAMPLE_GAP:
            if first is not None and last - first >= MIN_OUTSIDE_TIME:
                yield first, last
            last = at
        first = at
    if first is not None and last - first >= MIN_OUTSIDE_TIME:
        yield first, last


def history_samples(database, windows, end, stale_after):
    # Bound PostgREST URL length while fetching multiple alarm windows per request.
    while batch := list(islice(windows, 12)):
        ranges = [
            (first, end if end - last <= stale_after else
             min(end, last + MAX_SAMPLE_GAP + timedelta(microseconds=1)))
            for first, last in batch
        ]
        samples = read_samples(database, ranges[-1][0], ranges[0][1], windows=ranges)
        times = [sample.at for sample in samples]
        for (first, last), (_, stop) in zip(batch, ranges):
            # Keep the same context as a single query, including at most one successor.
            left = bisect_left(times, first)
            right = min(bisect_right(times, last) + 1, bisect_left(times, stop))
            yield samples[left:right]


def read_completed_alarms(database, start, end, band, *, limit, stale_after):
    completed = []
    windows = excursion_windows(excursion_times(database, start, end, band))
    for samples in history_samples(database, windows, end, stale_after):
        alarms = detect(samples, band, observed_until=end, stale_after=stale_after)
        for alarm in reversed(alarms):
            if alarm.ended_at is not None:
                completed.append(alarm)
                if len(completed) == limit:
                    return completed
    return completed


def verified_band(mode, device_id, source):
    if (mode, device_id, source) != ("dc", FAN_ID, SOURCE):
        return None
    try:
        rule = json.loads(RULE_FILE.read_text(encoding="utf-8"))
        if rule["verification"] == "passed" and rule["version"] == 1:
            return CurrentBand(rule["low_a"], rule["high_a"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None
