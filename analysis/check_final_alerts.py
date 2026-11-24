from tune_alerts import (
    combine_alarms,
    evaluate,
    fit_existing_model,
    make_scenario,
    score_scenario,
)

AI_WAIT = 5
FINAL_SCENARIOS = [
    (613, 0.224, (43, 250, 510)),
    (827, 0.229, (133, 440, 810)),
]


def main():
    model, threshold = fit_existing_model()

    for seed, normal_max, starts in FINAL_SCENARIOS:
        rows, events = make_scenario(seed, normal_max, starts)
        rule_flags, suspicious = score_scenario(model, threshold, rows)
        hybrid_flags = combine_alarms(rule_flags, suspicious, AI_WAIT)

        print(f"\nSenaryo {seed} | {len(rows)} ölçüm")

        for name, flags in (
            ("Sadece kural", rule_flags),
            ("Hibrit / 5 ölçüm", hybrid_flags),
        ):
            delays, unrelated, overrun = evaluate(flags, events)
            detected = sum(delay is not None for delay in delays.values())
            subtle = delays["subtle"]
            delay_text = "kaçtı" if subtle is None else f"{subtle} sn gecikme"
            print(
                f"{name}: {detected}/{len(events)} olay | "
                f"eşik altı: {delay_text} | ilgisiz alarm: {unrelated} | "
                f"olay sonrası açık: {overrun} sn"
            )


if __name__ == "__main__":
    main()