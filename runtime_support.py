from contextlib import contextmanager
from datetime import datetime,timezone
import json
from pathlib import Path
import os

RUNTIME=Path(__file__).resolve().parent/"runtime"

def snapshot(name,**fields):
    RUNTIME.mkdir(parents=True,exist_ok=True)
    path=RUNTIME/(name+".json");temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(updated_at=datetime.now(timezone.utc).isoformat(),**fields)),encoding="utf-8")
    temp.replace(path)

def read_snapshot(name,device_id):
    try:
        result=json.loads((RUNTIME/(name+".json")).read_text(encoding="utf-8"))
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(result["updated_at"])).total_seconds()
        if result.get("device_id")!=device_id or not 0<=age<=15:return {"status":"offline"}
        return result
    except (OSError,ValueError,KeyError,TypeError):return {"status":"offline"}

@contextmanager
def process_lock(name):
    RUNTIME.mkdir(parents=True,exist_ok=True)
    with (RUNTIME/(name+".lock")).open("a+b") as lock:
        lock.seek(0,os.SEEK_END)
        if lock.tell()==0:lock.write(b"0");lock.flush()
        lock.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield
        finally:
            lock.seek(0)
            if os.name=="nt":msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(lock.fileno(),fcntl.LOCK_UN)
