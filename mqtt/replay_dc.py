import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import paho.mqtt.client as mqtt
from config import BROKER, DEVICE_ID, PORT, TOPIC, make_client


DATA_FILE = (
    Path(__file__).resolve().parents[1]
    / "analysis"
    / "simulator_output"
    / "measurements.jsonl"
)


def main():
    with DATA_FILE.open(encoding="utf-8") as file:
        rows = [json.loads(line) for line in file if line.strip()]

    if not rows or any(row["device_id"] != DEVICE_ID for row in rows):
        raise SystemExit("Ölçüm dosyası boş veya DEVICE_ID dosyayla eşleşmiyor.")

    connected = threading.Event()
    client = make_client("dc-replay")

    def on_connect(client, userdata, flags, reason_code, properties):
        print(f"MQTT bağlantı sonucu: {reason_code}", flush=True)
        if not reason_code.is_failure:
            connected.set()

    client.on_connect = on_connect
    client.connect_async(BROKER, PORT, 60)
    client.loop_start()

    try:
        if not connected.wait(15):
            raise RuntimeError("Broker bağlantısı kurulamadı.")

        start_clock = time.monotonic()
        start_time = datetime.now(timezone.utc)

        for second, row in enumerate(rows):
            time.sleep(max(0, start_clock + second - time.monotonic()))

            payload = {
                **row,
                "measured_at": (
                    start_time + timedelta(seconds=second)
                ).isoformat(),
                "measurement_id": str(uuid4()),
            }

            result = client.publish(TOPIC, json.dumps(payload), qos=1, retain=False)
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"Yayın başarısız: {result.rc}")

            result.wait_for_publish(timeout=5)
            if not result.is_published():
                raise RuntimeError("Broker yayın onayı vermedi.")

            print(f"{second:03d}. saniye | {payload['power']} W", flush=True)

    except KeyboardInterrupt:
        print("\n5 V yayını durduruldu.")
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()