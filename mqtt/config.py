import os
from pathlib import Path
import uuid
import hashlib

from dotenv import load_dotenv
import paho.mqtt.client as mqtt

load_dotenv(Path(__file__).with_name("mqtt.env"), encoding="utf-8-sig")
BROKER = os.getenv("MQTT_BROKER", "test.mosquitto.org")
PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC = os.getenv("MQTT_TOPIC", "")
DEVICE_ID = os.getenv("DEVICE_ID", "ac-demo-01")
# İsteğe bağlı: ayarlanırsa abone yalnızca bu kaynaktan gelen ölçümleri kabul eder (gerçek cihaz için "device").
EXPECTED_SOURCE = os.getenv("EXPECTED_SOURCE", "").strip() or None
if EXPECTED_SOURCE not in (None, "simulator", "device"):
    raise ValueError("EXPECTED_SOURCE boş, simulator veya device olmalı.")
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000/api/veri-ekle")


def make_client(role):
    if not TOPIC or "CHANGE-ME" in TOPIC or any(c in TOPIC for c in "+#\x00"):
        raise ValueError("mqtt.env içinde benzersiz, +/# içermeyen MQTT_TOPIC ayarlayın.")
    session_id=hashlib.sha256((DEVICE_ID+"|"+TOPIC).encode()).hexdigest()[:16]
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"energy-sub-{session_id}" if role=="sub" else f"energy-{role}-{uuid.uuid4().hex[:12]}",
                         clean_session=role!="sub")
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    if os.getenv("MQTT_TLS", "false").lower() == "true":
        client.tls_set()  # Sistem CA sertifikaları; sertifika kontrolü açık.
    username = os.getenv("MQTT_USERNAME")
    if username:
        client.username_pw_set(username, os.getenv("MQTT_PASSWORD"))
    return client
