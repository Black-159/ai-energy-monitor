"""Offline synthetic AC experiment. Does not enable live or real-device detection."""
import argparse
from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import random
from statistics import mean
import platform
import joblib
import numpy as np
import sklearn
from sklearn.ensemble import IsolationForest
from sklearn.covariance import EllipticEnvelope

WINDOW = 10
STREAK = 5
RULE_W = 75.0  # Synthetic 50 W load experiment, NOT a socket safety limit.
TRAIN_SEED = 1103
CALIBRATION_SEED = 2207
TEST_SEEDS = (3301, 4409, 5501)
EVENTS = (("power_spike", 150, 153), ("sustained_high_power", 450, 480),
          ("subtle_high_power", 750, 790), ("low_power_factor", 1050, 1090))
START = datetime(2026, 11, 24, tzinfo=timezone.utc)
OUTPUT = Path(__file__).with_name("ac_artifacts")


def make_rows(seed, count, events=False):
    rng = random.Random(seed)
    start = START + timedelta(days=seed)
    rows = []
    for second in range(count):
        voltage = round(rng.uniform(225, 235), 3)
        power = rng.uniform(45, 55)
        pf = rng.uniform(.78, .82)
        if second % 300 < 20:
            power = 0.0
            pf = 0.0
        if events:
            if 150 <= second < 153:
                power = rng.uniform(110, 125)
            elif 450 <= second < 480:
                power = rng.uniform(85, 95)
            elif 750 <= second < 790:
                power = rng.uniform(56, 61)
            elif 1050 <= second < 1090:
                pf = rng.uniform(.48, .54)
        power = round(power, 3)
        rows.append(dict(device_id="ac-demo-01", source="simulator", voltage=voltage,
                         power=power, power_factor=round(pf, 4),
                         current=round(power/(voltage*pf), 6) if pf else 0.0,
                         measured_at=(start+timedelta(seconds=second)).isoformat()))
    return rows


def window_features(rows, window=WINDOW, gap_tolerance=0, rule_limit=None):
    recent = deque(maxlen=window)
    previous = None
    features = []
    for row in rows:
        time = datetime.fromisoformat(row["measured_at"])
        if previous is not None and abs((time-previous).total_seconds()-1) > gap_tolerance:
            recent.clear()
        previous = time
        if row["power"] <= 1 or row.get("power_factor") is None or (rule_limit is not None and row["power"] > rule_limit):
            recent.clear()
            features.append(None)
            continue
        recent.append(row)
        features.append([mean(x["power"] for x in recent), mean(x["power_factor"] for x in recent)]
                        if len(recent) == window else None)
    return features


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def fit_model(train_count=10000, calibration_count=5000, algorithm="elliptic"):
    train = make_rows(TRAIN_SEED, train_count)
    calibration = make_rows(CALIBRATION_SEED, calibration_count)
    x = [f for f in window_features(train) if f is not None]
    c = [f for f in window_features(calibration) if f is not None]
    if len(x) < 100 or len(c) < 100:
        raise ValueError("At least 100 usable fit and calibration windows required")
    if algorithm == "elliptic":
        model = EllipticEnvelope(contamination=.01, random_state=42)
        version, quantile = 2, .001
    elif algorithm == "isolation_forest":
        model = IsolationForest(n_estimators=150, random_state=42, n_jobs=1)
        version, quantile = 1, .01
    else:
        raise ValueError("Unknown algorithm")
    model.fit(x)
    # Calibration is normal-only; test labels and scores never enter threshold selection.
    threshold = float(np.quantile(model.score_samples(c), quantile))
    metadata = dict(scope="synthetic_ac_45_55w", model_version=version, algorithm=algorithm, reset_on_rule=version==2, train_seed=TRAIN_SEED,
                    calibration_seed=CALIBRATION_SEED, train_rows=len(train), calibration_rows=len(calibration),
                    train_features=len(x), calibration_features=len(c), train_sha256=digest(train),
                    calibration_sha256=digest(calibration), features=["trailing_mean_power_w", "trailing_mean_power_factor"],
                    window_samples=WINDOW, gap_tolerance_seconds=.5, required_consecutive_samples=STREAK, threshold_quantile=quantile,
                    threshold=threshold, rule_w=RULE_W, python=platform.python_version(), sklearn=sklearn.__version__,
                    data_origin="synthetic only; no physical measurements", live_enabled=False)
    return dict(model=model, threshold=threshold, metadata=metadata)


