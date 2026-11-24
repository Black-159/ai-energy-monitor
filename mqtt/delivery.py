"""Durable local HTTP outbox. Never loads secrets or connects to MQTT."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
import time
import requests

class Outbox:
    def __init__(self,path,capacity=10000):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.capacity=capacity
        with self.db() as db:
            db.execute("create table if not exists queue (id text primary key,payload text not null,status text not null default 'pending',attempts integer not null default 0,due real not null default 0,error text)")
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=10)
        try:
            with db:yield db
        finally:db.close()
    def put(self,payload):
        key=payload["measurement_id"];text=json.dumps(payload,sort_keys=True,separators=(",",":"))
        with self.db() as db:
            db.execute("begin immediate")
            old=db.execute("select payload from queue where id=?",(key,)).fetchone()
            if old:
                if old[0]!=text:raise ValueError("UUID reused with a different payload")
                return
            if db.execute("select count(*) from queue").fetchone()[0]>=self.capacity:
                raise OverflowError("Local outbox full; message was not acknowledged")
            db.execute("insert into queue(id,payload) values(?,?)",(key,text))
    def counts(self):
        with self.db() as db:
            found=dict(db.execute("select status,count(*) from queue group by status"))
        return {k:found.get(k,0) for k in ("pending","dead")}
    def next(self,now):
        with self.db() as db:
            row=db.execute("select id,payload,attempts,due from queue where status='pending' order by rowid limit 1").fetchone()
        return (row[0],json.loads(row[1]),row[2]) if row and row[3]<=now else None
    def done(self,key):
        with self.db() as db:db.execute("delete from queue where id=?",(key,))
    def failed(self,key,attempts,now,error,permanent=False):
        with self.db() as db:
            db.execute("update queue set status=?,attempts=?,due=?,error=? where id=?",("dead" if permanent else "pending",attempts+1,now+min(60,2**min(attempts,6)),error[:160],key))
    def requeue_dead(self):
        with self.db() as db:db.execute("update queue set status='pending',due=0 where status='dead'")


def deliver_once(outbox,session,url,now=None):
    now=time.time() if now is None else now
    item=outbox.next(now)
    if item is None:return "idle"
    key,payload,attempts=item
    try:
        response=session.post(url,json=payload,timeout=(3,10),allow_redirects=False)
    except requests.RequestException:
        outbox.failed(key,attempts,now,"network error")
        return "retry"
    code=response.status_code
    duplicate=False
    if code==409:
        try:
            body=response.json();duplicate=body.get("duplicate") is True and body.get("measurement_id")==key
        except (ValueError,AttributeError):pass
    if 200<=code<300 or duplicate:
        outbox.done(key)
        return "duplicate" if duplicate else "sent"
    retry=code in (408,425,429) or code>=500
    outbox.failed(key,attempts,now,f"HTTP {code}",permanent=not retry)
    return "retry" if retry else "quarantined"

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Inspect local measurement outboxes; no payloads/secrets printed")
    parser.add_argument("--requeue-dead",action="store_true",help="Retry quarantined rows after fixing the cause")
    args=parser.parse_args()
    runtime=Path(__file__).resolve().parents[1]/"runtime"
    for path in runtime.glob("measurements-*.sqlite"):
        queue=Outbox(path)
        if args.requeue_dead:queue.requeue_dead()
        print(path.name,queue.counts())
