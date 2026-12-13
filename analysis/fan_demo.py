"""Build an offline, read-only presentation from the archived 8 December run."""
from datetime import datetime
from functools import lru_cache
import json
from pathlib import Path
from statistics import mean

from analysis.dc_fan_detector import MAX_SAMPLE_GAP, MIN_OUTSIDE_TIME, Sample, detect
from analysis.validate_dc_fan import SECOND, TR, Label, replay

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "dc_fan_deney_2026-12-08.json"
DASHBOARD = ROOT / "dashboard"


def millis(at):
    return round(at.timestamp() * 1000)


def chart_band(band):
    return {
        "low": round(band.low * 1000, 6), "high": round(band.high * 1000, 6),
        "gapMs": MAX_SAMPLE_GAP.total_seconds() * 1000,
        "duration": MIN_OUTSIDE_TIME.total_seconds(),
    }


def demo_data():
    rows = json.loads(DATA.read_text(encoding="utf-8-sig"))
    samples = sorted((Sample.from_row(r) for r in rows
                      if r["device_id"] == "dc-fan-01" and r["source"] == "device"),
                     key=lambda sample: sample.at)
    start = datetime(2026, 12, 8, 15, 51, tzinfo=TR)
    normal_end = start + 1800 * SECOND
    labels = [
        Label(name, normal_end + offset * SECOND, duration * SECOND)
        for name, offset, duration in [
            ("Fren 1", 30, 10), ("Fren 2", 70, 10), ("Fren 3", 110, 10),
            ("Durdurma 1", 150, 3), ("Durdurma 2", 190, 3),
        ]
    ]
    end = labels[-1].start + labels[-1].duration + 5 * SECOND
    passed, band, _ = replay(samples, start, normal_end, labels, end)
    if not passed:
        raise ValueError("Arşiv deneyi doğrulanamadı.")
    normal = [s.current * 1000 for s in samples if start <= s.at < normal_end]
    segment = [s for s in samples if normal_end <= s.at < end]
    alarms = detect(segment, band, observed_until=end)
    events = []
    for label, alarm in zip(labels, alarms, strict=True):
        events.append({
            "name": label.name, "at": millis(label.start),
            "until": millis(label.start + label.duration),
            "detected": millis(alarm.detected_at),
            "ended": millis(alarm.ended_at) if alarm.ended_at else None,
            "peak": round(max(s.current * 1000 for s in segment
                              if label.start <= s.at < label.start + label.duration), 2),
        })
    return {
        "normal": round(mean(normal), 2),
        "band": chart_band(band),
        "events": events,
        "points": [[millis(s.at), round(s.current * 1000, 3)] for s in segment],
        "recovered": sum(r.get("recovered_from") == "serial_log" for r in rows),
        "total": len(rows),
    }


@lru_cache(maxsize=1)
def render_demo():
    template = (DASHBOARD / "fan-demo.html").read_text(encoding="utf-8")
    chart = (DASHBOARD / "fan-chart.js").read_text(encoding="utf-8")
    return template.replace("/*CHART*/", chart).replace(
        "/*ARCHIVE*/", json.dumps(demo_data(), separators=(",", ":"))
    )


if __name__ == "__main__":
    output = ROOT / "runtime" / "DC-Fan-Sunum.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(render_demo(), encoding="utf-8")
    print(output)