def detect(bundle, rows):
    config = bundle["metadata"]
    if config.get("scope") != "synthetic_ac_45_55w" or config.get("model_version") not in (1,2):
        raise ValueError("Unsupported model scope/version")
    features = window_features(rows, window=config["window_samples"], gap_tolerance=config.get("gap_tolerance_seconds",0), rule_limit=config["rule_w"] if config.get("reset_on_rule",False) else None)
    indices = [i for i, f in enumerate(features) if f is not None]
    suspects = set()
    if indices:
        scores = bundle["model"].score_samples([features[i] for i in indices])
        suspects = {i for i, score in zip(indices, scores) if score < bundle["threshold"]}
    rule = [r["power"] > config["rule_w"] for r in rows]
    ai = []
    streak = 0
    for i in range(len(rows)):
        streak = streak+1 if i in suspects else 0
        ai.append(streak >= config["required_consecutive_samples"])
    return dict(rule=rule, ai=ai, hybrid=[r or a for r, a in zip(rule, ai)])


def evaluate(rows, flags):
    # Labels are only used here AFTER detection; this evaluator is for make_rows(event=True).
    results = {}
    for name, decisions in flags.items():
        events = []
        for kind, start, end in EVENTS:
            hits = [i for i in range(start, min(end, len(rows))) if decisions[i]]
            events.append(dict(type=kind, detected=bool(hits), delay_s=hits[0]-start if hits else None,
                               flagged_samples=len(hits), event_samples=end-start))
        false_flags = [flag and not any(start <= i < end for _, start, end in EVENTS)
                       for i, flag in enumerate(decisions)]
        episodes = sum(flag and (i == 0 or not false_flags[i-1]) for i, flag in enumerate(false_flags))
        new_false_alarms = sum(flag and (i == 0 or not decisions[i-1])
                               for i, flag in enumerate(false_flags))
        results[name] = dict(events=events, false_positive_samples=sum(false_flags),
                             outside_event_periods=episodes, false_alarm_episodes=new_false_alarms)
    return results


def run(output=OUTPUT, algorithm="elliptic"):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    bundle = fit_model(algorithm=algorithm)
    joblib.dump(bundle, output / "ac_simulation.joblib")
    (output / "metadata.json").write_text(json.dumps(bundle["metadata"], indent=2), encoding="utf-8")
    scenarios = []
    for seed in TEST_SEEDS:
        rows = make_rows(seed, 1800, events=True)
        report = evaluate(rows, detect(bundle, rows))
        scenarios.append(dict(seed=seed, rows=len(rows), sha256=digest(rows), detectors=report))
        print(f"Scenario {seed}: {len(rows)} synthetic measurements")
        for name in ("rule", "hybrid"):
            r = report[name]
            print(f"  {name}: {sum(e['detected'] for e in r['events'])}/4 events; false episodes={r['false_alarm_episodes']}")
            for event in r["events"]:
                print(f"    {event['type']}: delay={event['delay_s']} s, hits={event['flagged_samples']}/{event['event_samples']}")
    result = dict(scope=bundle["metadata"]["scope"], synthetic_only=True, threshold_source="normal calibration only",
                  metadata=bundle["metadata"], scenarios=scenarios)
    (output / "evaluation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Artifacts: {output.resolve()}")
    print("Synthetic experiment only. Training does not enable live AC analysis.")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--algorithm", choices=("elliptic","isolation_forest"), default="elliptic")
    args=parser.parse_args()
    run(args.output,args.algorithm)
