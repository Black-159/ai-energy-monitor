import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
"""MQTT -> sÄ±nÄ±rlÄ± bellek kuyruÄŸu -> mevcut FastAPI HTTP endpoint'i."""
import queue
import threading

import requests
from config import BROKER, PORT, TOPIC, DEVICE_ID, API_URL, make_client


def parse_payload(raw):
    from measurement_schema import Measurement
    if len(raw) > 4096:
        raise ValueError("Mesaj 4096 bayttan bÃ¼yÃ¼k")
    data = Measurement.model_validate_json(raw)
    if data.device_id != DEVICE_ID:
        raise ValueError("Beklenmeyen cihaz")
    if data.measured_at is None or data.measurement_id is None or data.source is None:
        raise ValueError("MQTT mesajÄ±nda zaman, kimlik ve kaynak zorunlu")
    return data.model_dump(mode="json", exclude_none=True)


def main():
    pending = queue.Queue(maxsize=100)
    stopping = threading.Event()
    client = make_client("sub")

    def on_connect(client, userdata, flags, reason_code, properties):
        print(f"MQTT baÄŸlantÄ± sonucu: {reason_code}", flush=True)
        if not reason_code.is_failure:
            client.subscribe(TOPIC, qos=1)  # Yeniden baÄŸlanÄ±nca tekrar abone ol.

    def on_subscribe(client, userdata, mid, reason_codes, properties):
        if any(code.is_failure for code in reason_codes):
            print(f"Abonelik reddedildi: {reason_codes}", flush=True)
        else:
            print(f"DÄ°NLENÄ°YOR: {TOPIC}", flush=True)

    def on_message(client, userdata, message):
        try:
            if message.retain:
                raise ValueError("Eski retained mesaj kabul edilmedi")
            pending.put_nowait(parse_payload(message.payload))
        except (ValueError, UnicodeDecodeError, queue.Full) as exc:
            print(f"MESAJ ATLANDI: {exc}", flush=True)

    def worker():
        with requests.Session() as session:
            while not stopping.is_set() or not pending.empty():
                try:
                    data = pending.get(timeout=0.5)
                except queue.Empty:
                    continue
                try:
                    response = session.post(API_URL, json=data, timeout=(3, 10), allow_redirects=False)
                    if 200 <= response.status_code < 300:
                        print(f"POST OK {response.status_code}: {data}", flush=True)
                    else:
                        print(f"HTTP HATA {response.status_code}: {response.text[:500]}", flush=True)
                except requests.RequestException as exc:
                    print(f"POST HATA: {exc}; otomatik tekrar yok, kayÄ±t durumu belirsiz olabilir.", flush=True)
                finally:
                    pending.task_done()

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    thread = threading.Thread(target=worker)
    thread.start()
    client.connect_async(BROKER, PORT, 60)
    client.loop_start()
    print("Broker baÄŸlantÄ±sÄ± bekleniyor...", flush=True)
    try:
        while not stopping.wait(1):
            pass
    except KeyboardInterrupt:
        print("Subscriber durduruluyor; sÄ±radaki POST iÅŸlemleri bitiriliyor.", flush=True)
    finally:
        client.disconnect()
        client.loop_stop()
        stopping.set()
        thread.join()


if __name__ == "__main__":
    main()
