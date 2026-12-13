import csv
import io
import math
import os
import tempfile
import httpx
from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from postgrest.exceptions import APIError
from fastapi import FastAPI, Query, HTTPException
from pydantic import BaseModel, AwareDatetime
from typing import Annotated, Literal
from uuid import UUID
from supabase import create_client, Client
from measurement_schema import Measurement
from settings import DEVICE_ID, SOURCE, MODE, AC_SIMULATION_AI, LEGACY_DC_DEVICE, DEVICE_STALE_SECONDS, validate_profile
from analysis.dc_fan_detector import LIVE_WINDOW, detect, read_completed_alarms, read_samples, verified_band
from analysis.fan_demo import chart_band, render_demo
from analysis.dc_fan_detector import FAN_ID
from ac_api import register_ac_routes
from ac_contract import model_info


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
            if data.measurement_id is not None:
                try:
                    existing = supabase.table("energy_measurements").select("*").eq("measurement_id",str(data.measurement_id)).limit(1).execute().data
                    if existing:
                        stored = Measurement(**{k:v for k,v in existing[0].items() if k in Measurement.model_fields})
                        if stored == data:
                            return JSONResponse(status_code=409,content={"detail":"Ölçüm zaten kaydedildi.","duplicate":True,"measurement_id":str(data.measurement_id)})
                except (APIError,httpx.RequestError,ValueError) as lookup_error:
                    raise HTTPException(502,"Tekrar kaydı doğrulanamadı.") from lookup_error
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


def csv_measurements(hours, end):
    page_size = 500 if hours else 20
    cursor = None
    while True:
        query = (supabase.table("energy_measurements")
                 .select("id,created_at,measured_at,voltage,current,power")
                 .eq("device_id", DEVICE_ID).eq("source", SOURCE)
                 .lte("created_at", end.isoformat()))
        if hours:
            query = query.gte("created_at", (end - timedelta(hours=hours)).isoformat())
        if cursor:
            created_at, row_id = cursor
            query = query.or_(f"created_at.lt.{created_at},and(created_at.eq.{created_at},id.lt.{row_id})")
        rows = query.order("created_at", desc=True).order("id", desc=True).limit(page_size).execute().data
        yield from rows
        if not hours or len(rows) < page_size:
            return
        cursor = rows[-1]["created_at"], rows[-1]["id"]


