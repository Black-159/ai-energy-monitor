"""Bilinen 5 V sentetik AI olayını MQTT'ye yayınla; --dry-run ağ kullanmaz."""
import argparse
import json
import sys
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "analysis"))
from tune_alerts import make_scenario

DEVICE_ID = "sim-dc-01"
START, END = 495, 545  # 510-529 arası olay; başta ve sonda normal veri.


def make_rows():
    rows, _ = make_scenario(613, 0.224, (43, 250, 510))
    result = []
    for row in rows[START:END]:
        power = row["power"]
        result.append({"device_id": DEVICE_ID, "voltage": 5.0,
                       "current": round(power / 5, 4), "power": power,
                       "measured_at": row["measured_at"],
                       "measurement_id": str(uuid4()), "source": "simulator"})
    return result


def dry_run(rows):
    from compare_hybrid import stable_features, WINDOW
    from validate_hybrid import fit_existing_model
    from compare_detectors import POWER_LIMIT
    model, threshold = fit_existing_model()
    recent = deque(maxlen=WINDOW)
    streak = 0
    triggered = []
    for i, row in enumerate(rows):
        recent.append(row)
        feature = stable_features(recent)[-1]
        if row["power"] > POWER_LIMIT:
            streak = 0
            triggered.append((i, "kural"))
        else:
            suspicious = feature is not None and model.score_samples([feature])[0] < threshold
            streak = streak + 1 if suspicious else 0
            if streak == 5:
                triggered.append((i, "AI"))
    print(f"{len(rows)} ölçüm | olay saniye {510-START}–{529-START} | en yüksek güç {max(r['power'] for r in rows)} W")
    print("Tespit başlangıçları:", triggered)
    if any(kind == "kural" for _, kind in triggered) or not any(kind == "AI" and 15 <= i < 35 for i, kind in triggered):
        raise SystemExit("Beklenen AI olayı doğrulanmadı; yayınlamayın.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Ağ kullanmadan modeli ve senaryoyu test et")
    args = parser.parse_args()
    rows = make_rows()
    if args.dry_run:
        dry_run(rows)
        return

    import paho.mqtt.client as mqtt
    from config import BROKER, DEVICE_ID as configured_device, PORT, TOPIC, make_client
    if configured_device != DEVICE_ID:
        raise SystemExit("Önce bu terminalde $env:DEVICE_ID = 'sim-dc-01' ayarlayın.")

    connected = threading.Event()
    client = make_client("ai-dc")
    def on_connect(client, userdata, flags, reason_code, properties):
        print(f"MQTT bağlantısı: {reason_code}", flush=True)
        if not reason_code.is_failure:
            connected.set()
    client.on_connect = on_connect
    client.connect_async(BROKER, PORT, 60)
    client.loop_start()
    try:
        if not connected.wait(15):
            raise RuntimeError("Broker bağlantısı kurulamadı.")
        print("50 ölçüm: anomali 15–34. saniye; Ctrl+C ile durdur.", flush=True)
        start_clock = time.monotonic()
        start_time = datetime.now(timezone.utc)
        for second, row in enumerate(rows):
            time.sleep(max(0, start_clock + second - time.monotonic()))
            row["measured_at"] = (start_time + timedelta(seconds=second)).isoformat()
            result = client.publish(TOPIC, json.dumps(row), qos=1, retain=False)
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"Yayın başarısız: {result.rc}")
            result.wait_for_publish(timeout=5)
            if not result.is_published():
                raise RuntimeError("Broker yayın onayı vermedi.")
            print(f"{second:02d}. saniye | {row['power']} W", flush=True)
    except KeyboardInterrupt:
        print("Yayın durduruldu.")
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
