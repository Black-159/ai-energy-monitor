import json
from datetime import datetime, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "simulator_output"
POWER_LIMIT = 1.3  # W: yalnızca bu test senaryosu için
STEP = timedelta(seconds=1)


def detect_events(rows):
    events = []
    start = None
    last_high = None
    flagged = 0

    for row in rows:
        time = datetime.fromisoformat(row["measured_at"])
        is_high = row["power"] > POWER_LIMIT

        # Güç normale döndüyse veya beklenen ölçüm eksikse olayı kapat.
        if start is not None and (not is_high or time - last_high != STEP):
            events.append((start, last_high + STEP))
            start = None

        if is_high:
            flagged += 1
            if start is None:
                start = time
            last_high = time

    # Dosya yüksek güçle bittiyse açık kalan olayı da kaydet.
    if start is not None:
        events.append((start, last_high + STEP))

    return flagged, events


def main():
    with (DATA_DIR / "measurements.jsonl").open(encoding="utf-8") as file:
        rows = [json.loads(line) for line in file if line.strip()]

    rows.sort(key=lambda row: datetime.fromisoformat(row["measured_at"]))
    flagged, detected = detect_events(rows)

    # Cevap anahtarını ancak tespit bittikten sonra açıyoruz.
    labels = json.loads((DATA_DIR / "events.json").read_text(encoding="utf-8"))
    expected = {
        (
            datetime.fromisoformat(event["start"]),
            datetime.fromisoformat(event["end_exclusive"]),
        )
        for event in labels
    }

    print(f"{flagged} ölçüm eşiği aştı. {len(detected)} olay bulundu.")
    for start, end in detected:
        duration = int((end - start).total_seconds())
        print(f"{start.isoformat()} | {duration} saniye")

    found = set(detected)
    print(f"Tam eşleşme: {len(found & expected)}/{len(expected)}")
    print(f"Eşleşmeyen tespit: {len(found - expected)}")
    print(f"Eşleşmeyen beklenen olay: {len(expected - found)}")


if __name__ == "__main__":
    main()