"""MQTT -> disk outbox -> FastAPI. QoS1 is acknowledged after local commit."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import hashlib
import sqlite3
import threading
import requests
from config import BROKER, PORT, TOPIC, DEVICE_ID, EXPECTED_SOURCE, API_URL, make_client
from delivery import Outbox, deliver_once
from runtime_support import RUNTIME, snapshot, process_lock

def parse_payload(raw):
    from measurement_schema import Measurement
    if len(raw) > 4096:
        raise ValueError("Mesaj 4096 bayttan büyük")
    data = Measurement.model_validate_json(raw)
    if data.device_id != DEVICE_ID:
        raise ValueError("Beklenmeyen cihaz")
    if data.measured_at is None or data.measurement_id is None or data.source is None:
        raise ValueError("MQTT mesajında zaman, kimlik ve kaynak zorunlu")
    if EXPECTED_SOURCE is not None and data.source != EXPECTED_SOURCE:
        raise ValueError("Beklenmeyen kaynak: " + data.source)
    return data.model_dump(mode="json", exclude_none=True)


def main():
    identity=hashlib.sha256((DEVICE_ID+"|"+TOPIC).encode()).hexdigest()[:16]
    outbox=Outbox(RUNTIME/("measurements-"+identity+".sqlite"))
    stopping=threading.Event()
    state=dict(device_id=DEVICE_ID,status="connecting",broker_connected=False,subscribed=False,last_delivery="idle",terminal_error=None)
    client=make_client("sub")
    client.manual_ack_set(True)
    def on_connect(client,userdata,flags,reason,properties):
        state["status"]="connected" if not reason.is_failure else "broker_rejected"
        state["broker_connected"]=not reason.is_failure
        state["subscribed"]=False
        if not reason.is_failure:client.subscribe(TOPIC,qos=1)
    def on_subscribe(client,userdata,mid,reasons,properties):
        state["subscribed"]=not any(r.is_failure for r in reasons)
        state["status"]="running" if state["subscribed"] else "subscription_rejected"
        print("DINLENIYOR: "+TOPIC if state["subscribed"] else "Abonelik reddedildi",flush=True)
    def on_disconnect(client,userdata,flags,reason,properties):
        state["broker_connected"]=False;state["subscribed"]=False
        state["status"]="disconnected"
    def on_message(client,userdata,message):
        try:
            if message.retain:raise ValueError("Retained message rejected")
            payload=parse_payload(message.payload)
            outbox.put(payload)
        except (ValueError,UnicodeDecodeError) as error:
            # Invalid messages are intentionally discarded; retrying them cannot repair them.
            print("MESAJ REDDEDILDI: "+str(error),flush=True)
            client.ack(message.mid,message.qos)
            return
        except (sqlite3.Error,OSError,OverflowError):
            state["status"]="storage_error";state["terminal_error"]="storage_error"
            print("DISK KUYRUGU HATASI: mesaj onaylanmadi; subscriber yeniden baslatilmali.",flush=True)
            stopping.set()  # Leave QoS1 unacknowledged for persistent-session redelivery.
            return
        client.ack(message.mid,message.qos)
    def worker():
        try:
            with requests.Session() as session:
                while not stopping.is_set():
                    result=deliver_once(outbox,session,API_URL)
                    if result!="idle":
                        state["last_delivery"]=result
                        print("HTTP KUYRUK: "+result,flush=True)
                    stopping.wait(.2 if result!="idle" else .5)
        except Exception:
            state["status"]="worker_error";state["terminal_error"]="worker_error";stopping.set()

    def publish_status():
        queue = outbox.counts()
        try:
            snapshot("subscriber", **state, queue=queue, worker_alive=thread.is_alive())
        except PermissionError:
            # Windows can deny replacement while another process reads the status file.
            print("DURUM DOSYASI YAZILAMADI: olcum aktarimi etkilenmedi.", file=sys.stderr, flush=True)

    client.on_connect=on_connect;client.on_subscribe=on_subscribe
    client.on_disconnect=on_disconnect;client.on_message=on_message
    with process_lock("subscriber-"+identity):
        thread=threading.Thread(target=worker);thread.start()
        try:
            client.connect_async(BROKER,PORT,60);client.loop_start()
            print("Broker baglantisi bekleniyor...",flush=True)
            while not stopping.wait(2):
                publish_status()
        except KeyboardInterrupt:pass
        finally:
            stopping.set();client.disconnect();client.loop_stop();thread.join(timeout=15)
            state["status"]="stopped"
            publish_status()
            print("Subscriber durdu. Bekleyen olcumler diskte saklandi.",flush=True)

if __name__=="__main__":main()
