import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

OUTPUT = Path(__file__).resolve().parent / "ml_data"
DEVICE_ID = "sim-dc-01"
START = datetime(2026, 11, 12, 18, 0, tzinfo=timezone.utc)

# Ad, başlangıç saniyesi, bitiş saniyesi (hariç), akım aralığı.
TEST_EVENTS = [
    ("power_spike", 185, 188, (0.45, 0.55)),
    ("sustained_high_power", 405, 425, (0.31, 0.35)),
    ("subtle_high_power", 620, 650, (0.235, 0.249)),
]


def generate(name, start_time, seed, sample_count, events):
    rng = random.Random(seed)

    with (OUTPUT / f"{name}.jsonl").open("w", encoding="utf-8") as file:
        for second in range(sample_count):
            measured_at = (start_time + timedelta(seconds=second)).isoformat()
            voltage = round(rng.uniform(4.95, 5.05), 3)

            # Her 120 saniyede cihaz 20 saniye kapalı, 100 saniye açık.
            if second % 120 < 20:
                current = 0.0
            else:
                current_range = (0.18, 0.22)
                for _, start, end, event_range in events:
                    if start <= second < end:
                        current_range = event_range
                        break
                current = round(rng.uniform(*current_range), 3)

            row = {
                "device_id": DEVICE_ID,
                "voltage": voltage,
                "current": current,
                "power": round(voltage * current, 3),
                "measured_at": measured_at,
                "measurement_id": str(
                    uuid5(NAMESPACE_URL, f"ml/{DEVICE_ID}/{name}/{measured_at}")
                ),
                "source": "simulator",
            }
            file.write(json.dumps(row) + "\n")

    print(f"{name}: {sample_count} ölçüm")


def main():
    OUTPUT.mkdir(exist_ok=True)
    test_start = START + timedelta(days=1)

    generate("train", START, seed=42, sample_count=2400, events=[])
    generate("test", test_start, seed=99, sample_count=960, events=TEST_EVENTS)

    labels = [
        {
            "type": name,
            "start": (test_start + timedelta(seconds=start)).isoformat(),
            "end_exclusive": (test_start + timedelta(seconds=end)).isoformat(),
        }
        for name, start, end, _ in TEST_EVENTS
    ]

    (OUTPUT / "test_events.json").write_text(
        json.dumps(labels, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Test cevap anahtarı: {len(labels)} olay")


if __name__ == "__main__":
    main()