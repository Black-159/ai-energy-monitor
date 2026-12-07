import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"), encoding="utf-8-sig")

LEGACY_DC_DEVICE = "sim-dc-01"  # 5 V DC simülasyon araştırması için ayrılmış kimlik


def validate_profile(mode, device_id, source):
    """İzin verilen çalışma profilinin panel etiketini döndürür, değilse ValueError verir.

    ac   + simulator/device : 230 V AC izleme (sim-dc-01 kullanılamaz)
    dc   + simulator        : yalnızca sim-dc-01 (5 V DC simülasyon deneyi)
    dc   + device           : gerçek 12 V DC fan, ör. dc-fan-01 (sim-dc-01 kullanılamaz)
    """
    if mode not in ("ac", "dc") or source not in ("simulator", "device"):
        raise ValueError("MONITOR_MODE ac/dc ve MONITOR_SOURCE simulator/device olmalı.")
    if not device_id.strip() or len(device_id) > 128:
        raise ValueError("MONITOR_DEVICE_ID 1–128 karakter olmalı.")
    if mode == "ac":
        if device_id == LEGACY_DC_DEVICE:
            raise ValueError("sim-dc-01 eski DC deneyi için ayrılmıştır; AC için ayrı kimlik kullan.")
        return "230 V AC enerji izleme"
    if source == "simulator":
        if device_id != LEGACY_DC_DEVICE:
            raise ValueError("DC simülasyonu yalnızca sim-dc-01 araştırma profilini destekliyor.")
        return "5 V DC deneyi"
    if device_id == LEGACY_DC_DEVICE:
        raise ValueError("sim-dc-01 5 V simülasyonuna ayrılmıştır; gerçek DC cihaz için ayrı kimlik kullan (ör. dc-fan-01).")
    return "12 V DC fan"


MODE = os.getenv("MONITOR_MODE", "ac")
DEVICE_ID = os.getenv("MONITOR_DEVICE_ID", "ac-demo-01")
SOURCE = os.getenv("MONITOR_SOURCE", "simulator")
validate_profile(MODE, DEVICE_ID, SOURCE)

AC_SIMULATION_AI = os.getenv("AC_SIMULATION_AI", "false").lower() == "true"

DEVICE_STALE_SECONDS = int(os.getenv("DEVICE_STALE_SECONDS", "15"))
if DEVICE_STALE_SECONDS < 1:
    raise ValueError("DEVICE_STALE_SECONDS en az 1 olmalı.")
