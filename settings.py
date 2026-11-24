import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"), encoding="utf-8-sig")
MODE = os.getenv("MONITOR_MODE", "ac")
DEVICE_ID = os.getenv("MONITOR_DEVICE_ID", "ac-demo-01")
SOURCE = os.getenv("MONITOR_SOURCE", "simulator")
if MODE not in ("ac", "dc") or SOURCE not in ("simulator", "device"):
    raise ValueError("MONITOR_MODE ac/dc ve MONITOR_SOURCE simulator/device olmalÄ±.")
if not DEVICE_ID.strip() or len(DEVICE_ID) > 128:
    raise ValueError("MONITOR_DEVICE_ID 1â€“128 karakter olmalÄ±.")
if MODE == "ac" and DEVICE_ID == "sim-dc-01":
    raise ValueError("sim-dc-01 eski DC deneyi iÃ§in ayrÄ±lmÄ±ÅŸtÄ±r; AC iÃ§in ayrÄ± kimlik kullan.")

if MODE == "dc" and (DEVICE_ID != "sim-dc-01" or SOURCE != "simulator"):
    raise ValueError("DC modu yalnızca sim-dc-01 / simulator araştırma profilini destekliyor.")

AC_SIMULATION_AI = os.getenv("AC_SIMULATION_AI", "false").lower() == "true"
