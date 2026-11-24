import json
from collections import deque
from datetime import datetime
from statistics import mean

from sklearn.ensemble import IsolationForest

from compare_detectors import DATA_DIR, POWER_LIMIT, read_rows, report

ON_POWER = 0.1  # W: bu simülatörde açık/kapalı ayrımı
WINDOW = 5
REQUIRED_STREAK = 3


def stable_features(rows):
    recent = deque(maxlen=WINDOW)
    previous_time = None
    features = []

    for row in rows:
        time = datetime.fromisoformat(row["measured_at"])

        if previous_time is not None and (time - previous_time).total_seconds() != 1:
            recent.clear()
        previous_time = time

        power = row["power"]
        if power <= ON_POWER:
            recent.clear()
            features.append(None)
            continue

        recent.append(power)
        if len(recent) < WINDOW:
            features.append(None)
            continue

        features.append([power, mean(recent), recent[-1] - recent[-2]])

    return features


def main():
    train = read_rows("train.jsonl")
    test = read_rows("test.jsonl")
    split = int(len(train) * 0.8)

    fit_features = [x for x in stable_features(train[:split]) if x is not None]
    calibration = [x for x in stable_features(train[split:]) if x is not None]

    model = IsolationForest(n_estimators=150, random_state=42)
    model.fit(fit_features)

    normal_scores = sorted(model.score_samples(calibration))
    threshold = normal_scores[int(0.01 * (len(normal_scores) - 1))]

    rule_flags = [row["power"] > POWER_LIMIT for row in test]
    test_features = stable_features(test)
    candidates = [
        i for i, feature in enumerate(test_features)
        if feature is not None and not rule_flags[i]
    ]

    suspicious = set()
    if candidates:
        scores = model.score_samples([test_features[i] for i in candidates])
        suspicious = {i for i, score in zip(candidates, scores) if score < threshold}

    ai_flags = []
    streak = 0
    for i in range(len(test)):
        streak = streak + 1 if i in suspicious else 0
        ai_flags.append(streak >= REQUIRED_STREAK)

    hybrid_flags = [rule or ai for rule, ai in zip(rule_flags, ai_flags)]

    # Cevap anahtarı, kararlar verildikten sonra okunuyor.
    labels = json.loads((DATA_DIR / "test_events.json").read_text(encoding="utf-8"))
    events = [
        (
            event["type"],
            datetime.fromisoformat(event["start"]),
            datetime.fromisoformat(event["end_exclusive"]),
        )
        for event in labels
    ]
    times = [datetime.fromisoformat(row["measured_at"]) for row in test]

    print(f"AI eğitiminde kullanılan açık çalışma örneği: {len(fit_features)}")
    report("1,3 W kuralı", rule_flags, times, events)
    report("Kural + Isolation Forest", hybrid_flags, times, events)


if __name__ == "__main__":
    main()