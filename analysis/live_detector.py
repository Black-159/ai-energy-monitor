import os
import time
from collections import deque
from datetime import datetime
import json
from pathlib import Path
import requests
from compare_detectors import POWER_LIMIT
from compare_hybrid import WINDOW, stable_features
from validate_hybrid import fit_existing_model


API_URL = "http://127.0.0.1:8000/api/analiz/olcumler"
AI_WAIT = 5
def save_alarm(session, alarm, first_row, ended_at):
    payload = {
        "device_id": first_row["device_id"],
        "alarm_type": "rule" if alarm == "güç eşiği" else "ai",
        "start_measurement_id": first_row["measurement_id"],
        "started_at": first_row["measured_at"],
        "ended_at": ended_at.isoformat(),
        "start_power": first_row["power"],
    }

    try:
        response = session.post(
            "http://127.0.0.1:8000/api/analiz/alarmlar",
            json=payload,
            timeout=15,
        )
        response.raise_for_status()
    except requests.RequestException as error:
        raise SystemExit(
            f"Alarm kaydı doğrulanamadı: {error}\n"
            "API'yi kontrol edip analizi yeniden başlat."
        ) from error

    print(f"ALARM KAYDI ONAYLANDI | {alarm}", flush=True)

STATE_FILE = Path(__file__).with_name("detector_state.json")


def read_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise SystemExit(f"Analiz durum dosyası okunamadı: {error}") from error


def save_state(after_id, recent, previous_time, streak, active, active_start):
    state = {
        "after_id": after_id,
        "recent": list(recent),
        "previous_time": previous_time.isoformat() if previous_time else None,
        "streak": streak,
        "active": active,
        "active_start": active_start if active is not None else None,
    }

    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state), encoding="utf-8")
    temporary.replace(STATE_FILE)
    
def main():
    if os.getenv("ENABLE_LEGACY_DC_DETECTOR") != "1":
        raise SystemExit("Bu analiz 5 V DC modelidir. AC için çalıştırılmadı. Araştırma için ENABLE_LEGACY_DC_DETECTOR=1 ve DC cihaz ayarları gerekir.")
    config = requests.get("http://127.0.0.1:8000/api/config", timeout=10)
    config.raise_for_status()
    profile = config.json()
    if profile.get("mode") != "dc" or profile.get("device_id") != "sim-dc-01" or profile.get("source") != "simulator":
        raise SystemExit("API DC simülasyon modunda değil. Analiz ve checkpoint değiştirilmedi.")
    print("Model hazırlanıyor...", flush=True)
    model, threshold = fit_existing_model()

    state = read_state()
    after_id = state.get("after_id", 0)
    recent = deque(state.get("recent", []), maxlen=WINDOW)
    saved_time = state.get("previous_time")
    previous_time = datetime.fromisoformat(saved_time) if saved_time else None
    streak = state.get("streak", 0)
    active = state.get("active")
    active_start = state.get("active_start")

    print(f"Analiz, {after_id} numaralı kayıttan sonra devam edecek.", flush=True)

    print("Analiz başladı. Durdurmak için Ctrl+C.", flush=True)

    with requests.Session() as session:
        while True:
            try:
                response = session.get(
                    API_URL,
                    params={"after_id": after_id, "limit": 100},
                    timeout=15,
                )
                response.raise_for_status()
                rows = response.json()
            except requests.RequestException as error:
                print(f"API okunamadı, tekrar denenecek: {error}", flush=True)
                time.sleep(3)
                continue

            for row in rows:
                after_id = row["id"]

                if not row["measured_at"]:
                    recent.clear()
                    previous_time = None
                    streak = 0
                    if active is not None:
                        print(f"ALARM KESİLDİ | {active} | ölçüm zamanı eksik")
                        active = None
                    continue

                measured_at = datetime.fromisoformat(row["measured_at"])

                if previous_time is not None:
                    gap = (measured_at - previous_time).total_seconds()
                    if gap <= 0:
                        print(f"Geç veya tekrarlı zaman atlandı | id={after_id}")
                        continue
                    if gap != 1:
                        recent.clear()
                        streak = 0
                        if active is not None:
                            print(f"ALARM KESİLDİ | {active} | ölçüm aralığı bozuldu")
                            active = None

                previous_time = measured_at
                recent.append(row)
                feature = stable_features(recent)[-1]

                if row["power"] > POWER_LIMIT:
                    streak = 0
                    alarm = "güç eşiği"
                else:
                    suspicious = (
                        feature is not None
                        and model.score_samples([feature])[0] < threshold
                    )
                    streak = streak + 1 if suspicious else 0
                    alarm = "AI sapması" if streak >= AI_WAIT else None

                if alarm != active:
                    if active is not None:
                        print(f"ALARM BİTTİ | {active} | {measured_at.isoformat()}")
                        if active_start is not None:
                            save_alarm(session, active, active_start, measured_at)

                    if alarm is not None:
                        detected_at = datetime.now(measured_at.tzinfo)
                        delay = (detected_at - measured_at).total_seconds()

                        print(
                            f"ALARM BAŞLADI | {alarm} | "
                            f"{measured_at.isoformat()} | {row['power']} W | "
                            f"Ölçümden uyarıya: {delay:.2f} sn",
                            flush=True,
                        )
                        

                    active_start = (
                        row if alarm is not None and row.get("measurement_id") else None
                    )
                    active = alarm
            if rows:
                save_state(
                    after_id, recent, previous_time, streak, active, active_start
                )
            if len(rows) < 100:
                time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAnaliz durduruldu.")