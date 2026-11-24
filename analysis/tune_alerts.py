import random
from datetime import timedelta

from compare_detectors import POWER_LIMIT
from compare_hybrid import stable_features
from validate_hybrid import START, fit_existing_model


WAIT_OPTIONS = (3, 5, 8)

# Her satır: rastgelelik tohumu, normal akımın üst sınırı, olay başlangıçları.
SCENARIOS = [
    (201, 0.222, (68, 360, 700)),
    (307, 0.225, (95, 382, 660)),
    (419, 0.228, (110, 410, 725)),
]


def make_scenario(seed, normal_max, starts):
    rng = random.Random(seed)

    # Başlangıç dahil, bitiş hariç.
    events = [
        ("spike", starts[0], starts[0] + 3, (0.44, 0.52)),
        ("high", starts[1], starts[1] + 22, (0.30, 0.34)),
        ("subtle", starts[2], starts[2] + 20, (0.218, 0.247)),
    ]

    rows = []
    for second in range(900):
        voltage = rng.uniform(4.93, 5.07)
        current = 0.0

        if second % 150 >= 25:
            current_range = (0.175, normal_max)
            for _, start, end, event_range in events:
                if start <= second < end:
                    current_range = event_range
                    break
            current = rng.uniform(*current_range)

        rows.append({
            "measured_at": (START + timedelta(seconds=second)).isoformat(),
            "power": round(voltage * current, 3),
        })

    return rows, events


def score_scenario(model, threshold, rows):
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

    return rule_flags, suspicious


def combine_alarms(rule_flags, suspicious, wait):
    streak = 0
    alarms = []

    for i, rule in enumerate(rule_flags):
        streak = streak + 1 if i in suspicious else 0
        alarms.append(rule or streak >= wait)

    return alarms


def alarm_periods(flags):
    start = None

    # Sondaki False, dosya sonunda açık kalan alarmı da kapatır.
    for i, flag in enumerate([*flags, False]):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            yield start, i
            start = None


def evaluate(flags, events):
    delays = {}
    for name, start, end, _ in events:
        first = next((i for i in range(start, end) if flags[i]), None)
        delays[name] = None if first is None else first - start

    unrelated = 0
    overrun_seconds = 0

    for alarm_start, alarm_end in alarm_periods(flags):
        overlapping_ends = [
            end for _, start, end, _ in events
            if alarm_start < end and start < alarm_end
        ]

        if not overlapping_ends:
            unrelated += 1
        else:
            overrun_seconds += max(0, alarm_end - max(overlapping_ends))

    return delays, unrelated, overrun_seconds


def main():
    model, threshold = fit_existing_model()

    for seed, normal_max, starts in SCENARIOS:
        rows, events = make_scenario(seed, normal_max, starts)
        rule_flags, suspicious = score_scenario(model, threshold, rows)

        print(f"\nSenaryo {seed} | 15 dakika | 3 olay")

        methods = [("Sadece kural", rule_flags)]
        methods.extend(
            (f"Hibrit / {wait} ölçüm", combine_alarms(rule_flags, suspicious, wait))
            for wait in WAIT_OPTIONS
        )

        for name, flags in methods:
            delays, unrelated, overrun = evaluate(flags, events)
            detected = sum(delay is not None for delay in delays.values())
            subtle = delays["subtle"]
            subtle_result = "kaçtı" if subtle is None else f"{subtle} sn gecikme"

            print(
                f"{name}: {detected}/3 olay | eşik altı: {subtle_result}"
                f" | ilgisiz alarm: {unrelated} | olay sonrası açık: {overrun} sn"
            )


if __name__ == "__main__":
    main()