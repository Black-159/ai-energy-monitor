import random
from datetime import datetime, timedelta, timezone

from sklearn.ensemble import IsolationForest

from compare_detectors import POWER_LIMIT, read_rows, report
from compare_hybrid import REQUIRED_STREAK, stable_features


START = datetime(2026, 11, 15, 18, 0, tzinfo=timezone.utc)
SEED = 173

# Ad, başlangıç, bitiş (hariç), akım aralığı.
EVENTS = [
    ("power_spike", 80, 83, (0.44, 0.52)),
    ("sustained_high_power", 365, 387, (0.30, 0.34)),
    ("subtle_high_power", 680, 715, (0.218, 0.247)),
]


def make_validation_rows():
    rng = random.Random(SEED)
    rows = []

    for second in range(1200):
        time = START + timedelta(seconds=second)
        voltage = round(rng.uniform(4.93, 5.07), 3)
        current = 0.0

        # Her 150 saniyede yük 25 saniye kapalı, 125 saniye açık.
        if second % 150 >= 25:
            low, high = 0.175, 0.225

            for _, start, end, current_range in EVENTS:
                if start <= second < end:
                    low, high = current_range
                    break

            current = round(rng.uniform(low, high), 3)

        rows.append({
            "measured_at": time.isoformat(),
            "power": round(voltage * current, 3),
        })

    return rows


def fit_existing_model():
    train = read_rows("train.jsonl")
    split = int(len(train) * 0.8)

    fit_rows = [x for x in stable_features(train[:split]) if x is not None]
    calibration = [x for x in stable_features(train[split:]) if x is not None]

    model = IsolationForest(n_estimators=150, random_state=42)
    model.fit(fit_rows)

    scores = sorted(model.score_samples(calibration))
    threshold = scores[int(0.01 * (len(scores) - 1))]
    return model, threshold


def count_false_episodes(flags, times, events):
    count = 0
    previous_was_false = False

    for flag, time in zip(flags, times):
        inside_event = any(start <= time < end for _, start, end in events)
        is_false = flag and not inside_event

        if is_false and not previous_was_false:
            count += 1

        previous_was_false = is_false

    return count


def main():
    model, threshold = fit_existing_model()
    rows = make_validation_rows()

    rule_flags = [row["power"] > POWER_LIMIT for row in rows]
    features = stable_features(rows)

    candidates = [
        i for i, feature in enumerate(features)
        if feature is not None and not rule_flags[i]
    ]

    suspicious = set()
    if candidates:
        scores = model.score_samples([features[i] for i in candidates])
        suspicious = {
            i for i, score in zip(candidates, scores) if score < threshold
        }

    hybrid_flags = []
    streak = 0
    for i, rule in enumerate(rule_flags):
        streak = streak + 1 if i in suspicious else 0
        hybrid_flags.append(rule or streak >= REQUIRED_STREAK)

    # Olay aralıkları burada, kararlar verildikten sonra puanlama için kullanılır.
    events = [
        (
            name,
            START + timedelta(seconds=start),
            START + timedelta(seconds=end),
        )
        for name, start, end, _ in EVENTS
    ]
    times = [datetime.fromisoformat(row["measured_at"]) for row in rows]

    print(f"Yeni doğrulama: {len(rows)} ölçüm, {len(events)} olay")

    for name, flags in [
        ("1,3 W kuralı", rule_flags),
        ("Kural + Isolation Forest", hybrid_flags),
    ]:
        report(name, flags, times, events)
        print(f"  Ayrı yanlış alarm dönemi: {count_false_episodes(flags, times, events)}")


if __name__ == "__main__":
    main()