from datetime import datetime,timezone
from uuid import UUID,uuid5,NAMESPACE_URL
import httpx
from fastapi import HTTPException,Query
from pydantic import BaseModel,Field,AwareDatetime,ConfigDict
from typing import Literal
from postgrest.exceptions import APIError
from ac_contract import model_info
from runtime_support import read_snapshot

class AcEvent(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    event_id:UUID
    device_id:Literal["ac-demo-01"]
    source:Literal["simulator"]
    model_id:str=Field(pattern=r"^[0-9a-f]{64}$")
    alarm_type:Literal["rule","ai"]
    start_measurement_id:UUID
    started_at:AwareDatetime
    ended_at:AwareDatetime
    start_power:float=Field(ge=0)


def register_ac_routes(app,database,get_profile):
    def ready():
        profile=get_profile();info=model_info()
        if not (profile["mode"]=="ac" and profile["source"]=="simulator" and profile["device_id"]=="ac-demo-01" and profile["enabled"] and info):
            raise HTTPException(503,"AC analizi yalnızca açıkça etkinleştirilmiş ac-demo-01 simülasyonu içindir.")
        return info

    @app.get("/api/ac/olcumler")
    def measurements(after_id:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=100),latest:bool=False):
        ready()
        try:
            return database.table("energy_measurements").select("id,device_id,source,power,power_factor,measured_at,measurement_id").eq("device_id","ac-demo-01").eq("source","simulator").gt("id",after_id).order("id",desc=latest).limit(limit).execute().data
        except (APIError,httpx.RequestError) as error:raise HTTPException(502,"AC ölçümleri okunamadı.") from error

    @app.post("/api/ac/alarmlar")
    def save(event:AcEvent):
        info=ready()
        expected=uuid5(NAMESPACE_URL,f"ac-demo-01|{event.model_id}|{event.start_measurement_id}|{event.alarm_type}")
        if event.model_id!=info["model_id"] or event.event_id!=expected or event.ended_at<=event.started_at:
            raise HTTPException(422,"Model veya alarm kimliği/zamanı uyuşmuyor.")
        try:
            found=database.table("energy_measurements").select("device_id,source,measured_at,power").eq("measurement_id",str(event.start_measurement_id)).limit(1).execute().data
            if not found or found[0].get("device_id")!="ac-demo-01" or found[0].get("source")!="simulator":
                raise HTTPException(422,"Alarmın başlangıç ölçümü bulunamadı.")
            row=found[0]
            if not row.get("measured_at") or datetime.fromisoformat(row["measured_at"])!=event.started_at or row["power"]!=event.start_power:
                raise HTTPException(422,"Alarm başlangıcı ölçümle uyuşmuyor.")
            database.table("ac_simulation_events").upsert(event.model_dump(mode="json"),on_conflict="event_id",ignore_duplicates=True).execute()
        except (APIError,httpx.RequestError) as error:raise HTTPException(502,"AC alarmı kaydedilemedi; 002 geçişini kontrol edin.") from error
        return {"mesaj":"AC simülasyon alarmı kaydedildi."}

    @app.get("/api/ac/alarmlar")
    def alarms(limit:int=Query(10,ge=1,le=100)):
        info=ready()
        try:
            return database.table("ac_simulation_events").select("event_id,alarm_type,started_at,ended_at,start_power,model_id").eq("device_id","ac-demo-01").eq("source","simulator").eq("model_id",info["model_id"]).order("started_at",desc=True).order("event_id",desc=True).limit(limit).execute().data
        except (APIError,httpx.RequestError) as error:raise HTTPException(502,"AC alarmları okunamadı; 002 geçişini kontrol edin.") from error

    @app.get("/api/health")
    def health():
        profile=get_profile()
        try:
            database.table("energy_measurements").select("id").limit(1).execute()
            db="online"
        except (APIError,httpx.RequestError):db="unavailable"
        return {"api":"online","database":db,"subscriber":read_snapshot("subscriber",profile["device_id"]),"ac_detector":read_snapshot("ac_detector",profile["device_id"])}
