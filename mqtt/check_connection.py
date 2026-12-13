"""Check the configured MQTT subscription without publishing or storing messages."""
import argparse
import socket
import ssl
import time
import uuid
from threading import Event

import paho.mqtt.client as mqtt

from subscriber import BROKER, PORT, TOPIC, make_client, parse_payload


def check(timeout=15, *, client=None, port=PORT):
    # A separate clean session cannot take the running subscriber's client ID.
    if client is None:
        client = make_client("check")
    done = Event()
    stage = "TCP"
    valid = invalid = retained = 0

    def connected(c, userdata, flags, reason, properties):
        nonlocal stage
        print(f"MQTT CONNACK: {reason}", flush=True)
        if reason.is_failure:
            done.set()
            return
        stage = "SUBACK"
        result, _ = c.subscribe(TOPIC, qos=1)
        if result:
            print(f"Abonelik istegi gonderilemedi: {int(result)}")
            done.set()

    def subscribed(c, userdata, mid, reasons, properties):
        nonlocal stage
        print("MQTT SUBACK:", ", ".join(map(str, reasons)), flush=True)
        if not reasons or any(reason.is_failure for reason in reasons):
            done.set()
            return
        stage = "olcum"

    def received(c, userdata, message):
        nonlocal valid, invalid, retained
        if message.retain:
            retained += 1
            return
        try:
            parse_payload(message.payload)
        except (ValueError, UnicodeDecodeError):
            invalid += 1
            return
        valid += 1
        if valid >= 2:
            done.set()

    def disconnected(c, userdata, flags, reason, properties):
        if not done.is_set():
            print(f"Baglanti kesildi. Beklenen: {stage}. Neden: {reason}", flush=True)
            done.set()

    client.on_connect = connected
    client.on_subscribe = subscribed
    client.on_message = received
    client.on_disconnect = disconnected
    try:
        client.connect(BROKER, port, 30)
    except socket.gaierror:
        print("DNS: sunucu adi cozumlenemedi.")
        return 1
    except ssl.SSLError as error:
        print(f"TLS baglantisi kurulamadi: {error.reason}")
        return 1
    except OSError as error:
        print(f"TCP: {type(error).__name__} ({error.errno})")
        return 1
    stage = "CONNACK"
    print("TCP: baglandi. MQTT yaniti bekleniyor...", flush=True)
    deadline = time.monotonic() + timeout
    try:
        while not done.is_set() and time.monotonic() < deadline:
            result = client.loop(timeout=0.5)
            if result:
                print(f"MQTT hata kodu: {int(result)} ({mqtt.error_string(result)})")
                break
        else:
            if not done.is_set():
                print(f"Zaman asimi. Beklenen: {stage}")
    finally:
        done.set()
        client.disconnect()
    print(f"Gecerli olcum: {valid}, reddedilen: {invalid}, eski (retained): {retained}")
    return 0 if valid >= 2 else 1


def compare():
    if BROKER != "test.mosquitto.org" or PORT != 1883:
        print("Bu karsilastirma sadece test.mosquitto.org:1883 icindir.")
        return 1
    # Bypass the app's client factory, without reusing any session or credentials.
    for port in (1883, 8886):
        print(f"\n{port} - {'TLS' if port == 8886 else 'MQTT'}", flush=True)
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                             client_id="fan" + uuid.uuid4().hex[:12],
                             clean_session=True)
        if port == 8886:
            client.tls_set()
        if check(client=client, port=port) == 0:
            print(f"{port}: Olcum akisi var.")
            return 0
    return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare", action="store_true",
                        help="Test brokerinda once normal, gerekirse TLS ile dinle.")
    args = parser.parse_args()
    raise SystemExit(compare() if args.compare else check())
