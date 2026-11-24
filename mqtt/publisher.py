"""Sahte Ã¶lÃ§Ã¼mleri MQTT'ye gÃ¶nderir; Supabase anahtarÄ± kullanmaz."""
import argparse
import json
import random
from datetime import datetime, timezone
from uuid import uuid4
import threading
import time

import paho.mqtt.client as mqtt
from config import BROKER, PORT, TOPIC, DEVICE_ID, make_client


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=0, help="0: sÃ¼rekli yayÄ±n")
    parser.add_argument("--interval", type=float, default=5)
    args = parser.parse_args()
    if args.count < 0 or args.interval <= 0:
        parser.error("count >= 0 ve interval > 0 olmalÄ±")
    if DEVICE_ID == "sim-dc-01":
        raise ValueError("Bu yayıncı 230 V örneği üretir; DC için replay_dc.py veya replay_ai_dc.py kullan.")
    connected = threading.Event()
    client = make_client("pub")

    def on_connect(client, userdata, flags, reason_code, properties):
        print(f"MQTT baÄŸlantÄ± sonucu: {reason_code}", flush=True)
        if not reason_code.is_failure:
            connected.set()

    def on_disconnect(client, userdata, flags, reason_code, properties):
        connected.clear()
        print(f"MQTT baÄŸlantÄ±sÄ± kapandÄ±: {reason_code}", flush=True)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.connect_async(BROKER, PORT, 60)
    client.loop_start()
    try:
        if not connected.wait(20):
            raise RuntimeError("20 saniyede broker baÄŸlantÄ±sÄ± kurulamadÄ±.")
        sent = 0
        while args.count == 0 or sent < args.count:
            if not connected.wait(20):
                raise RuntimeError("Broker baÄŸlantÄ±sÄ± geri gelmedi.")
            voltage = round(random.uniform(220, 240), 2)
            current = round(random.uniform(0.1, 5), 2)
            payload = {
                "device_id": DEVICE_ID,
                "voltage": voltage,
                "current": current,
                "power": round(voltage * current, 2),
                "measured_at": datetime.now(timezone.utc).isoformat(),
                "measurement_id": str(uuid4()),
                "source": "simulator"
            }
            result = client.publish(TOPIC, json.dumps(payload), qos=1, retain=False)
            if result.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"YayÄ±n baÅŸarÄ±sÄ±z: {result.rc}")
            result.wait_for_publish(timeout=10)
            if not result.is_published():
                raise RuntimeError("Broker onayÄ± gelmedi; teslim durumu belirsiz.")
            sent += 1
            print(f"YAYIN {sent}: {json.dumps(payload)}", flush=True)
            if args.count == 0 or sent < args.count:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        print("Publisher durduruldu.")
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
