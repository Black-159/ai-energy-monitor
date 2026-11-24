import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

SEED = 42
DEVICE_ID = "sim-dc-01"
START = datetime(2026, 11, 14, 18, 0, tzinfo=timezone.utc)

# Olay adı, başlangıç saniyesi, bitiş saniyesi, akım aralığı (A).
# Başlangıç dahil, bitiş hariç.
EVENTS = [
    ("power_spike", 45, 48, (0.45, 0.55)),
    ("sustained_high_power", 80, 95, (0.30, 0.35)),
]


def timestamp(second):
    return (START + timedelta(seconds=second)).isoformat()


def make_measurement(second, rng):
    voltage = round(rng.uniform(4.95, 5.05), 3)

    # Yük ilk ve son 10 saniyede kapalı.
    current = 0.0
    if 10 <= second < 110:
        current_range = (0.18, 0.22)
        for _, start, end, event_range in EVENTS:
            if start <= second < end:
                current_range = event_range
                break
        current = round(rng.uniform(*current_range), 3)

    measured_at = timestamp(second)
    return {
        "device_id": DEVICE_ID,
        "voltage": voltage,
        "current": current,
        "power": round(voltage * current, 3),
        "measured_at": measured_at,
        "measurement_id": str(
            uuid5(NAMESPACE_URL, f"{DEVICE_ID}/{SEED}/{measured_at}")
        ),
        "source": "simulator",
    }


def main():
    rng = random.Random(SEED)
    output = Path(__file__).resolve().parent / "simulator_output"
    output.mkdir(exist_ok=True)

    with (output / "measurements.jsonl").open("w", encoding="utf-8") as file:
        for second in range(120):
            file.write(json.dumps(make_measurement(second, rng)) + "\n")

    event_labels = [
        {
            "type": name,
            "start": timestamp(start),
            "end_exclusive": timestamp(end),
        }
        for name, start, end, _ in EVENTS
    ]
    (output / "events.json").write_text(
        json.dumps(event_labels, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"120 ölçüm, {len(event_labels)} test olayı üretildi.")


if __name__ == "__main__":
    main()