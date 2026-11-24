"""Sahte AC ölçümü: fiziksel ölçüm veya AC modeli değildir."""
import argparse
import json
import random
import threading
import time
from datetime import datetime, timezone
from uuid import uuid4
import paho.mqtt.client as mqtt
from config import BROKER, PORT, TOPIC, DEVICE_ID, make_client


def run(count=30, interval=1):
    if DEVICE_ID == "sim-dc-01":
        raise ValueError("AC yayını için sim-dc-01 kullanılamaz. DEVICE_ID=ac-demo-01 ayarla.")
    if count < 1 or interval <= 0:
        raise ValueError("count >= 1 ve interval > 0 olmalı")
    client = make_client("ac-pub")  # TLS ve hesap ayarları subscriber ile aynıdır.
    connected = threading.Event()
    def on_connect(client, userdata, flags, reason, properties):
        if not reason.is_failure:
            connected.set()
    def on_disconnect(client, userdata, flags, reason, properties):
        connected.clear()
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    rng = random.Random(42)
    energy = 0.0
    previous = time.monotonic()
    previous_power = 0.0
    try:
        client.connect_async(BROKER, PORT, 60)
        client.loop_start()
        for index in range(count):
            if not connected.wait(20):
                raise RuntimeError("20 saniyede broker bağlantısı kurulamadı.")
            now = time.monotonic()
            energy += previous_power * (now - previous) / 3600
            previous = now
            voltage = round(rng.uniform(225, 235), 2)
            pf = .8
            power = round(rng.uniform(45, 55), 2)
            previous_power = power
            row = dict(device_id=DEVICE_ID, voltage=voltage, current=round(power/(voltage*pf), 4),
                       power=power, power_factor=pf, energy_wh=round(energy, 6), frequency_hz=50,
                       measured_at=datetime.now(timezone.utc).isoformat(), measurement_id=str(uuid4()), source="simulator")
            result = client.publish(TOPIC, json.dumps(row), qos=1, retain=False)
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError("MQTT yayını başarısız.")
            result.wait_for_publish(timeout=10)
            if not result.is_published():
                raise RuntimeError("Broker onayı alınamadı; teslim durumu belirsiz.")
            print(f"{index+1}/{count}: {power} W, PF={pf}", flush=True)
            if index + 1 < count:
                time.sleep(interval)
    finally:
        client.disconnect()
        client.loop_stop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--interval", type=float, default=1)
    args = parser.parse_args()
    try:
        run(args.count, args.interval)
    except KeyboardInterrupt:
        print("Yayın durduruldu.")

if __name__ == "__main__":
    main()
