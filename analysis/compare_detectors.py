import json
from collections import deque
from datetime import datetime
from pathlib import Path
from statistics import mean

from sklearn.ensemble import IsolationForest

DATA_DIR = Path(__file__).resolve().parent / "ml_data"
POWER_LIMIT = 1.3  # W


def read_rows(name):
    with (DATA_DIR / name).open(encoding="utf-8") as file:
        rows = [json.loads(line) for line in file if line.strip()]

    return sorted(rows, key=lambda row: datetime.fromisoformat(row["measured_at"]))


def make_features(rows):
    recent = deque(maxlen=5)
    previous = None
    features = []

    for row in rows:
        power = row["power"]
        change = 0.0 if previous is None else power - previous
        recent.append(power)
        features.append([power, mean(recent), change])
        previous = power

    return features


def report(name, flags, times, events):
    print(f"\n{name}")

    for kind, start, end in events:
        positions = [i for i, time in enumerate(times) if start <= time < end]
        hits = sum(flags[i] for i in positions)

        first_hit = next((i for i in positions if flags[i]), None)
        delay = (
            "tespit yok"
            if first_hit is None
            else f"ilk işaret: {(times[first_hit] - start).total_seconds():.0f} sn sonra"
        )

        print(f"  {kind}: {hits}/{len(positions)} saniye işaretli, {delay}")

    false_flags = sum(
        flag and not any(start <= time < end for _, start, end in events)
        for flag, time in zip(flags, times)
    )
    print(f"  Olay dışında işaretlenen ölçüm: {false_flags}")


def main():
    train_rows = read_rows("train.jsonl")
    test_rows = read_rows("test.jsonl")

    split = int(len(train_rows) * 0.8)
    model = IsolationForest(n_estimators=150, random_state=42)
    model.fit(make_features(train_rows[:split]))

    # Eşiği testten önce, eğitimde kullanılmayan normal bölümden seç.
    normal_scores = sorted(model.score_samples(make_features(train_rows[split:])))
    threshold = normal_scores[int(0.01 * (len(normal_scores) - 1))]

    rule_flags = [row["power"] > POWER_LIMIT for row in test_rows]
    model_scores = model.score_samples(make_features(test_rows))
    model_flags = [score < threshold for score in model_scores]

    # Cevap anahtarı yalnızca değerlendirmede açılıyor.
    labels = json.loads((DATA_DIR / "test_events.json").read_text(encoding="utf-8"))
    events = [
        (
            event["type"],
            datetime.fromisoformat(event["start"]),
            datetime.fromisoformat(event["end_exclusive"]),
        )
        for event in labels
    ]
    times = [datetime.fromisoformat(row["measured_at"]) for row in test_rows]

    report("1,3 W kuralı", rule_flags, times, events)
    report("Isolation Forest", model_flags, times, events)


if __name__ == "__main__":
    main()