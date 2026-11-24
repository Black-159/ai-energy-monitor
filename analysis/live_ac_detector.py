"""Experimental live detector for ac-demo-01 simulator ONLY."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import argparse
from contextlib import closing
from datetime import datetime
import json
import math
import sqlite3
import time
from uuid import UUID, uuid5, NAMESPACE_URL
import joblib
import requests
from analysis.ac_simulation import detect
from ac_contract import MODEL_FILE, model_info
from runtime_support import RUNTIME, snapshot, process_lock

API="http://127.0.0.1:8000"

class Checkpoint:
    def __init__(self,path,identity):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.identity=identity
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("create table if not exists checkpoint (identity text primary key,state text not null)");db.commit()
    def load(self):
        with closing(sqlite3.connect(self.path)) as db:
            row=db.execute("select state from checkpoint where identity=?",(self.identity,)).fetchone()
        return json.loads(row[0]) if row else None
    def save(self,state):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("insert into checkpoint(identity,state) values(?,?) on conflict(identity) do update set state=excluded.state",(self.identity,json.dumps(state)));db.commit()

class Engine:
    def __init__(self,bundle,model_id,state=None):
        self.bundle=bundle;self.model_id=model_id
        self.state=state if state is not None else dict(after_id=0,recent=[],active=None,pending=[],interrupted=0,invalid_rows=0)
    def process(self,row):
        if row.get("source")!="simulator" or row.get("device_id")!="ac-demo-01":
            raise ValueError("Only ac-demo-01 simulator input is supported")
        if not isinstance(row.get("id"),int) or row["id"]<=self.state["after_id"]:
            raise ValueError("Analysis cursor must increase")
        try:
            UUID(row["measurement_id"])
            at=datetime.fromisoformat(row["measured_at"])
            if at.utcoffset() is None:raise ValueError("Timezone required")
            for field in ("power","power_factor"):
                if not isinstance(row.get(field),(float,int)) or isinstance(row[field],bool) or not math.isfinite(row[field]):raise ValueError("Finite power/PF required")
            if row["power"]<0 or not 0<=row["power_factor"]<=1:raise ValueError("Invalid power/PF")
        except (ValueError,TypeError,KeyError,AttributeError):
            self.skip_invalid(row)
            return
        recent=self.state["recent"]
        if recent:
            gap=(at-datetime.fromisoformat(recent[-1]["measured_at"])).total_seconds()
            if gap<=0:
                self.skip_invalid(row)
                return
            if not .5<=gap<=1.5:
                if self.state["active"]:self.state["interrupted"]+=1
                self.state["active"]=None;recent.clear()
        recent.append(row)
        # Keep enough causal history to reproduce the streak decision, not just the feature window.
        size=self.bundle["metadata"]["window_samples"]+self.bundle["metadata"]["required_consecutive_samples"]
        del recent[:-size]
        flags=detect(self.bundle,recent)
        kind="rule" if flags["rule"][-1] else "ai" if flags["ai"][-1] else None
        active=self.state["active"]
        if active is not None and kind!=active["alarm_type"]:
            event=dict(active,ended_at=row["measured_at"])
            self.state["pending"].append(event)
            self.state["active"]=None
        if kind is not None and self.state["active"] is None:
            event_id=str(uuid5(NAMESPACE_URL,f"ac-demo-01|{self.model_id}|{row['measurement_id']}|{kind}"))
            self.state["active"]=dict(event_id=event_id,device_id="ac-demo-01",source="simulator",model_id=self.model_id,
                                      alarm_type=kind,start_measurement_id=row["measurement_id"],started_at=row["measured_at"],start_power=row["power"])
        self.state["after_id"]=row["id"]

    def skip_invalid(self,row):
        if self.state["active"]:self.state["interrupted"]+=1
        self.state["active"]=None;self.state["recent"].clear()
        self.state["invalid_rows"]=self.state.get("invalid_rows",0)+1
        self.state["after_id"]=row["id"]


def run(replay_history=False):
    with requests.Session() as session:
        config=session.get(API+"/api/config",timeout=10);config.raise_for_status();profile=config.json()
        if profile.get("mode")!="ac" or profile.get("source")!="simulator" or profile.get("device_id")!="ac-demo-01" or not profile.get("ac_simulation_ai"):
            raise SystemExit("API is not explicitly enabled for ac-demo-01 simulation analysis.")
        info=model_info()
        if not info or info["model_id"]!=profile.get("ac_model_id"):raise SystemExit("Matching local AC model required")
        # Load only the trusted artifact generated locally by ac_simulation.py.
        bundle=joblib.load(MODEL_FILE)
        identity="ac-demo-01-"+info["model_id"]
        with process_lock("ac-detector"):
            checkpoint=Checkpoint(RUNTIME/"ac-detector.sqlite",identity)
            saved=checkpoint.load();engine=Engine(bundle,info["model_id"],saved)
            if saved is None and not replay_history:
                latest=session.get(API+"/api/ac/olcumler",params={"latest":True,"limit":1},timeout=15);latest.raise_for_status()
                rows=latest.json();engine.state["after_id"]=rows[0]["id"] if rows else 0
                checkpoint.save(engine.state)
            print("AC simulation analysis started; Ctrl+C stops it.",flush=True)
            try:
                while True:
                    error=None
                    try:
                        # Flush durable completed events before advancing the input cursor.
                        while engine.state["pending"]:
                            response=session.post(API+"/api/ac/alarmlar",json=engine.state["pending"][0],timeout=(3,10));response.raise_for_status()
                            del engine.state["pending"][0];checkpoint.save(engine.state)
                        response=session.get(API+"/api/ac/olcumler",params={"after_id":engine.state["after_id"],"limit":100},timeout=(3,10));response.raise_for_status()
                        for row in response.json():
                            engine.process(row);checkpoint.save(engine.state)
                    except requests.RequestException:
                        error="api_unavailable"
                    snapshot("ac_detector",device_id="ac-demo-01",status=error or "running",model_id=info["model_id"],
                             after_id=engine.state["after_id"],pending_events=len(engine.state["pending"]),active=engine.state["active"],interrupted=engine.state["interrupted"],invalid_rows=engine.state.get("invalid_rows",0))
                    time.sleep(1)
            except KeyboardInterrupt:pass
            finally:
                snapshot("ac_detector",device_id="ac-demo-01",status="stopped",after_id=engine.state["after_id"])

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--replay-history",action="store_true")
    run(parser.parse_args().replay_history)
