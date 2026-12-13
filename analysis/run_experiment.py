"""Kılavuzlu veya serbest DC fan deneyini kaydet ve sonucu raporla."""
import argparse
from datetime import datetime
import json
from pathlib import Path
from time import sleep

import httpx

from analysis import validate_dc_fan
from analysis.dc_fan_detector import FAN_ID, SOURCE


OUTPUT_DIR = Path(__file__).resolve().parents[1] / "runtime" / "fan-experiments"
EVENTS = (("brake", validate_dc_fan.BRAKE_SECONDS),) * 3 + (("stop", 3),) * 2


def now():
    return datetime.now(validate_dc_fan.TR)


def check_live_measurement():
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=5, trust_env=False) as client:
        config = client.get("/api/config").raise_for_status().json()
        if (config.get("mode"), config.get("device_id"), config.get("source")) != ("dc", FAN_ID, SOURCE):
            raise ValueError(f"Beklenen profil: dc / {FAN_ID} / {SOURCE}.")
        rows = client.get("/api/veriler", params={"device_id": FAN_ID, "source": SOURCE, "limit": 1})
        rows = rows.raise_for_status().json()
    if not rows or not rows[0].get("measured_at"):
        raise ValueError("API'de zaman damgalı fan ölçümü bulunamadı.")
    row = rows[0]
    checked_at = now()
    measured_at = validate_dc_fan.timestamp(row["measured_at"])
    age = (checked_at - measured_at).total_seconds()
    if age < -1:
        detail = "ESP32 ve Windows saat eşitlemesini kontrol et."
        if row.get("created_at"):
            recorded_at = validate_dc_fan.timestamp(row["created_at"])
            if (recorded_at - checked_at).total_seconds() > 1:
                detail = "Sunucu kayıt zamanı da ileride. Önce Windows saatini eşitle."
        raise ValueError(f"Saat farkı: Son ölçüm Windows saatinden {-age:.1f} sn ileride. {detail}")
    if age >= 15:
        raise ValueError(f"Son fan ölçümü {age:.1f} sn önce. ESP32 ve MQTT dinleyicisini kontrol et.")


def save_session(path, session):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(session, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def record_experiment(output_dir):
    input("Fan normal çalışmaya hazır olduğunda Enter'a bas: ")
    check_live_measurement()
    start = now()
    folder = output_dir / start.strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    path = folder / "session.json"
    session = {"normal_start": start.isoformat(), "normal_end": None, "events": []}
    save_session(path, session)
    print(f"Kayıt: {path}\n{validate_dc_fan.NORMAL_MINUTES} dakika normal çalışma başladı.", flush=True)
    sleep(validate_dc_fan.NORMAL_MINUTES * 60)
    session["normal_end"] = now().isoformat()
    save_session(path, session)
    print("Normal çalışma tamamlandı.", flush=True)

    for index, (kind, seconds) in enumerate(EVENTS, 1):
        name = "Fren" if kind == "brake" else "Durdurma"
        input(f"{index}/5 {name} ({seconds} sn). Olayı başlattığın anda Enter'a bas: ")
        session["events"].append({"kind": kind, "start": now().isoformat(), "seconds": seconds})
        save_session(path, session)
        sleep(seconds)
        print(f"{name} için ayrılan süre bitti.", flush=True)
        if index < len(EVENTS):
            sleep(3)

    sleep(validate_dc_fan.TAIL_SECONDS + 2)
    return path


def validation_arguments(session, measurements):
    if not session["normal_end"] or len(session["events"]) != len(EVENTS):
        raise ValueError("Oturum tamamlanmamış. Normal çalışma ve beş olay gerekli.")
    arguments = ["--normal", session["normal_start"], session["normal_end"]]
    for event in session["events"]:
        kind, start, seconds = event["kind"], event["start"], event["seconds"]
        if kind == "brake" and seconds == validate_dc_fan.BRAKE_SECONDS:
            arguments.extend(("--fren", start))
        elif kind == "stop" and seconds in (2, 3):
            arguments.extend(("--durdurma", start, str(seconds)))
        else:
            raise ValueError("Oturumda geçersiz olay türü veya süresi var.")
    if measurements:
        arguments.extend(("--measurements", str(measurements)))
    return arguments


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--check", action="store_true", help="Deneye başlamadan canlı ölçümü kontrol et.")
    source.add_argument("--serbest", "--free", action="store_true",
                        help="Beklemeden, istediğin sırada fren ve durdurma kaydet.")
    source.add_argument("--session", type=Path, help="Tamamlanmış bir oturumun session.json dosyası.")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR, help="Yeni deney kayıtlarının dizini.")
    parser.add_argument("--measurements", type=Path, help="Çevrimdışı doğrulama için ölçüm JSON'u.")
    args = parser.parse_args(argv)
    if args.measurements and not args.session:
        parser.error("--measurements için --session gerekli.")

    try:
        if args.check:
            check_live_measurement()
            print("Fan ölçümü güncel. Deney başlatılabilir.")
            return 0
        if args.serbest:
            from analysis.free_experiment import record
            check_live_measurement()
            path = record(args.output_dir, save_session, now)
            if path is None:
                return 0
        else:
            path = args.session or record_experiment(args.output_dir)
        session = json.loads(path.read_text(encoding="utf-8-sig"))
        if session.get("mode") == "free":
            from analysis.free_experiment import report_session
            return report_session(path, session, args.measurements)
        arguments = validation_arguments(session, args.measurements)
        report = path.with_name(f"{path.stem}-report.md")
        result = validate_dc_fan.main(arguments, report_path=report, activate=False)
    except (KeyboardInterrupt, EOFError):
        print("\nDeney kesildi. Varsa kaydedilmiş olaylar oturum dosyasında duruyor.")
        return 130
    except httpx.HTTPError:
        parser.exit(1, "Yerel API'den ölçüm alınamadı. Önce .\\start.ps1 ile sistemi başlat.\n")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Deney açılamadı veya kaydedilemedi: {error}\n")
    print(f"Deney raporu: {report}")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
