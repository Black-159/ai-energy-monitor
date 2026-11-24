import os
import httpx
from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi.responses import FileResponse
from postgrest.exceptions import APIError
from fastapi import FastAPI, Query, HTTPException
from pydantic import BaseModel, AwareDatetime
from typing import Literal
from uuid import UUID
from supabase import create_client, Client
from measurement_schema import Measurement
from settings import DEVICE_ID, SOURCE, MODE


app = FastAPI(title="IoT Enerji Backend")

# Supabase'e bağlan
url: str = os.getenv("SUPABASE_URL")
key: str = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(url, key)

# Gelecek verinin formatı (Supabase tablomuzla uyumlu)

@app.post("/api/veri-ekle")
async def add_measurement(data: Measurement):
    payload = data.model_dump(mode="json", exclude_none=True)

    try:
        response = (
            supabase.table("energy_measurements")
            .insert(payload)
            .execute()
        )

    except APIError as error:
        if error.code == "23505":
            raise HTTPException(
                status_code=409,
                detail="Bu benzersiz kimlikle bir kayıt zaten mevcut."
            ) from error

        raise HTTPException(
            status_code=502,
            detail="Ölçüm veritabanına kaydedilemedi."
        ) from error

    except httpx.RequestError as error:
        raise HTTPException(
            status_code=502,
            detail="Veritabanına ulaşılamadı. Kayıt durumu doğrulanamadı."
        ) from error

    return {
        "mesaj": "Veri başarıyla kaydedildi",
        "kaydedilen": response.data
    }
@app.get("/api/veriler")
def list_measurements(
    limit: int = Query(default=20, ge=1, le=100),
    device_id: str | None = Query(
        default=None, min_length=1, max_length=128
    ),
    hours: int | None = Query(default=None, ge=1, le=168),
    source: Literal["simulator", "device"] | None = None
):
    try:
        query = (
            supabase.table("energy_measurements")
            .select("*")
        )

        if device_id is not None:
            query = query.eq("device_id", device_id)

        if source is not None:
            query = query.eq("source", source)

        if hours is not None:
            start_time = datetime.now(timezone.utc) - timedelta(hours=hours)
            query = query.gte("created_at", start_time.isoformat())

        response = (
            query
            .order("created_at", desc=True)
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )

    except (APIError, httpx.RequestError):
        raise HTTPException(
            status_code=502,
            detail="Ölçümler şu anda okunamıyor. Lütfen tekrar deneyin."
        )

    return response.data

@app.get("/", include_in_schema=False)
def dashboard():
    html_file = Path(__file__).resolve().parent / "dashboard" / "index.html"
    return FileResponse(html_file)

def require_dc_analysis():
    if MODE != "dc" or DEVICE_ID != "sim-dc-01" or SOURCE != "simulator":
        raise HTTPException(503, "Mevcut analiz yalnızca sim-dc-01 / simulator DC deneyi içindir. AC modeli henüz hazır değil.")


@app.get("/api/analiz/olcumler")
def list_analysis_measurements(
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
):
    require_dc_analysis()
    try:
        response = (
            supabase.table("energy_measurements")
            .select("id,device_id,power,measured_at,measurement_id,source")
            .eq("device_id", "sim-dc-01")
            .eq("source", "simulator")
            .gt("id", after_id)
            .order("id")
            .limit(limit)
            .execute()
        )
    except (APIError, httpx.RequestError) as error:
        raise HTTPException(
            status_code=502,
            detail="Analiz için ölçümler okunamadı.",
        ) from error

    return response.data



class AnomalyEvent(BaseModel):
    device_id: Literal["sim-dc-01"]
    alarm_type: Literal["rule", "ai"]
    start_measurement_id: UUID
    started_at: AwareDatetime
    ended_at: AwareDatetime
    start_power: float


@app.post("/api/analiz/alarmlar")
def save_anomaly_event(event: AnomalyEvent):
    require_dc_analysis()
    if event.ended_at <= event.started_at:
        raise HTTPException(422, "Bitiş zamanı başlangıçtan sonra olmalı.")

    if not 0 <= event.start_power < float("inf"):
        raise HTTPException(422, "Başlangıç gücü sonlu ve negatif olmayan bir sayı olmalı.")

    try:
        supabase.table("anomaly_events").upsert(
            event.model_dump(mode="json"),
            on_conflict="start_measurement_id",
            ignore_duplicates=True,
        ).execute()
    except (APIError, httpx.RequestError) as error:
        raise HTTPException(
            status_code=502,
            detail="Alarm kaydı doğrulanamadı.",
        ) from error

    return {"mesaj": "Alarm kaydı işlendi."}


@app.get("/api/analiz/alarmlar")
def list_anomaly_events(limit: int = Query(default=10, ge=1, le=100)):
    if MODE == "ac":
        return []
    require_dc_analysis()
    try:
        response = (
            supabase.table("anomaly_events")
            .select("id,alarm_type,started_at,ended_at,start_power")
            .eq("device_id", "sim-dc-01")
            .order("started_at", desc=True)
            .order("id", desc=True)
            .limit(limit)
            .execute()
        )
    except (APIError, httpx.RequestError) as error:
        raise HTTPException(502, "Alarmlar okunamadı.") from error

    return response.data
@app.get("/api/config")
def get_monitor_config():
    return {"device_id": DEVICE_ID, "source": SOURCE, "mode": MODE,
            "label": "230 V AC enerji izleme" if MODE == "ac" else "5 V DC deneyi",
            "ai_ready": MODE == "dc" and DEVICE_ID == "sim-dc-01" and SOURCE == "simulator"}