@app.get("/api/veriler/csv")
def export_measurements(hours: Annotated[int | None, Query(ge=1, le=168)] = None):
    now = datetime.now(timezone.utc)
    turkey = timezone(timedelta(hours=3))
    output = tempfile.SpooledTemporaryFile(max_size=1024 * 1024)
    stream = io.TextIOWrapper(output, encoding="utf-8-sig", newline="")
    try:
        writer = csv.writer(stream)
        writer.writerow(("measured_at", "voltage", "current_mA", "power_W"))
        for row in csv_measurements(hours, now):
            measured_at = row.get("measured_at")
            stamp = datetime.fromisoformat(measured_at).astimezone(turkey).isoformat() if measured_at else ""
            writer.writerow((stamp, row["voltage"], format(row["current"] * 1000, ".12g"), row["power"]))
        stream.flush()
        stream.detach()
        output.seek(0)
    except (APIError, httpx.RequestError, KeyError, ValueError, TypeError, OSError) as error:
        output.close()
        raise HTTPException(502, "Ölçümler CSV olarak hazırlanamadı.") from error

    def download():
        with output:
            yield from iter(lambda: output.read(65536), b"")

    filename = f"olcumler-{now.astimezone(turkey):%Y%m%d-%H%M%S}.csv"
    return StreamingResponse(download(), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def history_rpc(function: str, device_id: str, source: str, hours: int, **options):
    end = datetime.now(timezone.utc)
    params = {
        "p_device_id": device_id,
        "p_source": source,
        "p_start": (end - timedelta(hours=hours)).isoformat(),
        "p_end": end.isoformat(),
        **options,
    }
    try:
        return supabase.rpc(function, params).execute().data
    except APIError as error:
        if error.code in ("PGRST202", "42883"):
            raise HTTPException(503, "Ölçüm özeti için 003 geçişini çalıştırın.") from error
        raise HTTPException(503, "Ölçüm özeti şu anda okunamıyor.") from error
    except httpx.RequestError as error:
        raise HTTPException(503, "Ölçüm özeti şu anda okunamıyor.") from error


@app.get("/api/veriler/ozet")
def list_measurement_summary(
    device_id: str = Query(min_length=1, max_length=128),
    source: Literal["simulator", "device"] = Query(),
    hours: int = Query(ge=1, le=168),
    bucket: int | None = None,
):
    if bucket is None:
        bucket = 60 if hours <= 1 else 300 if hours <= 24 else 900
    elif bucket not in (60, 300, 900):
        raise HTTPException(422, "bucket değeri 60, 300 veya 900 saniye olmalı.")

    return history_rpc("measurement_bucket_summary", device_id, source, hours, p_bucket_seconds=bucket)


@app.get("/api/ozet")
def measurement_energy_summary(
    device_id: str = Query(min_length=1, max_length=128),
    source: Literal["simulator", "device"] = Query(),
    hours: int = Query(ge=1, le=168),
):
    summary = history_rpc("measurement_energy_summary", device_id, source, hours)
    cost = None
    tariff = os.getenv("ELECTRICITY_PRICE_TL_KWH")
    if tariff is not None:
        try:
            price = float(tariff)
        except ValueError:
            price = math.nan
        estimate = (summary["energy_wh"] / 1000) * price
        if price >= 0 and math.isfinite(estimate):
            cost = estimate
    return {**summary, "cost_tl": cost}


DASHBOARD = Path(__file__).resolve().parent / "dashboard"


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(DASHBOARD / "index.html")


@app.get("/fan-chart.js", include_in_schema=False)
def fan_chart():
    return FileResponse(DASHBOARD / "fan-chart.js", media_type="application/javascript")


@app.get("/fan-deneyi", include_in_schema=False)
def fan_demo():
    return HTMLResponse(render_demo())


@app.get("/api/dc-fan/bant")
def fan_band():
    band = verified_band(MODE, DEVICE_ID, SOURCE)
    if band is None:
        raise HTTPException(404, "Etkin fan kuralı yok.")
    return chart_band(band)


@app.get("/api/dc-fan/ai")
def fan_shadow_score(until: AwareDatetime):
    if (MODE, DEVICE_ID, SOURCE) != ("dc", FAN_ID, "device"):
        raise HTTPException(404, "DC fan profili etkin değil.")
    age = (datetime.now(timezone.utc) - until).total_seconds()
    if not -2 <= age <= DEVICE_STALE_SECONDS:
        return {"state": "stale"}
    try:
        from analysis.fan_shadow import live_result
        return live_result(supabase, until)
    except ImportError:
        return {"state": "unavailable"}
    except (APIError, httpx.RequestError, ValueError, TypeError, KeyError) as error:
        raise HTTPException(503, "Fan skoru hesaplanamadı.") from error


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
def list_anomaly_events(
    limit: int = Query(default=10, ge=1, le=100),
    hours: Annotated[int | None, Query(ge=1, le=168)] = None,
):
    if MODE == "ac":
        return []
    band = verified_band(MODE, DEVICE_ID, SOURCE)
    if band is not None:
        now = datetime.now(timezone.utc)
        stale_after = timedelta(seconds=DEVICE_STALE_SECONDS)
        try:
            if hours is not None:
                completed = read_completed_alarms(
                    supabase, now - timedelta(hours=hours), now, band, limit=limit, stale_after=stale_after,
                )
                return [alarm.as_dict() for alarm in completed]
            samples = read_samples(supabase, now - LIVE_WINDOW, now)
        except (APIError, httpx.RequestError, ValueError, TypeError, KeyError) as error:
            raise HTTPException(502, "DC fan ölçümleri okunamadı.") from error
        alarms = detect(
            samples, band, observed_until=now, stale_after=stale_after,
        )
        return [alarm.as_dict() for alarm in reversed(alarms[-limit:])]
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
    info=model_info()
    ac_ready=bool(MODE=="ac" and SOURCE=="simulator" and DEVICE_ID=="ac-demo-01" and AC_SIMULATION_AI and info)
    dc_simulation=MODE=="dc" and DEVICE_ID==LEGACY_DC_DEVICE and SOURCE=="simulator"
    notice=None
    if MODE=="dc":
        # Gerçek DC cihazda AI alarmı, model o cihazın verisiyle eğitilip doğrulanana kadar kapalı.
        notice=("5 V DC simülasyon deneyi. Model yalnızca bu deney için değerlendirilmiştir." if dc_simulation
                else "Gerçek 12 V DC fan ölçümleri. AI alarmı kapalı. Akım kuralı etkin değil.")
    rule_ready = verified_band(MODE, DEVICE_ID, SOURCE) is not None
    if rule_ready:
        notice = "Akım alarmı açık. Telegram bildirimleri akım kuralına ve ölçüm kesintilerine bağlı."
    return {**({"dc_fan_rule_ready": True} if rule_ready else {}),
            "device_id":DEVICE_ID,"source":SOURCE,"mode":MODE,
            "label":validate_profile(MODE,DEVICE_ID,SOURCE),"notice":notice,
            "ai_ready":ac_ready or dc_simulation,
            "ac_simulation_ai":ac_ready,"ac_model_id":info["model_id"] if ac_ready else None,
            "alarm_endpoint":"/api/ac/alarmlar" if MODE=="ac" else "/api/analiz/alarmlar",
            "stale_after_seconds": DEVICE_STALE_SECONDS}

register_ac_routes(app,supabase,lambda:dict(mode=MODE,device_id=DEVICE_ID,source=SOURCE,enabled=AC_SIMULATION_AI))
