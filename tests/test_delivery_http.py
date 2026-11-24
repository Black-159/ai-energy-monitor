"""Actual localhost HTTP outage/recovery; isolated SQLite, no MQTT or Supabase."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
import requests
from mqtt.delivery import Outbox, deliver_once

class DeliveryHttpTests(unittest.TestCase):
    def test_outage_restart_order_and_lost_response(self):
        records={};arrival=[];drop_once={"id-4"}
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                key=body["measurement_id"];arrival.append(key)
                duplicate=key in records
                records.setdefault(key,body)
                if key in drop_once:
                    drop_once.remove(key)
                    self.close_connection=True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    self.connection.close()
                    return
                payload=json.dumps({"duplicate":True,"measurement_id":key} if duplicate else {"saved":key}).encode()
                self.send_response(409 if duplicate else 200)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(payload)))
                self.end_headers();self.wfile.write(payload)
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1",0));port=reserve.getsockname()[1]
        url=f"http://127.0.0.1:{port}/api/veri-ekle"
        with tempfile.TemporaryDirectory() as folder, requests.Session() as session:
            session.trust_env=False
            path=Path(folder)/"outbox.sqlite"
            queue=Outbox(path)
            for index in range(1,4):queue.put({"measurement_id":f"id-{index}","power":50+index})
            # Nothing is listening: genuine connection failure, not a mock.
            self.assertEqual(deliver_once(queue,session,url,now=100),"retry")
            self.assertEqual(queue.counts(),{"pending":3,"dead":0})
            queue=Outbox(path)  # Reopen persisted state as after a process restart.
            self.assertEqual(queue.counts()["pending"],3)
            server=HTTPServer(("127.0.0.1",port),Handler)
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            try:
                self.assertEqual(deliver_once(queue,session,url,now=100.5),"idle")
                for _ in range(3):self.assertEqual(deliver_once(queue,session,url,now=102),"sent")
                self.assertEqual(arrival,["id-1","id-2","id-3"])
                self.assertEqual(queue.counts()["pending"],0)
                queue.put({"measurement_id":"id-4","power":54})
                # Server saves the row and drops the response: storage outcome is ambiguous.
                self.assertEqual(deliver_once(queue,session,url,now=200),"retry")
                self.assertIn("id-4",records)
                self.assertEqual(queue.counts()["pending"],1)
                queue=Outbox(path)
                self.assertEqual(deliver_once(queue,session,url,now=202),"duplicate")
                self.assertEqual(queue.counts(),{"pending":0,"dead":0})
                self.assertEqual(len(records),4)
                self.assertEqual(arrival,["id-1","id-2","id-3","id-4","id-4"])
            finally:
                server.shutdown();server.server_close();worker.join(timeout=5)
