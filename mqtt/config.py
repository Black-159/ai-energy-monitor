import os
from pathlib import Path
import uuid

from dotenv import load_dotenv
import paho.mqtt.client as mqtt

load_dotenv(Path(__file__).with_name("mqtt.env"), encoding="utf-8-sig")
BROKER = os.getenv("MQTT_BROKER", "test.mosquitto.org")
PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC = os.getenv("MQTT_TOPIC", "")
DEVICE_ID = os.getenv("DEVICE_ID", "ac-demo-01")
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000/api/veri-ekle")


def make_client(role):
    if not TOPIC or "CHANGE-ME" in TOPIC or any(c in TOPIC for c in "+#\x00"):
        raise ValueError("mqtt.env içinde benzersiz, +/# içermeyen MQTT_TOPIC ayarlayın.")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=f"energy-{role}-{uuid.uuid4().hex[:12]}")
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    if os.getenv("MQTT_TLS", "false").lower() == "true":
        client.tls_set()  # Sistem CA sertifikaları; sertifika kontrolü açık.
    username = os.getenv("MQTT_USERNAME")
    if username:
        client.username_pw_set(username, os.getenv("MQTT_PASSWORD"))
    return client
